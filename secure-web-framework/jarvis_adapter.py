from __future__ import annotations

import os
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .input_guard import inspect_request_target
from .rate_limiter import SlidingWindowRateLimiter
from .security_headers import apply_security_headers


def attach_secure_framework(
    app: FastAPI,
    *,
    max_requests: int | None = None,
    window_seconds: int | None = None,
) -> SlidingWindowRateLimiter:
    limit = max_requests if max_requests is not None else int(os.getenv("SWF_MAX_REQUESTS", "180"))
    window = window_seconds if window_seconds is not None else int(os.getenv("SWF_WINDOW_SECONDS", "60"))
    limiter = SlidingWindowRateLimiter(max_requests=limit, window_seconds=window)
    app.state.rate_limiter = limiter

    @app.middleware("http")
    async def swf_middleware(request: Request, call_next):
        client_ip = request.client.host if request.client else "0.0.0.0"
        path = request.url.path or "/"

        ok_path, reason = inspect_request_target(path)
        if not ok_path:
            resp = JSONResponse({"detail": "Requisicao bloqueada pela guarda de entrada.", "reason": reason}, status_code=400)
            for hk, hv in apply_security_headers().items():
                resp.headers[hk] = hv
            return resp

        allowed, retry_after = limiter.allow(f"{client_ip}:{path.split('/')[1] if len(path.split('/')) > 1 else 'root'}")
        if not allowed:
            resp = JSONResponse({"detail": "Limite de requisicoes excedido."}, status_code=429)
            resp.headers["Retry-After"] = str(retry_after)
            for hk, hv in apply_security_headers().items():
                resp.headers[hk] = hv
            return resp

        response = await call_next(request)
        for hk, hv in apply_security_headers().items():
            response.headers.setdefault(hk, hv)
        return response

    return limiter
