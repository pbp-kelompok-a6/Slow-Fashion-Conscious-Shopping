"""
API ulasan berbasis Django REST Framework untuk aplikasi Flutter.

Polanya mengikuti akun/api.py: autentikasi lewat session cookie (CookieRequest),
CSRF tidak dicek, dan setiap respons berbentuk {"status": bool, "message": ..., ...}.
Endpoint lama di views.py tetap dipakai versi web dan tidak diubah.
"""
from django.db import IntegrityError, transaction
from django.db.models import Avg, Count
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from akun.api import CookieSessionAuthentication
from akun.serializers import form_errors
from listing.models import Product
from profil_toko.models import Store

from .models import Review
from .serializers import ReviewInputSerializer, ReviewSerializer


def error(message, status, **extra):
    return Response({"status": False, "message": message, **extra}, status=status)


class ReviewAPIView(APIView):
    authentication_classes = [CookieSessionAuthentication]
    permission_classes = [AllowAny]

    def require_user(self, request, action="menulis"):
        if not request.user.is_authenticated:
            return error(f"Kamu harus login untuk {action} ulasan.", 401)
        return None

    def get_product(self, product_id):
        return Product.objects.filter(pk=product_id).first()

    def get_store(self, username):
        return Store.objects.select_related("owner").filter(owner__username=username).first()

    def list_response(self, request, reviews, target, target_owner_id):
        """Respons daftar ulasan + ringkasan, dipakai bersama oleh produk dan toko."""
        sort = request.query_params.get("sort", "terbaru")
        if sort == "rating":
            ordered = reviews.order_by("-rating", "-created_at")
        else:
            sort = "terbaru"
            ordered = reviews.order_by("-created_at")

        summary = reviews.aggregate(jumlah=Count("id"), rata_rata=Avg("rating"))
        rata_rata = round(summary["rata_rata"], 1) if summary["rata_rata"] is not None else 0

        user = request.user
        is_target_owner = user.is_authenticated and user.id == target_owner_id
        my_review = reviews.filter(user=user).first() if user.is_authenticated else None

        # Alasan tombol "Tulis ulasan" disembunyikan, untuk ditampilkan di aplikasi
        label = target["type"]
        if not user.is_authenticated:
            review_message = "Masuk dulu untuk menulis ulasan."
        elif is_target_owner:
            review_message = f"Kamu tidak bisa mengulas {label} milikmu sendiri."
        elif my_review is not None:
            review_message = f"Kamu sudah mengulas {label} ini."
        else:
            review_message = ""

        return Response({
            "status": True,
            "target": target,
            "sort": sort,
            "jumlah": summary["jumlah"],
            "rata_rata": rata_rata,
            # can_review: tombol "Tulis ulasan" boleh ditampilkan di aplikasi
            "can_review": user.is_authenticated and not is_target_owner and my_review is None,
            "review_message": review_message,
            "is_target_owner": is_target_owner,
            "my_review_id": str(my_review.id) if my_review else None,
            "reviews": ReviewSerializer(
                ordered.select_related("user"), many=True, context={"request": request}
            ).data,
        })

    def create_review(self, request, duplicate_message, **target):
        serializer = ReviewInputSerializer(data=request.data)
        if not serializer.is_valid():
            return error(
                "Ulasan gagal dikirim. Periksa kembali isian kamu.",
                400,
                errors=form_errors(serializer),
            )
        try:
            # atomic: kalau dua request dobel masuk bersamaan, UniqueConstraint yang menolak
            with transaction.atomic():
                review = serializer.save(user=request.user, **target)
        except IntegrityError:
            return error(duplicate_message, 400)
        return Response({
            "status": True,
            "message": "Ulasan berhasil dikirim. Terima kasih!",
            "review": ReviewSerializer(review, context={"request": request}).data,
        }, status=201)

    def get_own_review(self, request, review_id, action):
        """Mengembalikan (review, None) atau (None, respons error)."""
        denied = self.require_user(request, action)
        if denied:
            return None, denied
        review = Review.objects.select_related("user").filter(pk=review_id).first()
        if review is None:
            return None, error("Ulasan tidak ditemukan.", 404)
        if review.user_id != request.user.id:
            return None, error(f"Kamu hanya bisa {action} ulasanmu sendiri.", 403)
        return review, None


class ProductReviewsAPIView(ReviewAPIView):
    def get(self, request, product_id):
        product = self.get_product(product_id)
        if product is None:
            return error("Produk tidak ditemukan.", 404)
        target = {"type": "produk", "id": product.id, "name": product.name}
        return self.list_response(request, Review.objects.filter(product=product), target, product.seller_id)


class StoreReviewsAPIView(ReviewAPIView):
    def get(self, request, username):
        store = self.get_store(username)
        if store is None:
            return error("Toko tidak ditemukan.", 404)
        target = {"type": "toko", "username": store.owner.username, "name": store.name}
        return self.list_response(request, Review.objects.filter(seller=store.owner), target, store.owner_id)


@method_decorator(csrf_exempt, name="dispatch")
class CreateProductReviewAPIView(ReviewAPIView):
    def post(self, request, product_id):
        denied = self.require_user(request)
        if denied:
            return denied
        product = self.get_product(product_id)
        if product is None:
            return error("Produk tidak ditemukan.", 404)
        if product.seller_id == request.user.id:
            return error("Kamu tidak bisa mengulas produkmu sendiri.", 403)
        duplicate = "Kamu sudah mengulas produk ini."
        if Review.objects.filter(product=product, user=request.user).exists():
            return error(duplicate, 400)
        return self.create_review(request, duplicate, product=product)


@method_decorator(csrf_exempt, name="dispatch")
class CreateStoreReviewAPIView(ReviewAPIView):
    def post(self, request, username):
        denied = self.require_user(request)
        if denied:
            return denied
        store = self.get_store(username)
        if store is None:
            return error("Toko tidak ditemukan.", 404)
        if store.owner_id == request.user.id:
            return error("Kamu tidak bisa mengulas tokomu sendiri.", 403)
        duplicate = "Kamu sudah mengulas toko ini."
        if Review.objects.filter(seller=store.owner, user=request.user).exists():
            return error(duplicate, 400)
        return self.create_review(request, duplicate, seller=store.owner)


@method_decorator(csrf_exempt, name="dispatch")
class EditReviewAPIView(ReviewAPIView):
    def post(self, request, review_id):
        review, denied = self.get_own_review(request, review_id, "mengedit")
        if denied:
            return denied
        serializer = ReviewInputSerializer(review, data=request.data)
        if not serializer.is_valid():
            return error(
                "Ulasan gagal diperbarui. Periksa kembali isian kamu.",
                400,
                errors=form_errors(serializer),
            )
        review = serializer.save()
        return Response({
            "status": True,
            "message": "Ulasan berhasil diperbarui.",
            "review": ReviewSerializer(review, context={"request": request}).data,
        })


@method_decorator(csrf_exempt, name="dispatch")
class DeleteReviewAPIView(ReviewAPIView):
    def post(self, request, review_id):
        review, denied = self.get_own_review(request, review_id, "menghapus")
        if denied:
            return denied
        review.delete()
        return Response({"status": True, "message": "Ulasan berhasil dihapus."})
