from django.contrib import admin
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _
from unfold.decorators import action, display

from apps.core.admin_utils import PlainAdmin

from .models import Enquiry, PhoneLead


def new_enquiry_badge(request):
    """Sidebar badge (settings.UNFOLD) — the number of unread enquiries."""
    count = Enquiry.objects.filter(status=Enquiry.Status.NEW).count()
    return count or None


@admin.register(Enquiry)
class EnquiryAdmin(PlainAdmin):
    list_display = ["full_name", "email", "company", "language", "status_label", "created_at"]
    list_filter = ["status", "language", "created_at"]
    search_fields = ["full_name", "email", "company", "message"]
    date_hierarchy = "created_at"
    readonly_fields = ["full_name", "email", "phone", "company", "message", "language", "source_path", "created_at", "updated_at"]
    fieldsets = [
        (_("Message"), {"fields": ["full_name", "email", "phone", "company", "message"]}),
        (_("Context"), {"fields": ["language", "source_path", "created_at", "updated_at"]}),
        (_("Follow-up"), {"fields": ["status", "internal_notes"]}),
    ]
    actions = ["mark_in_progress", "mark_closed"]

    def has_add_permission(self, request):
        return False

    @display(
        description=_("Status"),
        ordering="status",
        label={Enquiry.Status.NEW.label: "info", Enquiry.Status.IN_PROGRESS.label: "warning", Enquiry.Status.CLOSED.label: "success"},
    )
    def status_label(self, obj):
        return obj.get_status_display()

    @action(description=_("Mark as in progress"))
    def mark_in_progress(self, request, queryset):
        queryset.update(status=Enquiry.Status.IN_PROGRESS)

    @action(description=_("Mark as closed"))
    def mark_closed(self, request, queryset):
        queryset.update(status=Enquiry.Status.CLOSED)


def new_lead_badge(request):
    """Sidebar badge: QR leads nobody has called yet."""
    return PhoneLead.objects.filter(status=PhoneLead.Status.NEW).count() or None


@admin.register(PhoneLead)
class PhoneLeadAdmin(PlainAdmin):
    # The number opens the record; calling and WhatsApp have their own column, so a click
    # on the number is never taken by a tel: link.
    list_display = ["phone_number", "contact", "status_label", "visits", "source", "language", "created_at", "last_visit_at"]
    list_display_links = ["phone_number"]
    list_filter = ["status", "source", "language", "created_at"]
    search_fields = ["phone", "phone_as_typed", "internal_notes"]
    date_hierarchy = "created_at"
    readonly_fields = ["phone", "phone_as_typed", "whatsapp", "language", "source", "visits", "created_at", "last_visit_at"]
    fieldsets = [
        (_("Visitor"), {"fields": ["phone", "whatsapp", "phone_as_typed"]}),
        (_("Context"), {"fields": ["source", "language", "visits", "created_at", "last_visit_at"]}),
        (_("Follow-up"), {"fields": ["status", "internal_notes"]}),
    ]
    actions = ["mark_contacted", "mark_closed"]

    def has_add_permission(self, request):
        return False

    @display(description=_("Phone"), ordering="phone")
    def phone_number(self, obj):
        return format_html('<span dir="ltr">{}</span>', obj.phone)

    @display(description=_("Contact"))
    def contact(self, obj):
        return format_html(
            '<a href="tel:{}" title="{}" class="material-symbols-outlined">call</a>&nbsp;&nbsp;'
            '<a href="https://wa.me/{}" target="_blank" rel="noopener" title="WhatsApp" class="material-symbols-outlined">chat</a>',
            obj.phone,
            _("Call"),
            obj.phone.lstrip("+"),
        )

    @display(description=_("WhatsApp"))
    def whatsapp(self, obj):
        return format_html('<a href="https://wa.me/{}" target="_blank" rel="noopener">{}</a>', obj.phone.lstrip("+"), _("Open chat"))

    @display(
        description=_("Status"),
        ordering="status",
        label={PhoneLead.Status.NEW.label: "info", PhoneLead.Status.CONTACTED.label: "warning", PhoneLead.Status.CLOSED.label: "success"},
    )
    def status_label(self, obj):
        return obj.get_status_display()

    @action(description=_("Mark as contacted"))
    def mark_contacted(self, request, queryset):
        queryset.update(status=PhoneLead.Status.CONTACTED)

    @action(description=_("Mark as closed"))
    def mark_closed(self, request, queryset):
        queryset.update(status=PhoneLead.Status.CLOSED)
