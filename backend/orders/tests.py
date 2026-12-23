from decimal import Decimal
from concurrent.futures import ThreadPoolExecutor
import json
from uuid import uuid4
from unittest.mock import patch

from django.core.cache import cache
from django.contrib.auth import get_user_model
from django.db import close_old_connections
from django.test import SimpleTestCase, TransactionTestCase
from django.test import override_settings
from rest_framework.test import APIClient, APITestCase

from .models import Category, DeliveryArea, Flavor, Order, OrderItem, Product, StoreSetting
from .management.commands.seed_store import Command as SeedStoreCommand


class StoreFixtureSelectionTests(SimpleTestCase):
    def test_seed_defaults_to_staging_and_requires_explicit_production_selection(self):
        parser = SeedStoreCommand().create_parser("manage.py", "seed_store")
        self.assertEqual(parser.parse_args([]).store_fixture, "staging")
        self.assertEqual(
            parser.parse_args(["--store-fixture", "staging"]).store_fixture,
            "staging",
        )
        self.assertEqual(
            parser.parse_args(["--store-fixture", "production"]).store_fixture,
            "production",
        )
        self.assertEqual(
            SeedStoreCommand.store_fixture_path("staging").name,
            "store.staging.json",
        )
        self.assertEqual(SeedStoreCommand.store_fixture_path("production").name, "store.json")
        with self.assertRaises(ValueError):
            SeedStoreCommand.store_fixture_path("unknown")

    def test_staging_fixture_is_self_contained_and_has_no_pix_identity(self):
        staging = json.loads(
            SeedStoreCommand.store_fixture_path("staging").read_text(encoding="utf-8")
        )

        self.assertTrue(staging["storeConfig"]["whatsappNumber"])
        self.assertTrue(staging["storeConfig"]["schedule"])
        self.assertEqual(len(staging["locaisEntrega"]), 7)
        for field in ("pixKey", "pixReceiver", "pixCity"):
            self.assertEqual(staging["storeConfig"][field], "")


def idempotency_headers(key=None):
    return {"HTTP_IDEMPOTENCY_KEY": str(key or uuid4())}


class OrderEndpointPermissionTests(APITestCase):
    list_url = "/api/orders/"

    def setUp(self):
        cache.clear()
        StoreSetting.objects.create(
            whatsapp_number="5592999999999",
            pix_key="staging-test-key",
            pix_receiver="TESTE",
            pix_city="MANAUS",
            schedule={},
        )
        category = Category.objects.create(name="Categoria de teste")
        self.product = Product.objects.create(
            category=category,
            legacy_id=1,
            name="Item de teste",
            description="",
            price=Decimal("10.00"),
        )

    def valid_order_payload(self):
        return {
            "customer_name": "Cliente de teste",
            "order_type": "retirada",
            "payment_method": "pix",
            "amount_paid": "0.00",
            "notes": "",
            "items": [
                {
                    "product_id": self.product.pk,
                    "quantity": 1,
                }
            ],
        }

    def create_order_as_anonymous(self):
        response = self.client.post(self.list_url, self.valid_order_payload(), format="json", **idempotency_headers())
        self.assertEqual(response.status_code, 201, response.data)
        return response.data["code"]

    def test_anonymous_user_can_create_order(self):
        response = self.client.post(self.list_url, self.valid_order_payload(), format="json", **idempotency_headers())

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(Order.objects.count(), 1)

    def test_anonymous_user_cannot_list_orders(self):
        self.create_order_as_anonymous()

        response = self.client.get(self.list_url)

        self.assertIn(response.status_code, (401, 403))

    def test_anonymous_user_cannot_retrieve_order_by_code(self):
        code = self.create_order_as_anonymous()

        response = self.client.get(f"{self.list_url}{code}/")

        self.assertIn(response.status_code, (401, 403))

    def test_authenticated_non_staff_user_cannot_access_order_admin_endpoints(self):
        code = self.create_order_as_anonymous()
        user = get_user_model().objects.create_user(username="customer", password="test-password")
        self.client.force_authenticate(user=user)

        list_response = self.client.get(self.list_url)
        detail_response = self.client.get(f"{self.list_url}{code}/")

        self.assertEqual(list_response.status_code, 403)
        self.assertEqual(detail_response.status_code, 403)

    def test_admin_user_can_list_and_retrieve_orders(self):
        code = self.create_order_as_anonymous()
        admin = get_user_model().objects.create_user(
            username="admin",
            password="test-password",
            is_staff=True,
        )
        self.client.force_authenticate(user=admin)

        list_response = self.client.get(self.list_url)
        detail_response = self.client.get(f"{self.list_url}{code}/")

        self.assertEqual(list_response.status_code, 200)
        self.assertEqual(len(list_response.data), 1)
        self.assertEqual(detail_response.status_code, 200)
        self.assertEqual(detail_response.data["code"], code)

    def test_public_menu_and_store_endpoints_remain_available(self):
        menu_response = self.client.get("/api/menu/")
        store_response = self.client.get("/api/store/")

        self.assertEqual(menu_response.status_code, 200)
        self.assertEqual(store_response.status_code, 200)

    @override_settings(
        STORAGES={
            "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
            "staticfiles": {
                "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"
            },
        }
    )
    def test_django_admin_remains_available_to_superuser(self):
        admin = get_user_model().objects.create_user(
            username="site-admin",
            password="test-password",
            is_staff=True,
            is_superuser=True,
        )
        self.client.force_login(admin)

        response = self.client.get("/admin/")

        self.assertEqual(response.status_code, 200)


class OrderPricingTests(APITestCase):
    list_url = "/api/orders/"

    def setUp(self):
        cache.clear()
        category = Category.objects.create(name="Categoria de preço")
        self.product = Product.objects.create(
            category=category,
            legacy_id=20,
            name="Produto oficial",
            description="",
            price=Decimal("12.34"),
        )
        self.delivery_area = DeliveryArea.objects.create(
            value="bairro-teste",
            label="Bairro de teste",
            fee=Decimal("3.50"),
        )

    def payload(self, item=None, **order_fields):
        data = {
            "customer_name": "Cliente de teste",
            "order_type": "retirada",
            "payment_method": "pix",
            "amount_paid": "0.00",
            "notes": "",
            "items": [item or {"product_id": self.product.pk, "quantity": 1}],
        }
        data.update(order_fields)
        return data

    def create_order(self, item=None, **order_fields):
        return self.client.post(self.list_url, self.payload(item, **order_fields), format="json", **idempotency_headers())

    def test_tampered_client_price_is_ignored(self):
        response = self.create_order({
            "product_id": self.product.pk,
            "quantity": 1,
            "unit_price": "0.01",
        })

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["items"][0]["unit_price"], "12.34")
        self.assertEqual(response.data["total"], "12.34")

    def test_tampered_client_name_is_ignored(self):
        response = self.create_order({
            "product_id": self.product.pk,
            "quantity": 1,
            "name": "Produto adulterado",
        })

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["items"][0]["product_name"], "Produto oficial")

    def test_invalid_quantities_are_rejected(self):
        for quantity in (0, -1, 51):
            with self.subTest(quantity=quantity):
                response = self.create_order({"product_id": self.product.pk, "quantity": quantity})

                self.assertEqual(response.status_code, 400)
        self.assertEqual(Order.objects.count(), 0)

    def test_nonexistent_product_is_rejected(self):
        response = self.create_order({"product_id": 999999, "quantity": 1})

        self.assertEqual(response.status_code, 400)
        self.assertIn("Produto nao encontrado", str(response.data))
        self.assertEqual(Order.objects.count(), 0)

    def test_inactive_product_is_rejected(self):
        self.product.is_active = False
        self.product.save(update_fields=["is_active"])

        response = self.create_order()

        self.assertEqual(response.status_code, 400)
        self.assertIn("indisponivel", str(response.data))
        self.assertEqual(Order.objects.count(), 0)

    def test_subtotal_uses_official_price_and_quantity(self):
        response = self.create_order({"product_id": self.product.pk, "quantity": 2})

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["subtotal"], "24.68")
        self.assertEqual(response.data["items"][0]["total"], "24.68")

    def test_delivery_fee_comes_from_active_database_area(self):
        response = self.create_order(
            order_type="entrega",
            address="Rua de teste, 1",
            reference="Casa de teste",
            delivery_area_value=self.delivery_area.value,
        )

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["delivery_fee"], "3.50")
        self.assertEqual(response.data["total"], "15.84")

    def test_credit_total_preserves_existing_percentage_and_server_calculation(self):
        response = self.create_order(
            {"product_id": self.product.pk, "quantity": 2},
            order_type="entrega",
            address="Rua de teste, 1",
            reference="Casa de teste",
            delivery_area_value=self.delivery_area.value,
            payment_method="credito",
        )

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["subtotal"], "24.68")
        self.assertEqual(response.data["delivery_fee"], "3.50")
        self.assertEqual(response.data["card_fee"], "1.40")
        self.assertEqual(response.data["card_fee_rate_percent"], "4.98")
        self.assertEqual(response.data["total"], "29.58")

    def test_order_item_snapshot_uses_official_product_values(self):
        response = self.create_order({
            "product_id": self.product.pk,
            "quantity": 3,
            "name": "Nome falso",
            "unit_price": "999.99",
        })

        self.assertEqual(response.status_code, 201, response.data)
        item = response.data["items"][0]
        self.assertEqual(item["product_name"], "Produto oficial")
        self.assertEqual(item["unit_price"], "12.34")
        self.assertEqual(item["total"], "37.02")

    def test_large_pizza_price_uses_selected_database_flavors(self):
        category = self.product.category
        product = Product.objects.create(
            category=category,
            legacy_id=106,
            name="Pizza grande de dois sabores",
            description="",
            price=Decimal("0.00"),
            requires_large_flavor_mix=True,
        )
        Flavor.objects.create(name="Calabresa", type=Flavor.LARGE, price=Decimal("35.00"))
        Flavor.objects.create(name="Portuguesa", type=Flavor.LARGE, price=Decimal("37.00"))

        response = self.create_order({
            "product_id": product.pk,
            "quantity": 1,
            "flavors": ["Calabresa", "Portuguesa"],
            "unit_price": "1.00",
        })

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["items"][0]["unit_price"], "37.00")
        self.assertEqual(response.data["total"], "37.00")

    def test_family_pizza_accepts_one_to_three_flavors_as_documented(self):
        family_product = Product.objects.create(
            category=self.product.category,
            legacy_id=102,
            name="Pizza Família",
            price=Decimal("52.00"),
            requires_flavors=True,
            flavor_count=3,
        )
        Flavor.objects.bulk_create([
            Flavor(name="Calabresa", type=Flavor.FAMILY),
            Flavor(name="Portuguesa", type=Flavor.FAMILY),
            Flavor(name="Frango", type=Flavor.FAMILY),
            Flavor(name="Havaiana", type=Flavor.FAMILY),
        ])

        for selections in (["Calabresa"], ["Calabresa", "Portuguesa", "Frango"]):
            with self.subTest(selections=selections):
                response = self.create_order({
                    "product_id": family_product.pk,
                    "quantity": 1,
                    "flavors": selections,
                })
                self.assertEqual(response.status_code, 201, response.data)

        for selections in ([], ["Calabresa", "Portuguesa", "Frango", "Havaiana"]):
            with self.subTest(selections=selections):
                response = self.create_order({
                    "product_id": family_product.pk,
                    "quantity": 1,
                    "flavors": selections,
                })
                self.assertEqual(response.status_code, 400, response.data)


class MenuAndOrderIntegrityTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.category_one = Category.objects.create(name="Categoria um", sort_order=1)
        self.category_two = Category.objects.create(name="Categoria dois", sort_order=2)
        self.empty_category = Category.objects.create(name="Categoria vazia", sort_order=3)
        self.product_one = Product.objects.create(
            category=self.category_one,
            legacy_id=7,
            name="Produto categoria um",
            price=Decimal("10.00"),
        )
        self.product_two = Product.objects.create(
            category=self.category_two,
            legacy_id=7,
            name="Produto categoria dois",
            price=Decimal("20.00"),
        )

    def order_payload(self, items):
        return {
            "customer_name": "Cliente de teste",
            "order_type": "retirada",
            "payment_method": "pix",
            "amount_paid": "0.00",
            "notes": "",
            "items": items,
        }

    def test_duplicate_legacy_ids_across_categories_resolve_by_primary_key(self):
        self.assertEqual(self.product_one.legacy_id, self.product_two.legacy_id)

        response = self.client.post(
            "/api/orders/",
            self.order_payload([
                {"product_id": self.product_two.pk, "quantity": 1},
            ]),
            format="json",
            **idempotency_headers(),
        )

        self.assertEqual(response.status_code, 201, response.data)
        item = OrderItem.objects.get()
        self.assertEqual(item.product_id, self.product_two.pk)
        self.assertEqual(item.product_name, self.product_two.name)

    def test_menu_excludes_inactive_products_and_categories_without_active_products(self):
        self.product_two.is_active = False
        self.product_two.save(update_fields=["is_active"])

        response = self.client.get("/api/menu/")

        self.assertEqual(response.status_code, 200)
        categories = response.data["cardapio"]
        self.assertEqual([category["categoria"] for category in categories], ["Categoria um"])
        self.assertEqual(
            [product["productId"] for product in categories[0]["produtos"]],
            [self.product_one.pk],
        )

    def test_multiple_items_are_saved_against_the_selected_products(self):
        response = self.client.post(
            "/api/orders/",
            self.order_payload([
                {"product_id": self.product_one.pk, "quantity": 2},
                {"product_id": self.product_two.pk, "quantity": 1},
            ]),
            format="json",
            **idempotency_headers(),
        )

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(Order.objects.count(), 1)
        self.assertEqual(OrderItem.objects.count(), 2)
        self.assertEqual(
            set(OrderItem.objects.values_list("product_id", flat=True)),
            {self.product_one.pk, self.product_two.pk},
        )

    def test_item_creation_failure_rolls_back_the_entire_order(self):
        real_create = OrderItem.objects.create
        calls = 0

        def fail_on_second_item(**kwargs):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise RuntimeError("simulated item creation failure")
            return real_create(**kwargs)

        payload = self.order_payload([
            {"product_id": self.product_one.pk, "quantity": 1},
            {"product_id": self.product_two.pk, "quantity": 1},
        ])
        with patch("orders.serializers.OrderItem.objects.create", side_effect=fail_on_second_item):
            with self.assertRaises(RuntimeError):
                self.client.post("/api/orders/", payload, format="json", **idempotency_headers())

        self.assertEqual(Order.objects.count(), 0)
        self.assertEqual(OrderItem.objects.count(), 0)


class OrderIdempotencyAndThrottleTests(TransactionTestCase):
    reset_sequences = True
    list_url = "/api/orders/"

    def setUp(self):
        cache.clear()
        category = Category.objects.create(name="Categoria de idempotencia")
        self.product = Product.objects.create(
            category=category,
            legacy_id=91,
            name="Produto idempotente",
            price=Decimal("8.50"),
        )

    def payload(self):
        return {
            "customer_name": "Cliente idempotente",
            "order_type": "retirada",
            "payment_method": "pix",
            "amount_paid": "0.00",
            "notes": "",
            "items": [{"product_id": self.product.pk, "quantity": 1}],
        }

    def post(self, key, client=None):
        client = client or APIClient()
        return client.post(
            self.list_url,
            self.payload(),
            format="json",
            **idempotency_headers(key),
        )

    def test_same_key_returns_original_order_without_duplicate(self):
        key = uuid4()
        first = self.post(key)
        replay = self.post(key)

        self.assertEqual(first.status_code, 201, first.data)
        self.assertEqual(replay.status_code, 200, replay.data)
        self.assertEqual(replay.data["id"], first.data["id"])
        self.assertEqual(Order.objects.count(), 1)
        self.assertEqual(OrderItem.objects.count(), 1)

    def test_different_keys_create_independent_orders(self):
        first = self.post(uuid4())
        second = self.post(uuid4())

        self.assertEqual(first.status_code, 201, first.data)
        self.assertEqual(second.status_code, 201, second.data)
        self.assertNotEqual(first.data["id"], second.data["id"])
        self.assertEqual(Order.objects.count(), 2)

    def test_simultaneous_same_key_requests_create_one_order(self):
        key = uuid4()

        def submit():
            close_old_connections()
            try:
                response = self.post(key)
                return response.status_code, response.data
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(lambda _index: submit(), range(2)))

        self.assertEqual(sorted(status_code for status_code, _data in results), [200, 201])
        self.assertEqual(Order.objects.count(), 1)
        self.assertEqual(OrderItem.objects.count(), 1)

    def test_rate_limit_allows_five_and_rejects_the_sixth_post(self):
        responses = [self.post(uuid4()) for _ in range(6)]

        self.assertEqual([response.status_code for response in responses[:5]], [201] * 5)
        self.assertEqual(responses[5].status_code, 429)
        self.assertEqual(Order.objects.count(), 5)

    def test_idempotent_replay_remains_available_after_rate_limit(self):
        original_key = uuid4()
        original = self.post(original_key)
        for _index in range(4):
            self.post(uuid4())

        replay = self.post(original_key)
        blocked_new_order = self.post(uuid4())

        self.assertEqual(original.status_code, 201)
        self.assertEqual(replay.status_code, 200)
        self.assertEqual(replay.data["id"], original.data["id"])
        self.assertEqual(blocked_new_order.status_code, 429)
        self.assertEqual(Order.objects.count(), 5)

    def test_failed_creation_does_not_consume_the_idempotency_key(self):
        key = uuid4()
        real_create = OrderItem.objects.create

        with patch("orders.serializers.OrderItem.objects.create", side_effect=RuntimeError("simulated failure")):
            with self.assertRaises(RuntimeError):
                self.post(key)

        self.assertEqual(Order.objects.count(), 0)
        response = self.post(key)
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(Order.objects.count(), 1)
        self.assertEqual(OrderItem.objects.count(), 1)

    def test_missing_or_invalid_idempotency_key_is_rejected(self):
        response = APIClient().post(self.list_url, self.payload(), format="json")
        invalid_response = APIClient().post(
            self.list_url,
            self.payload(),
            format="json",
            HTTP_IDEMPOTENCY_KEY="not-a-uuid",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(invalid_response.status_code, 400)
        self.assertEqual(Order.objects.count(), 0)


class OrderQuoteTests(APITestCase):
    quote_url = "/api/orders/quote/"

    def setUp(self):
        cache.clear()
        category = Category.objects.create(name="Categoria de cotacao")
        self.product = Product.objects.create(
            category=category,
            legacy_id=101,
            name="Produto de cotacao",
            price=Decimal("12.34"),
        )
        self.large_pizza = Product.objects.create(
            category=category,
            legacy_id=102,
            name="Pizza grande de dois sabores",
            price=Decimal("0.00"),
            requires_large_flavor_mix=True,
        )
        Flavor.objects.create(name="Calabresa", type=Flavor.LARGE, price=Decimal("35.00"))
        Flavor.objects.create(name="Portuguesa", type=Flavor.LARGE, price=Decimal("37.00"))
        self.area_one = DeliveryArea.objects.create(
            value="area-um", label="Area um", fee=Decimal("3.50"), sort_order=1
        )
        self.area_two = DeliveryArea.objects.create(
            value="area-dois", label="Area dois", fee=Decimal("8.25"), sort_order=2
        )

    def payload(self, items=None, **overrides):
        data = {
            "order_type": "retirada",
            "payment_method": "pix",
            "amount_paid": "0.00",
            "items": items or [{"product_id": self.product.pk, "quantity": 1}],
        }
        data.update(overrides)
        return data

    def quote(self, items=None, **overrides):
        return self.client.post(self.quote_url, self.payload(items, **overrides), format="json")

    def test_simple_product_quote_uses_official_price_without_saving(self):
        response = self.quote()

        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data["valid"])
        self.assertEqual(response.data["items"][0]["product_id"], self.product.pk)
        self.assertEqual(response.data["items"][0]["unit_price"], "12.34")
        self.assertEqual(response.data["subtotal"], "12.34")
        self.assertEqual(response.data["total"], "12.34")
        self.assertEqual(Order.objects.count(), 0)
        self.assertEqual(OrderItem.objects.count(), 0)

    def test_multiple_product_quote_returns_line_details_and_subtotal(self):
        response = self.quote([
            {"product_id": self.product.pk, "quantity": 2, "observation": "Sem cebola"},
            {"product_id": self.large_pizza.pk, "quantity": 1, "flavors": ["Calabresa", "Portuguesa"]},
        ])

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(len(response.data["items"]), 2)
        self.assertEqual(response.data["items"][0]["total"], "24.68")
        self.assertEqual(response.data["items"][0]["observation"], "Sem cebola")
        self.assertEqual(response.data["items"][1]["unit_price"], "37.00")
        self.assertEqual(response.data["subtotal"], "61.68")
        self.assertEqual(Order.objects.count(), 0)

    def test_delivery_area_fee_comes_from_selected_active_area(self):
        for area, expected_fee in ((self.area_one, "3.50"), (self.area_two, "8.25")):
            with self.subTest(area=area.value):
                response = self.quote(
                    order_type="entrega",
                    address="Rua de teste, 1",
                    reference="Casa de teste",
                    delivery_area_value=area.value,
                )
                self.assertEqual(response.status_code, 200, response.data)
                self.assertEqual(response.data["delivery_fee"], expected_fee)
                self.assertEqual(response.data["delivery_area"]["value"], area.value)

    def test_all_payment_methods_keep_existing_rules_and_cash_change(self):
        cases = (
            ("pix", "0.00", "0.00", "0.00", "12.34", "0.00"),
            ("dinheiro", "20.00", "0.00", "0.00", "12.34", "7.66"),
            ("debito", "0.00", "1.99", "0.25", "12.59", "0.00"),
            ("credito", "0.00", "4.98", "0.61", "12.95", "0.00"),
        )
        for payment, paid, rate_percent, card_fee, total, change in cases:
            with self.subTest(payment=payment):
                response = self.quote(payment_method=payment, amount_paid=paid)
                self.assertEqual(response.status_code, 200, response.data)
                self.assertEqual(response.data["card_fee_rate_percent"], rate_percent)
                self.assertEqual(response.data["card_fee"], card_fee)
                self.assertEqual(response.data["total"], total)
                self.assertEqual(response.data["change"], change)

    def test_invalid_products_quantities_flavors_and_payment_are_rejected(self):
        self.product.is_active = False
        self.product.save(update_fields=["is_active"])
        invalid_requests = (
            self.payload(),
            self.payload([{"product_id": 999999, "quantity": 1}]),
            self.payload([{"product_id": self.large_pizza.pk, "quantity": 0, "flavors": ["Calabresa", "Portuguesa"]}]),
            self.payload([{"product_id": self.large_pizza.pk, "quantity": 1, "flavors": ["Calabresa", "Nao existe"]}]),
            self.payload(payment_method="not-a-payment"),
            self.payload(payment_method="dinheiro", amount_paid="-1.00"),
        )
        for payload in invalid_requests:
            with self.subTest(payload=payload):
                response = self.client.post(self.quote_url, payload, format="json")
                self.assertEqual(response.status_code, 400)

        self.assertEqual(Order.objects.count(), 0)
        self.assertEqual(OrderItem.objects.count(), 0)

    def test_cash_quote_rejects_insufficient_tender(self):
        response = self.quote(payment_method="dinheiro", amount_paid="10.00")

        self.assertEqual(response.status_code, 400)
        self.assertIn("amount_paid", response.data)
        self.assertEqual(Order.objects.count(), 0)

    def test_quote_matches_created_order_calculation(self):
        payload = self.payload(
            [
                {"product_id": self.product.pk, "quantity": 2},
                {"product_id": self.large_pizza.pk, "quantity": 1, "flavors": ["Calabresa", "Portuguesa"]},
            ],
            order_type="entrega",
            address="Rua de teste, 1",
            reference="Casa de teste",
            delivery_area_value=self.area_one.value,
            payment_method="credito",
        )
        quote_response = self.client.post(self.quote_url, payload, format="json")
        create_response = self.client.post(
            "/api/orders/",
            {**payload, "customer_name": "Cliente de teste"},
            format="json",
            **idempotency_headers(),
        )

        self.assertEqual(quote_response.status_code, 200, quote_response.data)
        self.assertEqual(create_response.status_code, 201, create_response.data)
        for field in (
            "subtotal",
            "delivery_fee",
            "card_fee",
            "card_fee_rate_percent",
            "total",
            "change",
        ):
            self.assertEqual(quote_response.data[field], create_response.data[field])
        self.assertEqual(
            [item["total"] for item in quote_response.data["items"]],
            [item["total"] for item in create_response.data["items"]],
        )

    def test_quote_throttle_allows_thirty_and_rejects_the_next(self):
        responses = [self.quote() for _ in range(31)]

        self.assertTrue(all(response.status_code == 200 for response in responses[:30]))
        self.assertEqual(responses[30].status_code, 429)
        self.assertEqual(Order.objects.count(), 0)
        self.assertEqual(OrderItem.objects.count(), 0)
