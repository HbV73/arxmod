from fastapi import FastAPI, Request
from starlette._utils import get_route_path
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from kernel.config import Settings
from kernel.security import Authenticator

from .accounts import Accounts
from .local import Audit, Cache, Files, Inbox, Local, throttle

FEATURES = {"accounts", "cache", "files", "audit", "notifications", "rate_limit"}


def install(app: FastAPI, s: Settings, provider: Authenticator | None):
    if not FEATURES.intersection(s.features):
        return provider
    db = Local(s.services_path, "tenancy" in s.features)
    app.state.local = db
    if "cache" in s.features:
        app.state.cache = Cache(db)
    if "files" in s.features:
        app.state.files = Files(db, s.file_limit)
    if "notifications" in s.features:
        app.state.notifications = Inbox(db)
    if "audit" in s.features:
        app.state.audit = Audit(db)
    if "accounts" in s.features:
        accounts = Accounts(db, s)
        app.state.accounts = accounts

        async def authenticate(request: Request):
            user = await accounts.authenticate(request)
            if user is None and provider:
                user = await provider(request)
            return user

        return authenticate
    return provider


class ServiceMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, settings: Settings):
        super().__init__(app)
        self.settings = settings

    async def dispatch(self, request: Request, call_next):
        s = self.settings
        path = get_route_path(request.scope)
        if path in {"/live", "/ready", "/health"}:
            return await call_next(request)
        state = request.app.state
        account = "accounts" in s.features and path.startswith("/api/v1/auth/")
        wait = 0
        if "rate_limit" in s.features or account:
            ip = request.client.host if request.client else "unknown"
            if "rate_limit" in s.features:
                wait = await throttle(state.local, "api:" + ip, s.requests_per_minute)
            if account and not wait and request.method == "POST":
                wait = await throttle(state.local, "auth:" + ip, s.auth_per_minute)
        response = None
        try:
            if wait:
                response = JSONResponse(
                    {"status": False, "code": 429, "message": "Too many requests"},
                    status_code=429,
                    headers={"Retry-After": str(wait)},
                )
            else:
                response = await call_next(request)
            if account:
                response.headers["Cache-Control"] = "no-store"
            return response
        finally:
            if "audit" in s.features:
                user = getattr(request.state, "principal", None)
                route = getattr(request.scope.get("route"), "path", "unmatched")
                status = response.status_code if response else 500
                await state.audit._write(
                    (user.tenant or "") if user else "",
                    user.subject if user else "anonymous",
                    f"{request.method} {route} {status}",
                )
