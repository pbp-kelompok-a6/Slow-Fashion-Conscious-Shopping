"""
Web service (Django REST Framework) modul Katalog & Wishlist untuk aplikasi Flutter.

Pola respons sama dengan modul Akun: {"status": true/false, "message": "...", ...data}
Logika filter katalog TIDAK ditulis ulang: endpoint ini memakai parse_filters()
dan filter_products() yang sama dengan halaman katalog versi web.
"""
from django.core.paginator import Paginator
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from akun.api import CookieSessionAuthentication
from listing.models import Product

from .filters import filter_options, filter_products, parse_filters
from .models import WishlistItem
from .serializers import (
    CatalogProductSerializer, WishlistItemSerializer, WishlistNoteSerializer, WishlistToggleSerializer,
)

PER_PAGE = 12


def choice_list(choices):
    return [{"value": value, "label": label} for value, label in choices]


def price_number(value):
    """Decimal harga -> angka JSON (85000 atau 85000.5), None tetap None."""
    if value is None:
        return None
    return int(value) if value == value.to_integral_value() else float(value)


def wishlist_ids(user):
    if not user.is_authenticated:
        return set()
    return set(WishlistItem.objects.filter(user=user).values_list("product_id", flat=True))


def wishlist_count(user):
    return WishlistItem.objects.filter(user=user).count()


def error_response(message, status, **extra):
    return Response({"status": False, "message": message, **extra}, status=status)


class CatalogBaseAPIView(APIView):
    authentication_classes = [CookieSessionAuthentication]
    permission_classes = [AllowAny]

    def login_check(self, request):
        if not request.user.is_authenticated:
            return error_response("Masuk dulu untuk memakai wishlist.", 401)
        return None


class CatalogAPIView(CatalogBaseAPIView):
    """
    GET /katalog/api/
    Query opsional: q, category, brand (boleh berulang), size (boleh berulang),
    condition (boleh berulang), min_price, max_price, sort, page.
    """

    def get(self, request):
        filters = parse_filters(request.query_params)
        page_obj = Paginator(filter_products(filters), PER_PAGE).get_page(request.query_params.get("page"))
        saved_ids = wishlist_ids(request.user)
        products = CatalogProductSerializer(
            page_obj.object_list, many=True, context={"wishlist_ids": saved_ids}
        ).data
        options = filter_options()
        return Response({
            "status": True,
            "count": page_obj.paginator.count,
            "page": page_obj.number,
            "num_pages": page_obj.paginator.num_pages,
            "has_next": page_obj.has_next(),
            "filters": {
                **filters,
                "min_price": price_number(filters["min_price"]),
                "max_price": price_number(filters["max_price"]),
            },
            "options": {
                "brands": options["brands"],
                "sizes": options["sizes"],
                "conditions": choice_list(options["conditions"]),
                "categories": choice_list(options["categories"]),
                "sorts": choice_list(options["sorts"]),
            },
            "products": products,
        })


class WishlistAPIView(CatalogBaseAPIView):
    """GET /wishlist/api/ — isi wishlist user. Filter opsional: category."""

    def get(self, request):
        denied = self.login_check(request)
        if denied:
            return denied
        items = (
            WishlistItem.objects.filter(user=request.user)
            .select_related("product", "product__seller")
            .prefetch_related("product__images")
        )
        total = items.count()
        category = request.query_params.get("category", "")
        if category in dict(Product.CATEGORY_CHOICES):
            items = items.filter(product__category=category)
        else:
            category = ""
        data = WishlistItemSerializer(items, many=True).data
        return Response({
            "status": True,
            "count": len(data),
            "total": total,
            "category": category,
            "categories": choice_list(Product.CATEGORY_CHOICES),
            "items": data,
        })


class WishlistToggleAPIView(CatalogBaseAPIView):
    """POST /wishlist/api/toggle/<product_id>/ — tombol hati (tambah/hapus dari wishlist)."""

    def post(self, request, product_id):
        denied = self.login_check(request)
        if denied:
            return denied
        product = Product.objects.filter(pk=product_id).first()
        if product is None:
            return error_response("Produk tidak ditemukan.", 404)

        serializer = WishlistToggleSerializer(data=request.data)
        if not serializer.is_valid():
            return error_response("Status wishlist tidak valid.", 400, errors=serializer.errors)

        item = WishlistItem.objects.filter(user=request.user, product=product).first()
        desired = serializer.validated_data.get("in_wishlist")
        active = (item is None) if desired is None else desired == "true"

        if active and item is None:
            # Produk terjual atau milik seller nonaktif tidak bisa ditambahkan lagi.
            if not Product.objects.public().filter(pk=product.pk).exists():
                return error_response("Produk ini sudah tidak tersedia.", 400)
            WishlistItem.objects.get_or_create(user=request.user, product=product)
        elif not active:
            WishlistItem.objects.filter(user=request.user, product=product).delete()

        return Response({
            "status": True,
            "message": "Ditambahkan ke wishlist." if active else "Dihapus dari wishlist.",
            "product_id": product.pk,
            "in_wishlist": active,
            "count": wishlist_count(request.user),
        })


class WishlistNoteAPIView(CatalogBaseAPIView):
    """POST /wishlist/api/<item_id>/catatan/ — ubah catatan satu item wishlist."""

    def post(self, request, item_id):
        denied = self.login_check(request)
        if denied:
            return denied
        item = WishlistItem.objects.filter(pk=item_id, user=request.user).first()
        if item is None:
            return error_response("Item wishlist tidak ditemukan.", 404)
        serializer = WishlistNoteSerializer(item, data=request.data)
        if not serializer.is_valid():
            return error_response("Catatan gagal disimpan.", 400, errors=serializer.errors)
        serializer.save()
        return Response({"status": True, "message": "Catatan disimpan.", "note": item.note})


class WishlistRemoveAPIView(CatalogBaseAPIView):
    """POST /wishlist/api/<item_id>/hapus/ — hapus satu item dari halaman wishlist."""

    def post(self, request, item_id):
        denied = self.login_check(request)
        if denied:
            return denied
        item = WishlistItem.objects.filter(pk=item_id, user=request.user).first()
        if item is None:
            return error_response("Item wishlist tidak ditemukan.", 404)
        product_id = item.product_id
        item.delete()
        return Response({
            "status": True,
            "message": "Dihapus dari wishlist.",
            "product_id": product_id,
            "in_wishlist": False,
            "count": wishlist_count(request.user),
        })
