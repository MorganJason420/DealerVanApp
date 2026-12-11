from django.conf import settings
from django.db import models

from apps.fleet.models import Vehicle
from apps.organisation.models import Outlet


# Create your models here.
class Expense(models.Model):
    class Category(models.TextChoices):
        FUEL = "FUEL", "Fuel"
        AIRTIME = "AIRTIME", "Airtime"
        MAINTENANCE = "MAINTENANCE", "Vehicle maintenance"
        COMPLIANCE = "COMPLIANCE", "Vehicle compliance"
        OTHER = "OTHER", "Other"

    amount = models.DecimalField(max_digits=12, decimal_places=2)
    date = models.DateField()
    category = models.CharField(max_length=20, choices=Category.choices)
    description = models.TextField()
    vehicle = models.ForeignKey(Vehicle, null=True, blank=True, on_delete=models.PROTECT, related_name="expenses")
    outlet = models.ForeignKey(Outlet, null=True, blank=True, on_delete=models.PROTECT, related_name="expenses")
    receipt = models.FileField(upload_to="receipts/%Y/%m/", blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="expenses_created")
    is_void = models.BooleanField(default=False)
    void_reason = models.TextField(blank=True)
    replaced_by = models.OneToOneField("self", null=True, blank=True, on_delete=models.PROTECT, related_name="replaces")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class FuelTransaction(models.Model):
    expense = models.OneToOneField(Expense, on_delete=models.PROTECT, related_name="fuel_details")
    liters = models.DecimalField(max_digits=10, decimal_places=3)
    price_per_liter = models.DecimalField(max_digits=10, decimal_places=2)
    odometer = models.PositiveIntegerField(null=True, blank=True)


class AirtimeTransaction(models.Model):
    expense = models.OneToOneField(Expense, on_delete=models.PROTECT, related_name="airtime_details")
    recipient_phone = models.CharField(max_length=20)
    network = models.CharField(max_length=50)
