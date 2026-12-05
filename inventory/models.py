from django.conf import settings
from django.db import models, transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver

from .storage import delete_swatch, private_storage, swatch_path


class PolishItem(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="polish_items",
    )
    brand = models.CharField(max_length=100)
    name = models.CharField(max_length=100)
    color = models.CharField(max_length=100, blank=True)
    condition = models.CharField(max_length=50)
    notes = models.TextField(blank=True)
    is_for_sale = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_public = models.BooleanField(default=False)
    public_description = models.TextField(blank=True)
    swatch_image = models.ImageField(blank=True, storage=private_storage, upload_to=swatch_path)

    def __str__(self):
        return f"{self.brand} - {self.name}"


@receiver(post_delete, sender=PolishItem)
def remove_deleted_swatch(sender, instance, using, **kwargs):
    swatch = instance.swatch_image
    transaction.on_commit(lambda: delete_swatch(swatch.storage, swatch.name), using=using)


class LegacyPolishImport(models.Model):
    source_dataset = models.CharField(max_length=100)
    source_item_id = models.PositiveBigIntegerField()
    source_owner_id = models.PositiveBigIntegerField()
    destination_owner_id = models.PositiveBigIntegerField()
    source_fingerprint = models.CharField(max_length=64)
    item = models.OneToOneField(PolishItem, null=True, on_delete=models.SET_NULL)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("source_dataset", "source_item_id"), name="unique_legacy_polish_source"
            )
        ]
