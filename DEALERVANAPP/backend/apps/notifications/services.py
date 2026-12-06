from django.db import transaction
from django.utils import timezone

from .models import Notification, NotificationDelivery


@transaction.atomic
def create_notification(
    recipient,
    title,
    body,
    data=None,
    dedupe_key="",
):
    recipient = type(recipient).objects.select_for_update().get(pk=recipient.pk)
    if dedupe_key:
        existing = (
            Notification.objects.filter(recipient=recipient, dedupe_key=dedupe_key)
            .order_by("pk")
            .first()
        )
        if existing:
            return existing, False

    notification = Notification.objects.create(
        recipient=recipient,
        title=title,
        body=body,
        data=data or {},
        dedupe_key=dedupe_key,
    )
    NotificationDelivery.objects.create(
        notification=notification,
        channel="IN_APP",
        delivered_at=timezone.now(),
    )
    return notification, True
