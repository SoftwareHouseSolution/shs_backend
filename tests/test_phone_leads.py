"""The QR page: a phone number in, one row per person, the destination from Site settings."""

import io

import pytest
from django.urls import reverse
from PIL import Image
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
    lead = PhoneLead.objects.create(phone="+201001234567", source="qr-booth")
    listing = admin_client.get(reverse("admin:enquiries_phonelead_changelist")).content.decode()
    assert "+201001234567" in listing and "tel:+201001234567" in listing
    # The number opens the record (the call link lives in its own column).
    change = reverse("admin:enquiries_phonelead_change", args=[lead.pk])
    assert f'href="{change}' in listing
    assert admin_client.get(change).status_code == 200
    dashboard = admin_client.get(reverse("admin:index"), HTTP_ACCEPT_LANGUAGE="en").content.decode()
    assert "QR leads" in dashboard and "+201001234567" in dashboard and "qr-booth" in dashboard


@pytest.mark.django_db
def test_the_admin_qr_page_previews_the_code_for_the_chosen_language_and_source(admin_client, settings):
    settings.FRONTEND_URL = "https://www.example.com/"
    html = admin_client.get(reverse("admin-qr-code") + "?lang=en&src=qr-booth").content.decode()
    assert "https://www.example.com/en/connect?src=qr-booth" in html
    assert "data:image/png;base64," in html


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("fmt", "kind", "name"),
    [
        ("png", "image/png", "swh-qr-ar.png"),
        ("small", "image/png", "swh-qr-ar-small.png"),
        ("svg", "image/svg+xml", "swh-qr-ar.svg"),
    ],
)
def test_the_qr_code_downloads_with_the_logo(admin_client, fmt, kind, name):
    response = admin_client.get(reverse("admin-qr-code-download") + f"?format={fmt}")
    assert response["Content-Type"] == kind
    assert f'filename="{name}"' in response["Content-Disposition"]
    body = response.content
    if fmt == "svg":
        assert b"<svg" in body and b"data:image/png;base64," in body  # the logo is embedded
    else:
        img = Image.open(io.BytesIO(body))
        assert img.width == img.height and img.width > (1000 if fmt == "png" else 400)


@pytest.mark.django_db
def test_a_source_cannot_inject_into_the_link(admin_client, settings):
    settings.FRONTEND_URL = "https://www.example.com"
    html = admin_client.get(reverse("admin-qr-code"), {"src": 'x"&evil=<b>'}).content.decode()
    assert "https://www.example.com/ar/connect?src=xevilb" in html


@pytest.mark.django_db
def test_the_qr_page_needs_permission_to_see_leads(client, django_user_model):
    user = django_user_model.objects.create_user("editor", password="x" * 12, is_staff=True)
    client.force_login(user)
    assert client.get(reverse("admin-qr-code")).status_code == 403
    assert client.get(reverse("admin-qr-code-download")).status_code == 403
