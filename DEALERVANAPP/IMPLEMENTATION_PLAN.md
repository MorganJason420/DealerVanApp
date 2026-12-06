# MINIMAL AUTHENTICATION BRIDGE IMPLEMENTATION PLAN

**Architecture**: Reflex 0.11.0 → Browser fetch() → Django API  
**Status**: Ready for Implementation (No File Changes)  
**Date**: 2026-12-04

---

## PART 1: EXACT FILES REQUIRING CHANGES

### FRONTEND (Reflex)

#### 1. **PRIMARY: `frontend/DealerVanApp_Shared/auth.py`** (NEW FILE)
   - **Purpose**: Authentication state and event handlers
   - **Responsibilities**:
     - Define `AuthState` with CSRF token, user data, login/logout/error states
     - Implement async event handlers for CSRF fetch, login, profile check, logout
     - Use `rx.call_script()` with callbacks to execute browser fetch()
     - Handle errors, session expiry, network failures
   - **Size**: ~200 lines

#### 2. **SECONDARY: `frontend/DealerVanApp_Shared/DealerVanApp_Shared.py`** (MODIFY)
   - **Purpose**: Application entry point
   - **Changes**:
     - Import `AuthState` from `auth.py`
     - Replace placeholder `State` with app state that includes `AuthState` as a child state
     - Add app lifecycle handler: call `AuthState.check_current_user()` on app load (GET /api/v1/accounts/me/)
     - Conditionally show login page or main app based on `AuthState.user`
   - **Size**: ~50 lines added

#### 3. **TERTIARY: `frontend/DealerVanApp_Shared/pages/` directory** (NEW)
   - **Purpose**: Page components
   - **Files**:
     - `pages/login.py` → Login form with phone + password
     - `pages/app.py` → Placeholder for authenticated content
   - **Size**: ~50 lines each

#### 4. **CONFIGURATION: `frontend/rxconfig.py`** (VERIFY)
   - **Current state**: `api_url="http://localhost:8100"` (incorrect for Django at 8000)
   - **Action**: Verify correct backend address is used in auth.py fetch() calls
   - **Note**: rxconfig.api_url is for Reflex backend, not used for direct Django calls

---

### BACKEND (Django)

#### 1. **PRIMARY: `backend/config/settings.py`** (MODIFY)
   - **Line 184**: After `CORS_ALLOWED_ORIGINS = env.list(...)`, add:
     ```python
     CORS_ALLOW_CREDENTIALS = True
     ```
   - **New section** (after line 184): Add trusted origins for CSRF:
     ```python
     CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[
         "http://localhost:3000",
         "http://127.0.0.1:3000",
     ])
     ```
   - **Changes**: 2 lines (1 + 1 config line)

#### 2. **SECONDARY: `backend/apps/accounts/views.py`** (ADD NEW VIEW)
   - **New View**: CSRF token endpoint (10 lines)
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
   - **Purpose**: Allow browser to fetch CSRF token before login

#### 3. **TERTIARY: `backend/apps/accounts/urls.py`** (ADD URL)
   - **Line 1 (after imports)**: Add URL pattern:
     ```python
     path("csrf-token/", csrf_token_view, name="csrf_token")
     ```
   - **Changes**: 1 line

#### 4. **CONFIGURATION: `backend/.env`** (SET)
   - **New line**:
     ```
     CORS_ALLOWED_ORIGINS=http://localhost:3000,http://127.0.0.1:3000
     CSRF_TRUSTED_ORIGINS=http://localhost:3000,http://127.0.0.1:3000
     ```
   - **Note**: Use environment variable, not hardcoded

---

## PART 2: MINIMUM IMPLEMENTATION SEQUENCE

### Phase 1: Configuration (Backend, 5 minutes)
```
1. Add CORS_ALLOW_CREDENTIALS = True to settings.py
2. Add CSRF_TRUSTED_ORIGINS to settings.py
3. Add csrf-token endpoint to views.py
4. Add csrf-token URL to urls.py
5. Set CORS_ALLOWED_ORIGINS in .env
6. Set CSRF_TRUSTED_ORIGINS in .env
```

### Phase 2: Authentication Module (Frontend, 30 minutes)
```
1. Create frontend/DealerVanApp_Shared/auth.py with:
   - AuthState (CSRF token, user, login_error, is_loading)
   - Event handler: fetch_csrf_token() → updates state.csrf_token
   - Event handler: login(phone, password) → POST login, store sessionid (browser cookie)
   - Event handler: check_current_user() → GET /me/, verify authentication
   - Event handler: logout() → POST logout, clear state
   - Error handlers: handle 401 (session expired), network errors, etc.

2. Create frontend/DealerVanApp_Shared/pages/login.py with:
   - Phone input, password input, login button
   - Display login_error on failure
   - Trigger fetch_csrf_token() on page load

3. Update frontend/DealerVanApp_Shared/DealerVanApp_Shared.py with:
   - Import AuthState
   - Add app.add_page(login_page, route="/login")
   - Add conditional routing: if user logged in → show app, else → show login
   - Add app lifecycle: on mount → check_current_user()
```

### Phase 3: Integration (Frontend, 15 minutes)
```
1. Create placeholder app.py page component
2. Connect login → app navigation
3. Add logout button to app page
4. Test manual login flow with browser dev tools
```

---

## PART 3: HOW ASYNC FETCH RESULTS UPDATE REFLEX STATE

### Mechanism: `rx.call_script()` with Callback

**Step 1: Backend Event Handler Triggers Fetch**
```python
class AuthState(rx.State):
    def handle_csrf_response(self, response: dict):
        """Callback: browser sends CSRF token here."""
        self.csrf_token = response.get("csrfToken", "")
        if not self.csrf_token:
            self.login_error = response.get("error", "Failed to get CSRF token")

def fetch_csrf_token():
    """Event handler: execute fetch and get result."""
    js_code = """
    fetch('http://127.0.0.1:8000/api/v1/accounts/csrf-token/', {
        method: 'GET',
        credentials: 'include',
        headers: {'Accept': 'application/json'}
    })
    .then(r => r.json())
    .catch(e => ({ error: e.message }))
    """
    return rx.call_script(js_code, callback=AuthState.handle_csrf_response)
```

**Step 2: Browser Executes fetch()**
- Fetch runs in browser context (not server-side)
- Browser cookies (sessionid, csrftoken) automatically included via `credentials: 'include'`
- Response is JSON parsed

**Step 3: Result Passed to Callback**
- Fetch result (JSON object) becomes first argument to `handle_csrf_response(self, response)`
- `response` is the parsed JSON from server
- Handler runs on backend (Python)

**Step 4: State Updates**
- `self.csrf_token = response.get("csrfToken", "")` updates state
- State changes propagate to UI
- Browser rendered with new state (no CSRF token leakage to global state)

**Key Security Property**: CSRF token is in `AuthState` only, not in Reflex global state or browser local storage.

---

## PART 4: CSRF BOOTSTRAP, LOGIN, CURRENT-USER, LOGOUT FLOW

### A. CSRF Bootstrap (Page Load)

```
Timeline:
1. App loads in browser
2. DealerVanApp_Shared.py index() page renders
3. Component lifecycle triggers: event_state.check_current_user()
4. check_current_user() first calls fetch_csrf_token()

check_current_user():
    rx.call_script(
        "fetch('/api/v1/accounts/csrf-token/', {credentials: 'include'}).then(r => r.json())",
        callback=AuthState.handle_csrf_response
    )
    # After CSRF token obtained, call check_authenticated()
```

**Django Response**:
```
GET /api/v1/accounts/csrf-token/
Response:
  Set-Cookie: csrftoken=...  (HttpOnly, SameSite=Lax)
  {
    "csrfToken": "abc123def456"
  }
```

**Browser State After**:
- `state.csrf_token = "abc123def456"`
- Browser cookie jar: `csrftoken=...`
- Next requests include both cookie and token

---

### B. Login (Phone + Password)

```
Timeline:
1. User enters phone and password
2. Clicks "Login" button
3. Event handler: login(phone, password) triggers

login(phone, password):
    js_code = """
    fetch('http://127.0.0.1:8000/api/v1/accounts/login/', {
        method: 'POST',
        credentials: 'include',
        headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': state.csrf_token  // Browser-side state access
        },
        body: JSON.stringify({phone: phone, password: password})
    })
    .then(r => r.json())
    .catch(e => ({ error: e.message }))
    """
    return rx.call_script(js_code, callback=AuthState.handle_login_response)

handle_login_response(self, response):
    if response.get("error"):
        self.login_error = response["error"]
        self.is_loading = False
        return
    
    # Success: response contains user object
    self.user = response  # User data from server
    self.login_error = ""
    self.is_loading = False
```

**Django Response**:
```
POST /api/v1/accounts/login/
Request:
  X-CSRFToken: abc123def456
  {
    "phone": "+1234567890",
    "password": "secret"
  }

Response (success):
  Set-Cookie: sessionid=...  (HttpOnly, SameSite=Lax)
  {
    "id": 1,
    "phone": "+1234567890",
    "name": "John Doe",
    "status": "ACTIVE"
  }

Response (failure):
  HTTP 400 or 429
  {
    "phone": "Invalid phone or password",
    "detail": "..."
  }
```

**Browser State After Login Success**:
- `state.user = {id: 1, phone: ..., name: ...}`
- `state.login_error = ""`
- Browser cookie jar: `sessionid=...`
- UI renders authenticated content

---

### C. Current User Verification (Page Refresh)

```
Timeline:
1. User refreshes page
2. Reflex state resets to defaults (csrf_token: "", user: None)
3. App lifecycle: check_current_user() triggers
4. Browser cookies persist (sessionid still present)

check_current_user():
    rx.call_script(
        """
        fetch('http://127.0.0.1:8000/api/v1/accounts/me/', {
            method: 'GET',
            credentials: 'include'
        })
        .then(r => r.json())
        .catch(e => ({ error: e.message }))
        """,
        callback=AuthState.handle_check_user
    )

handle_check_user(self, response):
    if response.get("error") or response.get("detail") == "Logged out":
        # 401 Unauthorized or already logged out
        self.user = None
        self.login_error = ""
        return
    
    # Success: session still valid
    self.user = response  # User data
    self.csrf_token = get_csrf_token_from_cookie()  # Re-fetch CSRF
```

**Django Response**:
```
GET /api/v1/accounts/me/
Request:
  Cookie: sessionid=...
  
Response (authenticated):
  HTTP 200
  {
    "id": 1,
    "phone": "+1234567890",
    "name": "John Doe",
    "status": "ACTIVE"
  }

Response (not authenticated):
  HTTP 401
  {"detail": "Authentication credentials were not provided."}
```

**Key Property**: Session is maintained in browser cookie, not in Reflex state. Page refresh works because cookies persist.

---

### D. Logout

```
Timeline:
1. User clicks "Logout" button
2. Event handler: logout() triggers

logout():
    js_code = """
    fetch('http://127.0.0.1:8000/api/v1/accounts/logout/', {
        method: 'POST',
        credentials: 'include',
        headers: {
            'X-CSRFToken': state.csrf_token
        }
    })
    .then(r => r.json())
    .catch(e => ({ error: e.message }))
    """
    return rx.call_script(js_code, callback=AuthState.handle_logout)

handle_logout(self, response):
    # Django invalidates session in database
    self.user = None
    self.csrf_token = ""
    self.login_error = ""
    # Navigate back to login page (via router or state)
```

**Django Response**:
```
POST /api/v1/accounts/logout/
Request:
  Cookie: sessionid=...
  X-CSRFToken: abc123def456

Response:
  HTTP 200
  Set-Cookie: sessionid=; Max-Age=0  (Clears cookie)
  {"detail": "Logged out."}
```

**Browser State After Logout**:
- `state.user = None`
- `state.csrf_token = ""`
- Browser cookie jar: `sessionid` removed by Set-Cookie: Max-Age=0
- UI redirects to login page

---

## PART 5: ERROR HANDLING

### A. Session Expired (401 Unauthorized)

```
Scenario: User session expires, makes authenticated request

1. Reflex app calls: GET /api/v1/accounts/me/
2. Browser sends expired sessionid cookie
3. Django validates session in database → not found → returns HTTP 401

Response:
  HTTP 401
  {"detail": "Authentication credentials were not provided."}

Handling in auth.py:
  def handle_response(self, response: dict):
      if response.get("statusCode") == 401 or "not provided" in response.get("detail", ""):
          self.user = None
          self.login_error = "Session expired. Please log in again."
          # Navigate to login page

Result:
  - User automatically logged out
  - Redirected to login
  - Must re-authenticate
```

### B. CSRF Token Mismatch (403 Forbidden)

```
Scenario: Browser sends POST without X-CSRFToken header

1. Reflex calls: POST /api/v1/accounts/login/
2. Browser header missing: X-CSRFToken
3. Django CsrfViewMiddleware rejects → HTTP 403

Response:
  HTTP 403
  {"detail": "CSRF validation failed."}

Prevention:
  - Always fetch CSRF token before login
  - Always include X-CSRFToken header on POST/PATCH/DELETE
  - auth.py ensures token fetched before first POST

Code:
  def login(self, phone, password):
      # csrf_token already fetched and stored in self.csrf_token
      headers = {'X-CSRFToken': self.csrf_token}  # Guaranteed non-empty
```

### C. Rate Limit Exceeded (429 Too Many Requests)

```
Scenario: User fails login 5 times in 5 minutes

1. Reflex calls: POST /api/v1/accounts/login/
2. Django cache check: cache.get("login:+1234567890") >= 5
3. Returns HTTP 429

Response:
  HTTP 429
  {"detail": "Too many login attempts. Try again later."}

Handling in auth.py:
  def handle_login_response(self, response):
      if response.get("statusCode") == 429:
          self.login_error = "Too many attempts. Wait 5 minutes before trying again."
          self.is_loading = False
          # Disable login button for 5 minutes (optional UI enhancement)
```

### D. Network Failure (No Response)

```
Scenario: Browser fetch() fails (no network, CORS blocked, server down)

1. Reflex calls: rx.call_script(js_code, callback)
2. Browser fetch() throws error
3. Catch block returns: {error: "NetworkError"}

Handling in auth.py:
  def handle_response(self, response):
      if response.get("error"):
          self.login_error = f"Network error: {response['error']}"
          self.is_loading = False
          
          if "CORS" in response.get("error", ""):
              # Log CORS error (backend not configured for this origin)
              self.login_error = "Frontend cannot reach backend. Check CORS settings."
```

### E. Invalid Credentials

```
Scenario: User enters wrong phone or password

Response:
  HTTP 400
  {"phone": ["Invalid phone or password"]}
  OR
  {"password": ["This field may not be blank."]}

Handling in auth.py:
  def handle_login_response(self, response):
      if response.get("statusCode") in [400, 404]:
          errors = response  # Flatten error dict
          self.login_error = str(errors.get("phone", errors.get("password", "Invalid credentials")))
```

---

## PART 6: SESSION ISOLATION BETWEEN BROWSER PROFILES

### Mechanism: Django Session Database

Each browser maintains **completely independent session** because:

1. **Browser A**: Logs in
   - Django creates session record: `sessionid=abc123, user_id=1, expires=...`
   - Browser A cookie jar: `sessionid=abc123`

2. **Browser B**: Logs in (different user)
   - Django creates session record: `sessionid=xyz789, user_id=2, expires=...`
   - Browser B cookie jar: `sessionid=xyz789`

3. **API Request from Browser A**:
   - Sends: `Cookie: sessionid=abc123`
   - Django looks up session in database → finds user_id=1
   - Request authenticated as user 1

4. **API Request from Browser B**:
   - Sends: `Cookie: sessionid=xyz789`
   - Django looks up session in database → finds user_id=2
   - Request authenticated as user 2

**Key Properties**:
- ✓ No cross-contamination (each browser has its own sessionid)
- ✓ No shared state (session data in database, not Reflex app)
- ✓ Logout from Browser A does NOT affect Browser B (invalidates only abc123)
- ✓ Page refresh works (sessionid cookie persists until logout or expiry)
- ✓ WebSocket reconnection works (browser sends same sessionid cookie)

**How Reflex State Prevents Leakage**:

```python
# WRONG (would leak between sessions):
# GLOBAL_USER = None  # Shared across all connections
# 
# class AuthState(rx.State):
#     user = GLOBAL_USER  # All users see same user

# CORRECT (session-isolated):
class AuthState(rx.State):
    user: dict = {}  # Per-connection state (each browser has its own)
    csrf_token: str = ""
    
    def login(self, ...):
        self.user = {...}  # Only this connection's state updated
        # Other browser sessions unaffected
```

**Result**: Two simultaneous logins on different browsers → Each sees only its own user data.

---

## PART 7: CONFIGURATION SUMMARY

### Backend Changes

**File**: `backend/config/settings.py`

**After line 184** (CORS_ALLOWED_ORIGINS):
```python
CORS_ALLOW_CREDENTIALS = True

CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[
    "http://localhost:3000",
    "http://127.0.0.1:3000",
])
```

**Why CORS_ALLOW_CREDENTIALS**: Tells browser that credentials (cookies) are allowed in cross-origin requests.

**Why CSRF_TRUSTED_ORIGINS**: Allows CSRF cookie to be used by requests originating from these origins. Without this, Django rejects CSRF token from cross-origin request.

### Environment Variables

**File**: `backend/.env`

```
CORS_ALLOWED_ORIGINS=http://localhost:3000,http://127.0.0.1:3000
CSRF_TRUSTED_ORIGINS=http://localhost:3000,http://127.0.0.1:3000
```

### CSRF Flow with HttpOnly Cookies

```
Step 1: Browser requests CSRF token
  GET /api/v1/accounts/csrf-token/
  Response:
    Set-Cookie: csrftoken=...  (HttpOnly, SameSite=Lax)
    {
      "csrfToken": "abc123..."
    }

Step 2: Browser stores token in Reflex state (safe)
  state.csrf_token = "abc123..."
  
Step 3: Browser makes authenticated POST with both
  POST /api/v1/accounts/login/
  Cookie: csrftoken=...  (Sent automatically by browser)
  X-CSRFToken: abc123...  (Sent from Reflex state)
  
Step 4: Django middleware validates
  - Cookie value matches header value
  - Request origin in CSRF_TRUSTED_ORIGINS
  - POST proceeds
```

**Key Security**: JavaScript cannot read `csrftoken` cookie (HttpOnly), but can read it from JSON response and store it in Reflex state safely.

---

## PART 8: IMPLEMENTATION FILES CHECKLIST

### FRONTEND FILES

| File | Type | Status | Lines |
|------|------|--------|-------|
| `frontend/DealerVanApp_Shared/auth.py` | NEW | Required | ~200 |
| `frontend/DealerVanApp_Shared/DealerVanApp_Shared.py` | MODIFY | Required | +50 |
| `frontend/DealerVanApp_Shared/pages/login.py` | NEW | Required | ~50 |
| `frontend/DealerVanApp_Shared/pages/app.py` | NEW | Required | ~30 |

### BACKEND FILES

| File | Type | Changes | Lines |
|------|------|---------|-------|
| `backend/config/settings.py` | MODIFY | Add CORS_ALLOW_CREDENTIALS, CSRF_TRUSTED_ORIGINS | +3 |
| `backend/apps/accounts/views.py` | ADD | Add csrf_token_view() | +10 |
| `backend/apps/accounts/urls.py` | ADD | Add csrf-token URL | +1 |
| `backend/.env` | SET | Add CORS_ALLOWED_ORIGINS, CSRF_TRUSTED_ORIGINS | +2 |

### TOTAL CHANGES
- Frontend: 1 new module (auth.py), 2 new pages, 1 modified main file
- Backend: 2 settings + 1 view + 1 URL pattern
- Configuration: 2 environment variables

---

## PART 9: AUTHENTICATION STATE STRUCTURE

```python
class AuthState(rx.State):
    # Authentication state
    user: dict = {}  # {id, phone, name, status} or empty
    csrf_token: str = ""
    
    # UI state
    is_loading: bool = False
    login_error: str = ""
    
    # Event handlers (triggered by UI or lifecycle)
    def fetch_csrf_token(self):
        """Get CSRF token from server."""
        js = "fetch('/api/v1/accounts/csrf-token/', {credentials:'include'}).then(r => r.json())"
        return rx.call_script(js, callback=AuthState.handle_csrf_response)
    
    def handle_csrf_response(self, response):
        """Callback: CSRF token received."""
        self.csrf_token = response.get("csrfToken", "")
        self.login_error = response.get("error", "")
    
    def login(self, phone: str, password: str):
        """Login with phone and password."""
        self.is_loading = True
        js = f"""
        fetch('/api/v1/accounts/login/', {{
            method: 'POST',
            credentials: 'include',
            headers: {{'Content-Type': 'application/json', 'X-CSRFToken': state.csrf_token}},
            body: JSON.stringify({{phone: '{phone}', password: '{password}'}})
        }}).then(r => r.json())
        """
        return rx.call_script(js, callback=AuthState.handle_login_response)
    
    def handle_login_response(self, response):
        """Callback: Login response received."""
        if response.get("error") or response.get("statusCode") in [400, 401, 429]:
            self.login_error = response.get("error", response.get("phone", "Login failed"))
            self.is_loading = False
            return
        
        self.user = response
        self.login_error = ""
        self.is_loading = False
    
    def check_current_user(self):
        """Verify if user is currently authenticated."""
        js = "fetch('/api/v1/accounts/me/', {credentials:'include'}).then(r => r.json())"
        return rx.call_script(js, callback=AuthState.handle_check_response)
    
    def handle_check_response(self, response):
        """Callback: Current user check response."""
        if response.get("error") or "not provided" in response.get("detail", ""):
            self.user = {}
            return
        
        self.user = response
    
    def logout(self):
        """Logout current user."""
        self.is_loading = True
        js = """
        fetch('/api/v1/accounts/logout/', {
            method: 'POST',
            credentials: 'include',
            headers: {'X-CSRFToken': state.csrf_token}
        }).then(r => r.json())
        """
        return rx.call_script(js, callback=AuthState.handle_logout_response)
    
    def handle_logout_response(self, response):
        """Callback: Logout response received."""
        self.user = {}
        self.csrf_token = ""
        self.login_error = ""
        self.is_loading = False
```

---

## PART 10: SEQUENCE DIAGRAM (High Level)

```
App Lifecycle:
  1. Frontend loads → DealerVanApp_Shared.index() renders
  2. Component lifecycle → AuthState.check_current_user()
  3. fetch_csrf_token() → Django returns csrfToken
  4. handle_csrf_response() → state.csrf_token = "..."
  5. fetch /api/v1/accounts/me/ → check if authenticated
  6. handle_check_response() → if logged in, state.user = {...}
  7. UI renders:
     - If state.user empty → show login page
     - If state.user has data → show app page

Login Flow:
  1. User fills phone + password
  2. Clicks "Login" → login(phone, password) event
  3. rx.call_script(fetch POST /login) → browser sends request
  4. handle_login_response() → state.user = {...}
  5. UI conditionally routes to app page

Page Refresh:
  1. User refreshes browser
  2. Frontend loads → DealerVanApp_Shared.index() renders
  3. Reflex state resets to defaults (user: {}, csrf_token: "")
  4. check_current_user() → fetch /me/ with sessionid cookie
  5. handle_check_response() → state.user = {...}
  6. UI re-renders authenticated content (session persisted)

Logout Flow:
  1. User clicks "Logout"
  2. rx.call_script(fetch POST /logout) → Django invalidates session
  3. handle_logout_response() → state.user = {}, state.csrf_token = ""
  4. UI renders login page
  5. Browser sessionid cookie cleared by Django

Two Browser Profiles:
  1. Browser A logs in as user1 → sessionid=abc123, user=user1
  2. Browser B logs in as user2 → sessionid=xyz789, user=user2
  3. Each browser sends its own sessionid cookie
  4. Django authenticates each request to correct user
  5. No cross-contamination (separate session records)
```

---

## NEXT STEP

This plan provides:
✓ Exact files to create/modify (frontend: 4 files, backend: 3 files, config: 1 file)
✓ Minimum implementation sequence (Phase 1: config, Phase 2: auth module, Phase 3: pages)
✓ How async results update state (rx.call_script callback mechanism)
✓ Complete flow diagrams (CSRF bootstrap, login, check, logout)
✓ Error handling (401, 429, CORS, network, validation)
✓ Session isolation (Django database, independent cookies per browser)
✓ Security configuration (CORS_ALLOW_CREDENTIALS, CSRF_TRUSTED_ORIGINS)

**Ready to implement** when approved.
