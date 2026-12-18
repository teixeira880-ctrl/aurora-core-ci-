from fastapi.responses import JSONResponse


class ApiError(Exception):
    def __init__(self, status, code, message, headers=None, etype=None):
        self.status, self.code, self.message, self.headers, self.etype = status, code, message, headers or {}, etype


def _etype(status):
    return {400: "invalid_request_error", 401: "authentication_error", 403: "permission_error", 404: "not_found_error",
            408: "timeout", 413: "request_too_large", 422: "invalid_request_error", 429: "rate_limit_error",
            503: "overloaded_error", 504: "timeout"}.get(status, "server_error")


def render(e: ApiError, style="openai"):
    """Contract errors. Never 402 and never the words quota/billing/credit."""
    t = e.etype or _etype(e.status)
    if style == "anthropic":
        body = {"type": "error", "error": {"type": t, "message": e.message}}
    else:
        body = {"error": {"message": e.message, "type": t, "param": None, "code": e.code}}
    return JSONResponse(body, status_code=e.status, headers=e.headers)


def overloaded(retry=10, layer=None):
    """layer (observability, additive header): which admission point refused, e.g. gateway-lane:heavy or core-guardian."""
    h = {"Retry-After": str(retry)}
    if layer: h["X-Aurora-Busy-Layer"] = layer
    return ApiError(503, "server_overloaded", "Server busy, retry later", h)
