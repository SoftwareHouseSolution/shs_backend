from datetime import date, datetime, time, timedelta

from django.conf import settings
from django.core import signing
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.media import LinkField, UploadTo
from apps.core.models import TimeStampedModel
from apps.core.validators import image_validators

from .colour import validate_colour

PREVIEW_SALT = "occasions.preview"
PREVIEW_MAX_AGE = timedelta(days=1)


def _in_year(day: date, year: int) -> date:
    try:
        return day.replace(year=year)
    except ValueError:  # 29 February in an ordinary year
        return day.replace(year=year, day=28)


def _midnight(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=timezone.get_default_timezone())


class OccasionTheme(TimeStampedModel):
    """A look the website wears for an occasion — Christmas, Ramadan, Eid — and takes off
    again. It is laid over the site: nothing else in the CMS changes, so there is nothing
    to put back when it ends.

    It shows while it is switched on AND today is inside its days (either end may be open).
    Nothing starts or stops it on the day: the API sends the site each theme's exact start
    and end, and the visitor's browser compares them with the clock. Pages are prerendered,
    so a decision taken here would be frozen into them.
    """

    class Decoration(models.TextChoices):
        # The artwork for each lives in the frontend: content/occasions.ts, public/assets/occasions/.
        CHRISTMAS = "christmas", _("Christmas: Santa, his reindeer and a garland")
        RAMADAN = "ramadan", _("Ramadan: the mesaharati, lanterns and crescents")
        EID = "eid", _("Eid al-Fitr: a child with balloons, and bunting")
        ADHA = "adha", _("Eid al-Adha: the sheep, green hills and bunting")
        LIGHTS = "lights", _("String lights: New Year, an anniversary, any celebration")

    class Effect(models.TextChoices):
        NONE = "none", _("None")
        SNOW = "snow", _("Falling snow")
        STARS = "stars", _("Twinkling stars")
        CONFETTI = "confetti", _("Confetti")
        BALLOONS = "balloons", _("Rising balloons")

    class State(models.TextChoices):
        ON = "on", _("On the website now")
        COVERED = "covered", _("On, but another theme is showing")
        SCHEDULED = "scheduled", _("Scheduled")
        OVER = "over", _("Finished")
        OFF = "off", _("Off")

    name = models.CharField(_("name"), max_length=80, help_text=_("For you, in this list. Visitors do not see it."))
    is_active = models.BooleanField(
        _("activated"), default=False, db_index=True,
        help_text=_("On: the website wears this theme on its days. Off: it never shows, whatever the days."),
    )
    starts_on = models.DateField(_("first day"), null=True, blank=True, help_text=_("Empty: from the moment it is activated."))
    ends_on = models.DateField(_("last day"), null=True, blank=True, help_text=_("Empty: until you switch it off."))
    repeats_yearly = models.BooleanField(
        _("every year"), default=False,
        help_text=_("Comes back on the same days each year. For Christmas or New Year; Ramadan and the Eids move, so give them new days each year."),
    )

    decoration = models.CharField(_("decoration"), max_length=20, choices=Decoration.choices, default=Decoration.LIGHTS)
    show_strip = models.BooleanField(_("hanging decoration"), default=True, help_text=_("The garland, lanterns or bunting under the menu bar."))
    show_characters = models.BooleanField(_("walking characters"), default=True, help_text=_("They cross the bottom of the top picture and greet the visitor. String lights have none."))
    effect = models.CharField(_("effect"), max_length=12, choices=Effect.choices, default=Effect.NONE, help_text=_("Moves over the top picture only, never over text visitors are reading."))
    tint_site = models.BooleanField(_("colour the website"), default=True, help_text=_("Buttons, links and icons take the colour below. Off: they stay blue."))
    colour = models.CharField(_("colour"), max_length=7, default="#b3262e", validators=[validate_colour], help_text=_("Darkened or lightened where needed so text always reads, in light and dark mode."))

    greeting = models.CharField(_("greeting"), max_length=80, blank=True, help_text=_("Said by the characters and written on the greeting card."))
    show_card = models.BooleanField(_("greeting card"), default=True, help_text=_("Opens once per visitor on the home page, then waits behind a small button in the corner."))
    message = models.CharField(_("message"), max_length=240, blank=True, help_text=_("A line under the greeting, e.g. your holiday hours or an offer."))
    button_label = models.CharField(_("button text"), max_length=40, blank=True)
    button_url = LinkField(_("button link"), blank=True, help_text=_("Empty: the card has no button."))

    strip_image = models.ImageField(
        _("your own hanging decoration"), upload_to=UploadTo("occasions"), blank=True, max_length=255, validators=image_validators,
        help_text=_("Optional, replaces the ready one. A see-through PNG or WebP that repeats side by side, 1280 × 160."),
    )
    card_image = models.ImageField(
        _("your own card picture"), upload_to=UploadTo("occasions"), blank=True, max_length=255, validators=image_validators,
        help_text=_("Optional, replaces the ready one. Wide, about 800 × 450."),
    )

    class Meta:
        verbose_name = _("occasion theme")
        verbose_name_plural = _("occasion themes")
        ordering = ["-is_active", "starts_on", "id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(starts_on__isnull=True) | Q(ends_on__isnull=True) | Q(ends_on__gte=F("starts_on")),
                name="occasion_days_in_order",
            ),
            models.CheckConstraint(
                condition=Q(repeats_yearly=False) | Q(starts_on__isnull=False, ends_on__isnull=False),
                name="occasion_yearly_has_days",
            ),
        ]

    def __str__(self):
        return self.name

    def clean(self):
        super().clean()
        errors = {}
        if self.starts_on and self.ends_on and self.ends_on < self.starts_on:
            errors["ends_on"] = _("The last day is before the first day.")
        elif self.repeats_yearly:
            if not (self.starts_on and self.ends_on):
                errors["repeats_yearly"] = _("Give the first and last day, so it knows when to come back.")
            elif self.ends_on >= _in_year(self.starts_on, self.starts_on.year + 1):
                errors["ends_on"] = _("A theme that comes back every year must last less than a year.")
        if self.button_url and not (self.button_label_en or self.button_label_ar):
            errors["button_label_en"] = _("Write what the button says.")
        if errors:
            raise ValidationError(errors)

    # ── When ─────────────────────────────────────────────────────────────────────────

    def days(self, today: date) -> tuple[date | None, date | None]:
        """Its first and last day: for a yearly theme, this time round or the next."""
        first, last = self.starts_on, self.ends_on
        if not (self.repeats_yearly and first and last):
            return first, last
        wraps = last.year - first.year
        # Starting a year early catches a run that crosses New Year and is still going.
        for year in range(max(first.year, today.year - 1), max(first.year, today.year) + 2):
            start, end = _in_year(first, year), _in_year(last, year + wraps)
            if end >= today:
                break
        return start, end

    def window(self, today: date) -> tuple[datetime | None, datetime | None]:
        """The same as instants, midnight to midnight in Cairo; the end is exclusive."""
        first, last = self.days(today)
        return _midnight(first) if first else None, _midnight(last + timedelta(days=1)) if last else None

    def is_on(self, today: date) -> bool:
        first, last = self.days(today)
        return self.is_active and (first is None or first <= today) and (last is None or today <= last)

    # ── Preview ──────────────────────────────────────────────────────────────────────

    def preview_url(self, language: str = "ar") -> str:
        """The website wearing this theme, whether or not it is on. Works for a day, so a
        forwarded link does not keep showing a draft."""
        token = signing.dumps(self.pk, salt=PREVIEW_SALT)
        return f"{settings.FRONTEND_URL.rstrip('/')}/{language}?occasion={token}"
