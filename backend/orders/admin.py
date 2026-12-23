from django.contrib import admin

from .models import Category, DeliveryArea, Flavor, Order, OrderItem, Product, StoreSetting


class ProductInline(admin.TabularInline):
    model = Product
    extra = 0


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "is_featured", "sort_order")
    inlines = [ProductInline]


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "category", "price", "is_active", "sort_order")
    list_filter = ("category", "is_active")
    search_fields = ("name", "description")


@admin.register(Flavor)
class FlavorAdmin(admin.ModelAdmin):
    list_display = ("name", "type", "price", "sort_order")
    list_filter = ("type",)


@admin.register(DeliveryArea)
class DeliveryAreaAdmin(admin.ModelAdmin):
    list_display = ("label", "fee", "is_active", "sort_order")
    list_filter = ("is_active",)


@admin.register(StoreSetting)
class StoreSettingAdmin(admin.ModelAdmin):
    list_display = ("whatsapp_number", "pix_receiver", "pix_city", "updated_at")


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ("product_name", "quantity", "unit_price", "total", "flavors", "combo_pizzas", "observation")


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("code", "customer_name", "order_type", "payment_method", "total", "status", "created_at")
    list_filter = ("status", "order_type", "payment_method")
    search_fields = ("code", "customer_name", "address")
    readonly_fields = ("code", "subtotal", "delivery_fee", "card_fee", "total", "change", "created_at", "updated_at")
    inlines = [OrderItemInline]

# Register your models here.
