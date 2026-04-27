from rest_framework import serializers
from .models import ClerkUser


class ClerkUserSerializer(serializers.ModelSerializer):
    full_name = serializers.ReadOnlyField()

    class Meta:
        model = ClerkUser
        fields = [
            "id",
            "clerk_user_id",
            "email",
            "first_name",
            "last_name",
            "full_name",
            "image_url",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "clerk_user_id", "created_at", "updated_at"]
