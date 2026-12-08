from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from akun.models import Profile
from listing.models import Product
from .models import WishlistItem

PASSWORD = "Rahasia12345!"


def make_user(username, is_seller=False):
    user = User.objects.create_user(username=username, password=PASSWORD)
    Profile.objects.update_or_create(user=user, defaults={"is_seller": is_seller})
    return user


def make_product(seller, name, **extra):
    data = {
        "seller": seller, "name": name, "brand": "Uniqlo", "description": "Masih bagus",
        "category": "atasan", "size": "M", "condition": "good", "price": 85000,
    }
    data.update(extra)
    return Product.objects.create(**data)


class CatalogAPITests(TestCase):
    def setUp(self):
        self.seller = make_user("penjual", is_seller=True)
        self.buyer = make_user("pembeli")
        self.kemeja = make_product(self.seller, "Kemeja linen", price=65000)
        self.celana = make_product(self.seller, "Celana denim", category="bawahan", brand="Levi's", price=120000)

    def test_katalog_filter_pencarian_kategori_dan_harga(self):
        url = reverse("product_catalog:api_katalog")
        res = self.client.get(url, {"q": "denim"})
        self.assertEqual([p["name"] for p in res.json()["products"]], ["Celana denim"])

        res = self.client.get(url, {"category": "atasan"})
        self.assertEqual([p["name"] for p in res.json()["products"]], ["Kemeja linen"])

        res = self.client.get(url, {"min_price": "100000", "sort": "harga_terendah"})
        self.assertEqual(res.json()["count"], 1)
        self.assertEqual(res.json()["filters"]["min_price"], 100000)

    def test_katalog_mengirim_opsi_filter_dan_status_wishlist(self):
        WishlistItem.objects.create(user=self.buyer, product=self.kemeja)
        self.client.login(username="pembeli", password=PASSWORD)
        data = self.client.get(reverse("product_catalog:api_katalog")).json()
        self.assertIn("Uniqlo", data["options"]["brands"])
        self.assertEqual(data["options"]["categories"][0], {"value": "atasan", "label": "Atasan"})
        saved = {p["id"]: p["in_wishlist"] for p in data["products"]}
        self.assertTrue(saved[self.kemeja.pk])
        self.assertFalse(saved[self.celana.pk])

    def test_wishlist_butuh_login(self):
        res = self.client.get(reverse("product_catalog:api_wishlist"))
        self.assertEqual(res.status_code, 401)
        res = self.client.post(reverse("product_catalog:api_toggle_wishlist", args=[self.kemeja.pk]))
        self.assertEqual(res.status_code, 401)

    def test_toggle_wishlist_tambah_dan_hapus(self):
        self.client.login(username="pembeli", password=PASSWORD)
        url = reverse("product_catalog:api_toggle_wishlist", args=[self.kemeja.pk])
        res = self.client.post(url)
        self.assertTrue(res.json()["in_wishlist"])
        self.assertEqual(res.json()["count"], 1)

        # Mengirim in_wishlist=true lagi tidak membuat item ganda.
        self.client.post(url, {"in_wishlist": "true"})
        self.assertEqual(WishlistItem.objects.filter(user=self.buyer).count(), 1)

        res = self.client.post(url, {"in_wishlist": "false"})
        self.assertFalse(res.json()["in_wishlist"])
        self.assertFalse(WishlistItem.objects.exists())

    def test_produk_terjual_tidak_bisa_masuk_wishlist(self):
        self.kemeja.status = "sold"
        self.kemeja.save()
        self.client.login(username="pembeli", password=PASSWORD)
        res = self.client.post(reverse("product_catalog:api_toggle_wishlist", args=[self.kemeja.pk]))
        self.assertEqual(res.status_code, 400)

    def test_catatan_dan_hapus_item_wishlist(self):
        item = WishlistItem.objects.create(user=self.buyer, product=self.celana)
        self.client.login(username="pembeli", password=PASSWORD)

        res = self.client.post(reverse("product_catalog:api_update_note", args=[item.pk]), {"note": "x" * 201})
        self.assertEqual(res.status_code, 400)
        res = self.client.post(reverse("product_catalog:api_update_note", args=[item.pk]), {"note": " tunggu gajian "})
        self.assertEqual(res.json()["note"], "tunggu gajian")

        data = self.client.get(reverse("product_catalog:api_wishlist"), {"category": "bawahan"}).json()
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["items"][0]["product"]["name"], "Celana denim")

        res = self.client.post(reverse("product_catalog:api_remove_item", args=[item.pk]))
        self.assertEqual(res.status_code, 200)
        self.assertFalse(WishlistItem.objects.exists())

    def test_item_wishlist_orang_lain_tidak_bisa_diubah(self):
        other = make_user("lain")
        item = WishlistItem.objects.create(user=other, product=self.kemeja)
        self.client.login(username="pembeli", password=PASSWORD)
        res = self.client.post(reverse("product_catalog:api_remove_item", args=[item.pk]))
        self.assertEqual(res.status_code, 404)
        self.assertTrue(WishlistItem.objects.filter(pk=item.pk).exists())
