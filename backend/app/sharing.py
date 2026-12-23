"""Expiring links to a single invoice or credit note PDF, for sending by WhatsApp.

A link carries the document's kind, id and expiry, signed with SHARE_SECRET, so
it can't be changed to open another document and stops working after it expires.
"""

import base64
import hashlib
import hmac
import time

from app.config import settings

LINK_DAYS = 30
KINDS = ("invoices", "credit-notes")


class InvalidLink(Exception):
    pass


def _signature(kind: str, doc_id: int, expires: int) -> str:
    message = f"{kind}:{doc_id}:{expires}".encode()
    digest = hmac.new(settings.share_secret.encode(), message, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest).decode().rstrip("=")


def make_token(kind: str, doc_id: int, now: int | None = None) -> tuple[str, int]:
    if not settings.share_secret:
        raise RuntimeError("SHARE_SECRET is not set")
    expires = (now or int(time.time())) + LINK_DAYS * 24 * 3600
    return f"{doc_id}.{expires}.{_signature(kind, doc_id, expires)}", expires


def read_token(kind: str, token: str, now: int | None = None) -> int:
    """The document id in a valid, unexpired link."""
    if not settings.share_secret or kind not in KINDS:
        raise InvalidLink
    try:
        doc_id, expires, signature = token.split(".")
        doc_id, expires = int(doc_id), int(expires)
    except ValueError as error:
        raise InvalidLink from error
    if not hmac.compare_digest(signature, _signature(kind, doc_id, expires)):
        raise InvalidLink
    if expires < (now or int(time.time())):
        raise InvalidLink
    return doc_id
