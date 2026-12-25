from django.utils import timezone
from rest_framework import serializers

from apps.core.media import absolute_media_url

from .colour import palette
from .models import OccasionTheme


class ShadesSerializer(serializers.Serializer):
    accent = serializers.CharField()
    accent_hover = serializers.CharField()
    fill = serializers.CharField()
    fill_hover = serializers.CharField()
    soft = serializers.CharField()
    tint = serializers.CharField()
    sage = serializers.CharField()


class PaletteSerializer(serializers.Serializer):
    light = ShadesSerializer()
    dark = ShadesSerializer()


class OccasionButtonSerializer(serializers.Serializer):
    label = serializers.CharField()
    url = serializers.CharField()


class OccasionSerializer(serializers.Serializer):
    """An occasion theme as the website needs it. `starts_at`/`ends_at` are exact instants
    (null: open), compared with the clock in the visitor's browser."""

    key = serializers.CharField(help_text="Identifies this theme's run; a visitor who hid it sees the next one.")
    starts_at = serializers.DateTimeField(allow_null=True)
    ends_at = serializers.DateTimeField(allow_null=True)
    decoration = serializers.CharField()
    effect = serializers.CharField()
    show_strip = serializers.BooleanField()
    show_characters = serializers.BooleanField()
    show_card = serializers.BooleanField()
    palette = PaletteSerializer()
    tint_site = serializers.BooleanField()
    greeting = serializers.CharField(allow_blank=True)
    message = serializers.CharField(allow_blank=True)
    button = OccasionButtonSerializer(allow_null=True)
    strip_image = serializers.URLField(allow_null=True)
    card_image = serializers.URLField(allow_null=True)


def occasion_payload(theme: OccasionTheme, request=None) -> dict:
    today = timezone.localdate()
    first, _last = theme.days(today)
    starts_at, ends_at = theme.window(today)
    return OccasionSerializer(
        {
            "key": f"{theme.pk}:{first.isoformat() if first else 'open'}",
            "starts_at": starts_at,
            "ends_at": ends_at,
            "decoration": theme.decoration,
            "effect": theme.effect,
            "show_strip": theme.show_strip,
            "show_characters": theme.show_characters,
            "show_card": theme.show_card,
            "palette": palette(theme.colour),
            "tint_site": theme.tint_site,
            "greeting": theme.greeting or "",
            "message": theme.message or "",
            "button": {"label": theme.button_label, "url": theme.button_url} if theme.button_url else None,
            "strip_image": absolute_media_url(theme.strip_image, request),
            "card_image": absolute_media_url(theme.card_image, request),
        }
    ).data
