# General services 0.5.0

[فارسی](fa/SERVICES.md) · [Home](../README.md)

Apply the Git patch to a clean 0.4.0 checkout. No extra Python dependencies are required. Existing features and DATABASE_URL continue to work. All new services are disabled by default. Merge required flags into one FEATURES list in .env and restart the API and worker. Use SQLite 3.35+.

```dotenv
FEATURES=["accounts","cache","files","audit","notifications","rate_limit"]
OPEN_REGISTRATION=false
SERVICES_PATH=.arx-services.sqlite3
ACCESS_SECONDS=900
SESSION_SECONDS=604800
REQUESTS_PER_MINUTE=120
AUTH_PER_MINUTE=20
FILE_LIMIT=5242880
```

## User accounts

For a disposable local trial only, enable OPEN_REGISTRATION=true in a single-tenant app. Run the server, then run the requests in a separate terminal. Assign the login response's access_token to ACCESS_TOKEN before /me. The displayed password is for the local demo only. Use HTTPS for deployed systems.

```bash
uvicorn api_server:app --host 127.0.0.1 --port 8000
```

```bash
base=http://127.0.0.1:8000/api/v1/auth
curl -X POST "$base/register" -H 'Content-Type: application/json' -d '{"username":"demo","password":"demo-local-only-8291"}'
curl -X POST "$base/login" -H 'Content-Type: application/json' -d '{"username":"demo","password":"demo-local-only-8291"}'
curl "$base/me" -H "Authorization: Bearer $ACCESS_TOKEN"
```

| HTTP | /api/v1/auth | JSON | Bearer |
| --- | --- | --- | --- |
| POST | /register | username, password | — |
| POST | /login | username, password | — |
| POST | /refresh | refresh_token | — |
| GET | /me | — | ✓ |
| POST | /logout | — | ✓ |
| POST | /logout-all | — | ✓ |
| POST | /password | password, new_password | ✓ |
| POST | /reset | token, new_password | — |

Registration defaults to off and cannot be enabled with tenancy. Usernames are globally unique, case insensitive, 3–128 ASCII letters, digits or ._@+-. Passwords are 12–256 characters, stored with salted scrypt. Registration gives no roles. Login returns opaque access_token, refresh_token, token_type and expires_in in seconds. Refresh replaces both secrets atomically. Serialize refresh requests per session. The absolute session limit does not slide. Logout affects one session, logout-all affects all for that user. Password changes, resets, disabling a user and changing roles invalidate every session and reset secret.

For trusted server code only, use await app.state.accounts.create(username, password, org="acme", roles=("editor",)) with tenancy, rbac and ROLE_PERMISSIONS configured. Omit org without tenancy. Verify membership before provisioning. Administrative calls set_active(uid, False), set_roles(uid, ("editor",)) and reset_token(uid) are asynchronous. Deliver the single-use 15-minute reset secret privately to a verified owner. The product supplies verification and delivery. Never return reset secrets publicly. Service tokens still use auth and AUTH_TOKENS. The auth URL prefix is reserved. Protect business endpoints with require_permission as appropriate.

## Module services

Pass a Principal from Depends(require_principal) and derive owner IDs server-side. Under tenancy use authenticated module routes or tenant-aware jobs. Do not expose service handles through public endpoints.

```python
async def example(request, user):
    services = request.app.state
    uid = user.subject
    await services.cache.set(uid + ":summary", "ready", ttl=60)
    value = await services.cache.get(uid + ":summary")
    await services.cache.delete(uid + ":summary")
    key = await services.files.put(uid, b"example")
    data = await services.files.get(uid, key)
    await services.files.delete(uid, key)
    message = await services.notifications.send(uid, "Ready")
    inbox = await services.notifications.list(uid)
    await services.notifications.mark_read(uid, message)
    await services.audit.record(uid, "summary.viewed")
    return value, data, inbox
```

Cache values are text up to 1 MiB. Expired entries are hidden and cleared on writes. Files are private byte blobs with generated IDs and a default 5 MiB limit. Validate uploads and restrict request sizes before buffering. Notifications are in-app only. Inbox.list and audit.recent return up to 100 newest rows with optional before=<id> pagination. Limit audit access to authorized operators. HTTP audit records method, route template, status, time and resolved principal. Unauthenticated events, including login, go into the global anonymous scope. No request bodies are recorded. Custom event names must contain no secrets.

Fixed one-minute windows apply per client IP. Account POST requests have an independent limit even without rate_limit. Configure trusted proxy forwarding. Health probes bypass these services. HTTP 429 includes Retry-After. For one-host use only, keep SERVICES_PATH in a private persistent directory outside the web root. The production Compose volume includes the services database. Keep API and worker paths identical. Plan backups, cleanup and restore testing. Audit rows are not tamper-proof. No external storage, SMS or email transport is included. To roll back, stop workers, restore the previous code and configuration, and preserve the SQLite database separately. Do not mix tenancy modes or products in the same file.
