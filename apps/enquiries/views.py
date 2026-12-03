from django.db.models import F
from django.utils import timezone
from django.utils.translation import get_language
from rest_framework.throttling import AnonRateThrottle, ScopedRateThrottle

from apps.core.codes import ResponseCode
from apps.core.schema import ERROR_400_VALIDATION, ERROR_409, ERROR_415, api_schema, envelope
from apps.core.views import PublicAPIView
from apps.site_config.models import SiteSettings
from config.api_responses import ApiResponse

from .models import Enquiry, PhoneLead
from .phone import normalise_phone
from .serializers import (
    EnquiryCreateSerializer,
    EnquiryReceiptSerializer,
    PhoneLeadCreateSerializer,
    PhoneLeadReceiptSerializer,
)
from .services import EnquiryInput, EnquiryService


class EnquiryCreateView(PublicAPIView):
    throttle_scope = "enquiries"
    service_factory = staticmethod(EnquiryService.from_settings)

    def get_throttles(self):
        # The tight per-hour budget is for submissions only; any other method should get
        # its honest 405, not spend (or be refused by) the submission allowance.
        if self.request.method == "POST":
            return [AnonRateThrottle(), ScopedRateThrottle()]
        return [AnonRateThrottle()]

    @api_schema(
        summary="Send an enquiry from the contact form",
        request=EnquiryCreateSerializer,
        responses={
            201: envelope(EnquiryReceiptSerializer),
            400: ERROR_400_VALIDATION,
            409: ERROR_409,
            415: ERROR_415,
        },
        tags=["enquiries"],
    )
    def post(self, request):
        serializer = EnquiryCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        if serializer.is_bot:
            # Indistinguishable from success so the bot learns nothing; nothing is stored.
            receipt = EnquiryReceiptSerializer(Enquiry(created_at=timezone.now())).data
            return ApiResponse.created(receipt, code=ResponseCode.ENQUIRY_CREATED)

        data = {k: v for k, v in serializer.validated_data.items() if k != "website"}
        enquiry = self.service_factory().submit(EnquiryInput(**data), language=get_language())
        return ApiResponse.created(EnquiryReceiptSerializer(enquiry).data, code=ResponseCode.ENQUIRY_CREATED)


class PhoneLeadCreateView(PublicAPIView):
    """The QR landing page: a visitor leaves a phone number and is sent on to the company
    profile. The destination comes from Site settings and is returned here, never read from
    the request, so the page cannot be turned into an open redirect."""

    throttle_scope = "leads"

    def get_throttles(self):
        if self.request.method == "POST":
            return [AnonRateThrottle(), ScopedRateThrottle()]
        return [AnonRateThrottle()]

    @staticmethod
    def destination() -> str:
        url = SiteSettings.objects.filter(pk=SiteSettings.SINGLETON_PK).values_list("qr_redirect_url", flat=True).first()
        return url or "/customers"

    @api_schema(
        summary="Leave a phone number on the QR page",
        request=PhoneLeadCreateSerializer,
        responses={201: envelope(PhoneLeadReceiptSerializer), 400: ERROR_400_VALIDATION, 415: ERROR_415},
        tags=["enquiries"],
    )
    def post(self, request):
        serializer = PhoneLeadCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        receipt = {"redirect": self.destination()}
        if serializer.is_bot:
            return ApiResponse.created(receipt, code=ResponseCode.LEAD_RECEIVED)

        data = serializer.validated_data
        lead, created = PhoneLead.objects.get_or_create(
            phone=normalise_phone(data["phone"]),
            defaults={"phone_as_typed": data["phone"], "language": get_language(), "source": data["source"]},
        )
        if not created:
            # Scanned again: one row per person, with the visits counted.
            PhoneLead.objects.filter(pk=lead.pk).update(visits=F("visits") + 1, last_visit_at=timezone.now())
        return ApiResponse.created(receipt, code=ResponseCode.LEAD_RECEIVED)
