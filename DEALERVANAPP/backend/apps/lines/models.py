from django.conf import settings
from django.db import models


def normalize_serial(value):
    return str(value or "").strip().upper().replace(" ", "")


def luhn_check_digit(body):
    """Check digit for an ICCID body (all digits but the last)."""
    total = 0
    for index, char in enumerate(reversed(body)):
        digit = int(char)
        if index % 2 == 0:
            digit *= 2
            if digit > 9:
                digit -= 9
        total += digit
    return str((10 - total % 10) % 10)


def is_iccid(value):
    return value.isdigit() and 18 <= len(value) <= 22 and luhn_check_digit(value[:-1]) == value[-1]


MAX_BOX_SIZE = 5000


def iccid_range(start, end):
    """Every SIM serial (ICCID) from start to end inclusive.

    A box label shows the first and last serial. The last digit of an ICCID is a
    check digit, so the cards in between are the consecutive bodies (serial
    without its last digit), each followed by its own check digit. Raises
    ValueError with a readable message when the range isn't usable.
    """
    start = normalize_serial(start)
    end = normalize_serial(end)
    for label, value in (("start", start), ("end", end)):
        if not is_iccid(value):
            raise ValueError(f"The {label} serial isn't a valid SIM serial number. Scan it again or check the digits.")
    if len(start) != len(end):
        raise ValueError("The start and end serials have different lengths.")
    first, last = int(start[:-1]), int(end[:-1])
    if last < first:
        raise ValueError("The end serial comes before the start serial.")
    count = last - first + 1
    if count > MAX_BOX_SIZE:
        raise ValueError(f"That range has {count} SIM cards; a box can hold at most {MAX_BOX_SIZE}.")
    width = len(start) - 1
    serials = []
    for number in range(first, last + 1):
        body = str(number).zfill(width)
        serials.append(body + luhn_check_digit(body))
    return serials


class LineBatch(models.Model):
    """A box of SIM cards, as labelled by the supplier.

    `reference` is the supplier batch code printed on the label and `box_number`
    the large number at the top. `holder` is whoever has the box now: nobody
    (in the warehouse), a Driver delivering it, or a Brand Ambassador selling it.
    """

    name = models.CharField(max_length=150, unique=True)
    reference = models.CharField(max_length=100)
    box_number = models.CharField(max_length=20, blank=True)
    start_serial = models.CharField(max_length=30, blank=True)
    end_serial = models.CharField(max_length=30, blank=True)
    quantity = models.PositiveIntegerField(default=0)
    activate_by = models.DateField(null=True, blank=True)
    imported_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="line_batches")
    holder = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="held_line_batches",
    )
    deliver_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="incoming_line_batches",
    )
    holder_since = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["reference", "box_number"], name="unique_box_per_batch_reference"),
        ]

    def __str__(self):
        return self.name


class BatchAssignment(models.Model):
    """Who held a box, when, and why it moved on."""

    class Purpose(models.TextChoices):
        SELL = "SELL", "Selling"
        DELIVER = "DELIVER", "Delivering"

    batch = models.ForeignKey(LineBatch, on_delete=models.PROTECT, related_name="assignments")
    holder = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="batch_assignments")
    purpose = models.CharField(max_length=10, choices=Purpose.choices)
    deliver_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="batch_deliveries_expected",
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="batch_assignments_made"
    )
    started_at = models.DateTimeField()
    ended_at = models.DateTimeField(null=True, blank=True)
    end_reason = models.CharField(max_length=40, blank=True)
    reason = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["-started_at", "-pk"]
        indexes = [models.Index(fields=["batch", "ended_at"])]


class Line(models.Model):
    class Status(models.TextChoices):
        IN_STOCK = "IN_STOCK", "In stock"
        ALLOCATED = "ALLOCATED", "Allocated"
        REGISTERED = "REGISTERED", "Registered"
        DEACTIVATED = "DEACTIVATED", "Deactivated"

    serial_number = models.CharField(max_length=100, unique=True)
    batch = models.ForeignKey(LineBatch, on_delete=models.PROTECT, related_name="lines")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.IN_STOCK)
    allocated_to = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="allocated_lines"
    )
    activated_at = models.DateTimeField(null=True, blank=True)
    deactivated_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        self.serial_number = normalize_serial(self.serial_number)
        super().save(*args, **kwargs)


class LineAllocation(models.Model):
    line = models.ForeignKey(Line, on_delete=models.PROTECT, related_name="allocations")
    ambassador = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="line_allocations")
    allocated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="line_allocations_made")
    effective_from = models.DateTimeField()
    effective_to = models.DateTimeField(null=True, blank=True)
    reason = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class LineRegistration(models.Model):
    line = models.OneToOneField(Line, on_delete=models.PROTECT, related_name="registration")
    registered_by = (
        models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
        if False
        else models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="line_registrations")
    )
    customer_name = models.CharField(max_length=200, blank=True)
    customer_phone = models.CharField(max_length=20, blank=True)
    activation_confirmed = models.BooleanField(default=False)
    registered_at = models.DateTimeField(auto_now_add=True)
