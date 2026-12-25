"""Which themes are on, and which one the website shows."""

from datetime import date

from django.core import signing
from django.utils import timezone

from .models import PREVIEW_MAX_AGE, PREVIEW_SALT, OccasionTheme


def ranked(today: date | None = None) -> list[OccasionTheme]:
    """Every activated theme that is not over, the one that wins first.

    The website shows one at a time: the FIRST in this order whose days include the present
    moment. The one that starts later wins, so New Year takes over from a longer Christmas
    and hands back to it; a theme with no first day gives way to any that has one.
    """
    today = today or timezone.localdate()
    rows = []
    for theme in OccasionTheme.objects.filter(is_active=True):
        first, last = theme.days(today)
        if last is None or last >= today:
            rows.append(((first or date.min, theme.pk), theme))
    return [theme for _key, theme in sorted(rows, key=lambda row: row[0], reverse=True)]


def showing(today: date | None = None) -> OccasionTheme | None:
    today = today or timezone.localdate()
    return next((theme for theme in ranked(today) if theme.is_on(today)), None)


def state(theme: OccasionTheme, today: date, current: OccasionTheme | None) -> OccasionTheme.State:
    State = OccasionTheme.State
    if not theme.is_active:
        return State.OFF
    first, last = theme.days(today)
    if last is not None and last < today:
        return State.OVER
    if first is not None and first > today:
        return State.SCHEDULED
    return State.ON if current is not None and current.pk == theme.pk else State.COVERED


def overlapping(theme: OccasionTheme, today: date | None = None) -> list[OccasionTheme]:
    """Other activated themes that share at least one day with this one."""
    today = today or timezone.localdate()
    first, last = theme.days(today)
    clashes = []
    for other in ranked(today):
        start, end = other.days(today)
        if other.pk != theme.pk and (start or date.min) <= (last or date.max) and (first or date.min) <= (end or date.max):
            clashes.append(other)
    return clashes


def from_preview_token(token: str) -> OccasionTheme:
    """Raises DoesNotExist (the API's 404) for a link that is forged, expired or whose theme is gone."""
    try:
        pk = signing.loads(token, salt=PREVIEW_SALT, max_age=PREVIEW_MAX_AGE)
    except signing.BadSignature as exc:
        raise OccasionTheme.DoesNotExist from exc
    return OccasionTheme.objects.get(pk=pk)
