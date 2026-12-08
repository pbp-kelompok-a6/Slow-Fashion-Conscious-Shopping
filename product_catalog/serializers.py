from rest_framework import serializers

from listing.models import Product
from listing.templatetags.format_tags import format_rupiah
from listing.utils import first_image_url

from .models import WishlistItem


class CatalogProductSerializer(serializers.ModelSerializer):
    """
    Data satu kartu produk di katalog (read-only).
    `in_wishlist` diisi dari context["wishlist_ids"] supaya tombol hati
    di Flutter langsung tahu produk mana yang sudah disimpan user.
    """

    category_display = serializers.CharField(source="get_category_display", read_only=True)
    condition_display = serializers.CharField(source="get_condition_display", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    price = serializers.SerializerMethodField()
    price_display = serializers.SerializerMethodField()
    image_url = serializers.SerializerMethodField()
    seller = serializers.CharField(source="seller.username", read_only=True)
    in_wishlist = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = [
            "id", "name", "brand", "size",
            "category", "category_display",
            "condition", "condition_display",
            "price", "price_display",
            "status", "status_display",
            "image_url", "seller", "created_at",
            "in_wishlist",
        ]
        read_only_fields = fields

    def get_price(self, obj):
        return int(obj.price)

    def get_price_display(self, obj):
        return format_rupiah(obj.price)

    def get_image_url(self, obj):
        return first_image_url(obj)

    def get_in_wishlist(self, obj):
        return obj.pk in self.context.get("wishlist_ids", set())


class WishlistItemSerializer(serializers.ModelSerializer):
    """Satu item wishlist: catatan milik user + data produknya."""

    product = serializers.SerializerMethodField()

    class Meta:
        model = WishlistItem
        fields = ["id", "note", "created_at", "product"]
        read_only_fields = ["id", "created_at", "product"]

    def get_product(self, obj):
        # Item wishlist pasti sudah ada di wishlist, jadi in_wishlist selalu true.
        return CatalogProductSerializer(obj.product, context={"wishlist_ids": {obj.product_id}}).data


class WishlistNoteSerializer(serializers.ModelSerializer):
    """Input untuk mengubah catatan wishlist (maks. 200 karakter, boleh kosong)."""

    class Meta:
        model = WishlistItem
        fields = ["note"]
        extra_kwargs = {
            "note": {
                "required": True,
                "allow_blank": True,
                "error_messages": {
                    "required": "Catatan wajib dikirim (boleh kosong).",
                    "max_length": "Catatan maksimal 200 karakter.",
                },
            },
        }

    def validate_note(self, value):
        return value.strip()


class WishlistToggleSerializer(serializers.Serializer):
    """
    Input tombol hati. `in_wishlist` opsional:
    - "true"  -> pastikan produk masuk wishlist
    - "false" -> pastikan produk keluar dari wishlist
    - tidak dikirim -> dibalik dari kondisi sekarang
    ChoiceField dipakai (bukan BooleanField) karena BooleanField
    menganggap field kosong di form-data sebagai False.
    """

    in_wishlist = serializers.ChoiceField(
        choices=["true", "false"],
        required=False,
        error_messages={"invalid_choice": "Status wishlist tidak valid."},
    )
