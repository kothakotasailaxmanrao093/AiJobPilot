"""Work out the real client IP behind reverse proxies.

Each trusted proxy appends the address it received the request from to
`X-Forwarded-For`. Entries further left were written by the client and can be
forged, so we count `trusted_proxy_hops` entries from the right and ignore the
rest. With 0 hops the socket peer is used and the header is ignored entirely.

Typical values: 0 locally; 1 when only Render's proxy sits in front of the API;
2 when browsers reach the API through Vercel's rewrite and then Render.
"""

from starlette.requests import Request


def resolve_client_ip(request: Request, trusted_proxy_hops: int) -> str | None:
    peer_ip = request.client.host if request.client else None
    if trusted_proxy_hops <= 0:
        return peer_ip

    forwarded_for = request.headers.get("x-forwarded-for", "")
    addresses = [address.strip() for address in forwarded_for.split(",") if address.strip()]
    if len(addresses) < trusted_proxy_hops:
        # Fewer entries than proxies we expect: the leftmost one is the best we have.
        return addresses[0] if addresses else peer_ip
    return addresses[-trusted_proxy_hops]
