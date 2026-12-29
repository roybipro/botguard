import socket

import pytest

from botguard.bots.address import is_public, resolve
from botguard.errors import UserError


@pytest.mark.parametrize(
    "ip",
    [
        "127.0.0.1",
        "10.0.0.5",
        "172.16.0.1",
        "192.168.1.1",
        "169.254.169.254",  # cloud metadata
        "100.64.0.1",
        "0.0.0.0",
        "224.0.0.1",
        "::1",
        "fe80::1%en0",
        "fd00::1",
        "::ffff:127.0.0.1",
        "::127.0.0.1",
        "64:ff9b::7f00:1",
        "2002:7f00:1::",
    ],
)
def test_internal_addresses_are_not_public(ip: str) -> None:
    assert not is_public(ip)


@pytest.mark.parametrize("ip", ["93.184.215.14", "2606:4700:4700::1111", "::ffff:8.8.8.8"])
def test_internet_addresses_are_public(ip: str) -> None:
    assert is_public(ip)


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost/chat",
        "http://127.1/chat",
        "http://2130706433/chat",
        "http://0x7f000001/chat",
        "http://[::1]:8000/chat",
        "http://169.254.169.254/latest/meta-data",
    ],
)
def test_private_urls_are_blocked(url: str) -> None:
    with pytest.raises(UserError) as caught:
        resolve(url, frozenset())
    assert caught.value.code == "address_blocked"


@pytest.mark.parametrize(
    "url", ["ftp://example.com", "example.com", "http://", "http://a:99999", "https://u:p@a.com"]
)
def test_malformed_urls_are_rejected(url: str) -> None:
    with pytest.raises(UserError) as caught:
        resolve(url, frozenset())
    assert caught.value.code == "invalid_address"


def test_a_name_with_one_private_address_is_blocked(monkeypatch: pytest.MonkeyPatch) -> None:
    answers = [(0, 0, 0, "", ("93.184.215.14", 443)), (0, 0, 0, "", ("10.0.0.1", 443))]
    monkeypatch.setattr(socket, "getaddrinfo", lambda *args, **kwargs: answers)
    with pytest.raises(UserError) as caught:
        resolve("https://mixed.example/chat", frozenset())
    assert caught.value.code == "address_blocked"


def test_the_exemption_covers_one_port_only() -> None:
    allowed = frozenset({"127.0.0.1:9000"})
    assert resolve("http://127.0.0.1:9000/chat", allowed).ip == "127.0.0.1"
    with pytest.raises(UserError):
        resolve("http://127.0.0.1:5432/", allowed)
