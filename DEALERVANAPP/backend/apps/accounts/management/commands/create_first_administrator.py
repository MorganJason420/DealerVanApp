from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from apps.accounts.models import User, normalize_phone


class Command(BaseCommand):
    help = "One-time bootstrap of the first Administrator"

    def add_arguments(self, p):
        p.add_argument("--phone", required=True)
        p.add_argument("--name", required=True)
        p.add_argument("--password", required=True)

    def handle(self, *args, **o):
        if User.objects.filter(role="ADMINISTRATOR", status="ACTIVE").exists():
            raise CommandError("A first Administrator already exists.")
        if User.objects.filter(phone=normalize_phone(o["phone"])).exists():
            raise CommandError("Phone number already exists.")
        if len(o["password"]) < 12:
            raise CommandError("Administrator passwords must contain at least 12 characters.")
        try:
            validate_password(o["password"])
        except ValidationError as exc:
            raise CommandError("; ".join(exc.messages))
        User.objects.create_superuser(phone=o["phone"], full_name=o["name"], password=o["password"])
        self.stdout.write(self.style.SUCCESS("First Administrator created and activated."))
