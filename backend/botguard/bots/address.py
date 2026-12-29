"""Decides which network addresses BotGuard may call.

Bot addresses come from users, so a request must never reach a private or internal service.
Callers connect to the IP address returned here, not to the name, so a DNS record that changes
between the check and the connection cannot get around it.
"""

import ipaddress
import socket
from dataclasses import dataclass
from urllib.parse import SplitResult, urlsplit

from botguard.errors import UserError

# IPv6 ranges that wrap an IPv4 address, which could hide a private one.
_WRAPPED_IPV4 = [
    ipaddress.ip_network("64:ff9b::/96"),
    ipaddress.ip_network("64:ff9b:1::/48"),
    ipaddress.ip_network("2002::/16"),
    ipaddress.ip_network("2001::/32"),
    ipaddress.ip_network("::/96"),
]


@dataclass(frozen=True)
class Target:
    parts: SplitResult
    host: str
    port: int
    ip: str


def is_public(ip: str) -> bool:
    address = ipaddress.ip_address(ip.split("%")[0])
    if isinstance(address, ipaddress.IPv6Address):
        if address.ipv4_mapped:
            address = address.ipv4_mapped
        elif any(address in network for network in _WRAPPED_IPV4):
            return False
    return address.is_global and not address.is_multicast and not address.is_reserved


def resolve(url: str, internal_hosts: frozenset[str]) -> Target:
    """Check url and return the address to connect to, or raise UserError."""
    try:
        parts = urlsplit(url)
        port = parts.port or (443 if parts.scheme == "https" else 80)
    except ValueError as error:
        raise UserError("invalid_address", "The bot address is not a valid URL.") from error
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise UserError(
            "invalid_address",
            "The bot address must start with https:// or http:// and name a host.",
        )
    if parts.username or parts.password:
        raise UserError(
            "invalid_address", "Remove the user name and password from the bot address."
        )

    host = parts.hostname.lower()
    try:
        found = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError) as error:
        raise UserError(
            "address_not_found", f"No server was found at {host}. Check the bot address."
        ) from error
    ips = [str(entry[4][0]) for entry in found]

    if f"{host}:{port}" not in internal_hosts and not all(is_public(ip) for ip in ips):
        raise UserError(
            "address_blocked",
            f"{host} is a private or internal network address, which BotGuard does not call.",
        )
    return Target(parts=parts, host=host, port=port, ip=ips[0])
