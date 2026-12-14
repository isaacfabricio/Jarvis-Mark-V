from __future__ import annotations

DEFAULT_SECURITY_HEADERS: dict[str, str] = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "X-XSS-Protection": "0",
    "Cache-Control": "no-store",
    "Content-Security-Policy": "default-src 'self' 'unsafe-inline' 'unsafe-eval' data: blob: ws: wss: http://127.0.0.1:* http://localhost:*;",
}


def apply_security_headers(headers: dict[str, str] | None = None) -> dict[str, str]:
    merged = dict(DEFAULT_SECURITY_HEADERS)
    if headers:
        for k, v in headers.items():
            if k and v is not None:
                merged[str(k)] = str(v)
    return merged
