from django.contrib.auth import login, logout
from django.db.models import ProtectedError
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Profile
from .serializers import LoginSerializer, ProfileSerializer, RegisterSerializer, form_errors
from .views import user_has_store


class CookieSessionAuthentication(SessionAuthentication):
    """Use Django session cookies with the same CSRF behavior as the legacy API."""

    def enforce_csrf(self, request):
        return None


class AccountAPIView(APIView):
    authentication_classes = [CookieSessionAuthentication]
    permission_classes = [AllowAny]

    def require_user(self, request):
        if not request.user.is_authenticated:
            return Response({"status": False, "message": "Belum login."}, status=401)
        return None


@method_decorator(csrf_exempt, name="dispatch")
class LoginAPIView(AccountAPIView):
    def post(self, request):
        serializer = LoginSerializer(data=request.data, context={"request": request._request})
        if not serializer.is_valid():
            return Response({"status": False, "message": "Username atau password salah."}, status=401)
        user = serializer.validated_data["user"]
        login(request._request, user)
        profile = Profile.for_user(user)
        return Response({
            "status": True,
            "message": "Login berhasil.",
            "username": user.username,
            "is_seller": profile.is_seller,
        })


@method_decorator(csrf_exempt, name="dispatch")
class RegisterAPIView(AccountAPIView):
    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        if not serializer.is_valid():
            return Response({
                "status": False,
                "message": "Registrasi gagal.",
                "errors": form_errors(serializer),
            }, status=400)
        user = serializer.save()
        login(request._request, user)
        return Response({"status": True, "message": "Akun berhasil dibuat.", "username": user.username})


@method_decorator(csrf_exempt, name="dispatch")
class LogoutAPIView(AccountAPIView):
    def post(self, request):
        logout(request._request)
        return Response({"status": True, "message": "Logout berhasil."})


class ProfileAPIView(AccountAPIView):
    def get(self, request):
        denied = self.require_user(request)
        if denied:
            return denied
        return Response({"status": True, "profile": _profile_payload(request.user)})


@method_decorator(csrf_exempt, name="dispatch")
class EditProfileAPIView(AccountAPIView):
    def post(self, request):
        denied = self.require_user(request)
        if denied:
            return denied
        profile = Profile.for_user(request.user)
        serializer = ProfileSerializer(profile, data=request.data, partial=True)
        if not serializer.is_valid():
            return Response({
                "status": False,
                "message": "Bio gagal disimpan.",
                "errors": form_errors(serializer),
            }, status=400)
        serializer.save()
        return Response({
            "status": True,
            "message": "Bio berhasil disimpan.",
            "profile": _profile_payload(request.user),
        })


@method_decorator(csrf_exempt, name="dispatch")
class ToggleSellerAPIView(AccountAPIView):
    def post(self, request):
        denied = self.require_user(request)
        if denied:
            return denied
        profile = Profile.for_user(request.user)
        profile.is_seller = not profile.is_seller
        profile.save(update_fields=["is_seller"])
        if profile.is_seller:
            message = "Mode seller aktif."
            if not user_has_store(request.user):
                message = "Mode seller aktif. Lengkapi profil tokomu dulu, ya."
        else:
            message = "Mode seller dinonaktifkan."
        return Response({"status": True, "message": message, "profile": _profile_payload(request.user)})


@method_decorator(csrf_exempt, name="dispatch")
class DeleteAccountAPIView(AccountAPIView):
    def post(self, request):
        denied = self.require_user(request)
        if denied:
            return denied
        user = request.user
        try:
            user.delete()
        except ProtectedError:
            return Response({
                "status": False,
                "message": "Akun tidak dapat dihapus karena masih memiliki riwayat pesanan.",
            }, status=409)
        logout(request._request)
        return Response({"status": True, "message": "Akun kamu sudah dihapus."})


def _profile_payload(user):
    profile = Profile.for_user(user)
    return {
        "username": user.username,
        "bio": profile.bio,
        "is_seller": profile.is_seller,
        "has_store": user_has_store(user),
        "date_joined": user.date_joined.isoformat(),
        "product_count": user.product_listings.count(),
    }
