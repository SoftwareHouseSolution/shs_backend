"""The QR page: a phone number in, one row per person, the destination from Site settings."""

import pytest
from django.urls import reverse
from rest_framework.throttling import SimpleRateThrottle

from apps.core.codes import ResponseCode
from apps.enquiries.models import PhoneLead
from apps.enquiries.phone import normalise_phone
from apps.site_config.models import SiteSettings
from tests.contract import assert_envelope

URL = "/api/v1/leads/"


@pytest.mark.parametrize(
    ("typed", "stored"),
    [
        ("01001234567", "+201001234567"),
        ("010 0123 4567", "+201001234567"),
        ("٠١٠٠١٢٣٤٥٦٧", "+201001234567"),  # an Arabic keyboard
        ("۰۱۲۰۱۲۳۴۵۶۷", "+201201234567"),  # Persian digits
        ("+20 100-123-4567", "+201001234567"),
        ("0020 100 123 4567", "+201001234567"),
        ("201551234567", "+201551234567"),
        ("1001234567", "+201001234567"),
        ("02 2345 6789", "+20223456789"),  # Cairo landline
        ("+966 50 123 4567", "+966501234567"),
        ("00971501234567", "+971501234567"),
    ],
)
def test_every_way_of_typing_a_number_becomes_one_form(typed, stored):
    assert normalise_phone(typed) == stored


@pytest.mark.parametrize(
    "typed", ["", "0100", "01301234567", "010012345678", "call me", "+20+100", "12345", "+0123456789"]
)
def test_what_is_not_a_phone_number_is_refused(typed):
    assert normalise_phone(typed) is None


@pytest.mark.django_db
def test_a_number_is_stored_and_the_visitor_is_sent_on(api):
    body = assert_envelope(
        api.post(URL + "?lang=ar", {"phone": "٠١٠٠١٢٣٤٥٦٧", "source": "qr-booth"}, format="json"),
        status=201,
        code=ResponseCode.LEAD_RECEIVED,
    )
    assert body["data"] == {"redirect": "/customers"}
    lead = PhoneLead.objects.get()
    assert (lead.phone, lead.phone_as_typed, lead.language, lead.source, lead.status) == (
        "+201001234567",
        "٠١٠٠١٢٣٤٥٦٧",
        "ar",
        "qr-booth",
        PhoneLead.Status.NEW,
    )


@pytest.mark.django_db
def test_scanning_again_counts_a_visit_instead_of_adding_a_row(api):
    api.post(URL, {"phone": "01001234567", "source": "qr"}, format="json")
    api.post(URL, {"phone": "+20 100 123 4567", "source": "card"}, format="json")
    lead = PhoneLead.objects.get()
    assert lead.visits == 2 and lead.source == "qr"
    assert lead.last_visit_at > lead.created_at


@pytest.mark.django_db
def test_the_destination_comes_from_site_settings(api):
    SiteSettings.objects.filter(pk=SiteSettings.SINGLETON_PK).update(qr_redirect_url="https://example.com/profile.pdf")
    body = api.post(URL, {"phone": "01001234567", "redirect": "https://evil.example"}, format="json").json()
    assert body["data"]["redirect"] == "https://example.com/profile.pdf"


@pytest.mark.django_db
def test_a_bad_number_is_a_field_error_and_nothing_is_stored(api):
    body = assert_envelope(
        api.post(URL, {"phone": "call me"}, format="json"), status=400, code=ResponseCode.VALIDATION_ERROR
    )
    assert "phone" in body["errors"]
    assert not PhoneLead.objects.exists()


@pytest.mark.django_db
def test_a_bot_is_sent_on_but_not_stored(api):
    body = api.post(URL, {"phone": "01001234567", "website": "http://spam"}, format="json").json()
    assert body["data"]["redirect"] == "/customers"
    assert not PhoneLead.objects.exists()


@pytest.mark.django_db
def test_submissions_are_rate_limited(api, monkeypatch):
    monkeypatch.setattr(SimpleRateThrottle, "THROTTLE_RATES", {"anon": "1000/min", "leads": "2/hour"})
    for n in range(2):
        api.post(URL, {"phone": f"0100123456{n}"}, format="json")
    assert_envelope(
        api.post(URL, {"phone": "01001234569"}, format="json"), status=429, code=ResponseCode.RATE_LIMIT_EXCEEDED
    )


@pytest.mark.django_db
def test_leads_show_in_the_admin_and_on_the_dashboard(admin_client):
    PhoneLead.objects.create(phone="+201001234567", source="qr-booth")
    listing = admin_client.get(reverse("admin:enquiries_phonelead_changelist")).content.decode()
    assert "+201001234567" in listing and "tel:+201001234567" in listing
    dashboard = admin_client.get(reverse("admin:index"), HTTP_ACCEPT_LANGUAGE="en").content.decode()
    assert "QR leads" in dashboard and "+201001234567" in dashboard and "qr-booth" in dashboard
