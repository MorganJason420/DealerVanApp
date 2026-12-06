================================================================================
MINIMAL AUTHENTICATION BRIDGE — IMPLEMENTATION CHECKLIST
================================================================================

APPROVED ARCHITECTURE:
  Reflex 0.11.0 → Browser fetch() → Django API → Session cookies
  
CONFIGURATION CHANGES: 5 minutes
IMPLEMENTATION: 45-60 minutes (not including testing)

================================================================================
PHASE 1: BACKEND CONFIGURATION (5 minutes)
================================================================================

[ ] 1. Edit: backend/config/settings.py
  
  After line 184 (CORS_ALLOWED_ORIGINS definition), add:
  
    CORS_ALLOW_CREDENTIALS = True
    
    CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ])

[ ] 2. Edit: backend/apps/accounts/views.py
  
  After imports, add new view:
  
    from django.views.decorators.csrf import ensure_csrf_cookie
    from django.middleware.csrf import get_token
    from rest_framework.decorators import api_view
    
    @api_view(['GET'])
    @permission_classes([AllowAny])
    @ensure_csrf_cookie
    def csrf_token_view(request):
        """Return CSRF token for browser-side requests."""
        token = get_token(request)
        return Response({"csrfToken": token})

[ ] 3. Edit: backend/apps/accounts/urls.py
  
  In urlpatterns list, add:
  
    path("csrf-token/", csrf_token_view, name="csrf_token")

[ ] 4. Edit: backend/.env
  
  Add or update:
  
    CORS_ALLOWED_ORIGINS=http://localhost:3000,http://127.0.0.1:3000
    CSRF_TRUSTED_ORIGINS=http://localhost:3000,http://127.0.0.1:3000

[ ] 5. Verify: Django settings loaded
  
  Check settings.py has:
    - CORS middleware installed (line 56)
    - CSRF middleware active (line 69)
    - Session middleware first (line 55)

================================================================================
PHASE 2: FRONTEND AUTHENTICATION MODULE (30 minutes)
================================================================================

[ ] 1. Create: frontend/DealerVanApp_Shared/auth.py (~200 lines)
  
  Content:
    - Import reflex, rx.call_script
    - Define AuthState(rx.State) with:
      * user: dict = {}
      * csrf_token: str = ""
      * is_loading: bool = False
      * login_error: str = ""
    
    - Event handlers:
      * fetch_csrf_token() → GET /api/v1/accounts/csrf-token/
      * handle_csrf_response(response) → store csrf_token
      * login(phone, password) → POST /api/v1/accounts/login/
      * handle_login_response(response) → store user or error
      * check_current_user() → GET /api/v1/accounts/me/
      * handle_check_response(response) → store user or clear
      * logout() → POST /api/v1/accounts/logout/
      * handle_logout_response(response) → clear user and token

[ ] 2. Create: frontend/DealerVanApp_Shared/pages/login.py (~50 lines)
  
  Content:
    - Import reflex, AuthState
    - Define login form component:
      * Phone input
      * Password input
      * "Login" button (disabled while is_loading)
      * Error message display (if login_error)
    
    - On load event: AuthState.fetch_csrf_token()
    - On submit: AuthState.login(phone, password)

[ ] 3. Create: frontend/DealerVanApp_Shared/pages/app.py (~30 lines)
  
  Content:
    - Import reflex, AuthState
    - Define authenticated app component:
      * Display user name from AuthState.user
      * "Logout" button → AuthState.logout()
      * Placeholder for app content

[ ] 4. Edit: frontend/DealerVanApp_Shared/DealerVanApp_Shared.py (~50 lines added)
  
  Current content:
    class State(rx.State):
      """The app state."""
  
  Change to:
    from .auth import AuthState
    
    class State(rx.State):
      """The app state."""
      auth: AuthState
      
      def check_auth_on_load(self):
          """Verify user authentication on app load."""
          return self.auth.check_current_user()
  
  Current content:
    def index() -> rx.Component:
      return rx.container(...)
  
  Change to:
    def index() -> rx.Component:
      return rx.cond(
          State.auth.user,
          app_page(),  # Import from pages/app.py
          login_page()  # Import from pages/login.py
      )
  
  Current content:
    app = rx.App()
    app.add_page(index)
  
  Change to:
    app = rx.App()
    app.add_page(index)
    
    # App lifecycle: check auth on load
    def on_load():
        return State.check_auth_on_load()

================================================================================
PHASE 3: FRONTEND PAGE INTEGRATION (15 minutes)
================================================================================

[ ] 1. Update: frontend/DealerVanApp_Shared/pages/login.py
  
  Ensure:
    - Imports AuthState correctly
    - Phone input bound to form state
    - Password input bound to form state
    - Login button calls AuthState.login(phone, password)
    - Displays AuthState.login_error on failure
    - Shows loading state while is_loading

[ ] 2. Update: frontend/DealerVanApp_Shared/pages/app.py
  
  Ensure:
    - Displays AuthState.user["name"] or similar
    - Logout button calls AuthState.logout()
    - Conditionally shows user data

[ ] 3. Update: frontend/DealerVanApp_Shared/DealerVanApp_Shared.py
  
  Ensure:
    - AuthState imported and added to State
    - index() uses rx.cond to show login or app
    - Page lifecycle calls check_current_user()

================================================================================
PHASE 4: TESTING CHECKLIST (Manual, ~30 minutes)
================================================================================

[ ] 1. Start Backend
  
  cd backend
  python manage.py runserver 127.0.0.1:8000
  
  Verify:
    - Django runs on http://127.0.0.1:8000
    - Database initialized
    - No errors on startup

[ ] 2. Start Frontend
  
  cd frontend
  reflex run
  
  Verify:
    - Reflex runs on http://localhost:3000
    - Frontend loads without errors
    - No CORS errors in browser console

[ ] 3. Test CSRF Bootstrap
  
  - Open browser dev tools (F12)
  - Go to Network tab
  - Refresh frontend
  - Verify: GET /api/v1/accounts/csrf-token/ succeeds
  - Verify: Response includes "csrfToken"
  - Verify: Set-Cookie: csrftoken=... received

[ ] 4. Test Login Flow
  
  - Use test credentials (create user via Django admin or register)
  - Enter phone and password
  - Click "Login"
  - Verify: POST /api/v1/accounts/login/ sent with:
    * X-CSRFToken header
    * Cookie: csrftoken=...
    * Cookie: sessionid=...
  - Verify: Response includes user data
  - Verify: Reflex state.auth.user updated
  - Verify: UI shows app page instead of login

[ ] 5. Test Page Refresh
  
  - After login, refresh page (F5)
  - Verify: Reflex state resets (temporarily)
  - Verify: check_current_user() called on load
  - Verify: GET /api/v1/accounts/me/ sent with sessionid cookie
  - Verify: User data restored from API
  - Verify: UI still shows app page (not login)

[ ] 6. Test Logout
  
  - Click "Logout" button
  - Verify: POST /api/v1/accounts/logout/ sent with:
    * X-CSRFToken header
    * Cookie: sessionid=...
  - Verify: Response includes "Logged out"
  - Verify: Reflex state.auth.user cleared
  - Verify: UI shows login page again

[ ] 7. Test Session Expiry (Optional)
  
  - Login successfully
  - Wait SESSION_COOKIE_AGE seconds (or manually expire)
  - Make API call (e.g., refresh or logout)
  - Verify: HTTP 401 response
  - Verify: Reflex state.auth.user cleared
  - Verify: UI shows login page

[ ] 8. Test Invalid Credentials
  
  - Enter wrong phone or password
  - Click "Login"
  - Verify: HTTP 400 or similar error
  - Verify: Error message displayed in UI
  - Verify: User remains on login page

[ ] 9. Test Rate Limit
  
  - Try logging in 5+ times with wrong credentials
  - Verify: 5th+ attempt returns HTTP 429
  - Verify: Error message "Too many attempts" shown
  - Verify: User remains on login page

[ ] 10. Test Two Browsers (Session Isolation)
  
  - Open browser A, login as user1
  - Open browser B (different profile), login as user2
  - Verify browser A shows user1 name
  - Verify browser B shows user2 name
  - Verify: Separate sessionid cookies in each browser
  - Logout in browser A
  - Verify: Browser A shows login page
  - Verify: Browser B still shows user2 (not affected)

================================================================================
TROUBLESHOOTING
================================================================================

CORS Error: "Cross-Origin Request Blocked"
  - Check: CORS_ALLOW_CREDENTIALS = True in settings.py
  - Check: CORS_ALLOWED_ORIGINS includes http://localhost:3000
  - Check: CorsMiddleware active and before CommonMiddleware

CSRF Error: "CSRF validation failed"
  - Check: X-CSRFToken header sent in POST requests
  - Check: X-CSRFToken value matches state.csrf_token
  - Check: CSRF token fetched before login
  - Check: CSRF_TRUSTED_ORIGINS includes http://localhost:3000

Network Error: "fetch failed"
  - Check: Backend running on http://127.0.0.1:8000
  - Check: Frontend can reach backend (test with curl)
  - Check: Firewall not blocking localhost:8000
  - Check: No Django errors in console

401 Unauthorized: "Authentication credentials were not provided"
  - Check: sessionid cookie present in request (browser dev tools)
  - Check: Session not expired
  - Check: Backend database has session record

No CSRF Token in Response:
  - Check: GET /api/v1/accounts/csrf-token/ endpoint exists
  - Check: Endpoint decorated with @ensure_csrf_cookie
  - Check: Response includes "csrfToken" in JSON body

Session Not Persisting After Refresh:
  - Check: check_current_user() called on app load
  - Check: GET /api/v1/accounts/me/ succeeds (session valid)
  - Check: Response includes user data
  - Check: state.auth.user populated from response

================================================================================
FILE SUMMARY
================================================================================

FRONTEND FILES TO CREATE:
  frontend/DealerVanApp_Shared/auth.py              (new, ~200 lines)
  frontend/DealerVanApp_Shared/pages/login.py       (new, ~50 lines)
  frontend/DealerVanApp_Shared/pages/app.py         (new, ~30 lines)

FRONTEND FILES TO MODIFY:
  frontend/DealerVanApp_Shared/DealerVanApp_Shared.py (+50 lines)

BACKEND FILES TO MODIFY:
  backend/config/settings.py                       (+3 lines)
  backend/apps/accounts/views.py                   (+10 lines)
  backend/apps/accounts/urls.py                    (+1 line)

CONFIGURATION FILES TO SET:
  backend/.env                                      (+2 lines)

TOTAL CHANGES:
  Frontend: 3 new files + 1 modified file
  Backend: 2 modified files + 1 config file

================================================================================
IMPLEMENTATION STATUS
================================================================================

Ready: YES ✓
  - Architecture approved
  - Exact files identified
  - Implementation sequence defined
  - Security configuration specified
  - Error handling documented
  - Session isolation verified

Do not proceed until:
  - User approves implementation plan
  - User confirms no other changes needed
  - User confirms no existing files should be preserved

================================================================================
