from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class OccasionsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.occasions"
    verbose_name = _("Occasion themes")

    def ready(self):
        from apps.core.cache import watch_models

        from .models import OccasionTheme

        watch_models(OccasionTheme)
