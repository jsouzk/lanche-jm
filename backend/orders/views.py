import time
from uuid import UUID

from django.db import IntegrityError, OperationalError, connection
from django.utils import timezone
from django.db.models import Prefetch
from rest_framework import generics, permissions, status
from rest_framework.decorators import api_view
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .models import Category, DeliveryArea, Flavor, Order, Product, StoreSetting
from .serializers import (
    CategorySerializer,
    DeliveryAreaSerializer,
    FlavorSerializer,
    OrderCreateSerializer,
    OrderQuoteInputSerializer,
    OrderSerializer,
    StoreSettingSerializer,
    calculate_order_amounts,
)


DAY_KEYS = ["domingo", "segunda", "terca", "quarta", "quinta", "sexta", "sabado"]


def _to_minutes(value):
    hour, minute = [int(part) for part in value.split(":")]
    return hour * 60 + minute


def get_store_status(schedule, now=None):
    now = now or timezone.localtime()
    day_key = DAY_KEYS[(now.weekday() + 1) % 7]
    today = schedule.get(day_key)

    if not today or not today.get("open") or not today.get("close"):
        return {
            "isOpen": False,
            "label": "Fechado hoje",
            "detail": "Consulte o horário de atendimento.",
        }

    current = now.hour * 60 + now.minute
    open_time = _to_minutes(today["open"])
    close_time = _to_minutes(today["close"])
    is_open = (
        open_time <= current <= close_time
        if close_time > open_time
        else current >= open_time or current <= close_time
    )

    return {
        "isOpen": is_open,
        "label": "Aberto agora" if is_open else "Fechado agora",
        "detail": f"Atendimento hoje: {today['open']} às {today['close']}",
    }


@api_view(["GET"])
def health_check(_request):
    return Response({"status": "ok"})


@api_view(["GET"])
def menu(request):
    active_products = Product.objects.filter(is_active=True)
    categories = (
        Category.objects.prefetch_related(Prefetch("products", queryset=active_products))
        .filter(products__is_active=True)
        .distinct()
    )
    flavors = Flavor.objects.all()
    payload = {
        "cardapio": CategorySerializer(categories, many=True).data,
        "saboresPizzaFamilia": [item.name for item in flavors.filter(type=Flavor.FAMILY)],
        "saboresCombosPizza": [item.name for item in flavors.filter(type=Flavor.COMBO)],
        "saboresPizzaGrande": FlavorSerializer(flavors.filter(type=Flavor.LARGE), many=True).data,
    }
    return Response(payload)


@api_view(["GET"])
def store(request):
    setting = StoreSetting.objects.first()
    if not setting:
        return Response({"detail": "Configuração da loja não encontrada."}, status=status.HTTP_404_NOT_FOUND)

    areas = DeliveryArea.objects.filter(is_active=True)
    payload = StoreSettingSerializer(setting).data
    payload["status"] = get_store_status(setting.schedule)
    payload["locaisEntrega"] = DeliveryAreaSerializer(areas, many=True).data
    return Response(payload)


class OrderListCreateView(generics.ListCreateAPIView):
    queryset = Order.objects.prefetch_related("items").all()
    throttle_scope = "order_create"

    def get_permissions(self):
        if self.request.method == "POST":
            return [permissions.AllowAny()]
        return [permissions.IsAdminUser()]

    def get_serializer_class(self):
        return OrderCreateSerializer if self.request.method == "POST" else OrderSerializer

    def get_throttles(self):
        if self.request.method == "POST":
            return [OrderCreateThrottle()]
        return []

    def create(self, request, *args, **kwargs):
        for attempt in range(5):
            try:
                return self._create_idempotent(request, *args, **kwargs)
            except OperationalError as exc:
                if connection.vendor != "sqlite" or "locked" not in str(exc).lower() or attempt == 4:
                    raise
                time.sleep(0.02 * (attempt + 1))

    def _create_idempotent(self, request, *args, **kwargs):
        raw_key = request.headers.get("Idempotency-Key", "").strip()
        try:
            idempotency_key = UUID(raw_key)
        except (ValueError, AttributeError):
            raise ValidationError({"idempotency_key": "Envie uma chave UUID válida no cabeçalho Idempotency-Key."})

        existing_order = Order.objects.filter(idempotency_key=idempotency_key).first()
        if existing_order:
            return Response(OrderSerializer(existing_order).data, status=status.HTTP_200_OK)

        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            order = serializer.save(idempotency_key=idempotency_key)
        except IntegrityError:
            # The unique constraint resolves concurrent requests with the same key.
            order = Order.objects.filter(idempotency_key=idempotency_key).first()
            if order is None:
                raise
            return Response(OrderSerializer(order).data, status=status.HTTP_200_OK)
        return Response(OrderSerializer(order).data, status=status.HTTP_201_CREATED)


class OrderCreateThrottle(ScopedRateThrottle):
    scope = "order_create"

    def allow_request(self, request, view):
        try:
            key = UUID(request.headers.get("Idempotency-Key", ""))
        except (ValueError, AttributeError):
            key = None
        if key:
            for attempt in range(5):
                try:
                    if Order.objects.filter(idempotency_key=key).exists():
                        return True
                    break
                except OperationalError as exc:
                    sqlite_lock = connection.vendor == "sqlite" and "locked" in str(exc).lower()
                    if not sqlite_lock:
                        raise
                    if attempt < 4:
                        time.sleep(0.02 * (attempt + 1))
        return super().allow_request(request, view)


class OrderQuoteThrottle(ScopedRateThrottle):
    scope = "order_quote"


class OrderQuoteView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_classes = [OrderQuoteThrottle]
    throttle_scope = "order_quote"

    def post(self, request):
        serializer = OrderQuoteInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        area = data.get("_delivery_area")
        amounts = calculate_order_amounts(
            data["items"],
            data["payment_method"],
            data.get("amount_paid", 0),
            area,
        )

        items = [
            {
                "product_id": item["_product"].pk,
                "product_name": item["_product"].name,
                "quantity": item["quantity"],
                "unit_price": str(item["unit_price"]),
                "total": str(item["total"]),
                "flavors": ", ".join(item["_flavors"]),
                "combo_pizzas": item["_combo_pizzas"],
                "observation": item.get("observation", ""),
            }
            for item in amounts["items"]
        ]
        return Response({
            "valid": True,
            "items": items,
            "subtotal": str(amounts["subtotal"]),
            "delivery_fee": str(amounts["delivery_fee"]),
            "card_fee": str(amounts["card_fee"]),
            "card_fee_rate_percent": str(amounts["card_fee_rate_percent"]),
            "total": str(amounts["total"]),
            "amount_paid": str(amounts["amount_paid"]),
            "change": str(amounts["change"]),
            "payment_method": data["payment_method"],
            "order_type": data["order_type"],
            "delivery_area": (
                {"value": area.value, "label": area.label, "fee": str(amounts["delivery_fee"])}
                if area else None
            ),
        })


class OrderDetailView(generics.RetrieveAPIView):
    queryset = Order.objects.prefetch_related("items").all()
    serializer_class = OrderSerializer
    lookup_field = "code"
    permission_classes = [permissions.IsAdminUser]
