"""Admin → Inbox → QR code: preview the QR page's code with the logo, and download it."""

import base64

from django.conf import settings
from django.contrib import admin
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse
from django.urls import reverse
from django.utils.translation import gettext_lazy as _
from django.views import View
from django.views.generic import TemplateView

from . import qr

FORMATS = {
    "png": (_("For print"), _("PNG, 2000 px: cards, banners, the booth"), "print"),
    "svg": (_("For a designer"), _("SVG: sharp at any size, for Canva or a print shop"), "draw"),
    "small": (_("For WhatsApp"), _("PNG, 600 px: WhatsApp, Facebook, Instagram"), "chat"),
}


class _QRAccess:
    """Anyone who can see the QR leads can make the code that collects them."""

    def dispatch(self, request, *args, **kwargs):
        if not request.user.has_perm("enquiries.view_phonelead"):
            raise PermissionDenied
        request.current_app = admin.site.name
        return super().dispatch(request, *args, **kwargs)

    def choice(self):
        lang = self.request.GET.get("lang", "ar")
        lang = lang if lang in dict(settings.LANGUAGES) else "ar"
        return lang, qr.clean_source(self.request.GET.get("src", "qr"))


class QRCodeView(_QRAccess, TemplateView):
    template_name = "admin/enquiries/qr_code.html"
    title = _("QR code")

    def get_context_data(self, **kwargs):
        lang, src = self.choice()
        url = qr.page_url(lang, src)
        preview = base64.b64encode(qr.png(url, scale=10)).decode()
        download = reverse("admin-qr-code-download")
        return {
            **super().get_context_data(**kwargs),
            **admin.site.each_context(self.request),
            "title": self.title,
            "lang": lang,
            "src": src,
            "languages": settings.LANGUAGES,
            "url": url,
            "preview": f"data:image/png;base64,{preview}",
            "downloads": [
                {"label": label, "note": note, "icon": icon, "href": f"{download}?lang={lang}&src={src}&format={key}"}
                for key, (label, note, icon) in FORMATS.items()
            ],
            "leads_url": reverse("admin:enquiries_phonelead_changelist"),
        }


class QRCodeDownloadView(_QRAccess, View):
    def get(self, request):
        lang, src = self.choice()
        url = qr.page_url(lang, src)
        fmt = request.GET.get("format", "png")
        name = f"swh-qr-{lang}" + ("" if src == "qr" else f"-{src}")
        if fmt == "svg":
            response = HttpResponse(qr.svg(url), content_type="image/svg+xml")
            name += ".svg"
        else:
            small = fmt == "small"
            response = HttpResponse(qr.png(url, scale=12 if small else 40), content_type="image/png")
            name += "-small.png" if small else ".png"
        response["Content-Disposition"] = f'attachment; filename="{name}"'
        return response
