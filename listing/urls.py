from django.urls import path
from . import api, views

app_name = "listing"

urlpatterns = [
    path("", views.my_listings, name="my_listings"),
    path("tambah/", views.product_create, name="product_create"),
    path("json/", views.product_list_json, name="product_list_json"),
    path("json/mine/", views.my_products_json, name="my_products_json"),
    path("json/<int:pk>/", views.product_detail_json, name="product_detail_json"),
    path("<int:pk>/", views.product_detail, name="product_detail"),
    path("<int:pk>/edit/", views.product_edit, name="product_edit"),
    path("<int:pk>/hapus/", views.product_delete, name="product_delete"),
    path("<int:pk>/terjual/", views.product_mark_sold, name="product_mark_sold"),
    path("<int:pk>/aktif/", views.product_mark_active, name="product_mark_active"),
    # Flutter-facing API (session auth, CSRF-exempt POSTs) — see listing/api.py.
    path("api/", api.ProductListAPIView.as_view(), name="api_product_list"),
    path("api/mine/", api.MyListingsAPIView.as_view(), name="api_my_listings"),
    path("api/tambah/", api.CreateProductAPIView.as_view(), name="api_product_create"),
    path("api/<int:pk>/", api.ProductDetailAPIView.as_view(), name="api_product_detail"),
    path("api/<int:pk>/edit/", api.EditProductAPIView.as_view(), name="api_product_edit"),
    path("api/<int:pk>/hapus/", api.DeleteProductAPIView.as_view(), name="api_product_delete"),
    path("api/<int:pk>/terjual/", api.MarkSoldAPIView.as_view(), name="api_product_mark_sold"),
    path("api/<int:pk>/aktif/", api.MarkActiveAPIView.as_view(), name="api_product_mark_active"),
]