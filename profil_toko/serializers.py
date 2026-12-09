from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from .models import SizeChart, Store, normalize_whatsapp, whatsapp_validator


class StoreSerializer(serializers.ModelSerializer):
    """
    Data profil toko.
    - Input (buka/edit toko): nama, kota, deskripsi, nomor WhatsApp.
    - Output: ditambah username pemilik, inisial, tanggal bergabung, jumlah produk,
      is_owner, dan nomor WhatsApp (hanya untuk pengguna yang sudah masuk).
    """

    # Didefinisikan ulang supaya "+62 812-3456-7890" (lebih dari 15 karakter)
    # tidak langsung ditolak sebelum dinormalisasi.
    whatsapp_number = serializers.CharField(
        max_length=20,
        error_messages={
            "required": "No. WhatsApp wajib diisi.",
            "blank": "No. WhatsApp wajib diisi.",
            "max_length": "No. WhatsApp terlalu panjang.",
        },
    )

    class Meta:
        model = Store
        fields = ["name", "city", "description", "whatsapp_number"]
        extra_kwargs = {
            "name": {"error_messages": {
                "required": "Nama toko wajib diisi.",
                "blank": "Nama toko wajib diisi.",
                "max_length": "Nama toko maksimal 80 karakter.",
            }},
            "city": {"error_messages": {
                "required": "Kota wajib diisi.",
                "blank": "Kota wajib diisi.",
                "max_length": "Kota maksimal 80 karakter.",
            }},
            "description": {"error_messages": {
                "max_length": "Deskripsi maksimal 300 karakter.",
            }},
        }

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Nama toko wajib diisi.")
        return value

    def validate_city(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Kota wajib diisi.")
        return value

    def validate_description(self, value):
        return value.strip()

    def validate_whatsapp_number(self, value):
        number = normalize_whatsapp(value)
        try:
            whatsapp_validator(number)
        except DjangoValidationError:
            raise serializers.ValidationError(whatsapp_validator.message)
        return number

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get("request")
        user = getattr(request, "user", None)
        logged_in = bool(user and user.is_authenticated)
        counts = self.context.get("counts")
        data.update({
            "username": instance.owner.username,
            "initial": instance.initial,
            "joined": instance.created_at.isoformat(),
            "joined_display": instance.created_at.strftime("%b %Y"),
            "is_owner": logged_in and instance.owner_id == user.pk,
        })
        if counts is not None:
            data["counts"] = counts
        # Nomor WhatsApp hanya untuk pengguna yang sudah masuk (sama seperti versi web).
        if logged_in:
            data["whatsapp_url"] = instance.whatsapp_url
        else:
            data.pop("whatsapp_number", None)
        return data


class SizeChartSerializer(serializers.ModelSerializer):
    """Satu baris size chart (brand + size + ukuran dalam cm)."""

    created_by = serializers.SerializerMethodField()
    can_manage = serializers.SerializerMethodField()

    class Meta:
        model = SizeChart
        fields = ["id", "brand", "size", "chest_cm", "length_cm", "created_by", "can_manage"]
        read_only_fields = ["id"]
        extra_kwargs = {
            "brand": {"error_messages": {
                "required": "Brand wajib diisi.",
                "blank": "Brand wajib diisi.",
                "max_length": "Brand maksimal 60 karakter.",
            }},
            "size": {"error_messages": {
                "required": "Size wajib diisi.",
                "blank": "Size wajib diisi.",
                "max_length": "Size maksimal 10 karakter.",
            }},
            "chest_cm": {"error_messages": {
                "required": "Lingkar dada wajib diisi.",
                "invalid": "Lingkar dada harus berupa angka bulat.",
                "min_value": "Lingkar dada minimal 30 cm.",
                "max_value": "Lingkar dada maksimal 250 cm.",
            }},
            "length_cm": {"error_messages": {
                "required": "Panjang wajib diisi.",
                "invalid": "Panjang harus berupa angka bulat.",
                "min_value": "Panjang minimal 20 cm.",
                "max_value": "Panjang maksimal 200 cm.",
            }},
        }

    def get_created_by(self, obj):
        return obj.created_by.username if obj.created_by else None

    def get_can_manage(self, obj):
        request = self.context.get("request")
        user = getattr(request, "user", None)
        return bool(user and obj.can_manage(user))

    def validate_brand(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Brand wajib diisi.")
        return value

    def validate_size(self, value):
        value = value.strip().upper()
        if not value:
            raise serializers.ValidationError("Size wajib diisi.")
        return value

    def validate(self, attrs):
        # Satu brand tidak boleh punya dua baris dengan size yang sama
        # (tidak peduli huruf besar/kecil), sama seperti constraint di model.
        duplicates = SizeChart.objects.filter(
            brand__iexact=attrs["brand"], size__iexact=attrs["size"]
        )
        if self.instance is not None:
            duplicates = duplicates.exclude(pk=self.instance.pk)
        if duplicates.exists():
            raise serializers.ValidationError({"size": ["Size chart untuk brand dan size ini sudah ada."]})
        return attrs
