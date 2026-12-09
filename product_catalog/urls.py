from django.urls import path
from . import api, views

app_name = "product_catalog"

urlpatterns = [
    # Web service Django REST Framework untuk aplikasi Flutter
    path("katalog/api/", api.CatalogAPIView.as_view(), name="api_katalog"),
    path("wishlist/api/", api.WishlistAPIView.as_view(), name="api_wishlist"),
    path("wishlist/api/toggle/<int:product_id>/", api.WishlistToggleAPIView.as_view(), name="api_toggle_wishlist"),
    path("wishlist/api/<int:item_id>/catatan/", api.WishlistNoteAPIView.as_view(), name="api_update_note"),
    path("wishlist/api/<int:item_id>/hapus/", api.WishlistRemoveAPIView.as_view(), name="api_remove_item"),

    path("katalog/", views.katalog, name="katalog"),
    path("katalog/json/", views.katalog_json, name="katalog_json"),
    path("wishlist/", views.wishlist, name="wishlist"),
    path("wishlist/json/", views.wishlist_json, name="wishlist_json"),
    path("wishlist/toggle/<int:product_id>/", views.toggle_wishlist, name="toggle_wishlist"),
    path("wishlist/<int:item_id>/catatan/", views.update_note, name="update_note"),
    path("wishlist/<int:item_id>/hapus/", views.remove_item, name="remove_item"),
]
