from rest_framework import serializers

from .forms import ReviewForm
from .models import Review


class ReviewSerializer(serializers.ModelSerializer):
    """Bentuk satu ulasan di respons JSON API (dipakai aplikasi Flutter)."""

    username = serializers.CharField(source="user.username", read_only=True)
    created_display = serializers.SerializerMethodField()
    is_edited = serializers.SerializerMethodField()
    is_owner = serializers.SerializerMethodField()

    class Meta:
        model = Review
        fields = (
            "id",
            "username",
            "rating",
            "komentar",
            "created_at",
            "created_display",
            "is_edited",
            "is_owner",
        )

    def get_created_display(self, review):
        return review.created_at.strftime("%d %b %Y")

    def get_is_edited(self, review):
        return (review.updated_at - review.created_at).total_seconds() > 1

    def get_is_owner(self, review):
        request = self.context.get("request")
        user = getattr(request, "user", None)
        return bool(user and user.is_authenticated and review.user_id == user.id)


class ReviewInputSerializer(serializers.Serializer):
    """
    Input tambah/edit ulasan. Validasi diteruskan ke ReviewForm (pola yang sama dengan
    ProfileSerializer di modul akun), sehingga aturan rating 1-5, komentar wajib, dan
    pembersihan tag HTML tetap satu sumber dengan versi web.
    """

    # Dibuat longgar di sini; pesan error "wajib diisi" dan "rating 1-5" datang dari ReviewForm.
    rating = serializers.CharField(required=False, allow_blank=True)
    komentar = serializers.CharField(required=False, allow_blank=True, trim_whitespace=False)

    def validate(self, attrs):
        form = ReviewForm(attrs, instance=self.instance)
        if not form.is_valid():
            self.legacy_errors = form.errors.get_json_data()
            raise serializers.ValidationError({
                field: [error["message"] for error in errors]
                for field, errors in self.legacy_errors.items()
            })
        self.form = form
        return attrs

    def create(self, validated_data):
        # Target ulasan (product ATAU seller) dan penulisnya dikirim dari view lewat save(...)
        review = self.form.save(commit=False)
        review.product = validated_data.get("product")
        review.seller = validated_data.get("seller")
        review.user = validated_data["user"]
        review.save()
        return review

    def update(self, instance, validated_data):
        return self.form.save()
