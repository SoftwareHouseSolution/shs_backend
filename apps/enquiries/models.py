from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimeStampedModel


class Enquiry(TimeStampedModel):
    """A message sent from the website's contact form."""

    class Status(models.TextChoices):
        NEW = "new", _("New")
        IN_PROGRESS = "in_progress", _("In progress")
        CLOSED = "closed", _("Closed")

    full_name = models.CharField(_("name"), max_length=120)
    email = models.EmailField(_("e-mail"), db_index=True)
    phone = models.CharField(_("phone"), max_length=30, blank=True)
    company = models.CharField(_("company"), max_length=160, blank=True)
    message = models.TextField(_("message"))
    language = models.CharField(_("language"), max_length=5, choices=settings.LANGUAGES, default="en")
    source_path = models.CharField(_("sent from page"), max_length=255, blank=True)
    status = models.CharField(_("status"), max_length=20, choices=Status.choices, default=Status.NEW, db_index=True)
    internal_notes = models.TextField(_("internal notes"), blank=True)

    class Meta:
        verbose_name = _("enquiry")
        verbose_name_plural = _("enquiries")
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["email", "created_at"], name="enquiry_email_created")]

    def __str__(self):
        return f"{self.full_name} <{self.email}>"


class PhoneLead(TimeStampedModel):
    """A phone number left on the QR landing page (/[lang]/connect), the step between
    scanning the code on a printed card or stand and seeing the company profile.

    One row per number: scanning again does not add a row, it counts another visit and
    moves `last_visit_at`, so the list stays one line per person."""

    class Status(models.TextChoices):
        NEW = "new", _("New")
        CONTACTED = "contacted", _("Contacted")
        CLOSED = "closed", _("Closed")

    phone = models.CharField(
        _("phone"), max_length=20, unique=True, help_text=_("International form, e.g. +201001234567.")
    )
    phone_as_typed = models.CharField(_("as typed"), max_length=40, blank=True)
    language = models.CharField(_("language"), max_length=5, choices=settings.LANGUAGES, default="en")
    source = models.CharField(
        _("source"), max_length=60, blank=True, help_text=_("The ?src= of the scanned link, e.g. qr-booth.")
    )
    visits = models.PositiveIntegerField(_("visits"), default=1)
    last_visit_at = models.DateTimeField(_("last visit"), auto_now_add=True, db_index=True)
    status = models.CharField(_("status"), max_length=20, choices=Status.choices, default=Status.NEW, db_index=True)
    internal_notes = models.TextField(_("internal notes"), blank=True)

    class Meta:
        verbose_name = _("QR lead")
        verbose_name_plural = _("QR leads")
        ordering = ["-last_visit_at"]

    def __str__(self):
        return self.phone
