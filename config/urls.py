from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path, re_path
from drf_spectacular.views import SpectacularAPIView, SpectacularRedocView, SpectacularSwaggerView

from apps.analytics.views import CollectView
from apps.clients.views import ClientListView, ClientTaxonomyView
from apps.content.views import PartnerListView, TestimonialListView
from apps.core.admin_views import MediaCleanupView, SystemStatusView
from apps.core.views import ApiNotFoundView, HealthView
from apps.enquiries.admin_views import QRCodeDownloadView, QRCodeView
from apps.enquiries.views import EnquiryCreateView, PhoneLeadCreateView
from apps.events.views import EventDetailView, EventListView
from apps.home.views import HomeView
from apps.legal.views import LegalDocumentView
from apps.occasions.views import OccasionPreviewView
from apps.pages.views import PageDetailView, PageListView
from apps.reviews.views import ReviewCreateView, ReviewDraftView
from apps.site_config.views import SiteView

api_v1 = [
    path("health/", HealthView.as_view(), name="health"),
    path("site/", SiteView.as_view(), name="site"),
    path("home/", HomeView.as_view(), name="home"),
    path("pages/", PageListView.as_view(), name="page-list"),
    path("pages/<slug:slug>/", PageDetailView.as_view(), name="page-detail"),
    path("clients/", ClientListView.as_view(), name="client-list"),
    path("clients/taxonomy/", ClientTaxonomyView.as_view(), name="client-taxonomy"),
    path("events/", EventListView.as_view(), name="event-list"),
    path("events/<slug:slug>/", EventDetailView.as_view(), name="event-detail"),
    path("testimonials/", TestimonialListView.as_view(), name="testimonial-list"),
    path("partners/", PartnerListView.as_view(), name="partner-list"),
    path("legal/<slug:slug>/", LegalDocumentView.as_view(), name="legal-detail"),
    path("occasions/preview/<str:token>/", OccasionPreviewView.as_view(), name="occasion-preview"),
    path("enquiries/", EnquiryCreateView.as_view(), name="enquiry-create"),
    path("leads/", PhoneLeadCreateView.as_view(), name="lead-create"),
    path("reviews/", ReviewCreateView.as_view(), name="review-create"),
    path("reviews/draft/", ReviewDraftView.as_view(), name="review-draft"),
    path("analytics/collect/", CollectView.as_view(), name="analytics-collect"),
    # Documentation
    path("schema/", SpectacularAPIView.as_view(), name="schema"),
    path("docs/", SpectacularSwaggerView.as_view(url_name="api-v1:schema"), name="docs"),
    path("redoc/", SpectacularRedocView.as_view(url_name="api-v1:schema"), name="redoc"),
]

admin.site.site_header = "Software House Solutions"
admin.site.site_title = "SWH CMS"

urlpatterns = [
    # Before admin.site.urls, whose catch-all would otherwise answer this path.
    path(f"{settings.ADMIN_URL}system/", admin.site.admin_view(SystemStatusView.as_view()), name="admin-system-status"),
    path(
        f"{settings.ADMIN_URL}system/media-cleanup/",
        admin.site.admin_view(MediaCleanupView.as_view()),
        name="admin-media-cleanup",
    ),
    path(f"{settings.ADMIN_URL}qr-code/", admin.site.admin_view(QRCodeView.as_view()), name="admin-qr-code"),
    path(f"{settings.ADMIN_URL}qr-code/download/", admin.site.admin_view(QRCodeDownloadView.as_view()), name="admin-qr-code-download"),
    path(settings.ADMIN_URL, admin.site.urls),
    # set_language — the admin's language switcher posts here.
    path("i18n/", include("django.conf.urls.i18n")),
    path("api/v1/", include((api_v1, "api-v1"))),
    # Anything else under /api/ is a 404 in the envelope, never Django's HTML page.
    re_path(r"^api/", ApiNotFoundView.as_view()),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

handler404 = "apps.core.error_views.not_found"
handler500 = "apps.core.error_views.server_error"
