from django.urls import path

from . import views

app_name = "painted_tips"

urlpatterns = [
    path("", views.landing, name="landing"),
    path("collection/", views.collection, name="collection"),
    path("collection/<int:pk>/", views.collection_detail, name="collection_detail"),
    path("collection/<int:pk>/swatch/", views.collection_swatch, name="collection_swatch"),
    path("inventory/", views.inventory, name="inventory"),
    path("inventory/add/", views.edit_item, name="inventory_add"),
    path("inventory/import/", views.import_csv, name="inventory_import"),
    path("inventory/export/", views.export_csv, name="inventory_export"),
    path("inventory/<int:pk>/", views.inventory_detail, name="inventory_detail"),
    path("inventory/<int:pk>/edit/", views.edit_item, name="inventory_edit"),
    path("inventory/<int:pk>/delete/", views.delete_item, name="inventory_delete"),
    path("inventory/<int:pk>/publish/", views.set_publication, {"public": True}, name="inventory_publish"),
    path("inventory/<int:pk>/unpublish/", views.set_publication, {"public": False}, name="inventory_unpublish"),
    path("inventory/<int:pk>/swatch/", views.inventory_swatch, name="inventory_swatch"),
    path("login/", views.InventoryLoginView.as_view(), name="login"),
    path("logout/", views.InventoryLogoutView.as_view(), name="logout"),
]
