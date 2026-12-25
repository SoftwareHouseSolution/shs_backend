"""Admin → Site → Occasion themes: switch a look on or off, give it its days, preview it."""

from django.contrib import admin, messages
from django.http import HttpResponseRedirect
from django.shortcuts import redirect
from django.templatetags.static import static
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.html import format_html
from django.utils.translation import get_language
from django.utils.translation import gettext_lazy as _
from unfold.decorators import action, display
from unfold.widgets import UnfoldAdminColorInputWidget

from apps.core.admin_utils import ContentAdmin, translated_fieldsets

from . import selectors
from .colour import palette
from .models import OccasionTheme
from .services import duplicate, switch

State = OccasionTheme.State


def describe_days(theme: OccasionTheme) -> str:
    first, last = theme.days(timezone.localdate())
    start = date_format(first, "j M Y") if first else ""
    end = date_format(last, "j M Y") if last else ""
    if first and last:
        return f"{start} – {end}"
    if first:
        return _("From %(day)s, until switched off") % {"day": start}
    if last:
        return _("Until %(day)s") % {"day": end}
    return _("Any day, while it is on")


def dashboard_context() -> dict:
    """The dashboard's line about the theme visitors see right now, if any."""
    current = selectors.showing()
    if current is None:
        return {"occasion_now": None}
    return {
        "occasion_now": {
            "name": current.name, "days": describe_days(current),
            "url": reverse("admin:occasions_occasiontheme_change", args=[current.pk]),
        }
    }


@admin.register(OccasionTheme)
class OccasionThemeAdmin(ContentAdmin):
    list_display = ["look", "name", "days_label", "state_label", "is_active", "translation_status"]
    list_display_links = ["look", "name"]
    list_editable = ["is_active"]
    list_before_template = "admin/occasions/now.html"
    search_fields = ["name_en", "name_ar", "greeting_en", "greeting_ar"]
    readonly_fields = ["state_label", "colour_preview"]
    actions_detail = ["preview_this", "activate_this", "deactivate_this", "copy_this"]
    actions_row = ["preview_this"]
    fieldsets = translated_fieldsets(
        shared=[("is_active", "state_label"), ("starts_on", "ends_on"), "repeats_yearly"],
        translated=["name", "greeting", "message", "button_label"],
        extra=[
            (_("Look"), {"classes": ["tab"], "fields": [
                "decoration", ("show_strip", "show_characters"), "effect", "tint_site", ("colour", "colour_preview"),
            ]}),
            (_("Greeting card"), {"classes": ["tab"], "fields": ["show_card", "button_url"]}),
            (_("Your own pictures"), {"classes": ["tab"], "fields": ["strip_image", "card_image"]}),
        ],
    )

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        if db_field.name == "colour":
            kwargs["widget"] = UnfoldAdminColorInputWidget
        return super().formfield_for_dbfield(db_field, request, **kwargs)

    def changelist_view(self, request, extra_context=None):
        current = selectors.showing()
        now = {"theme": current, "days": describe_days(current), "url": current.preview_url(get_language())} if current else None
        return super().changelist_view(request, {**(extra_context or {}), "occasion_now": now})

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if {"is_active", "starts_on", "ends_on", "repeats_yearly"} & set(form.changed_data):
            self._explain(request, obj)

    def _explain(self, request, theme) -> None:
        """Say what visitors see now — an activated theme is not always the one showing."""
        if not theme.is_active:
            return
        today = timezone.localdate()
        current = selectors.showing(today)
        state = selectors.state(theme, today, current)
        name = {"name": theme.name}
        if state == State.ON:
            self.message_user(request, _("“%(name)s” is on the website now.") % name, messages.SUCCESS)
        elif state == State.COVERED:
            self.message_user(request, _("“%(name)s” is activated, but visitors see “%(other)s” now.") % {**name, "other": current.name}, messages.WARNING)
        elif state == State.SCHEDULED:
            self.message_user(request, _("“%(name)s” will show by itself on its days: %(days)s.") % {**name, "days": describe_days(theme)}, messages.INFO)
        elif state == State.OVER:
            self.message_user(request, _("“%(name)s” is activated, but its days have passed. Give it new days to show it.") % name, messages.WARNING)
        clashes = selectors.overlapping(theme, today)
        if clashes and state in (State.ON, State.SCHEDULED, State.COVERED):
            self.message_user(
                request,
                _("It shares days with %(others)s. Visitors see one at a time: the one that starts later.")
                % {"others": ", ".join(f"“{other.name}”" for other in clashes)},
                messages.WARNING,
            )

    # ── Columns and read-only fields ─────────────────────────────────────────────────

    @display(description=_("Look"))
    def look(self, obj):
        ready = static(f"occasions/{obj.decoration}.{'svg' if obj.decoration == OccasionTheme.Decoration.LIGHTS else 'webp'}")
        return format_html(
            '<span class="swh-occ-look" style="--c:{}"><i style="background-image:url(\'{}\')"></i></span>',
            obj.colour, obj.strip_image.url if obj.strip_image else ready,
        )

    @display(description=_("Days"), ordering="starts_on")
    def days_label(self, obj):
        days = describe_days(obj)
        return format_html("{} · {}", days, _("every year")) if obj.repeats_yearly else days

    @display(
        description=_("Status"),
        # Keyed by value, not by label: a label changes with the admin's language.
        label={State.ON.value: "success", State.COVERED.value: "warning", State.SCHEDULED.value: "info", State.OVER.value: "danger", State.OFF.value: None},
    )
    def state_label(self, obj):
        state = State.OFF if obj.pk is None else selectors.state(obj, timezone.localdate(), selectors.showing())
        return state.value, state.label

    @display(description=_("On the website"))
    def colour_preview(self, obj):
        shades = palette(obj.colour)
        return format_html(
            '<span class="swh-occ-shades"><span style="background:#fafaf8"><b style="background:{0}">{4}</b><em style="color:{1}">{5}</em></span>'
            '<span style="background:#101317"><b style="background:{2}">{4}</b><em style="color:{3}">{5}</em></span></span>',
            shades["light"]["fill"], shades["light"]["accent"], shades["dark"]["fill"], shades["dark"]["accent"], _("Button"), _("Link"),
        )

    # ── Buttons ──────────────────────────────────────────────────────────────────────

    @staticmethod
    def _active(object_id) -> bool:
        return OccasionTheme.objects.filter(pk=object_id, is_active=True).exists()

    def has_activate_permission(self, request, object_id=None):
        return self.has_change_permission(request) and (object_id is None or not self._active(object_id))

    def has_deactivate_permission(self, request, object_id=None):
        return self.has_change_permission(request) and (object_id is None or self._active(object_id))

    def has_duplicate_permission(self, request, object_id=None):
        return self.has_add_permission(request)

    def _back(self, object_id):
        return redirect(reverse("admin:occasions_occasiontheme_change", args=[object_id]))

    @action(description=_("Preview on the website"), url_path="preview", icon="visibility", permissions=["view"], attrs={"target": "_blank"})
    def preview_this(self, request, object_id):
        return HttpResponseRedirect(self.get_object(request, object_id).preview_url(get_language()))

    @action(description=_("Activate"), url_path="activate", icon="toggle_on", permissions=["activate"])
    def activate_this(self, request, object_id):
        theme = self.get_object(request, object_id)
        switch(theme, True)
        self._explain(request, theme)
        return self._back(object_id)

    @action(description=_("Deactivate"), url_path="deactivate", icon="toggle_off", permissions=["deactivate"])
    def deactivate_this(self, request, object_id):
        theme = self.get_object(request, object_id)
        switch(theme, False)
        self.message_user(request, _("“%(name)s” is off. The website is back to its own look.") % {"name": theme.name}, messages.SUCCESS)
        return self._back(object_id)

    @action(description=_("Copy"), url_path="copy", icon="content_copy", permissions=["duplicate"])
    def copy_this(self, request, object_id):
        copy = duplicate(self.get_object(request, object_id))
        self.message_user(request, _("Copied, switched off. Check its days, then activate it."), messages.SUCCESS)
        return self._back(copy.pk)
