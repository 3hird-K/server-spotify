from django.contrib import admin
from django.urls import path, include
from authentication.views import HealthCheckView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", HealthCheckView.as_view(), name="health"),
    path("api/auth/", include("authentication.urls")),
]
