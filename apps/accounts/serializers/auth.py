from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from apps.accounts.constants import UserRole

User = get_user_model()


class UserProfileSerializer(serializers.ModelSerializer):
    roles = serializers.SlugRelatedField(
        source="groups",
        many=True,
        read_only=True,
        slug_field="name",
    )
    current_password = serializers.CharField(
        write_only=True,
        required=False,
        style={"input_type": "password"},
    )

    class Meta:
        model = User
        fields = ("id", "email", "name", "roles", "date_joined", "current_password")
        read_only_fields = ("id", "roles", "date_joined")

    def validate_email(self, value: str) -> str:
        normalized = value.strip().lower()
        qs = User.all_objects.filter(email__iexact=normalized)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError(_("A user with this email already exists."))
        return normalized

    def validate(self, attrs: dict) -> dict:
        new_email = attrs.get("email")
        if self.instance and new_email and new_email != self.instance.email:
            current_password = attrs.get("current_password")
            if not current_password:
                raise serializers.ValidationError(
                    {"current_password": _("Current password is required to change email address.")}
                )
            if not self.instance.check_password(current_password):
                raise serializers.ValidationError(
                    {"current_password": _("Current password is incorrect.")}
                )
        attrs.pop("current_password", None)
        return attrs


class UserRegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, style={"input_type": "password"})
    roles = serializers.MultipleChoiceField(
        choices=UserRole.choices,
        default=[UserRole.TENANT],
        write_only=True,
    )

    class Meta:
        model = User
        fields = ("id", "email", "name", "password", "roles")
        read_only_fields = ("id",)

    def validate_email(self, value: str) -> str:
        normalized = value.strip().lower()
        if User.all_objects.filter(email__iexact=normalized).exists():
            raise serializers.ValidationError(_("A user with this email already exists."))
        return normalized

    def validate_roles(self, value) -> list[str]:
        if not value:
            raise serializers.ValidationError(_("At least one role must be selected."))
        return list(value)

    def validate(self, attrs: dict) -> dict:
        user_data = {k: v for k, v in attrs.items() if k not in ("password", "roles")}
        user = User(**user_data)
        try:
            validate_password(attrs["password"], user)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"password": list(exc.messages)})
        return attrs

    @transaction.atomic
    def create(self, validated_data: dict):
        roles = validated_data.pop("roles", [UserRole.TENANT])
        user = User.objects.create_user(**validated_data)
        groups = Group.objects.filter(name__in=roles)
        user.groups.set(groups)
        return user


class ChangePasswordSerializer(serializers.Serializer):
    old_password = serializers.CharField(write_only=True, style={"input_type": "password"})
    new_password = serializers.CharField(write_only=True, style={"input_type": "password"})

    def validate_old_password(self, value: str) -> str:
        user = self.context["request"].user
        if not user.check_password(value):
            raise serializers.ValidationError(_("Current password is incorrect."))
        return value

    def validate_new_password(self, value: str) -> str:
        validate_password(value, self.context["request"].user)
        return value

    def validate(self, attrs: dict) -> dict:
        if attrs.get("old_password") == attrs.get("new_password"):
            raise serializers.ValidationError(
                {"new_password": _("New password must differ from the current password.")}
            )
        return attrs

    def save(self, **kwargs):
        user = self.context["request"].user
        user.set_password(self.validated_data["new_password"])
        user.save(update_fields=["password", "updated_at"])
        return user
