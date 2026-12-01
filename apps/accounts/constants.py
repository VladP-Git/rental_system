from django.db import models
from django.utils.translation import gettext_lazy as _


class UserRole(models.TextChoices):
    TENANT = "Tenant", _("Tenant")
    LANDLORD = "Landlord", _("Landlord")
