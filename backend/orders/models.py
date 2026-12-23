from decimal import Decimal

from django.db import models
from django.utils import timezone


class StoreSetting(models.Model):
    whatsapp_number = models.CharField(max_length=20)
    pix_key = models.CharField(max_length=120)
    pix_receiver = models.CharField(max_length=80)
    pix_city = models.CharField(max_length=40)
    schedule = models.JSONField(default=dict)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return "Configuração da loja"


class DeliveryArea(models.Model):
    value = models.SlugField(unique=True)
    label = models.CharField(max_length=120)
    fee = models.DecimalField(max_digits=8, decimal_places=2)
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "label"]

    def __str__(self):
        return f"{self.label} - R$ {self.fee}"


class Category(models.Model):
    name = models.CharField(max_length=80, unique=True)
    is_featured = models.BooleanField(default=False)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "name"]
        verbose_name_plural = "categories"

    def __str__(self):
        return self.name


class Product(models.Model):
    category = models.ForeignKey(Category, related_name="products", on_delete=models.CASCADE)
    legacy_id = models.PositiveIntegerField()
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    price = models.DecimalField(max_digits=8, decimal_places=2)
    requires_flavors = models.BooleanField(default=False)
    requires_large_flavor_mix = models.BooleanField(default=False)
    requires_combo_flavors = models.BooleanField(default=False)
    flavor_count = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["category__sort_order", "sort_order", "name"]
        unique_together = ("category", "legacy_id")

    def __str__(self):
        return self.name


class Flavor(models.Model):
    FAMILY = "family"
    LARGE = "large"
    COMBO = "combo"

    FLAVOR_TYPES = (
        (FAMILY, "Pizza família"),
        (LARGE, "Pizza grande"),
        (COMBO, "Combo de pizza"),
    )

    name = models.CharField(max_length=80)
    type = models.CharField(max_length=20, choices=FLAVOR_TYPES)
    price = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["type", "sort_order", "name"]
        unique_together = ("name", "type")

    def __str__(self):
        return self.name


class Order(models.Model):
    DELIVERY = "entrega"
    PICKUP = "retirada"
    PIX = "pix"
    CASH = "dinheiro"
    CREDIT = "credito"
    DEBIT = "debito"
    PENDING = "pending"
    SENT_TO_WHATSAPP = "sent_to_whatsapp"
    CONFIRMED = "confirmed"
    CANCELED = "canceled"

    ORDER_TYPES = ((DELIVERY, "Entrega"), (PICKUP, "Retirada"))
    PAYMENT_METHODS = (
        (PIX, "Pix"),
        (CASH, "Dinheiro"),
        (CREDIT, "Cartão de crédito"),
        (DEBIT, "Cartão de débito"),
    )
    STATUSES = (
        (PENDING, "Pendente"),
        (SENT_TO_WHATSAPP, "Enviado ao WhatsApp"),
        (CONFIRMED, "Confirmado"),
        (CANCELED, "Cancelado"),
    )

    code = models.CharField(max_length=24, unique=True, editable=False)
    idempotency_key = models.UUIDField(unique=True, null=True, blank=True, editable=False)
    customer_name = models.CharField(max_length=120)
    order_type = models.CharField(max_length=20, choices=ORDER_TYPES)
    address = models.CharField(max_length=180, blank=True)
    reference = models.CharField(max_length=180, blank=True)
    delivery_area = models.ForeignKey(
        DeliveryArea,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="orders",
    )
    payment_method = models.CharField(max_length=20, choices=PAYMENT_METHODS)
    amount_paid = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("0.00"))
    notes = models.TextField(blank=True)
    subtotal = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("0.00"))
    delivery_fee = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("0.00"))
    card_fee = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("0.00"))
    total = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("0.00"))
    change = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("0.00"))
    status = models.CharField(max_length=20, choices=STATUSES, default=PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if not self.code:
            stamp = timezone.localtime().strftime("%Y%m%d%H%M%S%f")
            self.code = f"JM-{stamp}"
        super().save(*args, **kwargs)

    def __str__(self):
        return self.code


class OrderItem(models.Model):
    order = models.ForeignKey(Order, related_name="items", on_delete=models.CASCADE)
    product = models.ForeignKey(Product, null=True, blank=True, on_delete=models.SET_NULL)
    product_name = models.CharField(max_length=120)
    quantity = models.PositiveIntegerField()
    unit_price = models.DecimalField(max_digits=8, decimal_places=2)
    total = models.DecimalField(max_digits=8, decimal_places=2)
    flavors = models.CharField(max_length=240, blank=True)
    combo_pizzas = models.JSONField(default=list, blank=True)
    observation = models.TextField(blank=True)

    def __str__(self):
        return f"{self.quantity}x {self.product_name}"

# Create your models here.
