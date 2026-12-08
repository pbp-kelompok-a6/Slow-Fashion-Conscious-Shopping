from decimal import Decimal

from django.contrib.auth.models import User
from django.test import Client, TestCase
from django.urls import reverse

from akun.models import Profile
from pesanan.models import CheckoutAttempt, Order, OrderItem
from .models import Product

PASSWORD = "demo12345"


def make_user(username, is_seller=False):
    user = User.objects.create_user(username=username, password=PASSWORD)
    Profile.objects.update_or_create(user=user, defaults={"is_seller": is_seller})
    return user


def make_product(seller, name="Linen blazer krem", status="active", category="outerwear"):
    return Product.objects.create(
        seller=seller, name=name, brand="Uniqlo", description="Deskripsi",
        category=category, size="M", condition="good",
        price=Decimal("85000"), status=status,
    )


class ProductListAPITests(TestCase):

    def setUp(self):
        self.seller = make_user("seller1", is_seller=True)
        self.nonseller = make_user("buyer1", is_seller=False)

    def test_hanya_produk_aktif_milik_seller_aktif_tampil(self):
        make_product(self.seller, "Aktif")
        make_product(self.seller, "Terjual", status="sold")
        make_product(self.nonseller, "Bukan seller")

        response = self.client.get(reverse("listing:api_product_list"))
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["products"][0]["name"], "Aktif")

    def test_filter_category(self):
        make_product(self.seller, "Jaket", category="outerwear")
        make_product(self.seller, "Kaos", category="atasan")

        response = self.client.get(reverse("listing:api_product_list"), {"category": "atasan"})
        data = response.json()
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["products"][0]["name"], "Kaos")


class ProductDetailAPITests(TestCase):

    def setUp(self):
        self.seller = make_user("seller2", is_seller=True)
        self.other = make_user("other2", is_seller=False)
        self.product = make_product(self.seller)

    def test_detail_publik_tanpa_login(self):
        response = self.client.get(reverse("listing:api_product_detail", args=[self.product.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["is_owner"])

    def test_is_owner_true_untuk_pemilik(self):
        self.client.login(username="seller2", password=PASSWORD)
        response = self.client.get(reverse("listing:api_product_detail", args=[self.product.pk]))
        self.assertTrue(response.json()["is_owner"])

    def test_is_owner_false_untuk_user_lain(self):
        self.client.login(username="other2", password=PASSWORD)
        response = self.client.get(reverse("listing:api_product_detail", args=[self.product.pk]))
        self.assertFalse(response.json()["is_owner"])

    def test_404_untuk_pk_tidak_ada(self):
        response = self.client.get(reverse("listing:api_product_detail", args=[99999]))
        self.assertEqual(response.status_code, 404)


class MyListingsAPITests(TestCase):

    def setUp(self):
        self.seller = make_user("seller3", is_seller=True)
        self.buyer = make_user("buyer3", is_seller=False)

    def test_anonim_dapat_401(self):
        response = self.client.get(reverse("listing:api_my_listings"))
        self.assertEqual(response.status_code, 401)
        self.assertFalse(response.json()["status"])

    def test_bukan_seller_dapat_403(self):
        self.client.login(username="buyer3", password=PASSWORD)
        response = self.client.get(reverse("listing:api_my_listings"))
        self.assertEqual(response.status_code, 403)
        self.assertFalse(response.json()["status"])

    def test_hanya_milik_sendiri_dengan_filter_status_dan_counts(self):
        other = make_user("seller3b", is_seller=True)
        make_product(self.seller, "Punya saya aktif", status="active")
        make_product(self.seller, "Punya saya terjual", status="sold")
        make_product(other, "Punya orang lain")

        self.client.login(username="seller3", password=PASSWORD)
        response = self.client.get(reverse("listing:api_my_listings"))
        data = response.json()
        self.assertEqual(data["count"], 2)
        self.assertEqual(data["counts"], {"semua": 2, "active": 1, "sold": 1})

        response = self.client.get(reverse("listing:api_my_listings"), {"status": "sold"})
        data = response.json()
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["products"][0]["name"], "Punya saya terjual")

        response = self.client.get(reverse("listing:api_my_listings"), {"category": "outerwear"})
        self.assertEqual(response.json()["count"], 2)


class CreateEditProductAPITests(TestCase):

    def setUp(self):
        self.seller = make_user("seller4", is_seller=True)
        self.buyer = make_user("buyer4", is_seller=False)
        self.other_seller = make_user("seller4b", is_seller=True)

    def _data(self, **overrides):
        data = {
            "name": "Kemeja flanel", "brand": "Lokal", "description": "Lumayan bagus",
            "category": "atasan", "size": "M", "condition": "good", "price": "50000",
        }
        data.update(overrides)
        return data

    def test_create_butuh_login_dan_seller(self):
        response = self.client.post(reverse("listing:api_product_create"), self._data())
        self.assertEqual(response.status_code, 401)

        self.client.login(username="buyer4", password=PASSWORD)
        response = self.client.post(reverse("listing:api_product_create"), self._data())
        self.assertEqual(response.status_code, 403)

    def test_create_sukses(self):
        self.client.login(username="seller4", password=PASSWORD)
        response = self.client.post(reverse("listing:api_product_create"), self._data())
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["status"])
        product = Product.objects.get(pk=data["product"]["id"])
        self.assertEqual(product.seller, self.seller)
        self.assertEqual(product.name, "Kemeja flanel")
        self.assertEqual(product.status, "active")

    def test_create_harga_invalid_mengembalikan_error_per_field(self):
        self.client.login(username="seller4", password=PASSWORD)
        response = self.client.post(reverse("listing:api_product_create"), self._data(price="0"))
        self.assertEqual(response.status_code, 400)
        data = response.json()
        self.assertFalse(data["status"])
        self.assertIn("price", data["errors"])

    def test_edit_produk_orang_lain_404(self):
        product = make_product(self.other_seller)
        self.client.login(username="seller4", password=PASSWORD)
        response = self.client.post(reverse("listing:api_product_edit", args=[product.pk]), self._data())
        self.assertEqual(response.status_code, 404)

    def test_edit_sukses_tidak_mengubah_status(self):
        product = make_product(self.seller, status="sold")
        self.client.login(username="seller4", password=PASSWORD)
        response = self.client.post(
            reverse("listing:api_product_edit", args=[product.pk]),
            self._data(name="Kemeja flanel (edit)"),
        )
        self.assertEqual(response.status_code, 200)
        product.refresh_from_db()
        self.assertEqual(product.name, "Kemeja flanel (edit)")
        self.assertEqual(product.status, "sold")


class DeleteAndStatusAPITests(TestCase):

    def setUp(self):
        self.seller = make_user("seller5", is_seller=True)
        self.buyer = make_user("buyer5", is_seller=False)

    def test_delete_sukses(self):
        product = make_product(self.seller)
        self.client.login(username="seller5", password=PASSWORD)
        response = self.client.post(reverse("listing:api_product_delete", args=[product.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["status"])
        self.assertFalse(Product.objects.filter(pk=product.pk).exists())

    def test_delete_produk_orang_lain_404(self):
        other = make_user("seller5b", is_seller=True)
        product = make_product(other)
        self.client.login(username="seller5", password=PASSWORD)
        response = self.client.post(reverse("listing:api_product_delete", args=[product.pk]))
        self.assertEqual(response.status_code, 404)

    def test_delete_ditolak_jika_punya_riwayat_pesanan(self):
        product = make_product(self.seller, status="sold")
        attempt = CheckoutAttempt.objects.create(user=self.buyer, key="k1", fingerprint="f1")
        order = Order.objects.create(
            attempt=attempt, buyer=self.buyer, seller=self.seller,
            recipient_name="Pembeli", phone="08123", address="Jalan panjang nomor 12 Jakarta",
            subtotal=Decimal("85000"), shipping_cost=Decimal("15000"), total=Decimal("100000"),
            payment_method="cod", payment_status="unpaid",
        )
        OrderItem.objects.create(
            order=order, product=product, product_name=product.name, description=product.description,
            category=product.category, size=product.size, condition=product.condition, price=product.price,
        )

        self.client.login(username="seller5", password=PASSWORD)
        response = self.client.post(reverse("listing:api_product_delete", args=[product.pk]))
        self.assertEqual(response.status_code, 409)
        self.assertFalse(response.json()["status"])
        self.assertTrue(Product.objects.filter(pk=product.pk).exists())

    def test_mark_sold_dan_mark_active(self):
        product = make_product(self.seller, status="active")
        self.client.login(username="seller5", password=PASSWORD)

        response = self.client.post(reverse("listing:api_product_mark_sold", args=[product.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["product_status"], "sold")
        self.assertEqual(response.json()["counts"]["sold"], 1)

        response = self.client.post(reverse("listing:api_product_mark_active", args=[product.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["product_status"], "active")

    def test_endpoint_mutasi_tidak_butuh_csrf_token(self):
        # pbp_django_auth's CookieRequest never sends an X-CSRFToken header, so
        # these POSTs must stay csrf_exempt for the Flutter app to use them.
        product = make_product(self.seller)
        client = Client(enforce_csrf_checks=True)
        client.login(username="seller5", password=PASSWORD)
        response = client.post(reverse("listing:api_product_delete", args=[product.pk]))
        self.assertEqual(response.status_code, 200)
