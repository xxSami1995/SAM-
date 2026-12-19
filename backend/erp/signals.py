"""Audit trail: every create/update/delete of business records is logged with user and time."""
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from .middleware import get_current_user

SKIP = {"AuditLog", "StockMove", "Sequence", "JournalLine", "Token", "Session", "ProductionConsumption"}


def _log(sender, instance, action):
    if sender.__name__ in SKIP or sender._meta.app_label != "erp":
        return
    from .models import AuditLog
    u = get_current_user()
    try:
        AuditLog.objects.create(user=u if getattr(u, "is_authenticated", False) else None, action=action,
                                model=sender.__name__, object_id=str(instance.pk), object_repr=str(instance)[:200],
                                changes={"status": getattr(instance, "status", None)} if hasattr(instance, "status") else {})
    except Exception:  # never block business operations because of audit
        pass


@receiver(post_save)
def on_save(sender, instance, created, **kw):
    if kw.get("raw"):
        return
    _log(sender, instance, "create" if created else "update")


@receiver(post_delete)
def on_delete(sender, instance, **kw):
    _log(sender, instance, "delete")
