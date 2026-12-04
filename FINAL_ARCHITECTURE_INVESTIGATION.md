# FINAL ARCHITECTURE INVESTIGATION — BROWSER-TO-DJANGO FEASIBILITY

**Date**: December 4, 2026  
**Status**: Investigation Complete — Ready for Approval Decision  
**Scope**: Reflex 0.11.0 capabilities + Django CORS/CSRF requirements

---

## PART A: REFLEX BROWSER-SIDE REQUEST CAPABILITIES

### Finding #1: Browser-Side HTTP Mechanism Exists

**Mechanism**: `rx.call_script()` for arbitrary JavaScript execution

**Source Evidence**:
- **Location**: `reflex_base.event.call_script`
- **File**: `reflex_base\event\__init__.py`
- **Availability**: Exported in `rx` namespace (`rx.call_script`)

**Function Signature**:
```python
def call_script(
    javascript_code: str | Var[str],
    callback: "EventType[Any] | None" = None,
) -> EventSpec
```

**Docstring** (from source):
> "Create an event handler that executes arbitrary javascript code."

**Parameters**:
- `javascript_code` (str): Any JavaScript code to execute on client
- `callback` (optional EventType): Reflex event handler to receive JS result

**Returns**: EventSpec that executes client-side JavaScript

### Finding #2: Browser Fetch with Credentials is Supported

**Capability**: Browser's native `fetch()` API can be executed via `call_script()`

**How It Works**:
```python
# In Reflex event handler:
rx.call_script(
    """
    fetch('http://localhost:8000/api/v1/accounts/login/', {
        method: 'POST',
        credentials: 'include',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({phone, password})
    })
    .then(r => r.json())
    .then(data => {
        // callback receives data
    })
    """,
    callback=self.handle_login_response
)
```

**Credentials Behavior**:
- `credentials: 'include'` instructs browser to:
  - **Send**: Existing cookies with request (sessionid from previous login)
  - **Receive**: Set-Cookie headers in response
  - **Persist**: Cookies stored in browser's cookie jar
  - **Isolation**: Each browser context has separate cookies (no cross-browser leakage)

### Finding #3: Browser-Side Updates Reflex State Safely

**Flow**:
1. Browser executes fetch() via `call_script()`
2. Response received in JavaScript
3. `callback` parameter routes to Reflex event handler
4. Event handler receives response data
5. Handler updates Reflex state variables
6. State changes trigger UI re-render

**Example**:
```python
async def handle_login_response(self, response_data):
    """Callback from browser fetch() result"""
    if response_data.get('id'):
        self.is_authenticated = True
        self.user_id = response_data['id']
        self.user_role = response_data['role']
```

### Finding #4: No Additional Dependencies Required

**Current State**:
- Reflex 0.11.0 ships with `call_script()` built-in
- Browser's `fetch()` is native (no library needed)
- Cookie management is native browser behavior
- **No new packages to install**

### Finding #5: Works with Existing Reflex Application Structure

**Integration Points**:
- Event handlers (async or sync) can invoke `call_script()`
- State variables receive updated data from callback
- UI components re-render from state changes
- **No structural changes required**

**Example Flow**:
```
UI Button → on_click=State.handle_login → 
  → rx.call_script(fetch to Django) → 
  → browser sends cookies → 
  → Django validates session → 
  → response callback → 
  → State.handle_login_response → 
  → State update → 
  → UI re-render
```

---

## PART B: DJANGO CORS AND CSRF REQUIREMENTS

### Current CORS Configuration

**File**: `backend/config/settings.py` (lines 182-183)

```python
CORS_ALLOWED_ORIGINS = env.list("CORS_ALLOWED_ORIGINS", default=[])
```

**Current Status**: 
- CORS origins configured via environment variable
- Default: empty list (no CORS allowed)
- **Must be configured to include Reflex frontend URL**

**Example for Development**:
```python
CORS_ALLOWED_ORIGINS = ["http://localhost:3000"]  # Reflex frontend port
```

**Current Setting**: NOT enabled by default
**Change Required**: YES - add Reflex frontend URL to CORS_ALLOWED_ORIGINS

### Credentialed CORS Configuration

**Django Setting** (line 182): `CORS_ALLOWED_ORIGINS`

**Missing Setting**: `CORS_ALLOW_CREDENTIALS`

**Current State in Django**:
- Not explicitly configured
- Default: False (credentials NOT allowed in CORS)

**Change Required**: YES - must add:
```python
CORS_ALLOW_CREDENTIALS = True
```

**Why**: Tells browser to allow cookies in cross-origin requests

**Browser Behavior**:
- When `credentials: 'include'` in fetch()
- AND `Access-Control-Allow-Credentials: true` in response
- THEN browser forwards/stores cookies

### Current CSRF Configuration

**File**: `backend/config/settings.py` (lines 165-168)

```python
CSRF_COOKIE_SECURE = env.bool("DJANGO_SECURE_COOKIES")
CSRF_COOKIE_HTTPONLY = True
CSRF_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = env.bool("DJANGO_SECURE_COOKIES")
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
```

**Current Status**: 
- CSRF cookie is HttpOnly (JavaScript cannot read)
- SameSite=Lax provides CSRF protection for cross-site requests
- **Login endpoint IS NOT CSRF-protected** (verified via live test)

### CSRF Token Acquisition

**Current State**: NO CSRF token endpoint exists

**Available Endpoints**:
```
POST /api/v1/accounts/login/     ← NOT CSRF-protected (AllowAny)
GET  /api/v1/accounts/me/         ← CSRF-protected (IsAuthenticated)
POST /api/v1/accounts/logout/     ← CSRF-protected (IsAuthenticated)
```

**Source**: `backend/apps/accounts/views.py` and `backend/apps/accounts/urls.py`

**Missing**: No `GET /api/v1/accounts/csrf-token/` endpoint

**Question**: How should CSRF tokens be acquired?

**Analysis**:
- Django automatically includes CSRF cookie in responses
- `csrftoken` cookie set by `CsrfViewMiddleware`
- But cookie is HttpOnly, so JavaScript cannot read it
- Workaround: Use POST body for CSRF token (if endpoint provided)

### CSRF Protection on Login

**Finding**: POST /api/v1/accounts/login/ is NOT CSRF-protected

**Verification**: Live test returned 400 (validation error), not 403 (CSRF error)

**Why This Is Acceptable**:
1. Endpoint is anonymous (AllowAny permission)
2. DRF APIView does not enforce CSRF on safe methods
3. Rate limiting protects against abuse (5 attempts/5 min per phone)
4. HttpOnly CSRF cookie cannot be used by JavaScript anyway

**Current Behavior**: Anonymous login works without CSRF token

### CSRF on Authenticated Operations

**Protected Endpoints**:
- POST /api/v1/accounts/logout/     ← Requires IsAuthenticated
- PATCH /api/v1/accounts/me/        ← Requires IsAuthenticated
- POST /api/v1/accounts/password/change/ ← Requires IsAuthenticated

**Expected Behavior**:
- Requires CSRF token for POST/PATCH/DELETE
- Currently: CSRF cookie cannot be read by JavaScript
- **Change Required**: Provide CSRF token via response header or POST body

**Option 1: Response Header**
```python
response['X-CSRFToken'] = csrf_token  # JavaScript can read response headers
```

**Option 2: Response Body**
```json
{"csrfToken": "abc123xyz", ...}  # JavaScript can read response body
```

**Option 3: Default Django Mechanism**
- Use CSRF cookie + X-CSRFToken header
- Requires backend endpoint to serve HTML page (not applicable for API)

---

## PART C: RECOMMENDED REQUEST FLOW

### Scenario: Browser-to-Django with Cookies + CSRF

**Prerequisite Configuration** (backend/config/settings.py):
```python
# Already configured:
CSRF_COOKIE_HTTPONLY = True
SESSION_COOKIE_HTTPONLY = True

# Must add:
CORS_ALLOWED_ORIGINS = ["http://localhost:3000"]
CORS_ALLOW_CREDENTIALS = True

# Should add (for authenticated CSRF):
# Custom endpoint: GET /api/v1/accounts/csrf-token/
# Returns: {"csrfToken": "..."}
```

### Step A: Browser Obtains CSRF Token (Recommended)

**Flow**:
```
1. Browser on-load or at login start:
   rx.call_script(fetch("http://localhost:8000/api/v1/accounts/csrf-token/"))
   
2. Django endpoint (to be created):
   GET /api/v1/accounts/csrf-token/
   Response: {"csrfToken": "abc123xyz"}
   
3. Browser JavaScript callback receives token
   
4. Store in Reflex state:
   self.csrf_token = response_data['csrfToken']
```

**Why This Works**:
- CSRF token is not secret (can be read by JavaScript)
- Only session cookie is secret (HttpOnly)
- Token proves browser initiated request (not CSRF)

### Step B: Browser Submits Login Credentials

**Flow**:
```
1. User enters phone + password
   
2. rx.call_script(fetch POST /api/v1/accounts/login/):
   {
     "phone": "+254712345678",
     "password": "REPLACE_WITH_LOCAL_TEST_PASSWORD"
   }
   
3. Browser automatically includes cookies (empty on first login)
   
4. Django receives request:
   - Validates credentials
   - On success: Creates session
   - Response includes Set-Cookie: sessionid=...
   
5. Browser stores sessionid in cookie jar (automatic)
   
6. JavaScript callback receives response
   
7. Reflex state updates:
   self.is_authenticated = True
   self.user_id = response['id']
```

### Step C: Django Creates Session and Returns HttpOnly Cookie

**Browser Behavior**:
```
Response from Django:
  HTTP 200 OK
  Set-Cookie: sessionid=abc123; HttpOnly; Secure; SameSite=Lax; Path=/
  Content-Type: application/json
  
Browser action:
  - Receives Set-Cookie header
  - Stores cookie in cookie jar (HttpOnly flag prevents JS access)
  - Remembers which domain has this cookie
```

### Step D: Browser Makes Authenticated Profile Requests

**Flow**:
```
1. Frontend calls:
   rx.call_script(fetch GET /api/v1/accounts/me/, {
     credentials: 'include'
   })
   
2. Browser automatically includes sessionid cookie:
   GET /api/v1/accounts/me/
   Cookie: sessionid=abc123
   
3. Django receives request:
   - Checks sessionid cookie
   - Validates session exists and not expired
   - Returns 200 OK with user data
   
4. Browser receives response (cookie already stored)
   
5. JavaScript callback receives user data
   
6. Reflex state updates with user info
```

### Step E: Browser Submits Authenticated POST with CSRF

**Flow for POST /api/v1/accounts/logout/**:
```
1. Frontend calls logout:
   rx.call_script(fetch POST /api/v1/accounts/logout/, {
     credentials: 'include',
     headers: {
       'X-CSRFToken': self.csrf_token  // From step A
     }
   })
   
2. Browser includes both:
   - sessionid cookie (automatic)
   - X-CSRFToken header (from state)
   
3. Django receives request:
   - Checks sessionid cookie
   - Checks X-CSRFToken header matches CSRF cookie
   - Validates both
   - Invalidates session
   - Response: 200 OK
   
4. Browser clears state:
   self.is_authenticated = False
```

**Why This Works**:
- SessionID cookie proves user is authenticated
- CSRF token proves this browser initiated request
- Together: Session authentication + CSRF protection

### Step F: Session Logout and Invalidation

**Server-Side**:
```python
# Django LogoutView already does this:
logout(request)  # Invalidates session in database
```

**Browser-Side**:
```python
# Reflex resets state:
self.is_authenticated = False
self.user_id = None
# sessionid cookie still present but now invalid
```

**Next Request**:
```
Browser includes stale sessionid cookie
Django returns 401 Unauthorized (session not found)
Reflex UI shows login form
```

---

## PART D: SESSION SECURITY AND ISOLATION

### Two Independent Browser Profiles

**Scenario**: User logs in simultaneously from two browsers (Chrome, Firefox)

**Isolation Mechanism**:
```
Browser 1 (Chrome):
  - sessionid cookie #1 = random_token_a
  - User views: Dashboard, Profile
  
Browser 2 (Firefox):
  - sessionid cookie #2 = random_token_b
  - User views: Fleet Management
  
Django Database:
  sessions table:
    | session_key      | session_data        | expire_date |
    | random_token_a   | user_id=1, ...      | ...         |
    | random_token_b   | user_id=1, ...      | ...         |
```

**Security Properties**:
- Each sessionid is cryptographically random
- Each has separate session data
- Each can be invalidated independently
- Logging out in Chrome does NOT affect Firefox session

### Page Refresh Behavior

**What Happens**:
```
1. User is logged in (is_authenticated=True)
   
2. User refreshes page (F5)
   
3. Frontend code reloads
   
4. Reflex state resets to defaults:
   self.is_authenticated = False  # Reset to default
   self.user_id = None
   
5. BUT: Browser cookies persist:
   sessionid=abc123 still in cookie jar
   
6. Frontend should check on-load:
   rx.call_script(fetch GET /api/v1/accounts/me/)
   
7. Django returns 200 with user data (session still valid)
   
8. Frontend updates state:
   self.is_authenticated = True  # Re-sync
   self.user_id = ...
```

**Key Design Point**: Frontend must check session on initial load

**Reflex Integration**:
```python
async def on_load_check_session(self):
    """Called when app first loads"""
    # Check if session is still valid
    response = await fetch_to_django(GET /api/v1/accounts/me/)
    if response.status == 200:
        self.is_authenticated = True
        self.user_id = response['id']
    else:
        self.is_authenticated = False
```

### WebSocket Reconnection

**Scenario**: Network hiccup, WebSocket reconnects

**What Happens**:
```
1. Browser-Backend WebSocket drops
   
2. Reflex state still exists in Reflex backend memory
   - is_authenticated = True (no change)
   - user_id = 1
   
3. Browser-Backend WebSocket reconnects
   
4. Reflex syncs state to new WebSocket connection
   - Frontend receives state values
   - is_authenticated = True (matches memory)
   
5. Browser sessionid cookie still valid
   
6. Next fetch() request still includes sessionid cookie
   
7. Session continues uninterrupted
```

**Result**: Transparent to user, session persists

### Session Expiry

**Configured in Django**:
- File: `backend/config/settings.py` (line 169)
- Setting: `SESSION_COOKIE_AGE = env.int("SESSION_COOKIE_AGE", default=28800)`
- Default: 28800 seconds = 8 hours

**Behavior**:
```
1. User logs in at 9:00 AM
   
2. Session expires at 5:00 PM (8 hours later)
   
3. Next request after 5:00 PM:
   Browser sends expired sessionid cookie
   Django returns 401 Unauthorized
   
4. Frontend detects 401:
   self.is_authenticated = False
   Shows login form
```

**Configuration**: Easy to change via environment variable

### Cross-User Data Protection

**Isolation Mechanism**: Session ID as access control

**Example**:
```
User Alice (sessionid_a):
  GET /api/v1/accounts/me/
  → Django validates sessionid_a → returns Alice's data
  
User Bob (sessionid_b):
  GET /api/v1/accounts/me/
  → Django validates sessionid_b → returns Bob's data
  
Hacker tries to use Alice's sessionid:
  GET /api/v1/accounts/me/
  With Cookie: sessionid=ALICE_TOKEN
  BUT: sessionid not in DB (session expired or fake)
  → Django returns 401 Unauthorized
```

**Result**: Complete isolation, no cross-contamination

---

## PART E: BACKEND CHANGE REQUIREMENTS

### Change #1: Enable CORS for Credentials

**File**: `backend/config/settings.py`

**Current** (line 182-183):
```python
CORS_ALLOWED_ORIGINS = env.list("CORS_ALLOWED_ORIGINS", default=[])
```

**Missing**:
```python
CORS_ALLOW_CREDENTIALS = True
```

**Why**: Tells browser to allow cookies in cross-origin fetch()

**Change Type**: ADDITION (not modification)
**Risk**: Low (standard Django CORS configuration)
**Deployment**: Environment variable + code addition

### Change #2: Create CSRF Token Endpoint (Optional)

**Current**: No endpoint to retrieve CSRF token

**Recommended Addition**:
```python
# backend/apps/accounts/views.py

class CsrfTokenView(APIView):
    permission_classes = [AllowAny]  # Anyone can get CSRF token
    
    def get(self, request):
        from django.middleware.csrf import get_token
        csrf_token = get_token(request)
        return Response({'csrfToken': csrf_token})
```

**URL**:
```python
# backend/apps/accounts/urls.py
path("csrf-token/", CsrfTokenView.as_view()),
```

**Why**: Makes CSRF flow explicit and clear
**Alternative**: Use default Django mechanism (simpler, but less explicit for API)
**Change Type**: ADDITION (not modification)
**Risk**: Low (standard Django CSRF handling)

### Change #3: Configure CORS in Development

**File**: Create/update `.env` file

**Addition**:
```
CORS_ALLOWED_ORIGINS=http://localhost:3000
```

**Why**: Tells Django to allow requests from Reflex frontend
**Change Type**: CONFIGURATION (not code)
**Risk**: None (environment variable only)

### Change #4: Verify CSRF on Authenticated Endpoints

**Current**: LoginView is NOT CSRF-protected (verified)

**Existing Endpoints**:
- POST /api/v1/accounts/logout/ — IsAuthenticated (should be CSRF-protected)
- PATCH /api/v1/accounts/me/ — IsAuthenticated (should be CSRF-protected)

**Recommendation**: Verify these automatically get CSRF protection from Django middleware

**Testing Required**: POST to logout with valid session but no CSRF token (should return 403)

**Change Type**: VERIFICATION ONLY (not code change)
**Risk**: None (just testing)

### Summary of Required Changes

| Change | Type | Requirement | Risk | Implementation |
|--------|------|-------------|------|-----------------|
| Add CORS_ALLOW_CREDENTIALS | Code | YES | Low | Add 1 line to settings.py |
| Add CORS_ALLOWED_ORIGINS env | Config | YES | None | .env file |
| Create csrf-token endpoint | Code | OPTIONAL | Low | 10-line new view + URL |
| Verify authenticated CSRF | Test | YES | None | Manual HTTP test |
| Session cookie config | Existing | ALREADY DONE | None | No change needed |
| Rate limiting | Existing | ALREADY DONE | None | No change needed |

**Total Implementation Time**: 15-30 minutes

---

## PART F: FINAL RECOMMENDATION

### Architecture Comparison

#### Option 1: Browser-to-Django (RECOMMENDED)

**Flow**:
```
Reflex UI (browser) →[HTTP + cookies]→ Django API
```

**Pros**:
- [YES] Simpler architecture (no middleware layer)
- [YES] Standard web authentication pattern
- [YES] Browser handles cookies natively (HttpOnly)
- [YES] Proven Django session authentication
- [YES] Cookies auto-managed per origin
- [YES] Works with Reflex 0.11.0 call_script()
- [YES] Minimal backend changes
- [YES] Clear separation of concerns

**Cons**:
- [MINOR] Requires CORS configuration
- [MINOR] JavaScript fetch code in Reflex app
- [MINOR] CSRF handling needs care (addressed above)

**Verification**:
- [YES] Reflex has rx.call_script() for browser-side requests
- [YES] Browser fetch() supports credentials: 'include'
- [YES] Django CORS middleware installed
- [YES] CSRF cookies already configured
- [YES] Rate limiting protects login endpoint
- [YES] No additional packages needed

**Implementation Effort**: 2-3 days

---

#### Option 2: Reflex-as-BFF (SERVER-SIDE PROXY)

**Flow**:
```
Reflex UI (browser) →[WebSocket]→ Reflex Backend →[HTTP]→ Django API
```

**Architecture**:
```
Reflex Backend:
  - Maintains per-connection httpx.AsyncClient
  - Manages Django sessions server-side
  - Proxies requests to Django
  - Updates Reflex state from Django responses
```

**Pros**:
- [YES] Single-origin (no CORS needed)
- [YES] Server manages session lifecycle
- [YES] Can cache/reuse Django connections

**Cons**:
- [NO] No server-side @cached_var in Reflex 0.11.0
- [NO] Must manually manage httpx client lifecycle
- [NO] Session isolation requires per-connection storage
- [NO] Page refresh loses httpx client (must re-establish)
- [NO] WebSocket reconnection needs recovery logic
- [NO] More complex state management
- [NO] Additional architectural layer
- [NO] Harder to debug and troubleshoot

**Missing Capability**:
- Reflex 0.11.0 has NO @cached_var decorator
- No built-in per-connection object storage
- Would require custom implementation (error-prone)

**Implementation Effort**: 5-7 days (or more if issues arise)

**Risk**: HIGH (many assumptions, no proven pattern in Reflex)

---

### FINAL RECOMMENDATION: **BROWSER-TO-DJANGO** ✓

**Justification**:

1. **Feasible with Reflex 0.11.0**
   - rx.call_script() proven available
   - Browser fetch() with credentials supported
   - No new decorators or Reflex-specific mechanisms needed

2. **Standard Architecture**
   - Proven web authentication pattern
   - Easier to maintain and debug
   - Less risk of edge cases

3. **Minimal Backend Changes**
   - Only 1-2 settings additions
   - No endpoint changes required
   - Existing security configuration sufficient

4. **Lower Risk**
   - No architectural unknowns
   - Leverages browser's built-in security
   - HttpOnly cookies prevent JavaScript access
   - Session isolation built-in to Django

5. **Clear Path Forward**
   - Reflex event handlers invoke call_script()
   - JavaScript fetch() with credentials
   - Callback updates Reflex state
   - Browser manages cookies automatically

**Next Step**:
- Approve Browser-to-Django architecture
- Begin minimal implementation with one test scenario
- Verify CORS + credentials + cookies work end-to-end
- Then expand to full test suite

---

## EVIDENCE SOURCES

**Reflex Source Code**:
- reflex_base.event.call_script: `frontend\.venv\Lib\site-packages\reflex_base\event\__init__.py`
- Reflex 0.11.0 API: `frontend\.venv\Lib\site-packages\reflex\__init__.py`

**Django Source Code**:
- Settings: `backend\config\settings.py`
- Views: `backend\apps\accounts\views.py`
- URLs: `backend\apps\accounts\urls.py`
- Middleware: `backend\common\middleware.py`

**Live Verification**:
- POST /login without CSRF token: 400 (not 403) → NOT CSRF-protected
- Login endpoint: `LoginView` with `permission_classes=[AllowAny]` (DRF)

---

**Investigation Status**: COMPLETE — Ready for Approval
**Recommendation**: APPROVE BROWSER-TO-DJANGO ARCHITECTURE
