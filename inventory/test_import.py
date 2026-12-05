import hashlib
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError
from django.test import TestCase

from inventory.models import LegacyPolishImport, PolishItem


class LegacyInventoryImportTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = get_user_model().objects.create_user(username="inventory-owner")
        cls.other_owner = get_user_model().objects.create_user(username="another-owner")

    def setUp(self):
        temp_dir = self.enterContext(TemporaryDirectory())
        self.snapshot = Path(temp_dir) / "source.sqlite3"
        with closing(sqlite3.connect(self.snapshot)) as source, source:
            source.executescript("""
                CREATE TABLE accounts_customuser (id INTEGER PRIMARY KEY);
                INSERT INTO accounts_customuser VALUES (42);
                CREATE TABLE inventory_polishitem (
                    id INTEGER PRIMARY KEY,
                    owner_id INTEGER NOT NULL REFERENCES accounts_customuser(id),
                    brand TEXT NOT NULL,
                    name TEXT NOT NULL,
                    color TEXT NOT NULL,
                    condition TEXT NOT NULL,
                    notes TEXT NOT NULL,
                    is_for_sale BOOLEAN NOT NULL,
                    created_at DATETIME NOT NULL
                );
                INSERT INTO inventory_polishitem VALUES
                    (10, 42, 'Example', 'Violet', 'purple', 'Opened',
                     'Private detail', 1, '2026-02-01 09:30:00'),
                    (11, 42, 'Example', 'Blue', '', 'New',
                     '', 0, '2026-02-02 09:30:00');
            """)

    def run_import(self, *args, destination_id=None, map_owner=True):
        options = ["--dataset", "test-snapshot"]
        if map_owner:
            destination_id = self.owner.pk if destination_id is None else destination_id
            options += ["--owner-map", f"42={destination_id}"]
        output = StringIO()
        call_command(
            "import_painted_tips", str(self.snapshot), *options, *args, stdout=output,
        )
        return output.getvalue()

    def test_dry_run_preserves_both_databases(self):
        source_digest = hashlib.sha256(self.snapshot.read_bytes()).digest()
        self.assertIn("would import 2 items", self.run_import())
        self.assertFalse(PolishItem.objects.exists())
        self.assertFalse(LegacyPolishImport.objects.exists())
        self.assertEqual(hashlib.sha256(self.snapshot.read_bytes()).digest(), source_digest)
        self.assertEqual(list(self.snapshot.parent.iterdir()), [self.snapshot])

    def test_import_preserves_fields_and_rerun_preserves_destination_changes(self):
        self.assertIn("Imported 2 items", self.run_import("--commit"))
        item = PolishItem.objects.get(name="Violet")
        self.assertEqual(item.owner, self.owner)
        self.assertEqual(item.created_at, datetime(2026, 2, 1, 9, 30, tzinfo=UTC))
        self.assertEqual(item.notes, "Private detail")
        self.assertTrue(item.is_for_sale)
        self.assertFalse(item.is_public)
        item.name = "Edited violet"
        item.save()
        PolishItem.objects.get(name="Blue").delete()
        self.assertIn("Already recorded: 2", self.run_import("--commit"))
        self.assertEqual(list(PolishItem.objects.values_list("name", flat=True)), ["Edited violet"])

    def test_owner_mapping_must_be_complete_and_stable(self):
        with self.assertRaisesMessage(CommandError, "Owner map must cover exactly"):
            self.run_import("--commit", map_owner=False)
        with self.assertRaisesMessage(CommandError, "Missing destination owners"):
            self.run_import("--commit", destination_id=999999)
        self.assertFalse(PolishItem.objects.exists())
        self.run_import("--commit")
        with self.assertRaisesMessage(CommandError, "conflicts"):
            self.run_import("--commit", destination_id=self.other_owner.pk)
        self.assertEqual(PolishItem.objects.filter(owner=self.owner).count(), 2)

    def test_changed_source_row_conflicts(self):
        self.run_import("--commit")
        with closing(sqlite3.connect(self.snapshot)) as source, source:
            source.execute("UPDATE inventory_polishitem SET notes = 'Changed' WHERE id = 10")
        with self.assertRaisesMessage(CommandError, "conflicts"):
            self.run_import("--commit")
        self.assertEqual(PolishItem.objects.get(name="Violet").notes, "Private detail")

    def test_destination_failure_rolls_back_items_and_ledger(self):
        create = LegacyPolishImport.objects.create

        def create_first_only(**fields):
            if fields["source_item_id"] == 10:
                return create(**fields)
            raise IntegrityError("test failure")

        with patch.object(LegacyPolishImport.objects, "create", side_effect=create_first_only):
            with self.assertRaisesMessage(CommandError, "No import changes were committed"):
                self.run_import("--commit")
        self.assertFalse(PolishItem.objects.exists())
        self.assertFalse(LegacyPolishImport.objects.exists())
