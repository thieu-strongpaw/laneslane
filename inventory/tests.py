import csv
from io import BytesIO, StringIO
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.storage import storages
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from PIL import Image

from .models import PolishItem


def url(name, item=None):
    return reverse(f"painted_tips:{name}", args=[item.pk] if item else [])


def swatch_upload(color="red"):
    output = BytesIO()
    Image.new("RGB", (8, 8), color).save(output, format="PNG")
    return SimpleUploadedFile("swatch.png", output.getvalue(), content_type="image/png")


class InventoryTests(TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.enterContext(
            override_settings(
                STORAGES={
                    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
                    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
                    "inventory_private": {
                        "BACKEND": "inventory.storage.PrivateInventoryStorage",
                        "OPTIONS": {"location": temporary.name},
                    },
                },
            )
        )
        self.enterContext(
            patch.object(PolishItem._meta.get_field("swatch_image"), "storage", storages["inventory_private"])
        )
        users = get_user_model().objects
        self.owner = users.create_user(username="inventory-owner", password="sample-password")
        self.other = users.create_user(username="other-owner")
        self.polish = PolishItem.objects.create(
            owner=self.owner,
            brand="Studio",
            name="Rose",
            color="Rose pink",
            condition="Opened",
            notes="Private note",
            public_description="Sheer pink",
            is_for_sale=True,
        )
        self.fields = {"brand": "Studio", "name": "Red", "condition": "New"}

    def test_login_redirect_and_post_logout(self):
        self.assertRedirects(self.client.get(url("inventory")), f"{url('login')}?next={url('inventory')}")
        response = self.client.post(
            url("login"), {"username": self.owner.username, "password": "sample-password", "next": "//example.test/"}
        )
        self.assertRedirects(response, url("inventory"))
        self.assertEqual(self.client.get(url("logout")).status_code, 405)
        response = self.client.post(url("logout"), {"next": "//example.test/"})
        self.assertRedirects(response, url("landing"))
        self.assertEqual(self.client.get(url("inventory")).status_code, 302)

    def test_csv_routes_require_login_and_import_requires_csrf(self):
        for route in ("inventory_import", "inventory_export"):
            self.assertRedirects(self.client.get(url(route)), f"{url('login')}?next={url(route)}")
        self.assertEqual(self.client.post(url("inventory_import")).status_code, 302)
        guarded = Client(enforce_csrf_checks=True)
        guarded.force_login(self.owner)
        self.assertEqual(guarded.post(url("inventory_import")).status_code, 403)

    def test_csv_import_creates_private_items_and_rejects_invalid_batches(self):
        self.client.force_login(self.owner)
        endpoint = url("inventory_import")
        bad = b"brand,name,condition\nStudio,Valid,New\nStudio,,New\n"
        response = self.client.post(endpoint, {"file": SimpleUploadedFile("bad.csv", bad)})
        self.assertContains(response, "Line 3, name:")
        self.assertFalse(PolishItem.objects.filter(name="Valid").exists())
        forbidden = b"brand,name,condition,is_public\nStudio,Blue,New,True\n"
        response = self.client.post(endpoint, {"file": SimpleUploadedFile("publish.csv", forbidden)})
        self.assertContains(response, "Use the listed column names")
        good = '\ufeffbrand,name,condition,notes\nStudio,"Bleu, foncé",New,"Line one\nLine two"\n'.encode()
        response = self.client.post(endpoint, {"file": SimpleUploadedFile("good.csv", good)}, follow=True)
        self.assertContains(response, "Imported 1 polish")
        item = PolishItem.objects.get(name="Bleu, foncé")
        self.assertEqual(item.owner, self.owner)
        self.assertEqual(item.notes, "Line one\nLine two")
        self.assertFalse(item.is_public)

    def test_csv_export_is_owner_scoped_and_escapes_spreadsheet_formulas(self):
        self.polish.notes = "=1+1"
        self.polish.save()
        PolishItem.objects.create(owner=self.other, brand="Other", name="Hidden", condition="New")
        self.client.force_login(self.owner)
        response = self.client.get(url("inventory_export"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("attachment", response["Content-Disposition"])
        self.assertIn("no-store", response["Cache-Control"])
        rows = list(csv.DictReader(StringIO(response.content.decode("utf-8-sig"))))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["name"], self.polish.name)
        self.assertEqual(rows[0]["notes"], "'=1+1")
        self.assertNotIn("owner", rows[0])

    def test_create_edit_filter_and_delete(self):
        self.client.force_login(self.owner)
        response = self.client.post(url("inventory_add"), {
            **self.fields, "owner": self.other.pk, "is_public": True, "is_for_sale": True,
        })
        item = PolishItem.objects.get(name="Red")
        self.assertRedirects(response, url("inventory_detail", item))
        self.assertEqual(item.owner, self.owner)
        self.assertFalse(item.is_public)
        self.assertFalse(item.is_for_sale)
        response = self.client.get(url("inventory"), {"q": "pink", "visibility": "private"})
        self.assertContains(response, self.polish.name)
        self.assertNotContains(response, ">Red<")
        response = self.client.post(url("inventory_edit", item), {
            **self.fields, "name": "Blue", "revision": item.updated_at.isoformat(), "notes": "Owner notes",
        })
        self.assertRedirects(response, url("inventory_detail", item))
        self.assertContains(self.client.get(url("inventory_detail", item)), "Owner notes")
        self.assertEqual(self.client.get(url("inventory_delete", item)).status_code, 200)
        self.assertTrue(PolishItem.objects.filter(pk=item.pk).exists())
        self.assertRedirects(self.client.post(url("inventory_delete", item)), url("inventory"))
        self.assertFalse(PolishItem.objects.filter(pk=item.pk).exists())

    def test_other_user_cannot_see_or_manipulate_item(self):
        self.client.force_login(self.other)
        self.assertNotContains(self.client.get(url("inventory")), self.polish.name)
        for name in ("inventory_detail", "inventory_edit", "inventory_delete", "inventory_swatch"):
            with self.subTest(name=name):
                self.assertEqual(self.client.get(url(name, self.polish)).status_code, 404)
        for name in ("inventory_edit", "inventory_delete", "inventory_publish", "inventory_unpublish"):
            with self.subTest(name=name):
                self.assertEqual(self.client.post(url(name, self.polish), self.fields).status_code, 404)
        self.polish.refresh_from_db()
        self.assertFalse(self.polish.is_public)
        self.assertEqual(self.polish.name, "Rose")

    def test_empty_collection_and_inventory_show_descriptive_messages(self):
        response = self.client.get(url("collection"))
        self.assertContains(response, "No nail polishes have been published yet.")
        self.client.force_login(self.other)
        response = self.client.get(url("inventory"))
        self.assertContains(response, "Your inventory is empty.")
        self.assertContains(response, f'href="{url("inventory_add")}"')
        self.client.force_login(self.owner)
        response = self.client.get(url("inventory"), {"q": "teal"})
        self.assertContains(response, "No polishes match your search or filters.")

    def test_publication_requires_post_and_csrf_and_only_exposes_allowed_fields(self):
        public = Client()
        detail = url("collection_detail", self.polish)
        self.assertEqual(public.get(detail).status_code, 404)
        self.assertNotContains(public.get(url("collection")), self.polish.name)
        guarded = Client(enforce_csrf_checks=True)
        guarded.force_login(self.owner)
        publish = url("inventory_publish", self.polish)
        self.assertEqual(guarded.get(publish).status_code, 405)
        self.assertEqual(guarded.post(publish).status_code, 403)
        guarded.get(url("inventory_detail", self.polish))
        csrf_token = guarded.cookies["csrftoken"].value
        self.assertEqual(guarded.post(publish, {"csrfmiddlewaretoken": csrf_token}).status_code, 302)
        self.assertContains(public.get(url("collection")), self.polish.name)
        response = public.get(detail)
        self.assertContains(response, "Sheer pink")
        for private in (self.polish.notes, self.polish.condition, self.owner.username):
            self.assertNotContains(response, private)
        self.assertEqual(
            set(response.context["item"]), {"pk", "brand", "name", "color", "public_description", "has_swatch"}
        )
        self.assertEqual(
            guarded.post(url("inventory_unpublish", self.polish), {"csrfmiddlewaretoken": csrf_token}).status_code, 302
        )
        self.assertEqual(public.get(detail).status_code, 404)

    def test_stale_edit_does_not_overwrite_new_values(self):
        self.client.force_login(self.owner)
        revision = self.polish.updated_at.isoformat()
        self.client.post(url("inventory_publish", self.polish))
        response = self.client.post(url("inventory_edit", self.polish), {**self.fields, "revision": revision})
        self.assertEqual(response.status_code, 409)
        self.polish.refresh_from_db()
        self.assertEqual(self.polish.name, "Rose")
        self.assertTrue(self.polish.is_public)

    def test_swatch_validation_protected_delivery_replacement_and_deletion(self):
        self.client.force_login(self.owner)
        self.assertContains(
            self.client.post(url("inventory_add"), {
                **self.fields, "swatch_image": SimpleUploadedFile("pretend.png", b"invalid"),
            }),
            "Choose a valid swatch image.",
        )
        response = self.client.post(url("inventory_add"), {**self.fields, "swatch_image": swatch_upload()})
        item = PolishItem.objects.get(name="Red")
        self.assertRedirects(response, url("inventory_detail", item))
        old_name = item.swatch_image.name
        storage = storages["inventory_private"]
        with self.assertRaises(ValueError):
            storage.url(old_name)
        owner_swatch = self.client.get(url("inventory_swatch", item))
        self.assertEqual(owner_swatch["Content-Type"], "image/png")
        self.assertIn("no-store", owner_swatch["Cache-Control"])
        self.assertTrue(b"".join(owner_swatch.streaming_content).startswith(b"\x89PNG"))
        public = Client()
        swatch_url = url("collection_swatch", item)
        self.assertEqual(public.get(swatch_url).status_code, 404)
        self.assertEqual(public.get(url("inventory_swatch", item)).status_code, 302)
        self.client.post(url("inventory_publish", item))
        published_response = public.get(swatch_url)
        self.assertEqual(published_response.status_code, 200)
        self.assertIn("no-store", published_response["Cache-Control"])
        published_response.close()
        detail_response = public.get(url("collection_detail", item))
        self.assertContains(detail_response, swatch_url)
        self.assertNotContains(detail_response, old_name)
        self.client.post(url("inventory_unpublish", item))
        self.assertEqual(public.get(swatch_url).status_code, 404)
        item.refresh_from_db()
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(url("inventory_edit", item), {
                **self.fields, "revision": item.updated_at.isoformat(), "swatch_image": swatch_upload("blue"),
            })
        self.assertRedirects(response, url("inventory_detail", item))
        self.assertFalse(storage.exists(old_name))
        item.refresh_from_db()
        new_name = item.swatch_image.name
        self.assertTrue(storage.exists(new_name))
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(url("inventory_delete", item))
        self.assertFalse(storage.exists(new_name))
