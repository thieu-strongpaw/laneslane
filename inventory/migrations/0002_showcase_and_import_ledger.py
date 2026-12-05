import django.db.models.deletion
from django.db import migrations, models
from django.utils import timezone

import inventory.storage


class Migration(migrations.Migration):
    dependencies = [("inventory", "0001_initial")]

    operations = [
        migrations.AddField(
            model_name="polishitem",
            name="updated_at",
            field=models.DateTimeField(auto_now=True, default=timezone.now),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="polishitem",
            name="is_public",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="polishitem",
            name="public_description",
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name="polishitem",
            name="swatch_image",
            field=models.ImageField(
                blank=True,
                storage=inventory.storage.private_storage,
                upload_to=inventory.storage.swatch_path,
            ),
        ),
        migrations.CreateModel(
            name="LegacyPolishImport",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("source_dataset", models.CharField(max_length=100)),
                ("source_item_id", models.PositiveBigIntegerField()),
                ("source_owner_id", models.PositiveBigIntegerField()),
                ("destination_owner_id", models.PositiveBigIntegerField()),
                ("source_fingerprint", models.CharField(max_length=64)),
                ("item", models.OneToOneField(null=True, on_delete=django.db.models.deletion.SET_NULL, to="inventory.polishitem")),
            ],
            options={
                "constraints": [
                    models.UniqueConstraint(
                        fields=("source_dataset", "source_item_id"), name="unique_legacy_polish_source"
                    )
                ]
            },
        ),
    ]
