from django.urls import path

from . import views

urlpatterns = [
    path("health/", views.health_check, name="health-check"),
    path("menu/", views.menu, name="menu"),
    path("store/", views.store, name="store"),
    path("orders/quote/", views.OrderQuoteView.as_view(), name="order-quote"),
    path("orders/", views.OrderListCreateView.as_view(), name="orders"),
    path("orders/<str:code>/", views.OrderDetailView.as_view(), name="order-detail"),
]
