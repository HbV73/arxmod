import hashlib
import time
from contextvars import ContextVar

from fastapi import HTTPException, Request

from kernel.config import Settings
from kernel.persistence.factory import PortableStore, checked
from kernel.security import Principal

tenant: ContextVar[str | None] = ContextVar("tenant", default=None)


def current_tenant() -> str:
    value = tenant.get()
    if not value:
        raise HTTPException(403, "Tenant required")
    return value


class TenantStore(PortableStore):
    """Dedicated namespace; never fall back to pre-tenancy records."""

    @staticmethod
    def scoped(key: str) -> str:
        return "t4:" + hashlib.sha256(f"{current_tenant()}/{checked(key)}".encode()).hexdigest()

    async def get(self, key: str) -> str | None:
        return await super().get(self.scoped(key))

    async def put(self, key: str, value: str) -> None:
        await super().put(self.scoped(key), value)

    async def delete(self, key: str) -> bool:
        return await super().delete(self.scoped(key))


def token_provider(settings: Settings):
    async def authenticate(request: Request) -> Principal | None:
        headers = request.headers.getlist("authorization")
        if len(headers) != 1:
            return None
        scheme, _, token = headers[0].partition(" ")
        if scheme.lower() != "bearer" or not 32 <= len(token) <= 512 or not token.isascii():
            return None
        record = settings.auth_tokens.get(hashlib.sha256(token.encode()).hexdigest())
        if not record or record.expires_at <= time.time():
            return None
        permissions = frozenset(p for role in record.roles for p in settings.role_permissions[role])
        return Principal(record.subject, permissions, record.tenant, record.roles)

    return authenticate
