from decimal import Decimal

from django.db import transaction
from rest_framework import serializers

from .models import Category, DeliveryArea, Flavor, Order, OrderItem, Product, StoreSetting

CENTS = Decimal("0.01")
MAX_ITEM_QUANTITY = 50
CREDIT_CARD_FEE_RATE_PERCENT = Decimal("4.98")
DEBIT_CARD_FEE_RATE_PERCENT = Decimal("1.99")


def money(value):
    return Decimal(value).quantize(CENTS)


def card_fee_rate_percent(payment_method):
    if payment_method == Order.CREDIT:
        return CREDIT_CARD_FEE_RATE_PERCENT
    if payment_method == Order.DEBIT:
        return DEBIT_CARD_FEE_RATE_PERCENT
    return Decimal("0.00")


class DeliveryAreaSerializer(serializers.ModelSerializer):
    taxa = serializers.DecimalField(source="fee", max_digits=8, decimal_places=2, read_only=True)

    class Meta:
        model = DeliveryArea
        fields = ["id", "value", "label", "fee", "taxa", "is_active"]


class StoreSettingSerializer(serializers.ModelSerializer):
    whatsappNumber = serializers.CharField(source="whatsapp_number")
    pixKey = serializers.CharField(source="pix_key")
    pixReceiver = serializers.CharField(source="pix_receiver")
    pixCity = serializers.CharField(source="pix_city")

    class Meta:
        model = StoreSetting
        fields = ["whatsappNumber", "pixKey", "pixReceiver", "pixCity", "schedule"]


class ProductSerializer(serializers.ModelSerializer):
    productId = serializers.IntegerField(source="id", read_only=True)
    id = serializers.IntegerField(source="legacy_id")
    nome = serializers.CharField(source="name")
    preco = serializers.DecimalField(source="price", max_digits=8, decimal_places=2)
    descricao = serializers.CharField(source="description")
    requiresFlavors = serializers.BooleanField(source="requires_flavors")
    requiresLargeFlavorMix = serializers.BooleanField(source="requires_large_flavor_mix")
    requiresComboFlavors = serializers.BooleanField(source="requires_combo_flavors")
    flavorCount = serializers.IntegerField(source="flavor_count")

    class Meta:
        model = Product
        fields = [
            "productId",
            "id",
            "nome",
            "preco",
            "descricao",
            "requiresFlavors",
            "requiresLargeFlavorMix",
            "requiresComboFlavors",
            "flavorCount",
        ]


class CategorySerializer(serializers.ModelSerializer):
    categoria = serializers.CharField(source="name")
    destaque = serializers.BooleanField(source="is_featured")
    produtos = ProductSerializer(source="products", many=True)

    class Meta:
        model = Category
        fields = ["categoria", "destaque", "produtos"]


class FlavorSerializer(serializers.ModelSerializer):
    nome = serializers.CharField(source="name")
    preco = serializers.DecimalField(source="price", max_digits=8, decimal_places=2)

    class Meta:
        model = Flavor
        fields = ["id", "nome", "type", "preco"]


class OrderItemInputSerializer(serializers.Serializer):
    product_id = serializers.IntegerField(min_value=1)
    quantity = serializers.IntegerField(min_value=1, max_value=MAX_ITEM_QUANTITY)
    flavors = serializers.ListField(
        child=serializers.CharField(max_length=80),
        required=False,
        default=list,
        max_length=10,
    )
    observation = serializers.CharField(required=False, allow_blank=True)


def validate_pricing_items(items):
    if not items:
        raise serializers.ValidationError({"items": "Informe pelo menos um item."})

    products = Product.objects.in_bulk(item["product_id"] for item in items)
    item_errors = {}
    for index, item in enumerate(items):
        product = products.get(item["product_id"])
        if product is None:
            item_errors[index] = "Produto nao encontrado. Atualize o cardapio e tente novamente."
            continue
        if not product.is_active:
            item_errors[index] = "Este produto esta indisponivel. Remova-o do pedido."
            continue

        selected_flavors = [flavor.strip() for flavor in item.get("flavors", [])]
        if len(selected_flavors) != len(set(selected_flavors)):
            item_errors[index] = "Nao repita sabores no mesmo item."
            continue

        item["_product"] = product
        item["_flavors"] = selected_flavors
        item["_combo_pizzas"] = []
        item["_unit_price"] = product.price

        flavor_type = None
        expected_count = None
        if product.requires_large_flavor_mix:
            flavor_type = Flavor.LARGE
            expected_count = 2
        elif product.requires_combo_flavors:
            flavor_type = Flavor.COMBO
            expected_count = product.flavor_count
        elif product.requires_flavors:
            flavor_type = Flavor.FAMILY
            expected_count = product.flavor_count or 3
            if not 1 <= len(selected_flavors) <= expected_count:
                item_errors[index] = f"Escolha de 1 a {expected_count} sabores para este produto."
                continue
        elif selected_flavors:
            item_errors[index] = "Este produto nao aceita selecao de sabores."
            continue

        if flavor_type:
            if expected_count is None or (
                flavor_type != Flavor.FAMILY and len(selected_flavors) != expected_count
            ):
                item_errors[index] = f"Selecione exatamente {expected_count} sabores para este produto."
                continue

            flavors = {
                flavor.name: flavor
                for flavor in Flavor.objects.filter(type=flavor_type, name__in=selected_flavors)
            }
            if len(flavors) != len(selected_flavors):
                item_errors[index] = "Um ou mais sabores nao estao disponiveis. Atualize o cardapio."
                continue

            if flavor_type == Flavor.LARGE:
                prices = [flavors[name].price for name in selected_flavors]
                if any(price is None for price in prices):
                    item_errors[index] = "O preco de um dos sabores nao esta configurado."
                    continue
                item["_unit_price"] = max(prices)
            elif flavor_type == Flavor.COMBO:
                item["_combo_pizzas"] = [
                    {"label": f"Pizza {position}", "sabor": name}
                    for position, name in enumerate(selected_flavors, start=1)
                ]

    if item_errors:
        raise serializers.ValidationError({"items": item_errors})


def validate_delivery_area(attrs, require_delivery_area):
    area_value = attrs.get("delivery_area_value", "").strip()
    if require_delivery_area and attrs["order_type"] == Order.DELIVERY and not area_value:
        raise serializers.ValidationError({"delivery_area_value": "Escolha uma area de entrega."})

    area = None
    if area_value:
        area = DeliveryArea.objects.filter(value=area_value, is_active=True).first()
        if area is None:
            raise serializers.ValidationError({"delivery_area_value": "Area de entrega invalida ou indisponivel."})
    attrs["_delivery_area"] = area


def calculate_order_amounts(items_data, payment_method, amount_paid, delivery_area):
    priced_items = []
    for item in items_data:
        unit_price = money(item["_unit_price"])
        line_total = money(unit_price * item["quantity"])
        priced_items.append({**item, "unit_price": unit_price, "total": line_total})

    subtotal = money(sum((item["total"] for item in priced_items), Decimal("0.00")))
    delivery_fee = money(delivery_area.fee) if delivery_area else Decimal("0.00")
    total_before_card = money(subtotal + delivery_fee)
    rate_percent = card_fee_rate_percent(payment_method)
    card_fee = money(total_before_card * rate_percent / Decimal("100"))

    total = money(total_before_card + card_fee)
    amount_paid = amount_paid or Decimal("0.00")
    change = money(amount_paid - total) if payment_method == Order.CASH else Decimal("0.00")
    if payment_method == Order.CASH and amount_paid < total:
        raise serializers.ValidationError({"amount_paid": "Informe um valor suficiente para calcular o troco."})

    return {
        "items": priced_items,
        "subtotal": subtotal,
        "delivery_fee": delivery_fee,
        "card_fee": card_fee,
        "card_fee_rate_percent": rate_percent,
        "total": total,
        "amount_paid": money(amount_paid),
        "change": change,
    }


class OrderQuoteInputSerializer(serializers.Serializer):
    customer_name = serializers.CharField(required=False, allow_blank=True, max_length=120)
    order_type = serializers.ChoiceField(choices=Order.ORDER_TYPES, default=Order.PICKUP)
    address = serializers.CharField(required=False, allow_blank=True, max_length=180)
    reference = serializers.CharField(required=False, allow_blank=True, max_length=180)
    delivery_area_value = serializers.SlugField(required=False, allow_blank=True)
    payment_method = serializers.ChoiceField(choices=Order.PAYMENT_METHODS)
    amount_paid = serializers.DecimalField(
        max_digits=8,
        decimal_places=2,
        min_value=Decimal("0.00"),
        required=False,
        default=Decimal("0.00"),
    )
    notes = serializers.CharField(required=False, allow_blank=True)
    items = OrderItemInputSerializer(many=True, write_only=True)

    def validate(self, attrs):
        validate_pricing_items(attrs.get("items", []))
        validate_delivery_area(attrs, require_delivery_area=True)
        if attrs["order_type"] == Order.DELIVERY:
            if not attrs.get("address", "").strip():
                raise serializers.ValidationError({"address": "Informe o endereco completo."})
            if not attrs.get("reference", "").strip():
                raise serializers.ValidationError({"reference": "Informe um ponto de referencia."})
        return attrs


class OrderItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderItem
        fields = [
            "id",
            "product_name",
            "quantity",
            "unit_price",
            "total",
            "flavors",
            "combo_pizzas",
            "observation",
        ]


class OrderSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, read_only=True)
    card_fee_rate_percent = serializers.SerializerMethodField()

    def get_card_fee_rate_percent(self, order):
        return str(card_fee_rate_percent(order.payment_method))

    class Meta:
        model = Order
        fields = [
            "id",
            "code",
            "customer_name",
            "order_type",
            "address",
            "reference",
            "delivery_area",
            "payment_method",
            "amount_paid",
            "notes",
            "subtotal",
            "delivery_fee",
            "card_fee",
            "card_fee_rate_percent",
            "total",
            "change",
            "status",
            "items",
            "created_at",
        ]


class OrderCreateSerializer(serializers.ModelSerializer):
    items = OrderItemInputSerializer(many=True, write_only=True)
    amount_paid = serializers.DecimalField(
        max_digits=8, decimal_places=2, min_value=Decimal("0.00"), required=False, default=Decimal("0.00")
    )
    delivery_area_value = serializers.SlugField(write_only=True, required=False, allow_blank=True)
    order = OrderSerializer(read_only=True)

    class Meta:
        model = Order
        fields = [
            "customer_name",
            "order_type",
            "address",
            "reference",
            "delivery_area_value",
            "payment_method",
            "amount_paid",
            "notes",
            "items",
            "order",
        ]

    def validate(self, attrs):
        validate_pricing_items(attrs.get("items", []))
        validate_delivery_area(attrs, require_delivery_area=True)
        if attrs["order_type"] == Order.DELIVERY:
            if not attrs.get("address", "").strip():
                raise serializers.ValidationError({"address": "Informe o endereco completo."})
            if not attrs.get("reference", "").strip():
                raise serializers.ValidationError({"reference": "Informe um ponto de referencia."})
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        items_data = validated_data.pop("items")
        idempotency_key = validated_data.pop("idempotency_key")
        delivery_area = validated_data.pop("_delivery_area", None)
        validated_data.pop("delivery_area_value", None)

        amounts = calculate_order_amounts(
            items_data,
            validated_data["payment_method"],
            validated_data.get("amount_paid", Decimal("0.00")),
            delivery_area,
        )
        validated_data["amount_paid"] = amounts["amount_paid"]

        order = Order.objects.create(
            **validated_data,
            idempotency_key=idempotency_key,
            delivery_area=delivery_area,
            subtotal=amounts["subtotal"],
            delivery_fee=amounts["delivery_fee"],
            card_fee=amounts["card_fee"],
            total=amounts["total"],
            change=amounts["change"],
        )

        for item in amounts["items"]:
            product = item["_product"]
            OrderItem.objects.create(
                order=order,
                product=product,
                product_name=product.name,
                quantity=item["quantity"],
                unit_price=item["unit_price"],
                total=item["total"],
                flavors=", ".join(item["_flavors"]),
                combo_pizzas=item["_combo_pizzas"],
                observation=item.get("observation", ""),
            )

        return order
