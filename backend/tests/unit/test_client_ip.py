from starlette.requests import Request

from app.core.client_ip import resolve_client_ip


def _request(forwarded_for: str | None, peer: str = "10.0.0.1") -> Request:
    headers = [(b"x-forwarded-for", forwarded_for.encode())] if forwarded_for else []
    return Request({"type": "http", "headers": headers, "client": (peer, 1234)})


def test_zero_hops_uses_socket_peer_and_ignores_header() -> None:
    assert resolve_client_ip(_request("1.1.1.1"), trusted_proxy_hops=0) == "10.0.0.1"


def test_one_hop_takes_the_rightmost_entry() -> None:
    assert (
        resolve_client_ip(_request("6.6.6.6, 203.0.113.7"), trusted_proxy_hops=1) == "203.0.113.7"
    )


def test_two_hops_ignore_a_forged_leftmost_entry() -> None:
    forged = "6.6.6.6, 203.0.113.7, 76.76.21.21"
    assert resolve_client_ip(_request(forged), trusted_proxy_hops=2) == "203.0.113.7"


def test_short_header_falls_back_to_leftmost_entry() -> None:
    assert resolve_client_ip(_request("203.0.113.7"), trusted_proxy_hops=2) == "203.0.113.7"


def test_missing_header_falls_back_to_peer() -> None:
    assert resolve_client_ip(_request(None), trusted_proxy_hops=2) == "10.0.0.1"
