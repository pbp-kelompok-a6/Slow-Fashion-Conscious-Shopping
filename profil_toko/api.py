"""
Web service (Django REST Framework) modul Profil Toko & Size Chart untuk aplikasi Flutter.

Pola respons sama dengan modul Akun: {"status": true/false, "message": "...", ...data}
"""
from django.db import IntegrityError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from akun.api import CookieSessionAuthentication
from akun.models import Profile
from listing.utils import product_card_data

from .models import SizeChart, Store, size_sort_key
from .serializers import SizeChartSerializer, StoreSerializer
from .views import STATUS_TABS, store_counts, store_products


def error_response(message, status, **extra):
    return Response({"status": False, "message": message, **extra}, status=status)


def find_store(username):
    return Store.objects.select_related("owner").filter(owner__username=username).first()


class StoreBaseAPIView(APIView):
    authentication_classes = [CookieSessionAuthentication]
    permission_classes = [AllowAny]

    def login_check(self, request):
        if not request.user.is_authenticated:
            return error_response("Kamu harus masuk dulu.", 401)
        return None

    def seller_check(self, request):
        denied = self.login_check(request)
        if denied:
            return denied
        if not Profile.for_user(request.user).is_seller:
            return error_response("Hanya seller yang bisa mengelola size chart.", 403)
        return None

    def store_payload(self, request, store):
        return StoreSerializer(
            store, context={"request": request, "counts": store_counts(store)}
        ).data


# ---------- Profil toko ----------

class MyStoreAPIView(StoreBaseAPIView):
    """GET /toko/api/saya/ — status toko milik user yang login."""

    def get(self, request):
        denied = self.login_check(request)
        if denied:
            return denied
        store = Store.objects.select_related("owner").filter(owner=request.user).first()
        return Response({
            "status": True,
            "username": request.user.username,
            "is_seller": Profile.for_user(request.user).is_seller,
            "has_store": store is not None,
            "store": self.store_payload(request, store) if store else None,
        })


class OpenStoreAPIView(StoreBaseAPIView):
    """POST /toko/api/buka/ — buka toko baru. Otomatis mengaktifkan mode seller."""

    def post(self, request):
        denied = self.login_check(request)
        if denied:
            return denied
        if Store.objects.filter(owner=request.user).exists():
            return error_response("Kamu sudah punya toko.", 400)
        serializer = StoreSerializer(data=request.data, context={"request": request})
        if not serializer.is_valid():
            return error_response("Toko gagal dibuka. Periksa kembali isian.", 400, errors=serializer.errors)
        try:
            store = serializer.save(owner=request.user)
        except IntegrityError:
            return error_response("Kamu sudah punya toko.", 400)
        profile = Profile.for_user(request.user)
        profile.is_seller = True
        profile.save(update_fields=["is_seller"])
        return Response({
            "status": True,
            "message": "Toko berhasil dibuka. Yuk tambah listing pertamamu!",
            "store": self.store_payload(request, store),
        }, status=201)


class StoreDetailAPIView(StoreBaseAPIView):
    """GET /toko/api/<username>/ — profil toko publik."""

    def get(self, request, username):
        store = find_store(username)
        if store is None:
            return error_response("Toko tidak ditemukan.", 404)
        return Response({"status": True, "store": self.store_payload(request, store)})


class StoreProductsAPIView(StoreBaseAPIView):
    """GET /toko/api/<username>/produk/?status=semua|tersedia|terjual — produk di toko."""

    def get(self, request, username):
        store = find_store(username)
        if store is None:
            return error_response("Toko tidak ditemukan.", 404)
        tab = request.query_params.get("status", "semua")
        if tab not in STATUS_TABS:
            tab = "semua"
        products = [product_card_data(product) for product in store_products(store, tab)]
        return Response({
            "status": True,
            "tab": tab,
            "counts": store_counts(store),
            "products": products,
        })


class EditStoreAPIView(StoreBaseAPIView):
    """POST /toko/api/<username>/edit/ — edit profil toko milik sendiri."""

    def post(self, request, username):
        denied = self.login_check(request)
        if denied:
            return denied
        store = find_store(username)
        if store is None:
            return error_response("Toko tidak ditemukan.", 404)
        if store.owner_id != request.user.pk:
            return error_response("Kamu hanya bisa mengubah toko milikmu sendiri.", 403)
        serializer = StoreSerializer(store, data=request.data, context={"request": request})
        if not serializer.is_valid():
            return error_response(
                "Profil toko gagal disimpan. Periksa kembali isian.", 400, errors=serializer.errors
            )
        store = serializer.save()
        return Response({
            "status": True,
            "message": "Profil toko berhasil diperbarui.",
            "store": self.store_payload(request, store),
        })


class CloseStoreAPIView(StoreBaseAPIView):
    """POST /toko/api/<username>/tutup/ — tutup toko. Listing disimpan tapi disembunyikan."""

    def post(self, request, username):
        denied = self.login_check(request)
        if denied:
            return denied
        store = find_store(username)
        if store is None:
            return error_response("Toko tidak ditemukan.", 404)
        if store.owner_id != request.user.pk:
            return error_response("Kamu hanya bisa menutup toko milikmu sendiri.", 403)
        store.delete()
        profile = Profile.for_user(request.user)
        profile.is_seller = False
        profile.save(update_fields=["is_seller"])
        return Response({
            "status": True,
            "message": "Toko sudah ditutup. Listing-mu disembunyikan dari katalog.",
        })


# ---------- Size chart ----------

class SizeChartListAPIView(StoreBaseAPIView):
    """GET /toko/api/size-chart/?brand= — daftar size chart, bisa difilter per brand."""

    def get(self, request):
        brand = request.query_params.get("brand", "").strip()
        charts = SizeChart.objects.select_related("created_by")
        if brand:
            charts = charts.filter(brand__iexact=brand)
        charts = sorted(charts, key=lambda c: (c.brand.lower(), size_sort_key(c.size)))
        brands = sorted(
            {b.strip() for b in SizeChart.objects.values_list("brand", flat=True)},
            key=str.lower,
        )
        can_create = request.user.is_authenticated and Profile.for_user(request.user).is_seller
        return Response({
            "status": True,
            "brand": brand,
            "brands": brands,
            "can_create": can_create,
            "count": len(charts),
            "size_charts": SizeChartSerializer(charts, many=True, context={"request": request}).data,
        })


class SizeChartCreateAPIView(StoreBaseAPIView):
    """POST /toko/api/size-chart/tambah/ — tambah baris size chart (khusus seller)."""

    def post(self, request):
        denied = self.seller_check(request)
        if denied:
            return denied
        serializer = SizeChartSerializer(data=request.data, context={"request": request})
        if not serializer.is_valid():
            return error_response("Size chart gagal disimpan.", 400, errors=serializer.errors)
        try:
            chart = serializer.save(created_by=request.user)
        except IntegrityError:
            return error_response(
                "Size chart gagal disimpan.", 400,
                errors={"size": ["Size chart untuk brand dan size ini sudah ada."]},
            )
        return Response({
            "status": True,
            "message": f"Size chart {chart} berhasil ditambahkan.",
            "size_chart": SizeChartSerializer(chart, context={"request": request}).data,
        }, status=201)


class SizeChartManageMixin:
    def own_chart(self, request, pk):
        """(chart, None) kalau boleh dikelola, (None, Response error) kalau tidak."""
        chart = SizeChart.objects.select_related("created_by").filter(pk=pk).first()
        if chart is None:
            return None, error_response("Size chart tidak ditemukan.", 404)
        if not chart.can_manage(request.user):
            return None, error_response("Kamu hanya bisa mengelola size chart yang kamu buat.", 403)
        return chart, None


class SizeChartEditAPIView(SizeChartManageMixin, StoreBaseAPIView):
    """POST /toko/api/size-chart/<id>/edit/ — edit size chart buatan sendiri."""

    def post(self, request, pk):
        denied = self.seller_check(request)
        if denied:
            return denied
        chart, denied = self.own_chart(request, pk)
        if denied:
            return denied
        serializer = SizeChartSerializer(chart, data=request.data, context={"request": request})
        if not serializer.is_valid():
            return error_response("Size chart gagal disimpan.", 400, errors=serializer.errors)
        try:
            chart = serializer.save()
        except IntegrityError:
            return error_response(
                "Size chart gagal disimpan.", 400,
                errors={"size": ["Size chart untuk brand dan size ini sudah ada."]},
            )
        return Response({
            "status": True,
            "message": f"Size chart {chart} berhasil diperbarui.",
            "size_chart": SizeChartSerializer(chart, context={"request": request}).data,
        })


class SizeChartDeleteAPIView(SizeChartManageMixin, StoreBaseAPIView):
    """POST /toko/api/size-chart/<id>/hapus/ — hapus size chart buatan sendiri."""

    def post(self, request, pk):
        denied = self.seller_check(request)
        if denied:
            return denied
        chart, denied = self.own_chart(request, pk)
        if denied:
            return denied
        label = str(chart)
        chart.delete()
        return Response({"status": True, "message": f"Size chart {label} dihapus."})
