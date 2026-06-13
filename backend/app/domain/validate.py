import re
import socket
from urllib.parse import urlparse

# syntactic domain check - 1+ labels, valid chars, total length <= 253.
_DOMAIN_RE = re.compile(
    r"^(?=.{1,253}$)(?!-)[A-Za-z0-9-]{1,63}(?:\.[A-Za-z0-9-]{1,63})+$"
)


class DomainError(ValueError):
    """raised when a domain is malformed or does not resolve"""


def _normalize(raw: str) -> str:
    raw = raw.strip().lower()
    if "://" in raw:
        raw = urlparse(raw).netloc or raw
    raw = raw.split("/")[0]  # drop any path
    raw = raw.split("@")[-1]  # drop any user/email prefix
    if raw.startswith("www."):
        raw = raw[4:]
    return raw


def _resolves(host: str) -> bool:
    """True if the host has a DNS A/AAAA record. Patched in tests."""
    try:
        socket.getaddrinfo(host, None)
        return True
    except socket.gaierror:
        return False


def validate_domain(raw: str) -> str:
    """Normalize and validate a company domain

    Two checks
      1. Syntactic  -> malformed input fails loud (no agent run so no tokens burned)
      2. DNS A-record resolution -> a dead/parked domain basically non-resolving fails loud,
         so we never fabricate a company for a domain we cannot research.

    NB - domain that resolves but has thin web content is NOT a validation failure -
    that is the "near invisible company" case the agent handles downstream.
    """
    host = _normalize(raw)
    if not _DOMAIN_RE.match(host):
        raise DomainError(f"'{raw}' is not a valid domain")
    if not _resolves(host):
        raise DomainError(f"'{host}' does not resolve (dead or parked domain)")
    return host
