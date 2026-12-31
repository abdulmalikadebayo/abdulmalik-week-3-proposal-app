import re

from rest_framework.exceptions import ParseError
from rest_framework.parsers import JSONParser
from rest_framework.request import Request

# PostgreSQL cannot store a null character, and half a surrogate pair is not text.
UNSTORABLE = re.compile(r"[\x00\ud800-\udfff]")


def clean_text(value: str) -> str:
    return UNSTORABLE.sub("", value)


def _clean(value):
    if isinstance(value, str):
        return clean_text(value)
    if isinstance(value, list):
        return [_clean(item) for item in value]
    if isinstance(value, dict):
        return {_clean(key): _clean(item) for key, item in value.items()}
    return value


class SafeJSONParser(JSONParser):
    """Accepts only JSON objects and drops characters the database refuses."""

    def parse(self, stream, media_type=None, parser_context=None):
        data = super().parse(stream, media_type, parser_context)
        if not isinstance(data, dict):
            raise ParseError("Send a JSON object.")
        return _clean(data)


def get_text(request: Request, name: str) -> str:
    """Read an optional text field. Anything that is not text is refused."""
    value = request.data.get(name)
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ParseError(f"{name} must be text.")
    return clean_text(value)
