from io import BytesIO

from django import forms
from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError

from .models import PolishItem


class InventoryCsvForm(forms.Form):
    file = forms.FileField(label="CSV file", widget=forms.FileInput(attrs={"accept": ".csv,text/csv"}))

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_IMAGE_DIMENSION = 3000
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}


class PolishItemForm(forms.ModelForm):
    swatch_image = forms.FileField(
        required=False,
        widget=forms.FileInput(attrs={"accept": "image/jpeg,image/png,image/webp"}),
        help_text="JPEG, PNG or WebP, up to 5 MiB and 3000 pixels per side.",
    )
    remove_swatch = forms.BooleanField(required=False, label="Remove current swatch")
    revision = forms.CharField(widget=forms.HiddenInput, required=False)

    class Meta:
        model = PolishItem
        fields = ("brand", "name", "color", "condition", "notes", "public_description", "swatch_image")
        labels = {"notes": "Private notes"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.initial["swatch_image"] = None
        if self.instance.pk:
            self.initial["revision"] = self.instance.updated_at.isoformat()
        else:
            del self.fields["revision"]
        if not self.instance.swatch_image:
            del self.fields["remove_swatch"]

    def clean_swatch_image(self):
        upload = self.cleaned_data["swatch_image"]
        if not upload:
            return None
        if upload.size > MAX_UPLOAD_BYTES:
            raise forms.ValidationError("Choose a swatch that is 5 MiB or smaller.")
        try:
            with Image.open(upload) as image:
                if image.format not in ALLOWED_IMAGE_FORMATS or getattr(image, "is_animated", False):
                    raise forms.ValidationError("Choose a still JPEG, PNG or WebP image.")
                if max(image.size) > MAX_IMAGE_DIMENSION:
                    raise forms.ValidationError("The swatch must be 3000 pixels or fewer per side.")
                # Reserialize pixels to strip metadata and serve a known format.
                pixels = ImageOps.exif_transpose(image).convert("RGBA")
                pixels.info.clear()
                output = BytesIO()
                pixels.save(output, format="PNG")
        except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as error:
            raise forms.ValidationError("Choose a valid swatch image.") from error
        return ContentFile(output.getvalue(), name="swatch.png")

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("swatch_image") and cleaned.get("remove_swatch"):
            self.add_error("swatch_image", "Choose either replacement or removal.")
        return cleaned
