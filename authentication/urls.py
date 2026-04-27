from django.urls import path
from .views import MeView, HealthCheckView, ClerkWebhookView

urlpatterns = [
    path("me/", MeView.as_view(), name="clerk-me"),
    path("webhook/", ClerkWebhookView.as_view(), name="clerk-webhook"),
]
