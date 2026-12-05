import logging
from pathlib import Path
from uuid import uuid4

from django.core.files.storage import FileSystemStorage, storages

logger = logging.getLogger(__name__)


class PrivateInventoryStorage(FileSystemStorage):
    def url(self, name):
        raise ValueError("Use a permission-checked swatch route.")


def private_storage():
    return storages["inventory_private"]


def swatch_path(instance, filename):
    return f"swatches/{uuid4().hex}{Path(filename).suffix.lower()}"


def delete_swatch(storage, name):
    if name:
        try:
            storage.delete(name)
        except OSError:
            logger.exception("Could not remove inventory swatch %s", name)
