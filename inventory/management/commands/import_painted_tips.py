import hashlib
import json
import re
import sqlite3
from contextlib import closing
from datetime import UTC
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError, transaction
from django.utils.dateparse import parse_datetime

from inventory.models import LegacyPolishImport, PolishItem


TEXT_FIELDS = ("brand", "name", "color", "condition", "notes")
SOURCE_FIELDS = (
    "id", "owner_id", *TEXT_FIELDS, "is_for_sale", "created_at",
)
SQLITE_MAX_ID = 2**63 - 1


def positive_id(value):
    return type(value) is int and 0 < value <= SQLITE_MAX_ID


def parse_owner_map(entries):
    mapping = {}
    for entry in entries:
        if re.fullmatch(r"[0-9]{1,19}=[0-9]{1,19}", entry) is None:
            raise CommandError("Use --owner-map SOURCE_ID=DEST_ID with positive integers.")
        source_id, destination_id = map(int, entry.split("="))
        if not positive_id(source_id) or not positive_id(destination_id):
            raise CommandError("Owner IDs must be positive SQLite integer IDs.")
        if source_id in mapping:
            raise CommandError(f"Source owner {source_id} is mapped more than once.")
        mapping[source_id] = destination_id
    return mapping


def read_source(path):
    # The source must be a standalone, frozen snapshot. Immutable mode avoids
    # opening writable journals or creating shared-memory files beside it.
    if not path.is_file():
        raise CommandError("The Painted Tips snapshot is not a regular file.")
    if any(Path(f"{path}{suffix}").exists() for suffix in ("-wal", "-shm", "-journal")):
        raise CommandError("Create a standalone SQLite backup without journal sidecars.")
    try:
        with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro&immutable=1", uri=True)) as source:
            columns = {column[1] for column in source.execute("PRAGMA table_info(inventory_polishitem)")}
            if columns != set(SOURCE_FIELDS):
                raise CommandError("The snapshot does not match the legacy inventory schema.")
            source_owners = {row[0] for row in source.execute("SELECT id FROM accounts_customuser")}
            fields = ", ".join(SOURCE_FIELDS)
            rows = source.execute(f"SELECT {fields} FROM inventory_polishitem ORDER BY id").fetchall()
    except sqlite3.Error:
        raise CommandError("Could not read the Painted Tips SQLite snapshot.") from None
    return source_owners, rows


def prepare_item(row):
    values = dict(zip(SOURCE_FIELDS, row))
    item_id = values["id"]
    if not positive_id(item_id) or not positive_id(values["owner_id"]):
        raise CommandError("The snapshot contains an invalid item or owner ID.")
    try:
        for field_name in TEXT_FIELDS:
            value = values[field_name]
            if not isinstance(value, str):
                raise ValidationError(field_name)
            PolishItem._meta.get_field(field_name).clean(value, None)
        if type(values["is_for_sale"]) is not int or values["is_for_sale"] not in (0, 1):
            raise ValidationError("is_for_sale")
        created_at = parse_datetime(values["created_at"])
        if created_at is None:
            raise ValueError
        # Django's SQLite backend stores naive timestamps in UTC.
        created_at = (
            created_at.replace(tzinfo=UTC)
            if created_at.tzinfo is None
            else created_at.astimezone(UTC)
        )
    except (ValidationError, ValueError, TypeError, OverflowError):
        raise CommandError(f"Source item {item_id} contains invalid inventory values.") from None
    fingerprint = hashlib.sha256(json.dumps(row).encode("utf-8")).hexdigest()
    fields = {name: values[name] for name in TEXT_FIELDS}
    fields["is_for_sale"] = bool(values["is_for_sale"])
    return item_id, values["owner_id"], created_at, fingerprint, fields


class Command(BaseCommand):
    help = "Validate or import inventory from a frozen legacy Painted Tips SQLite snapshot."
    requires_migrations_checks = True

    def add_arguments(self, parser):
        parser.add_argument("snapshot", type=Path)
        parser.add_argument("--dataset", required=True, help="Stable label for this source inventory.")
        parser.add_argument("--owner-map", action="append", default=[], metavar="SOURCE_ID=DEST_ID")
        parser.add_argument("--commit", action="store_true", help="Write records after validation.")

    def handle(self, *args, **options):
        dataset = options["dataset"]
        if re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,99}", dataset) is None:
            raise CommandError("Use a lowercase dataset label with letters, digits, dashes or underscores.")
        owner_map = parse_owner_map(options["owner_map"])
        source_owners, rows = read_source(options["snapshot"].resolve())
        items = [prepare_item(row) for row in rows]
        if len({item[0] for item in items}) != len(items):
            raise CommandError("The snapshot contains duplicate source item IDs.")
        required_owners = {item[1] for item in items}
        if required_owners - source_owners:
            raise CommandError("The snapshot has inventory with missing source owners.")
        if set(owner_map) != required_owners:
            missing = sorted(required_owners - owner_map.keys())
            extra = sorted(owner_map.keys() - required_owners)
            raise CommandError(f"Owner map must cover exactly the inventory owners. Missing: {missing}. Extra: {extra}.")
        try:
            with transaction.atomic():
                new_items = self.transfer(dataset, items, owner_map, options["commit"])
        except DatabaseError:
            raise CommandError("Destination database error. No import changes were committed.") from None
        existing = len(items) - new_items
        if options["commit"]:
            self.stdout.write(f"Imported {new_items} items. Already recorded: {existing}.")
        else:
            self.stdout.write(f"Dry run: would import {new_items} items. Already recorded: {existing}.")

    def transfer(self, dataset, items, owner_map, commit):
        destination_ids = set(owner_map.values())
        destination_owners = set(
            get_user_model().objects.filter(pk__in=destination_ids).values_list("pk", flat=True)
        )
        if destination_ids - destination_owners:
            raise CommandError(f"Missing destination owners: {sorted(destination_ids - destination_owners)}.")

        existing = {
            record.source_item_id: record
            for record in LegacyPolishImport.objects.filter(source_dataset=dataset)
        }
        pending = []
        for item_id, owner_id, created_at, fingerprint, fields in items:
            destination_id = owner_map[owner_id]
            record = existing.get(item_id)
            if record is None:
                pending.append((item_id, owner_id, destination_id, created_at, fingerprint, fields))
            elif (
                record.source_fingerprint != fingerprint
                or record.source_owner_id != owner_id
                or record.destination_owner_id != destination_id
            ):
                raise CommandError(f"Source item {item_id} conflicts with an earlier import.")

        if commit:
            for item_id, owner_id, destination_id, created_at, fingerprint, fields in pending:
                item = PolishItem.objects.create(owner_id=destination_id, is_public=False, **fields)
                PolishItem.objects.filter(pk=item.pk).update(created_at=created_at)
                LegacyPolishImport.objects.create(
                    source_dataset=dataset,
                    source_item_id=item_id,
                    source_owner_id=owner_id,
                    destination_owner_id=destination_id,
                    source_fingerprint=fingerprint,
                    item=item,
                )
        return len(pending)
