"""
Clerk JWT Authentication for Django REST Framework.

Flow:
  1. Extract Bearer token from Authorization header
  2. Verify RS256 signature using Clerk's PEM public key
  3. Create/update local ClerkUser record
  4. Attach user to request
"""

import jwt
import requests
from django.conf import settings
from django.core.cache import cache
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed

from .models import ClerkUser

CLERK_JWKS_CACHE_KEY = "clerk_jwks_public_key"
CLERK_API_URL = "https://api.clerk.com/v1"


class ClerkJWTAuthentication(BaseAuthentication):
    """DRF authentication class — plugs into REST_FRAMEWORK settings."""

    def authenticate(self, request):
        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            return None  # Let other authenticators try

        token = auth_header.split("Bearer ", 1)[1].strip()
        if not token:
            return None

        payload = self._verify_token(token)
        user = self._get_or_create_user(payload)
        return (user, token)

    def _verify_token(self, token: str) -> dict:
        """Verify the JWT using Clerk's PEM public key."""
        pem_key = settings.CLERK_PEM_PUBLIC_KEY

        try:
            payload = jwt.decode(
                token,
                pem_key,
                algorithms=["RS256"],
                options={
                    "verify_exp": True,
                    "verify_nbf": True,
                },
            )
            return payload
        except jwt.ExpiredSignatureError:
            raise AuthenticationFailed("Token has expired.")
        except jwt.DecodeError:
            raise AuthenticationFailed("Token decode error.")
        except jwt.InvalidTokenError as exc:
            raise AuthenticationFailed(f"Invalid token: {exc}")

    def _get_or_create_user(self, payload: dict) -> "ClerkUser":
        """Sync Clerk user data into local DB."""
        clerk_user_id = payload.get("sub")
        if not clerk_user_id:
            raise AuthenticationFailed("Token missing 'sub' claim.")

        user, created = ClerkUser.objects.get_or_create(
            clerk_user_id=clerk_user_id,
            defaults={
                "email": payload.get("email", ""),
                "first_name": payload.get("given_name", ""),
                "last_name": payload.get("family_name", ""),
            },
        )

        # Optionally sync from Clerk API on first creation
        if created:
            self._sync_user_from_clerk_api(user)

        return user

    def _sync_user_from_clerk_api(self, user: "ClerkUser"):
        """Fetch full user profile from Clerk Backend API."""
        try:
            response = requests.get(
                f"{CLERK_API_URL}/users/{user.clerk_user_id}",
                headers={"Authorization": f"Bearer {settings.CLERK_SECRET_KEY}"},
                timeout=5,
            )
            if response.status_code == 200:
                data = response.json()
                emails = data.get("email_addresses", [])
                primary_email = next(
                    (e["email_address"] for e in emails
                     if e["id"] == data.get("primary_email_address_id")),
                    user.email,
                )
                user.email = primary_email
                user.first_name = data.get("first_name", "")
                user.last_name = data.get("last_name", "")
                user.image_url = data.get("image_url", "")
                user.save()
        except requests.RequestException:
            pass  # Non-fatal; local record already exists


class ClerkJWTMiddleware:
    """
    Django MIDDLEWARE version (not DRF).
    Attaches request.clerk_user for template views.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.clerk_user = None
        auth_header = request.headers.get("Authorization", "")

        if auth_header.startswith("Bearer "):
            token = auth_header.split("Bearer ", 1)[1].strip()
            try:
                auth = ClerkJWTAuthentication()
                user, _ = auth.authenticate_credentials_from_token(token)
                request.clerk_user = user
            except (AuthenticationFailed, Exception):
                pass

        return self.get_response(request)
