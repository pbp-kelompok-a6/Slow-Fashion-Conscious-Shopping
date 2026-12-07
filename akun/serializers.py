from django.contrib.auth import authenticate
from rest_framework import serializers

from .forms import ProfileForm, RegisterForm
from .models import Profile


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
        return serializer.legacy_errors
    output = {}
    for field, errors in serializer.errors.items():
        output[field] = [
            {"message": str(error), "code": getattr(error, "code", "invalid")}
            for error in errors
        ]
    return output
