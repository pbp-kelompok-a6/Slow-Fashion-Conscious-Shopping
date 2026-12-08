from rest_framework import serializers

from .forms import ProductForm


class ProductWriteSerializer(serializers.Serializer):
    """Wraps ProductForm so create/edit share the same validation (incl. clean_price)
    that the web form uses, surfacing errors in the shape profile.dart already parses."""

    name = serializers.CharField(allow_blank=True)
    brand = serializers.CharField(required=False, allow_blank=True, default="")
    description = serializers.CharField(allow_blank=True)
    category = serializers.CharField(allow_blank=True)
    size = serializers.CharField(allow_blank=True)
    condition = serializers.CharField(allow_blank=True)
    price = serializers.CharField(allow_blank=True)

    def validate(self, attrs):
        form = ProductForm(attrs, instance=self.instance)
        if not form.is_valid():
            self.legacy_errors = form.errors.get_json_data()
            raise serializers.ValidationError({
                field: [error["message"] for error in errors]
                for field, errors in self.legacy_errors.items()
            })
        self.form = form
        return attrs

    def save(self):
        return self.form.save(commit=False)
