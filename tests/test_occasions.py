"""Occasion themes: when they show, which one wins, their colours, and the admin's switch."""

import re
from datetime import date, datetime

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.urls import reverse
from django.utils import timezone

from apps.core.codes import ResponseCode
from apps.occasions import selectors
from apps.occasions.colour import contrast, palette
from apps.occasions.models import OccasionTheme
from apps.occasions.services import duplicate, switch
from tests.contract import assert_envelope

pytestmark = pytest.mark.django_db

State = OccasionTheme.State


@pytest.fixture
def on_day(monkeypatch):
    """Pretend today is a given date, everywhere the app asks."""

    def _set(day: date):
        monkeypatch.setattr(timezone, "localdate", lambda *args, **kwargs: day)

    return _set


def theme(**fields) -> OccasionTheme:
    return OccasionTheme.objects.create(**{"name": "Test", "is_active": True, "greeting_en": "Hello", "greeting_ar": "أهلا", **fields})


def ready(name: str) -> OccasionTheme:
    return OccasionTheme.objects.get(name_en=name)


def site_occasions(api, lang="en"):
    return api.get(f"/api/v1/site/?lang={lang}").json()["data"]["occasions"]


# ── Ready themes and the API ─────────────────────────────────────────────────────────


def test_ready_themes_ship_switched_off(api):
    assert set(OccasionTheme.objects.values_list("name", flat=True)) == {"Christmas", "New Year", "Ramadan", "Eid al-Fitr", "Eid al-Adha"}
    assert not OccasionTheme.objects.filter(is_active=True).exists()
    assert site_occasions(api) == []
    for row in OccasionTheme.objects.all():
        row.full_clean()


def test_an_activated_theme_reaches_the_site_in_both_languages(api, on_day):
    on_day(date(2026, 12, 25))
    switch(ready("Christmas"), True)
    [en], [ar] = site_occasions(api, "en"), site_occasions(api, "ar")
    assert en["greeting"] == "Merry Christmas" and ar["greeting"] == "عيد ميلاد مجيد"
    assert en["decoration"] == "christmas" and en["effect"] == "snow" and en["button"] is None
    # Midnight to midnight in Cairo; the end is the first moment it no longer shows.
    assert datetime.fromisoformat(en["starts_at"]) == datetime.fromisoformat("2026-12-20T00:00:00+02:00")
    assert datetime.fromisoformat(en["ends_at"]) == datetime.fromisoformat("2027-01-08T00:00:00+02:00")


def test_switching_off_takes_it_away_at_once(api, django_capture_on_commit_callbacks):
    row = theme()
    assert len(site_occasions(api)) == 1
    with django_capture_on_commit_callbacks(execute=True):
        switch(row, False)
    assert site_occasions(api) == []


def test_open_days_mean_until_switched_off(api):
    theme()
    [row] = site_occasions(api)
    assert row["starts_at"] is None and row["ends_at"] is None


# ── Which one, and when ──────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("today", "window"),
    [
        (date(2026, 12, 1), (date(2026, 12, 20), date(2027, 1, 7))),
        (date(2027, 1, 7), (date(2026, 12, 20), date(2027, 1, 7))),  # still last year's run
        (date(2027, 1, 8), (date(2027, 12, 20), date(2028, 1, 7))),
        (date(2031, 6, 1), (date(2031, 12, 20), date(2032, 1, 7))),
    ],
)
def test_a_yearly_theme_comes_back(today, window):
    christmas = ready("Christmas")
    christmas.is_active = True
    assert christmas.days(today) == window
    assert christmas.is_on(today) is (window[0] <= today <= window[1])


def test_a_yearly_leap_day_theme_survives_ordinary_years():
    leap = theme(starts_on=date(2028, 2, 29), ends_on=date(2028, 2, 29), repeats_yearly=True)
    assert leap.days(date(2029, 1, 1)) == (date(2029, 2, 28), date(2029, 2, 28))


def test_the_one_that_starts_later_wins_then_hands_back():
    christmas, new_year = ready("Christmas"), ready("New Year")
    switch(christmas, True)
    switch(new_year, True)
    always = theme(name="Always")
    for day, expected in [(date(2026, 12, 19), always), (date(2026, 12, 25), christmas), (date(2026, 12, 31), new_year),
                          (date(2027, 1, 1), new_year), (date(2027, 1, 2), christmas), (date(2027, 1, 8), always)]:
        assert selectors.showing(day) == expected, day
    new_years_eve = date(2026, 12, 31)
    assert selectors.state(christmas, new_years_eve, new_year) == State.COVERED
    assert selectors.state(new_year, new_years_eve, new_year) == State.ON


def test_a_finished_theme_is_not_sent(api, on_day):
    on_day(date(2027, 3, 10))
    old = theme(starts_on=date(2027, 3, 1), ends_on=date(2027, 3, 9))
    assert site_occasions(api) == []
    assert selectors.state(old, date(2027, 3, 10), None) == State.OVER


# ── Validation ───────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("fields", "error"),
    [
        ({"starts_on": date(2027, 3, 2), "ends_on": date(2027, 3, 1)}, "ends_on"),
        ({"repeats_yearly": True, "starts_on": date(2027, 3, 2)}, "repeats_yearly"),
        ({"repeats_yearly": True, "starts_on": date(2027, 3, 2), "ends_on": date(2028, 3, 2)}, "ends_on"),
        ({"button_url": "/customers"}, "button_label_en"),
        ({"button_url": "javascript:alert(1)", "button_label_en": "Go"}, "button_url"),
        ({"colour": "red"}, "colour"),
        ({"colour": "#fff;}</style>"}, "colour"),
    ],
)
def test_bad_settings_are_refused(fields, error):
    with pytest.raises(ValidationError) as exc:
        OccasionTheme(name="Bad", **fields).full_clean()
    assert error in exc.value.message_dict


def test_the_database_refuses_days_out_of_order():
    with pytest.raises(IntegrityError), transaction.atomic():
        theme(starts_on=date(2027, 3, 2), ends_on=date(2027, 3, 1))


@pytest.mark.parametrize("colour", ["#b3262e", "#ffe600", "#ffffff", "#000000", "#ff9ecb", "#00ff88", "#0f766e"])
def test_any_colour_stays_readable(colour):
    shades = palette(colour)
    light, dark = shades["light"], shades["dark"]
    assert contrast("#ffffff", light["fill"]) >= 4.5 and contrast("#ffffff", dark["fill"]) >= 4.5
    for surface in ("#fafaf8", light["tint"]):
        assert contrast(light["accent"], surface) >= 4.5, surface
    for surface in ("#101317", "#181c21", dark["tint"]):
        assert contrast(dark["accent"], surface) >= 4.5, surface
    assert contrast("#16191d", light["soft"]) >= 4.5 and contrast("#eceef1", dark["soft"]) >= 4.5


# ── Preview ──────────────────────────────────────────────────────────────────────────


def test_the_preview_link_shows_a_theme_that_is_off(api):
    row = ready("Ramadan")
    link = row.preview_url("ar")
    assert "/ar?occasion=" in link
    url = f"/api/v1/occasions/preview/{link.split('occasion=')[1]}/?lang=ar"
    data = assert_envelope(api.get(url), status=200, code=ResponseCode.CONTENT_RETRIEVED)["data"]
    assert data["greeting"] == "رمضان كريم"
    row.delete()
    assert_envelope(api.get(url), status=404, code=ResponseCode.RESOURCE_NOT_FOUND)


def test_a_forged_preview_link_is_a_404(api):
    assert_envelope(api.get("/api/v1/occasions/preview/1/"), status=404, code=ResponseCode.RESOURCE_NOT_FOUND)


# ── Admin ────────────────────────────────────────────────────────────────────────────


def _act(client, action, row):
    return client.get(reverse(f"admin:occasions_occasiontheme_{action}", args=[row.pk]), follow=action != "preview_this")


def test_the_admin_buttons_switch_it_on_and_off(admin_client):
    row = ready("Ramadan")
    assert _act(admin_client, "activate_this", row).status_code == 200
    row.refresh_from_db()
    assert row.is_active and selectors.showing() == row
    listing = admin_client.get(reverse("admin:occasions_occasiontheme_changelist")).content.decode()
    assert "On the website now: Ramadan" in listing
    assert "On the website now: Ramadan" in admin_client.get(reverse("admin:index")).content.decode()
    _act(admin_client, "deactivate_this", row)
    row.refresh_from_db()
    assert not row.is_active and selectors.showing() is None


def test_the_preview_button_opens_the_website(admin_client):
    response = _act(admin_client, "preview_this", ready("Ramadan"))
    assert response.status_code == 302 and "?occasion=" in response["Location"]


def test_the_list_switch_saves_and_explains(admin_client):
    rows = list(OccasionTheme.objects.order_by("-is_active", "starts_on", "id"))
    data = {"form-TOTAL_FORMS": len(rows), "form-INITIAL_FORMS": len(rows), "_save": "Save"}
    for i, row in enumerate(rows):
        data[f"form-{i}-id"] = row.pk
        if row.name == "Ramadan":
            data[f"form-{i}-is_active"] = "on"
    page = admin_client.post(reverse("admin:occasions_occasiontheme_changelist"), data, follow=True)
    assert ready("Ramadan").is_active and not ready("Christmas").is_active
    assert "“Ramadan” is on the website now." in page.content.decode()


def test_an_overlap_is_pointed_out(admin_client, on_day):
    on_day(date(2026, 12, 25))
    switch(ready("New Year"), True)
    page = _act(admin_client, "activate_this", ready("Christmas")).content.decode()
    assert "It shares days with “New Year”" in page


def test_a_copy_is_off_and_moves_to_coming_days(on_day):
    on_day(date(2027, 6, 1))
    source = theme(name="Sale", starts_on=date(2027, 3, 1), ends_on=date(2027, 3, 5), button_url="/customers", button_label_en="See")
    copy = duplicate(source)
    assert not copy.is_active and copy.pk != source.pk
    assert (copy.starts_on, copy.ends_on) == (date(2028, 3, 1), date(2028, 3, 5))
    assert copy.greeting_ar == "أهلا" and copy.button_label_en == "See"
    assert copy.name_en == "Sale (copy)" and not copy.name_ar


def test_the_arabic_admin_names_and_colours_the_themes(admin_client, on_day):
    on_day(date(2026, 12, 25))
    switch(ready("Christmas"), True)
    page = admin_client.get(reverse("admin:occasions_occasiontheme_changelist"), HTTP_ACCEPT_LANGUAGE="ar").content.decode()
    assert "على الموقع الآن: الكريسماس" in page
    # The status label keeps its colour: labels are matched by value, not by English text.
    badge = re.search(r'<span class="([^"]*)"[^>]*>\s*على الموقع الآن\s*</span>', page)
    assert badge and "green" in badge[1]
    assert re.search(r"<span[^>]*>\s*متوقف\s*</span>", page)


def test_activating_a_theme_another_one_covers_says_so(admin_client, on_day):
    on_day(date(2026, 12, 25))
    switch(ready("Christmas"), True)
    assert "“Ramadan” is activated, but visitors see “Christmas” now." in _act(admin_client, "activate_this", ready("Ramadan")).content.decode()


def test_a_switch_reaches_an_already_cached_site_at_once(api, admin_client, django_capture_on_commit_callbacks):
    def on_site():
        return [theme["decoration"] for theme in api.get("/api/v1/site/").json()["data"]["occasions"]]

    row = ready("Ramadan")
    assert on_site() == [] == on_site()  # the second one comes from the cache
    with django_capture_on_commit_callbacks(execute=True):
        switch(row, True)
    assert on_site() == ["ramadan"]
    with django_capture_on_commit_callbacks(execute=True):
        _act(admin_client, "deactivate_this", row)
    assert on_site() == []
    url = reverse("admin:occasions_occasiontheme_changelist")
    rows = list(admin_client.get(url).context["cl"].result_list)
    form = {"form-TOTAL_FORMS": len(rows), "form-INITIAL_FORMS": len(rows), "_save": "Save"}
    for i, theme in enumerate(rows):
        form[f"form-{i}-id"] = theme.pk
        if theme.pk == row.pk:
            form[f"form-{i}-is_active"] = "on"
    with django_capture_on_commit_callbacks(execute=True):
        admin_client.post(url, form)
    assert on_site() == ["ramadan"]
