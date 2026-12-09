from django.contrib.auth import authenticate
from rest_framework import serializers

from .forms import ProfileForm, RegisterForm
from .models import Profile


_ACCOUNT_ERROR_MESSAGES = {
    ("username", "required"): "Nama pengguna wajib diisi.",
    ("username", "unique"): "Nama pengguna sudah digunakan.",
    ("username", "invalid"): (
        "Nama pengguna hanya boleh berisi huruf, angka, dan karakter @/./+/-/_."
    ),
    ("password1", "required"): "Password wajib diisi.",
    ("password1", "password_too_short"): "Password minimal 8 karakter.",
    ("password1", "password_too_common"): "Password terlalu umum. Gunakan password yang lebih kuat.",
    ("password1", "password_entirely_numeric"): "Password tidak boleh hanya berisi angka.",
    ("password1", "password_too_similar"): (
        "Password tidak boleh terlalu mirip dengan nama pengguna atau data pribadi."
    ),
    ("password2", "required"): "Konfirmasi password wajib diisi.",
    ("password2", "password_mismatch"): "Konfirmasi password belum sama.",
    ("bio", "max_length"): "Bio maksimal 200 karakter.",
}


def _localized_error(field, code, message):
    return _ACCOUNT_ERROR_MESSAGES.get((field, code), message)


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField(required=True, allow_blank=False)
    password = serializers.CharField(required=True, allow_blank=False, trim_whitespace=False)

    def validate(self, attrs):
        request = self.context.get("request")
        user = authenticate(request, username=attrs["username"], password=attrs["password"])
        if user is None:
            raise serializers.ValidationError({"non_field_errors": ["Username atau password salah."]})
        attrs["user"] = user
        return attrs


class RegisterSerializer(serializers.Serializer):
    username = serializers.CharField(required=True, allow_blank=False)
    password1 = serializers.CharField(required=True, allow_blank=False, trim_whitespace=False)
    password2 = serializers.CharField(required=True, allow_blank=False, trim_whitespace=False)

    def validate(self, attrs):
        form = RegisterForm(attrs)
        if not form.is_valid():
            self.legacy_errors = form.errors.get_json_data()
            raise serializers.ValidationError({
                field: [error["message"] for error in errors]
                for field, errors in self.legacy_errors.items()
            })
        self.form = form
        return attrs

    def create(self, validated_data):
        return self.form.save()


class ProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = Profile
        fields = ("bio",)

    def validate(self, attrs):
        form = ProfileForm(attrs, instance=self.instance)
        if not form.is_valid():
            self.legacy_errors = form.errors.get_json_data()
            raise serializers.ValidationError({
                field: [error["message"] for error in errors]
                for field, errors in self.legacy_errors.items()
            })
        self.form = form
        return attrs

    def update(self, instance, validated_data):
        return self.form.save()


def form_errors(serializer):
    """Keep the form-error payload consumed by the Flutter app."""
    if hasattr(serializer, "legacy_errors"):
        return {
            field: [
                {
                    **error,
                    "message": _localized_error(
                        field, error.get("code"), error.get("message", "")
                    ),
                }
                for error in errors
            ]
            for field, errors in serializer.legacy_errors.items()
        }
    output = {}
    for field, errors in serializer.errors.items():
        output[field] = [
            {
                "message": _localized_error(
                    field, getattr(error, "code", "invalid"), str(error)
                ),
                "code": getattr(error, "code", "invalid"),
            }
            for error in errors
        ]
    return output
