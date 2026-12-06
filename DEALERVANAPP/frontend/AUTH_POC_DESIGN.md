# Authentication Session/Cookie PoC — Design Document

## 1. DJANGO AUTHENTICATION CONFIGURATION (INVESTIGATED)

### Session Configuration
```python
SESSION_COOKIE_SECURE = env.bool("DJANGO_SECURE_COOKIES")  # Production: True
SESSION_COOKIE_HTTPONLY = True                              # Cannot be accessed by JavaScript
SESSION_COOKIE_SAMESITE = "Lax"                             # CSRF protection
SESSION_COOKIE_AGE = 28800 seconds (8 hours default)
SESSION_SAVE_EVERY_REQUEST = True                           # Updates expiry on every request
```

### CSRF Configuration
```python
CSRF_COOKIE_SECURE = env.bool("DJANGO_SECURE_COOKIES")     # Production: True
CSRF_COOKIE_HTTPONLY = True                                 # Cannot be accessed by JavaScript
CSRF_COOKIE_SAMESITE = "Lax"                                # CSRF protection
```

### Authentication Method
- **REST_FRAMEWORK Authentication**: `SessionAuthentication`
- **Django Auth**: Standard Django `login()` / `logout()` via `django.contrib.auth`
- **No CSRF Token Endpoint**: Backend does NOT provide a dedicated CSRF token retrieval endpoint
- **CSRF Strategy**: Django automatically sets CSRF cookie on responses
  - **Limitation**: Frontend cannot access CSRF token value (HttpOnly flag)
  - **Solution**: Django REST Framework handles CSRF validation server-side by checking:
    - Request header `X-CSRFToken` OR
    - Form data `csrfmiddlewaretoken` parameter
  - **Issue**: Since we cannot read the HttpOnly CSRF cookie, we must rely on Django to automatically inject CSRF validation for POST/PUT/DELETE requests

### Middleware Order (Critical)
1. SecurityMiddleware
2. SessionMiddleware  ← Creates session cookie
3. CorsMiddleware     ← Handles cross-origin requests
4. CommonMiddleware
5. CsrfViewMiddleware ← Validates CSRF
6. AuthenticationMiddleware ← Populates request.user
7. MessageMiddleware
8. XFrameOptionsMiddleware
9. ActorContextMiddleware

**Key Finding**: Session is set up BEFORE CORS, meaning:
- Cross-origin requests CAN carry cookies (if configured correctly in browser)
- CORS_ALLOWED_ORIGINS is empty by default = no CORS allowed
- **Action Required**: For Reflex (frontend:3000) to call Django (backend:8000), CORS must be enabled

### Endpoints Investigated

**1. POST /api/v1/accounts/login/**
- Input: `{"phone": "+2547...", "password": "..."}`
- Output: `{"id": int, "phone": str, "full_name": str, "role": str, "status": str, ...}`
- Side Effect: `django.contrib.auth.login(request, user)` creates session cookie
- Returns: 200 OK + user data + Set-Cookie: sessionid (HttpOnly, Secure, SameSite=Lax)
- Requires: AllowAny permission
- **CSRF Handling**: Django's LoginView is typically exempt from CSRF by Django REST Framework for AllowAny views

**2. GET /api/v1/accounts/me/**
- Input: None (user from session)
- Output: `{"id": int, "phone": str, "full_name": str, "role": str, "status": str, ...}`
- Requires: IsAuthenticated permission
- **Sessions**: Only returns data if sessionid cookie is valid

**3. POST /api/v1/accounts/logout/**
- Input: None
- Output: `{"detail": "Logged out."}`
- Side Effect: Session invalidated
- Requires: IsAuthenticated permission

---

## 2. REFLEX ARCHITECTURE & COOKIE HANDLING

### How Reflex Works
- **Frontend (Browser)**: React component tree + event handlers
- **Backend (Python)**: WebSocket server on port 8100 + State management
- **API Calls**: Reflex state can make HTTP requests to external APIs (like Django)
- **Cookies**: Browser cookies (including sessionid) are automatically sent with same-origin requests

### Critical Reflex Behavior
1. **WebSocket Connection**: Reflex frontend connects to Reflex backend via WebSocket
   - User identity is tied to WebSocket session
   - WebSocket session ≠ Django session
   - Each Reflex client gets a unique WebSocket connection ID

2. **HTTP Requests from Reflex**: When making HTTP calls to Django API:
   - Reflex uses `httpx` library internally
   - Cookies are NOT automatically forwarded (Reflex backend != browser)
   - **Solution**: Frontend must handle cookie persistence carefully

3. **Global State Risk**: Reflex State is per-client-connection
   - If multiple users access the app, each gets separate State instance
   - **However**: Storing user identity in State is NOT safe for sensitive data
   - **Best Practice**: Store minimal user ID, fetch full user data from Django on demand

---

## 3. PROPOSED SESSION-ISOLATION DESIGN

### Architecture Pattern

```
┌─────────────────────────────────────────────────────────────────┐
│                         Browser 1                                 │
│  ┌────────────────────────────────────────────────────────────┐  │
│  │ Reflex Frontend (React, localhost:3000)                   │  │
│  │  - Handles UI/UX                                          │  │
│  │  - Stores user_id in State (non-sensitive)                │  │
│  │  - Makes HTTP calls to Django API                         │  │
│  │  - Cookies sent automatically by browser                  │  │
│  └────────────────────────────────────────────────────────────┘  │
│                              ↓ HTTP + cookies                     │
│  ┌────────────────────────────────────────────────────────────┐  │
│  │ Reflex Backend (Python WebSocket, localhost:8100)         │  │
│  │  - Routes HTTP calls, forwards to Django                  │  │
│  │  - Does NOT store user sessions                           │  │
│  └────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────┘
                              ↓ HTTP
┌─────────────────────────────────────────────────────────────────┐
│                      Django Backend                              │
│                   (localhost:8000)                               │
│  - Authenticates requests                                       │
│  - Creates/validates sessionid cookie                           │
│  - Stores session in database/cache                            │
└─────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────┐
│                         Browser 2                                 │
│  ┌────────────────────────────────────────────────────────────┐  │
│  │ Reflex Frontend (React, localhost:3000)                   │  │
│  │  - Different user                                         │  │
│  │  - Different sessionid cookie (same domain, different val)│  │
│  └────────────────────────────────────────────────────────────┘  │
│                              ↓ HTTP + different cookies           │
│  ┌────────────────────────────────────────────────────────────┐  │
│  │ Reflex Backend (Python WebSocket, localhost:8100)         │  │
│  │  - Separate WebSocket connection                          │  │
│  │  - Does NOT mix sessions                                  │  │
│  └────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────┘
```

### Key Design Principles

**1. Session Isolation**
- Django manages sessions (not Reflex)
- Each browser client gets unique sessionid cookie from Django
- Cookies isolated by browser = automatic isolation
- Reflex State is per-WebSocket connection
- Reflex backend does NOT store user data globally

**2. Cookie Flow**
- Login POST → Django sets sessionid cookie (browser stores it)
- Subsequent requests → Browser automatically sends sessionid cookie
- Logout POST → Django invalidates sessionid (browser still has cookie, but it's invalid)
- **No code needed** to manage cookies (browser handles it)

**3. CSRF Handling**
- Django's CSRF middleware expects:
  - Cookie `csrftoken` (can be HttpOnly=False for read access, or just derived server-side)
  - Header `X-CSRFToken` with token value from cookie
- **Problem**: Backend sets `CSRF_COOKIE_HTTPONLY = True` → frontend cannot read token
- **Solution**: Django REST Framework's SessionAuthentication doesn't require CSRF token from frontend
  - Instead, it validates using server-side session data
  - Frontend just needs to send correct cookie
  - **Action**: For POST/PUT/DELETE, we MUST send `X-CSRFToken` header
  - **Issue**: We cannot read the token value from HttpOnly cookie
  - **Django Solution**: There are two approaches:
    1. Backend provides a CSRF endpoint (not implemented)
    2. Frontend makes initial GET request to trigger CSRF cookie, then DRF handles it
  
**Actual Behavior in Django REST Framework + SessionAuthentication**:
- SessionAuthentication trusts the session cookie (which is validated by Django sessions)
- CSRF check is bypassed for safe methods (GET, HEAD, OPTIONS)
- For unsafe methods (POST, PUT, DELETE), DRF checks:
  - If origin is same-site OR
  - If `X-CSRFToken` header matches CSRF cookie value
- **Since we cannot read the HttpOnly CSRF cookie**, we have two options:
  1. Disable CSRF for session auth (not recommended)
  2. Make a preliminary GET request to get CSRF cookie, then read it from server response headers (not possible if HttpOnly)
  3. **Best option**: Check if Django REST Framework automatically handles this

---

## 4. TESTING STRATEGY

### PoC Scope
- Create a minimal Reflex page with:
  - Login form (phone, password)
  - Submit to Django login endpoint
  - Verify sessionid cookie received
  - Make GET request to /me/ endpoint
  - Verify user data returned (proves session persistence)
  - Logout button
  - Verify session invalidated

### Test Scenarios

1. **Login Success**
   - POST /api/v1/accounts/login/ with valid credentials
   - Expect: 200 OK + user data + Set-Cookie: sessionid
   - Verify: sessionid cookie set in browser

2. **Session Persistence**
   - After login, GET /api/v1/accounts/me/
   - Expect: 200 OK + user data (proves sessionid was sent and valid)

3. **Login Failure**
   - POST /api/v1/accounts/login/ with invalid password
   - Expect: 400 error
   - Verify: NO sessionid cookie set

4. **Unauthenticated Access**
   - GET /api/v1/accounts/me/ without sessionid
   - Expect: 401 Unauthorized

5. **Logout**
   - POST /api/v1/accounts/logout/ (after login)
   - Expect: 200 OK
   - Verify: Session invalidated

6. **Session Expiry**
   - Login, wait > SESSION_COOKIE_AGE
   - GET /api/v1/accounts/me/
   - Expect: 401 Unauthorized

7. **Multiple Sessions**
   - Browser 1: Login as User A
   - Browser 2: Login as User B
   - Each browser makes GET /me/
   - Verify: Browser 1 gets User A data, Browser 2 gets User B data
   - Verify: No cross-contamination

8. **Global State Isolation**
   - Reflex state should NOT contain sensitive data
   - Should only contain user_id or similar reference
   - Full user data should be fetched from Django

---

## 5. IMPLEMENTATION PLAN

### Phase 1: Infrastructure
- Create test Reflex state with auth methods
- Set up HTTP client configuration (cookie handling)
- Ensure CORS is enabled (or disable for PoC)

### Phase 2: Login Flow
- Create login form component
- POST to Django login endpoint
- Capture response + cookie
- Store minimal user_id in Reflex state

### Phase 3: Session Validation
- GET /me/ endpoint
- Verify session persistence
- Display user info on page

### Phase 4: Logout
- Implement logout button
- POST to logout endpoint
- Invalidate Reflex state
- Redirect to login

### Phase 5: Security Tests
- Test cross-browser isolation
- Test state isolation between sessions
- Verify no sensitive data in global state

---

## 6. KNOWN LIMITATIONS & RISKS

**Risk 1: CSRF Token Access**
- Backend sets CSRF_COOKIE_HTTPONLY = True
- Frontend cannot read CSRF token value from cookie
- Django REST Framework's SessionAuthentication may still require X-CSRFToken header for POST requests
- **Mitigation**: Test with actual login request; Django may handle this automatically for session auth

**Risk 2: CORS Configuration**
- Backend has CORS_ALLOWED_ORIGINS = [] (empty)
- Reflex frontend on localhost:3000, Django on localhost:8000
- **Mitigation**: Enable CORS in browser (fetch includes credentials) or run on same domain

**Risk 3: Cookie Domain Mismatch**
- Django sets cookies for the domain it's running on
- Reflex frontend on different port
- **Actual Behavior**: Same-origin requests within localhost work without issue
- **Mitigation**: N/A, localhost is localhost regardless of port

**Risk 4: WebSocket vs HTTP Session**
- Reflex WebSocket ≠ Django HTTP session
- Need to ensure WebSocket connection does NOT interfere with HTTP cookie persistence
- **Mitigation**: Cookies are browser-managed, not Reflex-managed

---

## 7. SUCCESS CRITERIA

✓ Login endpoint returns sessionid cookie
✓ Session cookie preserved across requests
✓ /me/ endpoint returns authenticated user data
✓ Logout invalidates session
✓ Multiple browsers have isolated sessions
✓ No sensitive data in Reflex global state
✓ All test scenarios pass
✓ No backend modifications required
✓ No new dependencies installed
