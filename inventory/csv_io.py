import csv
from io import StringIO

from django.core.exceptions import ValidationError

from .models import PolishItem

FIELDS = ("brand", "name", "condition", "color", "notes", "public_description")
REQUIRED_FIELDS = {"brand", "name", "condition"}
MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS = 5000


def read_items(upload, owner):
    if upload.size > MAX_BYTES:
        raise ValidationError("Choose a CSV file no larger than 5 MiB.")
    items = []
    try:
        source = StringIO(upload.read().decode("utf-8-sig"), newline="")
        reader = csv.reader(source, strict=True)
        headers = [header.strip().lower() for header in next(reader, [])]
        columns = set(headers)
        if (
            len(columns) != len(headers)
            or not REQUIRED_FIELDS <= columns
            or columns.difference(FIELDS)
        ):
            raise ValidationError("Use the listed column names and include brand, name and condition.")

        validators = {field: PolishItem._meta.get_field(field).formfield() for field in headers}
        for row in reader:
            if not row:
                continue
            if len(items) >= MAX_ROWS:
                raise ValidationError("Upload up to 5,000 polishes per file.")
            if len(row) != len(headers):
                raise ValidationError(f"Line {reader.line_num} has the wrong number of columns.")
            values = {}
            for field, value in zip(headers, row):
                try:
                    values[field] = validators[field].clean(value)
                except ValidationError as error:
                    raise ValidationError(f"Line {reader.line_num}, {field}: {error.messages[0]}") from error
            items.append(PolishItem(owner=owner, **values))
    except UnicodeDecodeError as error:
        raise ValidationError("Save the file as UTF-8 CSV and try again.") from error
    except csv.Error as error:
        raise ValidationError(f"Invalid CSV at line {reader.line_num}. Check quoting and field length.") from error
    if not items:
        raise ValidationError("Add at least one polish row below the header.")
    return items


def spreadsheet_cell(value):
    # Spreadsheet programs can execute formula-like text even in CSV quotes.
    if value.startswith(("\t", "\r", "\n")) or value.lstrip().startswith(("=", "+", "-", "@", "＝", "＋", "－", "＠")):
        return "'" + value
    return value
