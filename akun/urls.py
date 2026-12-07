from django.urls import path
from . import views
from . import views, api
app_name = "akun"

urlpatterns = [
    path("register/", views.register, name="register"),
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("profil/", views.profil, name="profil"),
    path("profil/edit/", views.edit_profil, name="edit_profil"),
    path("hapus/", views.hapus_akun, name="hapus_akun"),
    path("toggle-seller/", views.toggle_seller, name="toggle_seller"),
    path("json/", views.profil_json, name="profil_json"),
    path("api/login/", api.LoginAPIView.as_view(), name="api_login"),
    path("api/register/", api.RegisterAPIView.as_view(), name="api_register"),
    path("api/logout/", api.LogoutAPIView.as_view(), name="api_logout"),
    path("api/profil/", api.ProfileAPIView.as_view(), name="api_profil"),
    path("api/profil/edit/", api.EditProfileAPIView.as_view(), name="api_edit_profil"),
    path("api/toggle-seller/", api.ToggleSellerAPIView.as_view(), name="api_toggle_seller"),
    path("api/hapus/", api.DeleteAccountAPIView.as_view(), name="api_hapus_akun"),
]
