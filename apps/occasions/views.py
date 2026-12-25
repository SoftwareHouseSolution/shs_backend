from apps.core.codes import ResponseCode
from apps.core.schema import api_schema, envelope
from apps.core.views import PublicAPIView
from config.api_responses import ApiResponse

from .selectors import from_preview_token
from .serializers import OccasionSerializer, occasion_payload


class OccasionPreviewView(PublicAPIView):
    """One theme, on or not, for the admin's preview link. Never cached: an editor saves
    and reloads the preview. The themes visitors see come with GET /site/."""

    @api_schema(summary="Preview an occasion theme (signed link from the admin)", responses={200: envelope(OccasionSerializer)}, tags=["site"])
    def get(self, request, token: str):
        return ApiResponse.success(occasion_payload(from_preview_token(token), request), code=ResponseCode.CONTENT_RETRIEVED)
