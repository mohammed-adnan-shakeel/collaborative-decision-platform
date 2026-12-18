"""Trusted-proxy handling.

When running behind Cloud Run (Google Global LB / ingress), the peer address
is the proxy and the true client IP is in X-Forwarded-For. We only trust the
XFF header when the peer is in the configured trusted-proxy list.
"""

import ipaddress

from starlette.requests import Request

from app.core.config import get_settings


def get_client_ip(request: Request) -> str:
    s = get_settings()
    peer = request.client.host if request.client else "unknown"

    if s.trusted_proxies:
        try:
            peer_addr = ipaddress.ip_address(peer)
            trusted = any(
                peer_addr in ipaddress.ip_network(cidr, strict=False)
                for cidr in s.trusted_proxies
            )
        except ValueError:
            trusted = False

        if trusted:
            xff = request.headers.get("x-forwarded-for", "")
            if xff:
                return xff.split(",")[0].strip()

    return peer