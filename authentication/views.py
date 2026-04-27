import json
import hmac
import hashlib
import time

from django.conf import settings
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator

from rest_framework import status
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import ClerkUser
from .serializers import ClerkUserSerializer


class MeView(APIView):
    """
    GET /api/auth/me/
    Returns the authenticated Clerk user's profile.
    Requires: Authorization: Bearer <clerk_jwt>
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        serializer = ClerkUserSerializer(request.user)
        return Response(serializer.data)


class HealthCheckView(APIView):
    """
    GET /api/health/
    Public endpoint to verify the API is running.
    """
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({
            "status": "ok",
            "message": "Django + Clerk + Neon is running 🚀",
        })


@method_decorator(csrf_exempt, name="dispatch")
class ClerkWebhookView(APIView):
    """
    POST /api/auth/webhook/
    Handles Clerk webhook events (user.created, user.updated, user.deleted).
    Verify the Svix signature from Clerk Dashboard → Webhooks.
    """
    permission_classes = [AllowAny]

    def post(self, request):
        # Verify Svix signature
        svix_id = request.headers.get("svix-id")
        svix_timestamp = request.headers.get("svix-timestamp")
        svix_signature = request.headers.get("svix-signature")

        if not all([svix_id, svix_timestamp, svix_signature]):
            return Response(
                {"error": "Missing Svix headers"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        webhook_secret = getattr(settings, "CLERK_WEBHOOK_SECRET", "")
        if webhook_secret:
            body = request.body.decode("utf-8")
            signed_content = f"{svix_id}.{svix_timestamp}.{body}"
            import base64
            secret_bytes = base64.b64decode(webhook_secret.split("_")[1])
            signature = base64.b64encode(
                hmac.new(secret_bytes, signed_content.encode(), hashlib.sha256).digest()
            ).decode()

            expected = f"v1,{signature}"
            received = svix_signature.split(" ")[0]
            if not hmac.compare_digest(expected, received):
                return Response(
                    {"error": "Invalid signature"},
                    status=status.HTTP_401_UNAUTHORIZED,
                )

        try:
            payload = json.loads(request.body)
        except json.JSONDecodeError:
            return Response(
                {"error": "Invalid JSON"}, status=status.HTTP_400_BAD_REQUEST
            )

        event_type = payload.get("type")
        data = payload.get("data", {})

        if event_type == "user.created":
            self._handle_user_created(data)
        elif event_type == "user.updated":
            self._handle_user_updated(data)
        elif event_type == "user.deleted":
            self._handle_user_deleted(data)

        return Response({"status": "ok"})

    def _handle_user_created(self, data: dict):
        clerk_user_id = data.get("id")
        emails = data.get("email_addresses", [])
        primary_email = next(
            (e["email_address"] for e in emails
             if e["id"] == data.get("primary_email_address_id")),
            "",
        )
        ClerkUser.objects.get_or_create(
            clerk_user_id=clerk_user_id,
            defaults={
                "email": primary_email,
                "first_name": data.get("first_name", ""),
                "last_name": data.get("last_name", ""),
                "image_url": data.get("image_url", ""),
            },
        )

    def _handle_user_updated(self, data: dict):
        clerk_user_id = data.get("id")
        try:
            user = ClerkUser.objects.get(clerk_user_id=clerk_user_id)
            emails = data.get("email_addresses", [])
            primary_email = next(
                (e["email_address"] for e in emails
                 if e["id"] == data.get("primary_email_address_id")),
                user.email,
            )
            user.email = primary_email
            user.first_name = data.get("first_name", user.first_name)
            user.last_name = data.get("last_name", user.last_name)
            user.image_url = data.get("image_url", user.image_url)
            user.save()
        except ClerkUser.DoesNotExist:
            self._handle_user_created(data)

    def _handle_user_deleted(self, data: dict):
        clerk_user_id = data.get("id")
        ClerkUser.objects.filter(clerk_user_id=clerk_user_id).update(is_active=False)
