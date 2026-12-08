from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from akun.api import CookieSessionAuthentication
from akun.models import Profile
from akun.serializers import form_errors
from pesanan.guards import delete_listing, set_listing_status
from pesanan.validation import DomainError

from .forms import ProductForm
from .models import Product
from .serializers import ProductWriteSerializer
from .utils import product_card_data
from .views import product_detail_data, status_counts


class ListingAPIView(APIView):
    """Base for Flutter-facing listing endpoints: session auth, JSON-only responses.

    Plain listing/views.py views redirect (302) or render HTML on auth failure,
    which breaks json.decode() on the Flutter side, so API consumers get their
    own 401/403 JSON responses here instead of reusing seller_required.
    """

    authentication_classes = [CookieSessionAuthentication]
    permission_classes = [AllowAny]

    def require_seller(self, request):
        if not request.user.is_authenticated:
            return Response({"status": False, "code": "not_logged_in", "message": "Belum login."}, status=401)
        try:
            profile = request.user.profile
        except Profile.DoesNotExist:
            profile = None
        if not profile or not profile.is_seller:
            return Response(
                {
                    "status": False,
                    "code": "not_seller",
                    "message": "Halaman ini hanya bisa diakses oleh seller.",
                },
                status=403,
            )
        return None

    def get_own_product(self, request, pk):
        """Produk milik seller yang login; produk orang lain -> 404."""
        return get_object_or_404(Product, pk=pk, seller=request.user)


class ProductListAPIView(ListingAPIView):
    """Produk aktif publik (seller aktif). Filter opsional: category, seller."""

    def get(self, request):
        products = (
            Product.objects.public()
            .select_related("seller")
            .prefetch_related("images")
        )
        category = request.query_params.get("category")
        if category in dict(Product.CATEGORY_CHOICES):
            products = products.filter(category=category)
        seller = request.query_params.get("seller")
        if seller:
            products = products.filter(seller__username=seller)

        data = [product_card_data(product) for product in products]
        return Response({"status": True, "message": "OK", "count": len(data), "products": data})


class ProductDetailAPIView(ListingAPIView):
    def get(self, request, pk):
        product = get_object_or_404(
            Product.objects.select_related("seller").prefetch_related("images"),
            pk=pk,
        )
        is_owner = request.user.is_authenticated and product.seller_id == request.user.pk
        return Response({
            "status": True,
            "message": "OK",
            "is_owner": is_owner,
            "product": product_detail_data(product),
        })


class MyListingsAPIView(ListingAPIView):
    """Listing milik seller yang login. Filter opsional: status, category."""

    def get(self, request):
        denied = self.require_seller(request)
        if denied:
            return denied

        products = (
            Product.objects.filter(seller=request.user)
            .select_related("seller")
            .prefetch_related("images")
        )

        status_filter = request.query_params.get("status")
        if status_filter in dict(Product.STATUS_CHOICES):
            products = products.filter(status=status_filter)

        category = request.query_params.get("category")
        if category in dict(Product.CATEGORY_CHOICES):
            products = products.filter(category=category)

        # product_detail_data (not product_card_data) so the Flutter edit
        # form can prefill description without an extra detail fetch.
        data = [product_detail_data(product) for product in products]
        return Response({
            "status": True,
            "message": "OK",
            "count": len(data),
            "counts": status_counts(request.user),
            "products": data,
        })


@method_decorator(csrf_exempt, name="dispatch")
class CreateProductAPIView(ListingAPIView):
    def post(self, request):
        denied = self.require_seller(request)
        if denied:
            return denied

        product = Product(seller=request.user)
        serializer = ProductWriteSerializer(data=request.data, instance=product)
        if not serializer.is_valid():
            return Response({
                "status": False,
                "message": "Produk gagal ditambahkan.",
                "errors": form_errors(serializer),
            }, status=400)

        product = serializer.save()
        product.seller = request.user
        product.save()
        return Response({
            "status": True,
            "message": "Produk berhasil ditambahkan!",
            "product": product_detail_data(product),
        })


@method_decorator(csrf_exempt, name="dispatch")
class EditProductAPIView(ListingAPIView):
    def post(self, request, pk):
        denied = self.require_seller(request)
        if denied:
            return denied

        product = self.get_own_product(request, pk)
        serializer = ProductWriteSerializer(data=request.data, instance=product)
        if not serializer.is_valid():
            return Response({
                "status": False,
                "message": "Produk gagal diperbarui.",
                "errors": form_errors(serializer),
            }, status=400)

        edited = serializer.save()
        # A form loaded before checkout must not write its stale active
        # status back over a newly sold listing (mirrors listing/views.py).
        edited.save(update_fields=[*ProductForm.Meta.fields, "updated_at"])
        return Response({
            "status": True,
            "message": "Produk berhasil diperbarui!",
            "product": product_detail_data(edited),
        })


@method_decorator(csrf_exempt, name="dispatch")
class DeleteProductAPIView(ListingAPIView):
    def post(self, request, pk):
        denied = self.require_seller(request)
        if denied:
            return denied

        product = self.get_own_product(request, pk)
        try:
            delete_listing(request.user.pk, product.pk)
        except DomainError as exc:
            return Response({"status": False, "code": exc.code, "message": exc.message}, status=exc.status)

        return Response({
            "status": True,
            "message": "Produk berhasil dihapus.",
            "counts": status_counts(request.user),
        })


class _SetStatusAPIView(ListingAPIView):
    new_status = None
    success_message = ""

    def post(self, request, pk):
        denied = self.require_seller(request)
        if denied:
            return denied

        product = self.get_own_product(request, pk)
        try:
            set_listing_status(request.user.pk, product.pk, self.new_status)
        except DomainError as exc:
            return Response({"status": False, "code": exc.code, "message": exc.message}, status=exc.status)

        product.refresh_from_db()
        return Response({
            "status": True,
            "message": self.success_message,
            "product_status": product.status,
            "status_display": product.get_status_display(),
            "counts": status_counts(request.user),
        })


@method_decorator(csrf_exempt, name="dispatch")
class MarkSoldAPIView(_SetStatusAPIView):
    new_status = "sold"
    success_message = "Produk berhasil ditandai sebagai terjual."


@method_decorator(csrf_exempt, name="dispatch")
class MarkActiveAPIView(_SetStatusAPIView):
    new_status = "active"
    success_message = "Produk kembali aktif dan tampil di katalog."
