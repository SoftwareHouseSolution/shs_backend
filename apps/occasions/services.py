from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import override

from .models import OccasionTheme, _in_year

COPIED = [
    "repeats_yearly", "decoration", "show_strip", "show_characters", "effect", "tint_site", "colour", "show_card", "button_url",
    "strip_image", "card_image",
    *(f"{field}_{language}" for field in ("greeting", "message", "button_label") for language in ("en", "ar")),
]


def switch(theme: OccasionTheme, on: bool) -> bool:
    """Activate or deactivate; False when it already was."""
    if theme.is_active == on:
        return False
    theme.is_active = on
    theme.save(update_fields=["is_active", "updated_at"])  # a real save: it refreshes the content cache
    return True


def duplicate(theme: OccasionTheme) -> OccasionTheme:
    """A switched-off copy. Days already gone by move to the next year they are ahead."""
    first, last = theme.starts_on, theme.ends_on
    today = timezone.localdate()
    while last and last < today:
        first, last = first and _in_year(first, first.year + 1), _in_year(last, last.year + 1)
    names = {}
    for language in ("en", "ar"):
        if name := getattr(theme, f"name_{language}"):
            with override(language):
                names[f"name_{language}"] = _("%(name)s (copy)") % {"name": name[:70]}
    with transaction.atomic():
        return OccasionTheme.objects.create(
            **names, starts_on=first, ends_on=last, is_active=False,
            **{field: getattr(theme, field) for field in COPIED},
        )
