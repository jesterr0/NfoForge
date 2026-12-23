from typing import Any

import niquests

from nfoforge.backend.utils import cancellation


class HttpSession(niquests.Session):
    """Sends nothing more to a tracker once its upload was cancelled."""

    def request(self, method: Any, *args: Any, **kwargs: Any) -> Any:
        if str(method).upper() in {"POST", "PUT", "PATCH"}:
            cancellation.sending()
        return super().request(method, *args, **kwargs)


def new_http_session() -> niquests.Session:
    """Build a niquests Session with HTTP/3 (QUIC) disabled.

    HTTP/3 negotiation has been observed to fail intermittently against some
    tracker servers, and offers no real benefit for NfoForge's request
    pattern (occasional API calls / uploads, not latency-critical traffic).
    Disabling it still allows normal HTTP/2 vs HTTP/1.1 ALPN negotiation per
    server.
    """
    return HttpSession(disable_http3=True)
