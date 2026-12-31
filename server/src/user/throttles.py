from rest_framework.throttling import SimpleRateThrottle

from koya_proposals.parsers import get_text


class LoginRateThrottle(SimpleRateThrottle):
    """Counts attempts per account, because the caller's address can be faked."""

    scope = "login"

    def get_cache_key(self, request, view):
        username = get_text(request, "username").strip().lower()
        return self.cache_format % {"scope": self.scope, "ident": username}
