import logging

from rest_framework.exceptions import Throttled, ValidationError
from rest_framework.response import Response
from rest_framework.views import exception_handler

from proposal.services.errors import ServiceError
from proposal.services.events import new_reference

logger = logging.getLogger(__name__)


def json_exception_handler(error, context) -> Response:
    """Give every failure the same shape: {"error": "...", "reference"?: "..."}."""
    if isinstance(error, ServiceError):
        data = dict(error=error.message, **error.data)
        if error.reference:
            data["reference"] = error.reference
        return Response(data=data, status=error.status)

    response = exception_handler(error, context)
    if response is None:
        reference = new_reference()
        logger.exception("Unexpected error [%s]", reference, exc_info=error)
        return Response(
            data=dict(
                error="Something went wrong on our side. Please try again.",
                reference=reference,
            ),
            status=500,
        )
    if isinstance(error, ValidationError) and isinstance(response.data, dict):
        response.data = dict(
            error="Please check the highlighted fields.", fields=response.data
        )
    elif isinstance(error, Throttled):
        seconds = max(1, int(error.wait or 60))
        unit = "second" if seconds == 1 else "seconds"
        response.data = dict(error=f"Too many attempts. Try again in {seconds} {unit}.")
    else:
        detail = getattr(error, "detail", None) or "Not found."
        response.data = dict(error=str(detail))
    return response
