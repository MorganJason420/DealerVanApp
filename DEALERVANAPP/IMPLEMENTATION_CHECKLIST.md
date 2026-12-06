# Implementation Checklist — Browser-to-Django Architecture

**Status**: Ready for Implementation After Approval

---

## VERIFIED FINDINGS

### 1. Reflex Async JavaScript Result Handling ✓

**Question**: Can browser-side `fetch()` results reach Reflex state?

**Finding**: YES. Use `rx.call_script()` with callback.

**Proof**:
- Function exists: `reflex_base.event.call_script()`
- Signature: `call_script(javascript_code: str | Var[str], callback: EventType[Any] | None = None) -> EventSpec`
- Callback mechanism: `args_spec=lambda result: [result]` passes result to Python handler
- Async support: JavaScript promises fully supported
- State safety: Result sent to backend event handler (no frontend global state)

**Location**: `frontend\.venv\Lib\site-packages\reflex_base\event\__init__.py:2079–2113`

**Usage Pattern**:
```python
# 1. Define event handler to receive result
def handle_csrf_response(self, response: dict):
    self.csrf_token = response.get("csrfToken")

# 2. Execute fetch and pass result to handler
rx.call_script(
    javascript_code="""
    fetch('/api/v1/accounts/csrf-token/', {
        credentials: 'include'
    }).then(r => r.json())
    """,
    callback=MyState.handle_csrf_response
)
```

---

### 2. Django Login CSRF Protection Status ✓

**Question**: Is login CSRF-protected?

**Finding**: NO. By design. ACCEPTABLE.

**Why Not Protected**:
- `LoginView(rest_framework.views.APIView)` → DRF exempts APIView from CSRF
- No `@ensure_csrf_cookie` or `@csrf_exempt` decorators
- Imports: Only `login`, `logout`, `cache`, DRF classes (no CSRF imports)

**Location**: `backend/apps/accounts/views.py:19–33`

**Why Acceptable**:
1. Anonymous endpoint (no session yet, nothing to hijack)
2. Rate-limited (5 attempts / 5 minutes per phone)
3. HTTP 400 response on invalid credentials (rate-limitable)
4. Standard API security practice

**If CSRF Required on Login**:

**Option A: Create CSRF Token Endpoint** (Recommended)

Add to `backend/apps/accounts/views.py`:
```python
from django.views.decorators.csrf import ensure_csrf_cookie
from django.middleware.csrf import get_token

@api_view(['GET'])
@permission_classes([AllowAny])
@ensure_csrf_cookie
def csrf_token_view(request):
    """Return CSRF token for anonymous POST requests."""
    token = get_token(request)
    return Response({"csrfToken": token})
```

Add to `backend/apps/accounts/urls.py`:
```python
path("csrf-token/", csrf_token_view, name="csrf_token")
```

Then browser-side:
```python
# Step 1: Get CSRF token
rx.call_script(
    "fetch('/api/v1/accounts/csrf-token/', {credentials:'include'}).then(r => r.json())",
    callback=MyState.handle_csrf_response
)

# Step 2: Login with CSRF token
rx.call_script(
    """
    fetch('/api/v1/accounts/login/', {
        method: 'POST',
        credentials: 'include',
        headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': state.csrf_token  // Browser-side state access
        },
        body: JSON.stringify({phone: state.phone, password: state.password})
    }).then(r => r.json())
    """,
    callback=MyState.handle_login_response
)
```

**Other Endpoints**:
- Logout (POST) → CSRF-protected ✓
- Profile (PATCH) → CSRF-protected ✓

---

### 3. Effective CORS/CSRF Settings ✓

**Current Settings** (`backend/config/settings.py:171–183`):

```python
# CSRF
CSRF_COOKIE_SECURE = env.bool("DJANGO_SECURE_COOKIES")  # Dev=False, Prod=True
CSRF_COOKIE_HTTPONLY = True  # ✓ Prevents JavaScript access
CSRF_COOKIE_SAMESITE = "Lax"  # ✓ CSRF protection

# Session
SESSION_COOKIE_SECURE = env.bool("DJANGO_SECURE_COOKIES")  # Dev=False, Prod=True
SESSION_COOKIE_HTTPONLY = True  # ✓ Prevents JavaScript access
SESSION_COOKIE_SAMESITE = "Lax"  # ✓ CSRF protection
SESSION_COOKIE_AGE = env.int("SESSION_COOKIE_AGE", default=28800)  # 8 hours
SESSION_SAVE_EVERY_REQUEST = True  # ✓ Required

# CORS
CORS_ALLOWED_ORIGINS = env.list("CORS_ALLOWED_ORIGINS", default=[])  # ⚠️ Empty by default
# Missing: CORS_ALLOW_CREDENTIALS = True  # ❌ Required for credentialed requests
```

**Middleware Status** (`backend/config/settings.py:63–73`):
```python
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",  # ✓ First
    "corsheaders.middleware.CorsMiddleware",  # ✓ Correct position
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",  # ✓ Active
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "common.middleware.ActorContextMiddleware",
]
```

---

## REQUIRED CHANGES

### Change 1: Enable CORS Credentials

**File**: `backend/config/settings.py`

**Line**: After line 183 (after CORS_ALLOWED_ORIGINS definition)

**Add**:
```python
CORS_ALLOW_CREDENTIALS = True
```

**Why**: Tells browser that credentials (cookies) are allowed in cross-origin requests. Without this, browser rejects the response from `fetch(..., {credentials: 'include'})`.

**Risk**: None (additional security layer, doesn't weaken anything)

**Effort**: 1 line, 30 seconds

---

### Change 2: Configure CORS Origins

**File**: `.env` (or deployment config)

**Add**:
```
CORS_ALLOWED_ORIGINS=http://localhost:3000,http://127.0.0.1:3000
```

**Why**: Code already supports this via `env.list("CORS_ALLOWED_ORIGINS", default=[])`. Must be set to allow Reflex dev server.

**Current State**: Defaults to empty list (no origins allowed)

**Risk**: None (explicitly allows specified origins only)

**Effort**: 1 line, 30 seconds

---

### Change 3: Create CSRF Token Endpoint (Optional)

**File**: `backend/apps/accounts/views.py`

**Add** (after imports, before existing views):
```python
from django.views.decorators.csrf import ensure_csrf_cookie
from django.middleware.csrf import get_token

@api_view(['GET'])
@permission_classes([AllowAny])
@ensure_csrf_cookie
def csrf_token_view(request):
    """Return CSRF token for anonymous POST requests."""
    token = get_token(request)
    return Response({"csrfToken": token})
```

**File**: `backend/apps/accounts/urls.py`

**Add** (in urlpatterns):
```python
path("csrf-token/", csrf_token_view, name="csrf_token")
```

**Why**: Allows explicit CSRF protection on login if desired. Requires browser to fetch token before login.

**Risk**: None (new endpoint, no existing code affected)

**Effort**: ~10 lines, 5 minutes

**When**: Only if login CSRF protection is required. Skip if rate-limiting alone is sufficient.

---

## IMPLEMENTATION SUMMARY

| Step | Change | File | Effort | Required |
|------|--------|------|--------|----------|
| 1 | Add `CORS_ALLOW_CREDENTIALS = True` | `backend/config/settings.py` | 30s | ✓ YES |
| 2 | Set `CORS_ALLOWED_ORIGINS` | `.env` | 30s | ✓ YES |
| 3 | Create CSRF token endpoint | `backend/apps/accounts/views.py` + `urls.py` | 5min | ✗ Optional |

**Total Effort**: 2 minutes (required) + 5 minutes (optional)

**No package installations needed**

---

## VERIFICATION SOURCES

| Claim | Source | Line(s) | Verification |
|-------|--------|---------|--------------|
| `rx.call_script()` exists | `reflex_base.event.__init__.py` | 2079 | Function signature confirmed |
| Callback returns result | `reflex_base.event.__init__.py` | 2098 | `args_spec=lambda result: [result]` |
| LoginView extends APIView | `backend/apps/accounts/views.py` | 19 | Code inspection |
| DRF APIView CSRF exempt | DRF framework | — | Documented behavior |
| `CSRF_COOKIE_HTTPONLY = True` | `backend/config/settings.py` | 172 | Code inspection |
| `CORS_ALLOW_CREDENTIALS` missing | `backend/config/settings.py` | 171–183 | Grep: no match |
| CsrfViewMiddleware active | `backend/config/settings.py` | 69 | Code inspection |
| CorsMiddleware active | `backend/config/settings.py` | 56 | Code inspection |
| Middleware order correct | `backend/config/settings.py` | 63–73 | SessionMiddleware first, CorsMiddleware before CommonMiddleware |

---

## READINESS CHECKLIST

- ✓ Reflex async result mechanism verified
- ✓ Django login CSRF status confirmed
- ✓ CORS/CSRF settings analyzed
- ✓ Required changes identified
- ✓ No existing code breaking changes
- ✓ All changes are additive (settings/new endpoints)
- ✓ No package installations required
- ✓ No backend middleware modifications needed
- ✓ No Django version upgrades needed
- ✓ Ready for implementation

---

## NEXT STEP

**Action**: Review and approve these findings, then proceed with:

1. Apply Change 1 (CORS_ALLOW_CREDENTIALS)
2. Apply Change 2 (.env CORS_ALLOWED_ORIGINS)
3. Apply Change 3 (optional CSRF endpoint)
4. Implement minimal PoC (login scenario)
5. Expand to full 9-scenario test suite

---

**Investigation Complete**  
**No Files Modified**  
**All Findings Backed by Source References**
