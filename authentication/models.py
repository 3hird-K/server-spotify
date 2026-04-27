from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models


class ClerkUserManager(BaseUserManager):
    def create_user(self, clerk_user_id, email="", **extra_fields):
        if not clerk_user_id:
            raise ValueError("The Clerk User ID must be set")
        email = self.normalize_email(email)
        user = self.model(clerk_user_id=clerk_user_id, email=email, **extra_fields)
        user.set_unusable_password()  # Clerk manages passwords
        user.save(using=self._db)
        return user

    def create_superuser(self, clerk_user_id, email="", **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        return self.create_user(clerk_user_id, email, **extra_fields)


class ClerkUser(AbstractBaseUser, PermissionsMixin):
    """
    Custom user model backed by Clerk authentication.
    Stored in Neon PostgreSQL.
    """

    clerk_user_id = models.CharField(
        max_length=255,
        unique=True,
        db_index=True,
        help_text="Clerk user ID (e.g. user_2abc123...)",
    )
    email = models.EmailField(blank=True)
    first_name = models.CharField(max_length=150, blank=True)
    last_name = models.CharField(max_length=150, blank=True)
    image_url = models.URLField(blank=True)

    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ClerkUserManager()

    USERNAME_FIELD = "clerk_user_id"
    REQUIRED_FIELDS = []

    class Meta:
        db_table = "clerk_users"
        verbose_name = "Clerk User"
        verbose_name_plural = "Clerk Users"

    def __str__(self):
        return f"{self.email or self.clerk_user_id}"

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}".strip()
