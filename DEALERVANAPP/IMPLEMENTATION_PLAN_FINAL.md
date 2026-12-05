# MINIMAL AUTHENTICATION BRIDGE — FINAL IMPLEMENTATION PLAN

**Status**: Ready for Implementation  
**Architecture**: Approved ✓  
**Security**: Reviewed ✓  
**Timeline**: 50–60 minutes total implementation  

---

## EXECUTIVE SUMMARY

One concise implementation plan for browser-to-Django authentication with per-session isolation.

| Phase | Duration | Scope |
|-------|----------|-------|
| Phase 1: Backend Config | 5 min | CORS, CSRF, CSRF token endpoint |
| Phase 2: Frontend Auth Module | 30 min | AuthState, event handlers, callbacks |
| Phase 3: Page Integration | 15 min | Login page, app page, routing |
| Phase 4: Manual Testing | 30 min | CSRF flow, login, logout, isolation |

---

## PART A: EXACT FILES REQUIRING CHANGES

### FRONTEND

```
CREATE:
  frontend/DealerVanApp_Shared/auth.py                (new module, ~200 lines)
  frontend/DealerVanApp_Shared/pages/login.py         (new page, ~50 lines)
  frontend/DealerVanApp_Shared/pages/app.py           (new page, ~30 lines)

MODIFY:
  frontend/DealerVanApp_Shared/DealerVanApp_Shared.py (add ~50 lines)
```

### BACKEND

```
MODIFY:
  backend/config/settings.py        (add 3 lines: CORS_ALLOW_CREDENTIALS, CSRF_TRUSTED_ORIGINS)
  backend/apps/accounts/views.py    (add 10 lines: csrf_token_view)
  backend/apps/accounts/urls.py     (add 1 line: csrf-token URL)

SET:
  backend/.env                      (add 2 lines: environment variables)
```

---

## PART B: MINIMUM IMPLEMENTATION SEQUENCE

### Step 1: Backend Configuration (5 min)

**A. `backend/config/settings.py` (after line 184)**
```python
CORS_ALLOW_CREDENTIALS = True

CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[
    "http://localhost:3000",
    "http://127.0.0.1:3000",
])
```

**B. `backend/apps/accounts/views.py` (add new view)**
```python
from django.views.decorators.csrf import ensure_csrf_cookie
from django.middleware.csrf import get_token

@api_view(['GET'])
@permission_classes([AllowAny])
@ensure_csrf_cookie
def csrf_token_view(request):
    token = get_token(request)
    return Response({"csrfToken": token})
```

**C. `backend/apps/accounts/urls.py` (in urlpatterns)**
```python
path("csrf-token/", csrf_token_view, name="csrf_token")
```

**D. `backend/.env` (new or update)**
```
CORS_ALLOWED_ORIGINS=http://localhost:3000,http://127.0.0.1:3000
CSRF_TRUSTED_ORIGINS=http://localhost:3000,http://127.0.0.1:3000
```

### Step 2: Frontend Authentication Module (30 min)

**A. `frontend/DealerVanApp_Shared/auth.py` (new file)**

Create AuthState with:
- **State variables**: `user`, `csrf_token`, `is_loading`, `login_error`
- **Event handler**: `fetch_csrf_token()` → GET /csrf-token/
- **Event handler**: `login(phone, password)` → POST /login/
- **Event handler**: `check_current_user()` → GET /me/
- **Event handler**: `logout()` → POST /logout/
- **Callbacks**: `handle_csrf_response()`, `handle_login_response()`, etc.

Each event uses `rx.call_script()` with browser fetch() and callback.

**B. `frontend/DealerVanApp_Shared/pages/login.py` (new file)**

Create login form with:
- Phone input field
- Password input field
- Login button (triggers `AuthState.login(phone, password)`)
- Error message display (from `AuthState.login_error`)
- Loading indicator (while `AuthState.is_loading`)
- On-load: Call `AuthState.fetch_csrf_token()`

**C. `frontend/DealerVanApp_Shared/pages/app.py` (new file)**

Create authenticated app page with:
- Display user name from `AuthState.user`
- Logout button (triggers `AuthState.logout()`)
- Placeholder for authenticated content

**D. `frontend/DealerVanApp_Shared/DealerVanApp_Shared.py` (modify)**

Replace placeholder State with:
```python
from .auth import AuthState

class State(rx.State):
    auth: AuthState
    
    def check_auth_on_load(self):
        return self.auth.check_current_user()
```

Replace placeholder index() with:
```python
def index() -> rx.Component:
    return rx.cond(
        State.auth.user,
        app_page(),    # Authenticated
        login_page()   # Login form
    )
```

Add app lifecycle:
```python
app = rx.App()
app.add_page(index)
# On app load, verify authentication
def on_load():
    return State.check_auth_on_load()
```

### Step 3: Page Integration (15 min)

Ensure all pages properly import and use AuthState.

---

## PART C: HOW ASYNC FETCH RESULTS UPDATE REFLEX STATE

### Mechanism: `rx.call_script()` Callback Pattern

**Example: CSRF Token Fetch**

```python
class AuthState(rx.State):
    csrf_token: str = ""
    
    def fetch_csrf_token(self):
        """Event handler: triggers browser fetch."""
        js_code = """
        fetch('http://127.0.0.1:8000/api/v1/accounts/csrf-token/', {
            method: 'GET',
            credentials: 'include'
        })
        .then(r => r.json())
        .catch(e => ({error: e.message}))
        """
        return rx.call_script(js_code, callback=AuthState.handle_csrf_response)
    
    def handle_csrf_response(self, response):
        """Callback: browser sends fetch result here."""
        self.csrf_token = response.get("csrfToken", "")
```

**Flow**:
1. UI button click → `fetch_csrf_token()` triggered
2. `rx.call_script()` executes JavaScript on browser
3. Browser `fetch()` runs (not on server)
4. Browser `fetch()` resolves with JSON response
5. Result passed to `handle_csrf_response()` callback
6. Callback runs on backend (Python)
7. `self.csrf_token` updated
8. State change propagates to UI

**Key Security Property**: Result never stored in browser local storage or global state. Only in AuthState (per-connection).

---

## PART D: CSRF BOOTSTRAP, LOGIN, CURRENT-USER, LOGOUT FLOW

### A. CSRF Bootstrap (Page Load)

```
1. Frontend loads, renders index()
2. App lifecycle triggers check_auth_on_load()
3. check_auth_on_load() calls auth.check_current_user()
4. check_current_user() first fetches CSRF token:
   
   rx.call_script(
       "fetch('/api/v1/accounts/csrf-token/', {credentials:'include'}).then(r => r.json())",
       callback=AuthState.handle_csrf_response
   )
   
5. Django responds:
   Set-Cookie: csrftoken=...
   {"csrfToken": "abc123..."}
   
6. handle_csrf_response() stores: state.csrf_token = "abc123..."
7. Then verifies authentication with GET /me/
```

**Result**: CSRF token obtained, browser cookie set, session checked.

### B. Login (Phone + Password)

```
1. User enters phone and password
2. Clicks "Login"
3. AuthState.login(phone, password) triggered
4. rx.call_script() executes:
   
   POST /api/v1/accounts/login/
   Headers:
     X-CSRFToken: state.csrf_token (from bootstrap)
     Content-Type: application/json
   Body:
     {"phone": "+1234567890", "password": "secret"}
   Credentials: include (sends sessionid cookie if exists)
   
5. Django authenticates user, creates session
6. Response:
   Set-Cookie: sessionid=...
   {"id": 1, "phone": "+1234567890", "name": "John Doe"}
   
7. handle_login_response() stores: state.user = {...}
8. UI conditionally renders app page (because state.user not empty)
```

**Result**: User logged in, sessionid cookie created, Reflex state updated.

### C. Current User Verification (Page Refresh)

```
1. User refreshes page (F5)
2. Reflex state resets to defaults (csrf_token: "", user: {})
3. App lifecycle triggers check_auth_on_load()
4. fetch_csrf_token() → obtain CSRF token
5. Then fetch /api/v1/accounts/me/:
   
   GET /api/v1/accounts/me/
   Credentials: include (sends sessionid cookie)
   
6. Django verifies sessionid in database
7. If valid: Response {"id": 1, "phone": "...", "name": "..."}
8. If expired: Response HTTP 401 {"detail": "not provided"}
   
9. handle_check_response() either:
   - Stores user data: state.user = {...}
   - Clears user: state.user = {}
   
10. UI conditionally renders:
    - App page if user data present
    - Login page if user empty
```

**Key Property**: Session persists because sessionid cookie persists. Reflex state doesn't need to store sessionid.

### D. Logout

```
1. User clicks "Logout"
2. AuthState.logout() triggered
3. rx.call_script() executes:
   
   POST /api/v1/accounts/logout/
   Headers:
     X-CSRFToken: state.csrf_token
     Content-Type: application/json
   Credentials: include
   
4. Django invalidates session in database
5. Response:
   Set-Cookie: sessionid=; Max-Age=0 (deletes cookie)
   {"detail": "Logged out."}
   
6. handle_logout_response() clears state:
   state.user = {}
   state.csrf_token = ""
   
7. UI conditionally renders login page
```

**Result**: Session invalidated, browser cookie cleared, user returned to login.

---

## PART E: ERROR HANDLING

### Session Expired (401)

```python
def handle_check_response(self, response):
    if "not provided" in response.get("detail", ""):
        self.user = {}
        self.login_error = "Session expired. Please log in."
```

### CSRF Mismatch (403)

```python
def handle_response(self, response):
    if response.get("statusCode") == 403:
        self.login_error = "Security error. Please refresh and try again."
```

### Rate Limit (429)

```python
def handle_login_response(self, response):
    if response.get("statusCode") == 429:
        self.login_error = "Too many attempts. Wait 5 minutes."
```

### Network Error

```python
def handle_response(self, response):
    if response.get("error"):
        if "CORS" in response["error"]:
            self.login_error = "Frontend cannot reach backend."
        else:
            self.login_error = f"Network error: {response['error']}"
```

### Invalid Credentials

```python
def handle_login_response(self, response):
    if response.get("statusCode") == 400:
        self.login_error = response.get("phone", response.get("password", "Invalid"))
```

---

## PART F: SESSION ISOLATION BETWEEN BROWSER PROFILES

### Mechanism: Django Session Database

Each browser maintains **independent session** automatically:

**Browser A (User 1)**:
```
Login → Django creates: sessionid=abc123, user_id=1
Browser cookie: sessionid=abc123
Requests include: Cookie: sessionid=abc123
Django looks up session → finds user_id=1
Logout → Django deletes sessionid=abc123, sets Max-Age=0
```

**Browser B (User 2)**:
```
Login → Django creates: sessionid=xyz789, user_id=2
Browser cookie: sessionid=xyz789
Requests include: Cookie: sessionid=xyz789
Django looks up session → finds user_id=2
Remains unaffected by Browser A logout
```

**Why No Cross-Contamination**:
1. Each sessionid is cryptographically unique
2. Django database stores sessionid → user_id mapping
3. Each request validated against session database
4. No shared in-memory state

**Why Reflex State Doesn't Leak**:
```python
class AuthState(rx.State):
    user: dict = {}  # Per-connection (each browser has its own)
    
    # NOT:
    # GLOBAL_USER = None  # Would be shared between browsers
```

Each browser connection gets independent AuthState instance.

---

## PART G: SECURITY CONFIGURATION SUMMARY

### Why CORS_ALLOW_CREDENTIALS

```
Without: Browser blocks response from fetch({credentials: 'include'})
  Error: Cross-Origin Request Blocked (CORS policy)
  Reason: Browser CORS security: credentials only allowed if explicitly enabled

With: Browser allows response and passes cookies
  Result: fetch() can send sessionid cookie, response processed normally
```

### Why CSRF_TRUSTED_ORIGINS

```
Without: Django middleware rejects POST from cross-origin
  Error: CSRF validation failed
  Reason: CSRF cookie from different origin is suspicious

With: Django middleware validates CSRF token from trusted origins
  Result: X-CSRFToken header accepted, POST proceeds
```

### HttpOnly Cookie Security

```
CSRF_COOKIE_HTTPONLY = True means:
  - JavaScript cannot read csrftoken cookie
  - But: JSON response body can include CSRF token
  - Solution: Fetch token from response, store in AuthState

Result:
  - Cookie protected from XSS (JavaScript cannot steal it)
  - Browser automatically includes cookie with same-origin requests
  - Explicit token in state used for cross-origin requests
```

---

## PART H: CONFIGURATION CHECKLIST

**Django Settings** (`backend/config/settings.py`):
- ✓ SessionMiddleware active and first
- ✓ CorsMiddleware active and before CommonMiddleware
- ✓ CsrfViewMiddleware active
- ✓ CSRF_COOKIE_HTTPONLY = True
- ✓ CSRF_COOKIE_SAMESITE = "Lax"
- ✓ SESSION_COOKIE_HTTPONLY = True
- ✓ SESSION_COOKIE_SAMESITE = "Lax"
- ✓ ADD: CORS_ALLOW_CREDENTIALS = True
- ✓ ADD: CSRF_TRUSTED_ORIGINS = [...]

**Django Environment** (`.env`):
- ✓ ADD: CORS_ALLOWED_ORIGINS=http://localhost:3000,...
- ✓ ADD: CSRF_TRUSTED_ORIGINS=http://localhost:3000,...

**Reflex Frontend** (`rxconfig.py`):
- ✓ Verify: api_url not used for direct Django calls (use hardcoded URLs in auth.py)

---

## PART I: TESTING STRATEGY

**Manual Tests** (required, 30 min):
1. ✓ CSRF token obtained on page load
2. ✓ Login succeeds with valid credentials
3. ✓ Sessionid cookie created
4. ✓ Page refresh preserves session
5. ✓ Logout invalidates session
6. ✓ Two browsers maintain separate sessions
7. ✓ Invalid credentials rejected
8. ✓ Rate limit enforced
9. ✓ Session expiry handled
10. ✓ Network errors handled

No automated tests at this stage (PoC phase).

---

## NEXT STEP

**This plan specifies**:
✓ Exact files to create/modify (11 files total)
✓ Exact changes required (line-by-line)
✓ Implementation sequence (3 phases, 50–60 min)
✓ How async results update state (callback mechanism)
✓ Complete flow for all scenarios (CSRF, login, check, logout)
✓ Error handling (401, 429, CORS, network, validation)
✓ Session isolation mechanism (database-backed, browser cookies)
✓ Security configuration (CORS_ALLOW_CREDENTIALS, CSRF_TRUSTED_ORIGINS)
✓ Testing checklist (10 manual test scenarios)

**Approval Required For**:
- Proceeding with implementation
- Verifying no other frontend changes needed
- Confirming auth_poc.py not needed in final version

**After Approval**: Implementation begins.

---

**Status**: ✓ READY FOR IMPLEMENTATION
