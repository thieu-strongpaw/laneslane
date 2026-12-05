import csv

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, LogoutView
from django.db import transaction
from django.core.exceptions import ValidationError
from django.db.models import Case, Q, Value, When
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST, require_safe, require_http_methods

from .csv_io import FIELDS as CSV_FIELDS, read_items, spreadsheet_cell
from .forms import InventoryCsvForm, PolishItemForm
from .models import PolishItem
from .storage import delete_swatch, swatch_path

PUBLIC_FIELDS = ("pk", "brand", "name", "color", "public_description", "has_swatch")


class InventoryLoginView(LoginView):
    template_name = "inventory/login.html"
    next_page = reverse_lazy("painted_tips:inventory")


class InventoryLogoutView(LogoutView):
    next_page = reverse_lazy("painted_tips:landing")

    def get_success_url(self):
        return self.get_default_redirect_url()


def owner_items(request):
    return PolishItem.objects.filter(owner=request.user)


def published_items():
    return PolishItem.objects.filter(is_public=True)


def collection_items():
    return published_items().annotate(
        has_swatch=Case(When(swatch_image="", then=Value(False)), default=Value(True))
    ).values(*PUBLIC_FIELDS)


@require_safe
def landing(request):
    return render(request, "inventory/landing.html")


@never_cache
@require_safe
def collection(request):
    items = collection_items().order_by("brand", "name", "pk")
    return render(request, "inventory/collection.html", {"items": items})


@never_cache
@require_safe
def collection_detail(request, pk):
    item = get_object_or_404(collection_items(), pk=pk)
    return render(request, "inventory/collection_detail.html", {"item": item})


@never_cache
@login_required(login_url="painted_tips:login")
@require_safe
def inventory(request):
    items = owner_items(request).order_by("brand", "name", "pk")
    search = request.GET.get("q", "").strip()
    visibility = request.GET.get("visibility", "")
    if search:
        items = items.filter(
            Q(brand__icontains=search) | Q(name__icontains=search) | Q(color__icontains=search)
        )
    if visibility in ("private", "public"):
        items = items.filter(is_public=visibility == "public")
    return render(
        request, "inventory/inventory.html", {"items": items, "search": search, "visibility": visibility}
    )


@never_cache
@login_required(login_url="painted_tips:login")
@require_safe
def inventory_detail(request, pk):
    item = get_object_or_404(owner_items(request), pk=pk)
    return render(request, "inventory/detail.html", {"item": item})


@never_cache
@login_required(login_url="painted_tips:login")
@require_http_methods(["GET", "POST"])
def import_csv(request):
    form = InventoryCsvForm(request.POST, request.FILES) if request.method == "POST" else InventoryCsvForm()
    if form.is_valid():
        try:
            items = read_items(form.cleaned_data["file"], request.user)
        except ValidationError as error:
            form.add_error("file", error)
        else:
            with transaction.atomic():
                PolishItem.objects.bulk_create(items)
            messages.success(request, f"Imported {len(items)} polish item(s) into your private inventory.")
            return redirect("painted_tips:inventory")
    return render(request, "inventory/import_csv.html", {"form": form})


@never_cache
@login_required(login_url="painted_tips:login")
@require_safe
def export_csv(request):
    response = HttpResponse("\ufeff", content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="painted-tips-inventory.csv"'
    writer = csv.writer(response, quoting=csv.QUOTE_ALL)
    writer.writerow(CSV_FIELDS)
    items = owner_items(request).order_by("brand", "name", "pk").values_list(*CSV_FIELDS)
    writer.writerows([spreadsheet_cell(value) for value in row] for row in items.iterator())
    return response


@never_cache
@login_required(login_url="painted_tips:login")
@require_http_methods(["GET", "POST"])
def edit_item(request, pk=None):
    item = PolishItem(owner=request.user) if pk is None else get_object_or_404(owner_items(request), pk=pk)
    original_swatch = item.swatch_image
    storage = original_swatch.storage
    original_name = original_swatch.name
    revision = item.updated_at
    form = PolishItemForm(
        request.POST if request.method == "POST" else None,
        request.FILES if request.method == "POST" else None,
        instance=item,
    )
    status = 200
    if request.method == "POST" and form.is_valid():
        if pk is not None and form.cleaned_data["revision"] != revision.isoformat():
            form.add_error(None, "This item changed. Reload the page before editing it again.")
            status = 409
        else:
            upload = form.cleaned_data["swatch_image"]
            new_name = ""
            try:
                if upload:
                    new_name = storage.save(swatch_path(item, upload.name), upload)
                    item.swatch_image = new_name
                elif form.cleaned_data.get("remove_swatch"):
                    item.swatch_image = ""
                else:
                    item.swatch_image = original_name
                if pk is None:
                    item.save()
                    return redirect("painted_tips:inventory_detail", pk=item.pk)

                updated = owner_items(request).filter(pk=pk, updated_at=revision).update(
                    brand=item.brand,
                    name=item.name,
                    color=item.color,
                    condition=item.condition,
                    notes=item.notes,
                    public_description=item.public_description,
                    swatch_image=item.swatch_image.name,
                    updated_at=timezone.now(),
                )
                if updated:
                    if original_name != item.swatch_image.name:
                        transaction.on_commit(lambda: delete_swatch(storage, original_name))
                    return redirect("painted_tips:inventory_detail", pk=pk)
            except Exception:
                delete_swatch(storage, new_name)
                raise

            delete_swatch(storage, new_name)
            form.add_error(None, "This item changed. Reload the page before editing it again.")
            status = 409

    return render(request, "inventory/form.html", {"form": form, "item": item}, status=status)


@never_cache
@login_required(login_url="painted_tips:login")
@require_http_methods(["GET", "POST"])
def delete_item(request, pk):
    items = owner_items(request)
    item = get_object_or_404(items, pk=pk)
    if request.method == "POST":
        items.filter(pk=pk).delete()
        return redirect("painted_tips:inventory")
    return render(request, "inventory/confirm_delete.html", {"item": item})


@never_cache
@login_required(login_url="painted_tips:login")
@require_POST
def set_publication(request, pk, public):
    updated = owner_items(request).filter(pk=pk).update(is_public=public, updated_at=timezone.now())
    if not updated:
        raise Http404
    return redirect("painted_tips:inventory_detail", pk=pk)


def swatch_response(items, pk):
    item = get_object_or_404(items.only("swatch_image"), pk=pk)
    if not item.swatch_image:
        raise Http404
    try:
        image = item.swatch_image.open("rb")
    except FileNotFoundError as error:
        raise Http404 from error
    return FileResponse(image, content_type="image/png")


@never_cache
@require_safe
def collection_swatch(request, pk):
    return swatch_response(published_items(), pk)


@never_cache
@login_required(login_url="painted_tips:login")
@require_safe
def inventory_swatch(request, pk):
    return swatch_response(owner_items(request), pk)
