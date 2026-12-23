"""Limits and headers for every request."""

import logging

from fastapi import HTTPException
from starlette.datastructures import MutableHeaders
from starlette.responses import JSONResponse

log = logging.getLogger("uvicorn.error")

# The largest upload is a 5 MB CSV file.
MAX_BODY_BYTES = 6 * 1024 * 1024

HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Robots-Tag": "noindex, nofollow",  # keep shared invoices out of search engines
    "Cache-Control": "no-store",  # patient data shouldn't stay on a shared clinic computer
}


class Guard:
    """Refuses oversized requests, and turns a crash into a plain error message."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        size = 0
        started = False

        async def limited_receive():
            nonlocal size
            message = await receive()
            size += len(message.get("body", b""))
            if size > MAX_BODY_BYTES:
                raise HTTPException(413, "That's too large to upload (5 MB at most)")
            return message

        async def send_with_headers(message):
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                headers = MutableHeaders(scope=message)
                for name, value in HEADERS.items():
                    headers.setdefault(name, value)
            await send(message)

        try:
            await self.app(scope, limited_receive, send_with_headers)
        except Exception:
            if started:
                raise
            log.exception("%s %s failed", scope["method"], scope["path"])
            response = JSONResponse({"detail": "Something went wrong. Please try again"}, status_code=500)
            await response(scope, receive, send_with_headers)
