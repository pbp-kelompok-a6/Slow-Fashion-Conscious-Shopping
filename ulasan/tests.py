import uuid
from datetime import timedelta

from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from listing.models import Product
from profil_toko.models import Store
from .forms import ReviewForm
from .models import Review


class ReviewTestBase(TestCase):
    """Data dasar yang dipakai semua test: 1 seller, 2 buyer, 1 produk."""

    def setUp(self):
        self.seller = User.objects.create_user(username="seller", password="pass12345!")
        self.buyer = User.objects.create_user(username="buyer", password="pass12345!")
        self.other = User.objects.create_user(username="other", password="pass12345!")
        self.product = Product.objects.create(
            seller=self.seller,
            name="Kemeja Flanel",
            description="Kemeja flanel bekas, masih bagus.",
            category="atasan",
            size="M",
            condition="good",
            price=75000,
        )

    def create_review(self, user, rating=4, komentar="Bagus"):
        return Review.objects.create(product=self.product, user=user, rating=rating, komentar=komentar)


class ReviewModelTest(ReviewTestBase):
    def test_str(self):
        review = self.create_review(self.buyer, rating=5)
        self.assertEqual(str(review), "buyer - Kemeja Flanel (5)")

    def test_one_review_per_user_per_product(self):
        self.create_review(self.buyer)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self.create_review(self.buyer)

    def test_review_deleted_with_product(self):
        self.create_review(self.buyer)
        self.product.delete()
        self.assertEqual(Review.objects.count(), 0)


class ReviewFormTest(TestCase):
    def test_valid_form_strips_html_tags(self):
        form = ReviewForm(data={"rating": 5, "komentar": "<script>x</script>Bagus <b>banget</b>"})
        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data["komentar"], "xBagus banget")

    def test_comment_only_tags_is_invalid(self):
        form = ReviewForm(data={"rating": 5, "komentar": "<b></b>   "})
        self.assertFalse(form.is_valid())
        self.assertIn("Komentar tidak boleh kosong.", form.errors["komentar"])

    def test_rating_required(self):
        form = ReviewForm(data={"komentar": "Bagus"})
        self.assertFalse(form.is_valid())
        self.assertIn("Pilih rating 1 sampai 5.", form.errors["rating"])

    def test_rating_out_of_range(self):
        form = ReviewForm(data={"rating": 6, "komentar": "Bagus"})
        self.assertFalse(form.is_valid())
        self.assertIn("rating", form.errors)


class ProductReviewsPageTest(ReviewTestBase):
    def setUp(self):
        super().setUp()
        self.url = reverse("ulasan:product_reviews", args=[self.product.pk])

    def test_page_uses_templates(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "ulasan/product_reviews.html")
        self.assertTemplateUsed(response, "ulasan/slots/product_reviews.html")
        self.assertContains(response, "Kemeja Flanel")

    def test_page_product_not_found(self):
        response = self.client.get(reverse("ulasan:product_reviews", args=[99999]))
        self.assertEqual(response.status_code, 404)

    def test_guest_sees_login_note_without_form(self):
        response = self.client.get(self.url)
        self.assertContains(response, "untuk menulis ulasan")
        self.assertNotContains(response, 'id="review-form"')

    def test_seller_cannot_see_form_for_own_product(self):
        self.client.force_login(self.seller)
        response = self.client.get(self.url)
        self.assertContains(response, "Ini produkmu sendiri")
        self.assertNotContains(response, 'id="review-form"')

    def test_buyer_sees_form(self):
        self.client.force_login(self.buyer)
        response = self.client.get(self.url)
        self.assertContains(response, 'id="review-form"')


class ProductDetailIntegrationTest(ReviewTestBase):
    """Slot ulasan harus muncul di halaman Detail Produk milik modul listing."""

    def setUp(self):
        super().setUp()
        self.url = reverse("listing:product_detail", args=[self.product.pk])

    def test_detail_page_includes_review_slot(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "ulasan/slots/product_reviews.html")
        self.assertContains(response, reverse("ulasan:show_json", args=[self.product.pk]))

    def test_buyer_sees_review_form_on_detail_page(self):
        self.client.force_login(self.buyer)
        response = self.client.get(self.url)
        self.assertContains(response, 'id="review-form"')
        self.assertContains(response, reverse("ulasan:create_review", args=[self.product.pk]))

    def test_seller_does_not_see_review_form_on_own_detail_page(self):
        self.client.force_login(self.seller)
        response = self.client.get(self.url)
        self.assertContains(response, "Ini produkmu sendiri")
        self.assertNotContains(response, 'id="review-form"')


class ShowJsonTest(ReviewTestBase):
    def setUp(self):
        super().setUp()
        self.url = reverse("ulasan:show_json", args=[self.product.pk])

    def test_empty_reviews(self):
        data = self.client.get(self.url).json()
        self.assertEqual(data["jumlah"], 0)
        self.assertEqual(data["rata_rata"], 0)
        self.assertEqual(data["reviews"], [])

    def test_summary(self):
        self.create_review(self.buyer, rating=5)
        self.create_review(self.other, rating=2)
        data = self.client.get(self.url).json()
        self.assertEqual(data["jumlah"], 2)
        self.assertEqual(data["rata_rata"], 3.5)

    def test_sort_terbaru_is_default(self):
        old = self.create_review(self.buyer, rating=5)
        Review.objects.filter(pk=old.pk).update(created_at=old.created_at - timedelta(days=1))
        self.create_review(self.other, rating=1)

        data = self.client.get(self.url).json()
        self.assertEqual(data["sort"], "terbaru")
        self.assertEqual([r["username"] for r in data["reviews"]], ["other", "buyer"])

    def test_sort_rating(self):
        old = self.create_review(self.buyer, rating=5)
        Review.objects.filter(pk=old.pk).update(created_at=old.created_at - timedelta(days=1))
        self.create_review(self.other, rating=1)

        data = self.client.get(self.url, {"sort": "rating"}).json()
        self.assertEqual(data["sort"], "rating")
        self.assertEqual([r["username"] for r in data["reviews"]], ["buyer", "other"])

    def test_unknown_sort_falls_back_to_terbaru(self):
        data = self.client.get(self.url, {"sort": "ngawur"}).json()
        self.assertEqual(data["sort"], "terbaru")

    def test_guest_is_not_owner(self):
        self.create_review(self.buyer)
        review = self.client.get(self.url).json()["reviews"][0]
        self.assertFalse(review["is_owner"])
        self.assertIsNone(review["edit_url"])
        self.assertIsNone(review["delete_url"])

    def test_owner_gets_edit_and_delete_url(self):
        mine = self.create_review(self.buyer)
        self.create_review(self.other)
        self.client.force_login(self.buyer)

        reviews = {r["username"]: r for r in self.client.get(self.url).json()["reviews"]}
        self.assertTrue(reviews["buyer"]["is_owner"])
        self.assertEqual(reviews["buyer"]["edit_url"], reverse("ulasan:edit_review", args=[mine.id]))
        self.assertEqual(reviews["buyer"]["delete_url"], reverse("ulasan:delete_review", args=[mine.id]))
        self.assertFalse(reviews["other"]["is_owner"])
        self.assertIsNone(reviews["other"]["edit_url"])

    def test_is_edited(self):
        review = self.create_review(self.buyer)
        self.assertFalse(self.client.get(self.url).json()["reviews"][0]["is_edited"])

        Review.objects.filter(pk=review.pk).update(updated_at=review.created_at + timedelta(minutes=5))
        self.assertTrue(self.client.get(self.url).json()["reviews"][0]["is_edited"])

    def test_product_not_found(self):
        response = self.client.get(reverse("ulasan:show_json", args=[99999]))
        self.assertEqual(response.status_code, 404)


class CreateReviewTest(ReviewTestBase):
    def setUp(self):
        super().setUp()
        self.url = reverse("ulasan:create_review", args=[self.product.pk])
        self.valid_data = {"rating": 4, "komentar": "Sesuai foto"}

    def test_guest_forbidden(self):
        response = self.client.post(self.url, self.valid_data)
        self.assertEqual(response.status_code, 403)
        self.assertEqual(Review.objects.count(), 0)

    def test_seller_cannot_review_own_product(self):
        self.client.force_login(self.seller)
        response = self.client.post(self.url, self.valid_data)
        self.assertEqual(response.status_code, 403)
        self.assertEqual(Review.objects.count(), 0)

    def test_create_success(self):
        self.client.force_login(self.buyer)
        response = self.client.post(self.url, {"rating": 5, "komentar": "<i>Mantap</i>"})
        self.assertEqual(response.status_code, 201)

        review = Review.objects.get()
        self.assertEqual(review.user, self.buyer)
        self.assertEqual(review.product, self.product)
        self.assertEqual(review.rating, 5)
        self.assertEqual(review.komentar, "Mantap")

    def test_invalid_data(self):
        self.client.force_login(self.buyer)
        response = self.client.post(self.url, {"rating": "", "komentar": ""})
        self.assertEqual(response.status_code, 400)
        self.assertIn("rating", response.json()["errors"])
        self.assertIn("komentar", response.json()["errors"])
        self.assertEqual(Review.objects.count(), 0)

    def test_cannot_review_twice(self):
        self.create_review(self.buyer)
        self.client.force_login(self.buyer)
        response = self.client.post(self.url, self.valid_data)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["message"], "Kamu sudah mengulas produk ini.")
        self.assertEqual(Review.objects.count(), 1)

    def test_get_not_allowed(self):
        self.client.force_login(self.buyer)
        self.assertEqual(self.client.get(self.url).status_code, 405)

    def test_product_not_found(self):
        self.client.force_login(self.buyer)
        response = self.client.post(reverse("ulasan:create_review", args=[99999]), self.valid_data)
        self.assertEqual(response.status_code, 404)


class EditReviewTest(ReviewTestBase):
    def setUp(self):
        super().setUp()
        self.review = self.create_review(self.buyer, rating=3, komentar="Lumayan")
        self.url = reverse("ulasan:edit_review", args=[self.review.id])
        self.new_data = {"rating": 5, "komentar": "Ternyata bagus banget"}

    def test_guest_forbidden(self):
        response = self.client.post(self.url, self.new_data)
        self.assertEqual(response.status_code, 403)

    def test_other_user_forbidden(self):
        self.client.force_login(self.other)
        response = self.client.post(self.url, self.new_data)
        self.assertEqual(response.status_code, 403)
        self.review.refresh_from_db()
        self.assertEqual(self.review.komentar, "Lumayan")

    def test_edit_success(self):
        self.client.force_login(self.buyer)
        response = self.client.post(self.url, self.new_data)
        self.assertEqual(response.status_code, 200)

        self.review.refresh_from_db()
        self.assertEqual(self.review.rating, 5)
        self.assertEqual(self.review.komentar, "Ternyata bagus banget")
        self.assertEqual(Review.objects.count(), 1)

    def test_invalid_data(self):
        self.client.force_login(self.buyer)
        response = self.client.post(self.url, {"rating": 9, "komentar": ""})
        self.assertEqual(response.status_code, 400)
        self.assertIn("rating", response.json()["errors"])
        self.review.refresh_from_db()
        self.assertEqual(self.review.rating, 3)

    def test_get_not_allowed(self):
        self.client.force_login(self.buyer)
        self.assertEqual(self.client.get(self.url).status_code, 405)

    def test_review_not_found(self):
        self.client.force_login(self.buyer)
        response = self.client.post(reverse("ulasan:edit_review", args=[uuid.uuid4()]), self.new_data)
        self.assertEqual(response.status_code, 404)


class DeleteReviewTest(ReviewTestBase):
    def setUp(self):
        super().setUp()
        self.review = self.create_review(self.buyer)
        self.url = reverse("ulasan:delete_review", args=[self.review.id])

    def test_guest_forbidden(self):
        response = self.client.post(self.url)
        self.assertEqual(response.status_code, 403)
        self.assertEqual(Review.objects.count(), 1)

    def test_other_user_forbidden(self):
        self.client.force_login(self.other)
        response = self.client.post(self.url)
        self.assertEqual(response.status_code, 403)
        self.assertEqual(Review.objects.count(), 1)

    def test_delete_success(self):
        self.client.force_login(self.buyer)
        response = self.client.post(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Review.objects.count(), 0)

    def test_get_not_allowed(self):
        self.client.force_login(self.buyer)
        self.assertEqual(self.client.get(self.url).status_code, 405)
        self.assertEqual(Review.objects.count(), 1)

    def test_review_not_found(self):
        self.client.force_login(self.buyer)
        response = self.client.post(reverse("ulasan:delete_review", args=[uuid.uuid4()]))
        self.assertEqual(response.status_code, 404)


class StoreReviewTestBase(ReviewTestBase):
    """Sama seperti ReviewTestBase, ditambah toko milik seller."""

    def setUp(self):
        super().setUp()
        self.store = Store.objects.create(
            owner=self.seller,
            name="Toko Seller",
            city="Depok",
            whatsapp_number="081234567890",
        )

    def create_store_review(self, user, rating=4, komentar="Seller ramah"):
        return Review.objects.create(seller=self.seller, user=user, rating=rating, komentar=komentar)


class StoreReviewModelTest(StoreReviewTestBase):
    def test_str(self):
        review = self.create_store_review(self.buyer, rating=5)
        self.assertEqual(str(review), "buyer - toko seller (5)")

    def test_one_review_per_user_per_store(self):
        self.create_store_review(self.buyer)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self.create_store_review(self.buyer)

    def test_product_and_store_review_by_same_user_allowed(self):
        self.create_review(self.buyer)
        self.create_store_review(self.buyer)
        self.assertEqual(Review.objects.filter(user=self.buyer).count(), 2)

    def test_store_review_survives_closing_store(self):
        self.create_store_review(self.buyer)
        self.store.delete()
        self.assertEqual(Review.objects.filter(seller=self.seller).count(), 1)


class ShowStoreJsonTest(StoreReviewTestBase):
    def setUp(self):
        super().setUp()
        self.url = reverse("ulasan:show_store_json", args=[self.seller.username])

    def test_only_store_reviews_listed(self):
        self.create_store_review(self.buyer, rating=5, komentar="Ulasan toko")
        self.create_review(self.other, rating=1, komentar="Ulasan produk")

        data = self.client.get(self.url).json()
        self.assertEqual(data["jumlah"], 1)
        self.assertEqual(data["reviews"][0]["komentar"], "Ulasan toko")

    def test_sort_rating(self):
        old = self.create_store_review(self.buyer, rating=5)
        Review.objects.filter(pk=old.pk).update(created_at=old.created_at - timedelta(days=1))
        self.create_store_review(self.other, rating=2)

        data = self.client.get(self.url, {"sort": "rating"}).json()
        self.assertEqual([r["username"] for r in data["reviews"]], ["buyer", "other"])

    def test_owner_gets_edit_url(self):
        review = self.create_store_review(self.buyer)
        self.client.force_login(self.buyer)
        data = self.client.get(self.url).json()
        self.assertEqual(data["reviews"][0]["edit_url"], reverse("ulasan:edit_review", args=[review.id]))

    def test_store_not_found(self):
        response = self.client.get(reverse("ulasan:show_store_json", args=[self.buyer.username]))
        self.assertEqual(response.status_code, 404)


class CreateStoreReviewTest(StoreReviewTestBase):
    def setUp(self):
        super().setUp()
        self.url = reverse("ulasan:create_store_review", args=[self.seller.username])
        self.valid_data = {"rating": 5, "komentar": "Pengiriman cepat"}

    def test_guest_forbidden(self):
        response = self.client.post(self.url, self.valid_data)
        self.assertEqual(response.status_code, 403)
        self.assertEqual(Review.objects.count(), 0)

    def test_owner_cannot_review_own_store(self):
        self.client.force_login(self.seller)
        response = self.client.post(self.url, self.valid_data)
        self.assertEqual(response.status_code, 403)
        self.assertEqual(Review.objects.count(), 0)

    def test_create_success(self):
        self.client.force_login(self.buyer)
        response = self.client.post(self.url, self.valid_data)
        self.assertEqual(response.status_code, 201)

        review = Review.objects.get()
        self.assertEqual(review.seller, self.seller)
        self.assertIsNone(review.product)
        self.assertEqual(review.user, self.buyer)

    def test_cannot_review_store_twice(self):
        self.create_store_review(self.buyer)
        self.client.force_login(self.buyer)
        response = self.client.post(self.url, self.valid_data)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["message"], "Kamu sudah mengulas toko ini.")

    def test_invalid_data(self):
        self.client.force_login(self.buyer)
        response = self.client.post(self.url, {"rating": "", "komentar": ""})
        self.assertEqual(response.status_code, 400)
        self.assertIn("rating", response.json()["errors"])

    def test_store_not_found(self):
        self.client.force_login(self.buyer)
        response = self.client.post(reverse("ulasan:create_store_review", args=[self.other.username]), self.valid_data)
        self.assertEqual(response.status_code, 404)

    def test_get_not_allowed(self):
        self.client.force_login(self.buyer)
        self.assertEqual(self.client.get(self.url).status_code, 405)

    def test_edit_and_delete_store_review(self):
        review = self.create_store_review(self.buyer, rating=3)
        self.client.force_login(self.buyer)

        response = self.client.post(reverse("ulasan:edit_review", args=[review.id]), {"rating": 4, "komentar": "Diubah"})
        self.assertEqual(response.status_code, 200)
        review.refresh_from_db()
        self.assertEqual(review.rating, 4)
        self.assertEqual(review.seller, self.seller)

        response = self.client.post(reverse("ulasan:delete_review", args=[review.id]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Review.objects.count(), 0)


class StoreDetailIntegrationTest(StoreReviewTestBase):
    """Slot ulasan toko harus muncul di halaman Profil Toko milik modul profil_toko."""

    def setUp(self):
        super().setUp()
        # Toko dibuat tanpa produk: kartu produk di halaman toko memakai
        # partials/product_card.html (template bersama) yang bukan bagian modul ulasan.
        self.product.delete()
        self.url = reverse("profil_toko:detail", args=[self.seller.username])

    def test_store_page_includes_review_slot(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "ulasan/slots/store_reviews.html")
        self.assertContains(response, "Ulasan Toko")
        self.assertContains(response, reverse("ulasan:show_store_json", args=[self.seller.username]))

    def test_buyer_sees_form(self):
        self.client.force_login(self.buyer)
        response = self.client.get(self.url)
        self.assertContains(response, 'id="review-form"')
        self.assertContains(response, reverse("ulasan:create_store_review", args=[self.seller.username]))

    def test_owner_does_not_see_form(self):
        self.client.force_login(self.seller)
        response = self.client.get(self.url)
        self.assertContains(response, "Ini tokomu sendiri")
        self.assertNotContains(response, 'id="review-form"')


# ---------------------------------------------------------------------------
# API DRF untuk aplikasi Flutter (ulasan/api.py)
# ---------------------------------------------------------------------------

class ReviewAPITestBase(StoreReviewTestBase):
    def login(self, user):
        self.client.login(username=user.username, password="pass12345!")

    def product_list_url(self):
        return reverse("ulasan:api_product_reviews", args=[self.product.pk])

    def store_list_url(self, username="seller"):
        return reverse("ulasan:api_store_reviews", args=[username])

    def create_product_url(self, product_id=None):
        return reverse("ulasan:api_create_review", args=[product_id or self.product.pk])

    def create_store_url(self, username="seller"):
        return reverse("ulasan:api_create_store_review", args=[username])


class ReviewAPIListTest(ReviewAPITestBase):
    def test_produk_tanpa_ulasan(self):
        response = self.client.get(self.product_list_url())
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["status"])
        self.assertEqual(data["jumlah"], 0)
        self.assertEqual(data["rata_rata"], 0)
        self.assertEqual(data["reviews"], [])
        self.assertEqual(data["target"], {"type": "produk", "id": self.product.pk, "name": "Kemeja Flanel"})

    def test_rata_rata_jumlah_dan_urutan(self):
        self.create_review(self.buyer, rating=5)
        self.create_review(self.other, rating=2)
        data = self.client.get(self.product_list_url()).json()
        self.assertEqual(data["jumlah"], 2)
        self.assertEqual(data["rata_rata"], 3.5)
        self.assertEqual(data["sort"], "terbaru")
        self.assertEqual(data["reviews"][0]["username"], "other")

        data = self.client.get(self.product_list_url(), {"sort": "rating"}).json()
        self.assertEqual(data["sort"], "rating")
        self.assertEqual([r["rating"] for r in data["reviews"]], [5, 2])

    def test_field_ulasan_lengkap(self):
        self.create_review(self.buyer, rating=4, komentar="Bagus")
        review = self.client.get(self.product_list_url()).json()["reviews"][0]
        for field in ("id", "username", "rating", "komentar", "created_at",
                      "created_display", "is_edited", "is_owner"):
            self.assertIn(field, review)
        self.assertFalse(review["is_edited"])

    def test_tamu_tidak_bisa_menulis(self):
        self.create_review(self.buyer)
        data = self.client.get(self.product_list_url()).json()
        self.assertFalse(data["can_review"])
        self.assertEqual(data["review_message"], "Masuk dulu untuk menulis ulasan.")
        self.assertIsNone(data["my_review_id"])
        self.assertFalse(data["reviews"][0]["is_owner"])

    def test_is_owner_dan_my_review_id_untuk_penulis(self):
        mine = self.create_review(self.buyer)
        self.create_review(self.other)
        self.login(self.buyer)
        data = self.client.get(self.product_list_url()).json()
        self.assertFalse(data["can_review"])
        self.assertEqual(data["my_review_id"], str(mine.id))
        owners = {r["username"]: r["is_owner"] for r in data["reviews"]}
        self.assertEqual(owners, {"buyer": True, "other": False})

    def test_pembeli_belum_mengulas_boleh_menulis(self):
        self.login(self.buyer)
        data = self.client.get(self.product_list_url()).json()
        self.assertTrue(data["can_review"])
        self.assertEqual(data["review_message"], "")

    def test_seller_tidak_bisa_menulis_di_produk_sendiri(self):
        self.login(self.seller)
        data = self.client.get(self.product_list_url()).json()
        self.assertFalse(data["can_review"])
        self.assertTrue(data["is_target_owner"])

    def test_ulasan_toko_terpisah_dari_ulasan_produk(self):
        self.create_review(self.buyer, rating=1)
        self.create_store_review(self.buyer, rating=5)
        self.create_store_review(self.other, rating=4)
        data = self.client.get(self.store_list_url()).json()
        self.assertEqual(data["jumlah"], 2)
        self.assertEqual(data["rata_rata"], 4.5)
        self.assertEqual(data["target"]["type"], "toko")
        self.assertEqual(data["target"]["name"], "Toko Seller")

    def test_target_tidak_ditemukan(self):
        response = self.client.get(reverse("ulasan:api_product_reviews", args=[99999]))
        self.assertEqual(response.status_code, 404)
        self.assertFalse(response.json()["status"])
        response = self.client.get(self.store_list_url("buyer"))
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["message"], "Toko tidak ditemukan.")


class ReviewAPICreateTest(ReviewAPITestBase):
    def test_wajib_login(self):
        response = self.client.post(self.create_product_url(), {"rating": "5", "komentar": "Mantap"})
        self.assertEqual(response.status_code, 401)
        self.assertFalse(response.json()["status"])
        response = self.client.post(self.create_store_url(), {"rating": "5", "komentar": "Mantap"})
        self.assertEqual(response.status_code, 401)
        self.assertFalse(Review.objects.exists())

    def test_tambah_ulasan_produk(self):
        self.login(self.buyer)
        response = self.client.post(self.create_product_url(), {"rating": "5", "komentar": "<b>Mantap</b> banget"})
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertTrue(data["status"])
        self.assertEqual(data["review"]["rating"], 5)
        self.assertTrue(data["review"]["is_owner"])
        review = Review.objects.get()
        self.assertEqual(review.komentar, "Mantap banget")
        self.assertEqual(review.product, self.product)
        self.assertIsNone(review.seller)
        self.assertEqual(review.user, self.buyer)

    def test_tambah_ulasan_toko(self):
        self.login(self.buyer)
        response = self.client.post(self.create_store_url(), {"rating": "4", "komentar": "Ramah"})
        self.assertEqual(response.status_code, 201)
        review = Review.objects.get()
        self.assertEqual(review.seller, self.seller)
        self.assertIsNone(review.product)

    def test_rating_di_luar_1_sampai_5_ditolak(self):
        self.login(self.buyer)
        for rating in ("0", "6", "abc", ""):
            response = self.client.post(self.create_product_url(), {"rating": rating, "komentar": "Oke"})
            self.assertEqual(response.status_code, 400, rating)
            self.assertIn("rating", response.json()["errors"])
        self.assertFalse(Review.objects.exists())

    def test_komentar_kosong_ditolak(self):
        self.login(self.buyer)
        response = self.client.post(self.create_product_url(), {"rating": "9", "komentar": "   "})
        self.assertEqual(response.status_code, 400)
        errors = response.json()["errors"]
        self.assertIn("rating", errors)
        self.assertIn("komentar", errors)
        # Format error sama dengan modul akun: [{"message": ..., "code": ...}]
        self.assertIn("message", errors["komentar"][0])

    def test_satu_ulasan_per_user_per_produk(self):
        self.login(self.buyer)
        self.client.post(self.create_product_url(), {"rating": "5", "komentar": "Pertama"})
        response = self.client.post(self.create_product_url(), {"rating": "4", "komentar": "Kedua"})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["message"], "Kamu sudah mengulas produk ini.")
        self.assertEqual(Review.objects.count(), 1)

    def test_satu_ulasan_per_user_per_toko(self):
        self.login(self.buyer)
        self.client.post(self.create_store_url(), {"rating": "5", "komentar": "Pertama"})
        response = self.client.post(self.create_store_url(), {"rating": "4", "komentar": "Kedua"})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Review.objects.count(), 1)

    def test_seller_tidak_bisa_mengulas_produk_dan_toko_sendiri(self):
        self.login(self.seller)
        response = self.client.post(self.create_product_url(), {"rating": "5", "komentar": "Bagus"})
        self.assertEqual(response.status_code, 403)
        response = self.client.post(self.create_store_url(), {"rating": "5", "komentar": "Bagus"})
        self.assertEqual(response.status_code, 403)
        self.assertFalse(Review.objects.exists())

    def test_target_tidak_ditemukan(self):
        self.login(self.buyer)
        response = self.client.post(self.create_product_url(99999), {"rating": "5", "komentar": "Oke"})
        self.assertEqual(response.status_code, 404)
        response = self.client.post(self.create_store_url("other"), {"rating": "5", "komentar": "Oke"})
        self.assertEqual(response.status_code, 404)

    def test_get_tidak_diizinkan_untuk_tambah(self):
        self.login(self.buyer)
        response = self.client.get(self.create_product_url())
        self.assertEqual(response.status_code, 405)


class ReviewAPIEditDeleteTest(ReviewAPITestBase):
    def setUp(self):
        super().setUp()
        self.review = self.create_review(self.buyer, rating=3, komentar="Lumayan")
        self.edit_url = reverse("ulasan:api_edit_review", args=[self.review.id])
        self.delete_url = reverse("ulasan:api_delete_review", args=[self.review.id])

    def test_pemilik_bisa_mengedit(self):
        self.login(self.buyer)
        response = self.client.post(self.edit_url, {"rating": "5", "komentar": "Ternyata bagus"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["review"]["rating"], 5)
        self.review.refresh_from_db()
        self.assertEqual(self.review.rating, 5)
        self.assertEqual(self.review.komentar, "Ternyata bagus")

    def test_edit_tidak_valid(self):
        self.login(self.buyer)
        response = self.client.post(self.edit_url, {"rating": "7", "komentar": "Oke"})
        self.assertEqual(response.status_code, 400)
        self.review.refresh_from_db()
        self.assertEqual(self.review.rating, 3)

    def test_bukan_pemilik_tidak_bisa_mengedit_atau_menghapus(self):
        self.login(self.other)
        response = self.client.post(self.edit_url, {"rating": "1", "komentar": "Jelek"})
        self.assertEqual(response.status_code, 403)
        response = self.client.post(self.delete_url)
        self.assertEqual(response.status_code, 403)
        self.review.refresh_from_db()
        self.assertEqual(self.review.rating, 3)

    def test_wajib_login(self):
        self.assertEqual(self.client.post(self.edit_url, {"rating": "5", "komentar": "x"}).status_code, 401)
        self.assertEqual(self.client.post(self.delete_url).status_code, 401)
        self.assertTrue(Review.objects.filter(pk=self.review.pk).exists())

    def test_pemilik_bisa_menghapus(self):
        self.login(self.buyer)
        response = self.client.post(self.delete_url)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["status"])
        self.assertFalse(Review.objects.filter(pk=self.review.pk).exists())

    def test_ulasan_tidak_ditemukan(self):
        self.login(self.buyer)
        response = self.client.post(reverse("ulasan:api_delete_review", args=[uuid.uuid4()]))
        self.assertEqual(response.status_code, 404)

    def test_ulasan_dari_api_muncul_di_endpoint_web_lama(self):
        self.login(self.other)
        self.client.post(self.create_product_url(), {"rating": "4", "komentar": "Dari aplikasi"})
        data = self.client.get(reverse("ulasan:show_json", args=[self.product.pk])).json()
        self.assertEqual(data["jumlah"], 2)
        self.assertIn("Dari aplikasi", [r["komentar"] for r in data["reviews"]])
