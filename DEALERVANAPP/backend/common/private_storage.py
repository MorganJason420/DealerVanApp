import os
from pathlib import Path

from django.conf import settings
from django.core.files.storage import FileSystemStorage, default_storage
from django.utils.deconstruct import deconstructible


@deconstructible
class PrivateDocumentStorage(FileSystemStorage):
    def __init__(self):
        super().__init__(location=None, base_url=None)

    @property
    def location(self):
        return str(Path(settings.PRIVATE_MEDIA_ROOT))

    @property
    def legacy_storage(self):
        # Resolved on each use so MEDIA_ROOT changes (e.g. override_settings in
        # tests) are honoured instead of being fixed at import time.
        return FileSystemStorage(location=settings.MEDIA_ROOT, base_url=None)

    def _private_exists(self, name):
        return os.path.lexists(super().path(name))

    def exists(self, name):
        return self._private_exists(name) or self.legacy_storage.exists(name)

    def open(self, name, mode="rb"):
        if self._private_exists(name):
            return super().open(name, mode)
        return self.legacy_storage.open(name, mode)

    def path(self, name):
        return super().path(name)

    def size(self, name):
        if self._private_exists(name):
            return super().size(name)
        return self.legacy_storage.size(name)

    def delete(self, name):
        if self._private_exists(name):
            return super().delete(name)
        return self.legacy_storage.delete(name)


def private_document_storage():
    if settings.STORAGE_BACKEND == "s3":
        return default_storage
    return PrivateDocumentStorage()
