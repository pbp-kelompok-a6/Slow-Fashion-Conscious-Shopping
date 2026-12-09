from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from akun.models import Profile
from .models import SizeChart, Store

PASSWORD = "Rahasia12345!"

STORE_FORM = {
    "name": "Rara Preloved",
    "city": "Depok",
    "description": "Baju kuliah",
    "whatsapp_number": "+62 812-3456-7890",
}


def make_user(username, is_seller=False):
    user = User.objects.create_user(username=username, password=PASSWORD)
    Profile.objects.update_or_create(user=user, defaults={"is_seller": is_seller})
    return user


class StoreAPITests(TestCase):
    def setUp(self):
        self.user = make_user("rara")

    def test_buka_toko_mengaktifkan_seller_dan_normalisasi_wa(self):
        self.client.login(username="rara", password=PASSWORD)
        res = self.client.get(reverse("profil_toko:api_toko_saya"))
        self.assertFalse(res.json()["has_store"])

        res = self.client.post(reverse("profil_toko:api_buka_toko"), STORE_FORM)
        self.assertEqual(res.status_code, 201)
        store = Store.objects.get(owner=self.user)
        self.assertEqual(store.whatsapp_number, "6281234567890")
        self.assertTrue(Profile.for_user(self.user).is_seller)

        res = self.client.post(reverse("profil_toko:api_buka_toko"), STORE_FORM)
        self.assertEqual(res.status_code, 400)

    def test_nomor_wa_tidak_valid_ditolak(self):
        self.client.login(username="rara", password=PASSWORD)
        res = self.client.post(reverse("profil_toko:api_buka_toko"), {**STORE_FORM, "whatsapp_number": "12345"})
        self.assertEqual(res.status_code, 400)
        self.assertIn("whatsapp_number", res.json()["errors"])

    def test_detail_toko_menyembunyikan_wa_untuk_tamu(self):
        Store.objects.create(owner=self.user, name="Rara", city="Depok", whatsapp_number="081234567890")
        res = self.client.get(reverse("profil_toko:api_store_detail", args=["rara"]))
        self.assertEqual(res.status_code, 200)
        self.assertNotIn("whatsapp_number", res.json()["store"])
        self.assertFalse(res.json()["store"]["is_owner"])

        self.client.login(username="rara", password=PASSWORD)
        store = self.client.get(reverse("profil_toko:api_store_detail", args=["rara"])).json()["store"]
        self.assertEqual(store["whatsapp_url"], "https://wa.me/6281234567890")
        self.assertTrue(store["is_owner"])

    def test_edit_dan_tutup_hanya_pemilik(self):
        Store.objects.create(owner=self.user, name="Rara", city="Depok", whatsapp_number="081234567890")
        make_user("lain")
        self.client.login(username="lain", password=PASSWORD)
        res = self.client.post(reverse("profil_toko:api_edit_toko", args=["rara"]), STORE_FORM)
        self.assertEqual(res.status_code, 403)

        self.client.login(username="rara", password=PASSWORD)
        res = self.client.post(reverse("profil_toko:api_edit_toko", args=["rara"]), {**STORE_FORM, "city": "Bandung"})
        self.assertEqual(res.json()["store"]["city"], "Bandung")

        res = self.client.post(reverse("profil_toko:api_tutup_toko", args=["rara"]))
        self.assertEqual(res.status_code, 200)
        self.assertFalse(Store.objects.exists())
        self.assertFalse(Profile.for_user(self.user).is_seller)

    def test_toko_tidak_ada_404(self):
        res = self.client.get(reverse("profil_toko:api_store_detail", args=["tidakada"]))
        self.assertEqual(res.status_code, 404)


class SizeChartAPITests(TestCase):
    def setUp(self):
        self.seller = make_user("seller", is_seller=True)
        self.buyer = make_user("buyer")

    def test_hanya_seller_bisa_tambah(self):
        self.client.login(username="buyer", password=PASSWORD)
        res = self.client.post(reverse("profil_toko:api_size_chart_create"),
                               {"brand": "Uniqlo", "size": "m", "chest_cm": "100", "length_cm": "70"})
        self.assertEqual(res.status_code, 403)

    def test_tambah_validasi_duplikat_dan_rentang(self):
        self.client.login(username="seller", password=PASSWORD)
        url = reverse("profil_toko:api_size_chart_create")
        res = self.client.post(url, {"brand": " Uniqlo ", "size": "m", "chest_cm": "100", "length_cm": "70"})
        self.assertEqual(res.status_code, 201)
        chart = SizeChart.objects.get()
        self.assertEqual((chart.brand, chart.size), ("Uniqlo", "M"))

        res = self.client.post(url, {"brand": "uniqlo", "size": "M", "chest_cm": "100", "length_cm": "70"})
        self.assertEqual(res.status_code, 400)

        res = self.client.post(url, {"brand": "Zara", "size": "S", "chest_cm": "10", "length_cm": "70"})
        self.assertIn("chest_cm", res.json()["errors"])

    def test_daftar_filter_brand_dan_hak_kelola(self):
        SizeChart.objects.create(brand="Uniqlo", size="L", chest_cm=110, length_cm=72, created_by=self.seller)
        SizeChart.objects.create(brand="Zara", size="S", chest_cm=90, length_cm=65)
        self.client.login(username="seller", password=PASSWORD)
        data = self.client.get(reverse("profil_toko:api_size_chart_list"), {"brand": "uniqlo"}).json()
        self.assertEqual(data["count"], 1)
        self.assertTrue(data["size_charts"][0]["can_manage"])
        self.assertEqual(data["brands"], ["Uniqlo", "Zara"])

    def test_edit_dan_hapus_hanya_pembuat(self):
        other = make_user("other", is_seller=True)
        chart = SizeChart.objects.create(brand="Uniqlo", size="L", chest_cm=110, length_cm=72, created_by=other)
        self.client.login(username="seller", password=PASSWORD)
        res = self.client.post(reverse("profil_toko:api_size_chart_delete", args=[chart.pk]))
        self.assertEqual(res.status_code, 403)

        self.client.login(username="other", password=PASSWORD)
        res = self.client.post(reverse("profil_toko:api_size_chart_edit", args=[chart.pk]),
                               {"brand": "Uniqlo", "size": "L", "chest_cm": "112", "length_cm": "72"})
        self.assertEqual(res.status_code, 200)
        res = self.client.post(reverse("profil_toko:api_size_chart_delete", args=[chart.pk]))
        self.assertEqual(res.status_code, 200)
        self.assertFalse(SizeChart.objects.exists())
