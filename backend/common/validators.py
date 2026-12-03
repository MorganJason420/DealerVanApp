import os
import magic
from django.core.exceptions import ValidationError

ALLOWED_DOCUMENT_TYPES = {
    'application/pdf': 'pdf',
    'image/jpeg': 'jpg',
    'image/png': 'png',
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document': 'docx',
    'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': 'xlsx',
}


def validate_document(upload):
    if upload.size > 10 * 1024 * 1024:
        raise ValidationError('File exceeds the 10 MB limit.')
    upload.seek(0)
    mime = magic.from_buffer(upload.read(2048), mime=True)
    upload.seek(0)
    if mime not in ALLOWED_DOCUMENT_TYPES:
        raise ValidationError('Unsupported file type or invalid file content.')
