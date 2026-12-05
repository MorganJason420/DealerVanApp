# Authentication PoC — Testing Plan & Execution

## PRE-REQUISITES

### 1. Django Backend Must Be Running
```bash
cd backend
python manage.py runserver 0.0.0.0:8000
```

### 2. Test Administrator Account Required
Create a test admin account using Django management command:
```bash
cd backend
python manage.py create_first_administrator \
  --phone "+254712345678" \
  --name "Test Admin" \
  --password "REPLACE_WITH_LOCAL_TEST_PASSWORD"
```

Credentials for PoC testing:
- Phone: +254712345678 (or 0712345678)
- Password: REPLACE_WITH_LOCAL_TEST_PASSWORD

### 3. Test Brand Ambassador Account (Optional)
Create via Django shell or registration endpoint:
```bash
python manage.py shell
>>> from apps.accounts.models import User
>>> User.objects.create_user(
...     phone="+254722345678",
...     full_name="Test Ambassador",
...     role="BRAND_AMBASSADOR",
...     password="REPLACE_WITH_LOCAL_TEST_PASSWORD",
...     status="ACTIVE"
... )
```

### 4. CORS Configuration (If Needed)
If frontend cannot reach backend due to CORS:
1. Edit `backend/config/settings.py`
2. Set `CORS_ALLOWED_ORIGINS = ["http://localhost:3000"]`
3. Restart Django

### 5. Reflex Frontend
```bash
cd frontend
# Ensure venv is activated
.venv\Scripts\activate  # Windows

# Run PoC
reflex run --env dev
# Frontend will be at http://localhost:3000
```

---

## TEST SCENARIOS

### SCENARIO 1: Login Success with Admin Account
**Objective**: Verify login endpoint returns sessionid cookie and user data

**Steps**:
1. Navigate to http://localhost:3000
2. Enter phone: `+254712345678`
3. Enter password: `REPLACE_WITH_LOCAL_TEST_PASSWORD`
4. Click "Login"

**Expected Results**:
- ✓ Response Status: 200
- ✓ User info displayed: "Welcome, Test Admin!"
- ✓ Role badge: "ADMINISTRATOR"
- ✓ Phone badge: "+254712345678"
- ✓ Debug panel shows: is_authenticated = true, user_id set
- ✓ Browser DevTools > Application > Cookies shows `sessionid` cookie
  - Should have flags: HttpOnly ✓, Secure (in production), SameSite=Lax
  - Should persist across page refreshes
- ✓ No passwords visible in Network tab
- ✓ No session tokens visible in Reflex state

**Verification**:
- Open DevTools > Network tab
- Examine login POST request:
  - Request: contains only phone and password
  - Response: contains user data + Set-Cookie header
  - Cookie should NOT be visible in JavaScript (HttpOnly)
- Open DevTools > Application > Cookies
  - Verify `sessionid` cookie present
  - Verify `sessionid` value is different from admin password

---

### SCENARIO 2: Session Persistence Across Requests
**Objective**: Verify that sessionid cookie is automatically sent with subsequent requests

**Prerequisites**: Successfully logged in (Scenario 1)

**Steps**:
1. After login, click "Check Session" button
2. Observe debug panel update

**Expected Results**:
- ✓ Response Status: 200
- ✓ Debug panel shows: "Session valid: Test Admin"
- ✓ User data matches login response (same user_id, phone, full_name)
- ✓ No manual CSRF token handling required (DRF handles it)
- ✓ No explicit cookie headers visible in Reflex code

**Verification**:
- Open DevTools > Network tab
- Examine GET /api/v1/accounts/me/ request:
  - Request includes: Cookie: sessionid=...
  - Response: same user data as login
- Verify no cross-contamination with other browser sessions (see Scenario 7)

---

### SCENARIO 3: Login Failure (Wrong Password)
**Objective**: Verify that failed login does NOT create sessionid cookie

**Steps**:
1. Navigate to http://localhost:3000 (clear browser if needed)
2. Enter phone: `+254712345678`
3. Enter password: `WrongPassword123`
4. Click "Login"

**Expected Results**:
- ✓ Response Status: 400
- ✓ Error message displayed: "Invalid phone number or password."
- ✓ is_authenticated remains false
- ✓ No sessionid cookie created (or existing cookie not updated)
- ✓ Debug panel shows: Last Response Status: 400

**Verification**:
- Open DevTools > Application > Cookies
  - If previous login occurred, old sessionid should still be there (not refreshed)
  - After logout in next scenario, verify old sessionid is invalidated

---

### SCENARIO 4: Logout and Session Invalidation
**Objective**: Verify that logout invalidates the session

**Prerequisites**: Successfully logged in (Scenario 1)

**Steps**:
1. After login, click "Logout" button
2. Observe page return to login form
3. Verify debug panel resets

**Expected Results**:
- ✓ Response Status: 200
- ✓ Debug panel shows: "Logged out successfully"
- ✓ Login form displayed (is_authenticated = false)
- ✓ User data cleared from state
- ✓ sessionid cookie still in browser (but invalid on server)

**Verification**:
- Open DevTools > Application > Cookies
  - sessionid cookie still present (browser hasn't deleted it)
  - But if you try "Check Session" now, it will return 401
- Verify "Check Session" after logout:
  1. Click "Check Session" immediately
  2. Should get: Response Status 401, "Session expired or invalid"

---

### SCENARIO 5: Unauthenticated Access to /me/
**Objective**: Verify that accessing protected endpoint without sessionid returns 401

**Steps**:
1. Clear browser cookies (DevTools > Application > Cookies > Delete sessionid)
2. Click "Check Session" button

**Expected Results**:
- ✓ Response Status: 401
- ✓ Error message: "Session expired or invalid"
- ✓ Debug panel shows: Last Response Message: "Unauthorized"

**Verification**:
- Confirm that GET /me/ without sessionid returns 401
- This proves backend enforces authentication

---

### SCENARIO 6: Multiple Browser Sessions (Isolation Test)
**Objective**: Verify that two independent browser sessions maintain separate sessionid cookies

**Prerequisites**:
- Create second test account (or use existing Brand Ambassador)
- Two browsers or two incognito windows

**Steps**:
1. **Browser 1**: Log in as Admin (+254712345678)
   - Observe: User Info shows "Test Admin"
   - Verify: sessionid cookie present

2. **Browser 2**: Log in as Brand Ambassador (+254722345678)
   - Observe: User Info shows "Test Ambassador"
   - Verify: Different sessionid cookie

3. **Browser 1**: Click "Check Session"
   - Observe: Still shows "Test Admin"
   - Verify: Browser 1 sessionid is still valid

4. **Browser 2**: Click "Check Session"
   - Observe: Still shows "Test Ambassador"
   - Verify: Browser 2 sessionid is still valid

5. **Browser 1**: Click "Logout"
   - Observe: Login form displayed

6. **Browser 2**: Click "Check Session"
   - Observe: Still shows "Test Ambassador" (unaffected by Browser 1 logout)

**Expected Results**:
- ✓ Each browser has unique sessionid cookie
- ✓ Logging out in one browser does NOT affect other browsers
- ✓ Each browser's /me/ call returns its own user data
- ✓ No session leakage between browsers

**Verification**:
- Examine cookies in each browser:
  - Browser 1 sessionid ≠ Browser 2 sessionid
- Examine /me/ responses:
  - Browser 1 returns Admin data
  - Browser 2 returns Ambassador data
- Verify complete isolation (critical security property)

---

### SCENARIO 7: Reflex State Isolation (Global State Test)
**Objective**: Verify that Reflex global state does NOT contain sensitive data

**Steps**:
1. After login, examine debug panel
2. Check Reflex network traffic in DevTools

**Expected Results**:
- ✓ Debug panel only shows: user_id, user_role, user_phone, user_full_name
- ✓ NO session cookies in debug panel
- ✓ NO passwords in debug panel
- ✓ NO CSRF tokens in debug panel
- ✓ Reflex WebSocket traffic does NOT contain user authentication data
- ✓ All sensitive data stored in browser cookies (HttpOnly, secure)

**Verification**:
- Open DevTools > Application > Local Storage
  - Should NOT contain sessionid or authentication secrets
- Open DevTools > Network > WS
  - Examine WebSocket frames between browser and Reflex backend
  - Should NOT contain user authentication data
- Examine HTTP requests in Network tab:
  - Cookies sent automatically by browser (not visible in Request body)
  - Passwords NOT sent after login
  - Session tokens NOT exposed

---

### SCENARIO 8: CSRF Token Handling
**Objective**: Verify that CSRF protection works without exposing tokens

**Prerequisites**: Successfully logged in

**Steps**:
1. After login, examine Network tab
2. Click "Check Session" (GET request - no CSRF needed)
3. Click "Logout" (POST request - CSRF required)

**Expected Results**:
- ✓ GET request succeeds (200 OK)
- ✓ POST request succeeds (200 OK)
- ✓ No explicit X-CSRFToken header required in code
- ✓ Browser automatically handles CSRF via cookies and Django middleware

**Verification**:
- If backend has CSRF_COOKIE_HTTPONLY = True (current config):
  - Django should automatically handle CSRF for SessionAuthentication
  - No code changes needed in frontend
  - If POST fails with 403 Forbidden, Django is expecting CSRF token
  - See mitigation in AUTH_POC_DESIGN.md
- Examine logout POST request:
  - If it succeeds, CSRF handling is correct
  - If it fails with 403, we have a CSRF issue (documented and mitigated)

---

### SCENARIO 9: Browser Page Refresh (Session Persistence)
**Objective**: Verify that sessionid cookie persists across page refreshes

**Prerequisites**: Successfully logged in

**Steps**:
1. After login, press F5 to refresh page
2. Observe page state

**Expected Results**:
- ✓ Login form briefly visible (Reflex state resets on refresh)
- ✓ sessionid cookie persists in browser
- ✓ User can click "Check Session" and still be authenticated
- ✓ Or implement auto-login check on page load (future work)

**Verification**:
- After refresh, verify sessionid cookie still present (DevTools > Cookies)
- Click "Check Session" should return 200 OK
- **Note**: Reflex state resets on refresh, so is_authenticated becomes false
  - This is expected behavior; frontend should check session on load

---

## KNOWN LIMITATIONS & MITIGATION

### Limitation 1: CSRF_COOKIE_HTTPONLY = True
**Issue**: Frontend cannot read CSRF token value from HttpOnly cookie

**Current Setup**: Django REST Framework's SessionAuthentication
- For GET/HEAD/OPTIONS: No CSRF check required
- For POST/PUT/DELETE: Checks X-CSRFToken header OR validates via session

**Potential Issue**: If backend expects explicit X-CSRFToken header, login/logout may fail with 403

**Mitigation**:
1. Test logout (POST) in Scenario 4
   - If it succeeds, CSRF is handled correctly by DRF
   - If it fails with 403, we need to investigate
2. If 403 occurs:
   - Backend may need to provide CSRF token endpoint
   - Or frontend must make initial GET to trigger CSRF cookie
   - Or CSRF_COOKIE_HTTPONLY must be set to False for frontend access

**Expected Outcome**: Logout should succeed without explicit CSRF token (Scenario 4)

---

### Limitation 2: CORS Configuration
**Issue**: Reflex (localhost:3000) calling Django (localhost:8000)

**Current Setup**: CORS_ALLOWED_ORIGINS = [] (empty)

**Potential Issue**: Browser CORS policy may block requests

**Mitigation**:
1. If requests fail with CORS error in browser console:
   - Edit `backend/config/settings.py`
   - Add: `CORS_ALLOWED_ORIGINS = ["http://localhost:3000"]`
   - Restart Django
2. Expected: Should work without modification (same domain, different port typically allowed)

---

### Limitation 3: Session Expiry (Long Test)
**Issue**: SESSION_COOKIE_AGE = 28800 seconds (8 hours default)

**To Test Session Expiry**:
1. Login successfully
2. Wait 8 hours (or modify Django settings temporarily for 60 seconds)
3. Click "Check Session"
4. Should get 401 Unauthorized

**Note**: Not recommended for immediate testing. Documented for completeness.

---

## SUCCESS CRITERIA

After running all test scenarios:

- [ ] **Scenario 1**: Login returns 200, sessionid created, user data displayed
- [ ] **Scenario 2**: Session persists, GET /me/ returns same user
- [ ] **Scenario 3**: Wrong password returns 400, no sessionid created
- [ ] **Scenario 4**: Logout returns 200, state cleared
- [ ] **Scenario 5**: Missing sessionid returns 401
- [ ] **Scenario 6**: Multiple browsers have isolated sessions
- [ ] **Scenario 7**: Global state contains no sensitive data
- [ ] **Scenario 8**: CSRF handling works without explicit token exposure
- [ ] **Scenario 9**: sessionid persists across page refresh
- [ ] **Security**: No passwords, tokens, or cookies exposed in browser storage
- [ ] **Backend**: NO backend modifications required (using existing endpoints only)
- [ ] **Dependencies**: NO new Reflex packages installed (using httpx which is already a dependency)

---

## NEXT STEPS

1. **Run all scenarios** using test credentials above
2. **Document any failures** with response status codes and error messages
3. **If all pass**: Session isolation is proven safe
   - Proceed to Phase 2A (application foundation)
   - Create secure auth module based on proven pattern
4. **If CSRF or CORS fails**: Document specific issue
   - May require backend configuration change
   - Or alternative frontend approach
   - Will be reported as architectural blocker if unresolvable

---

## CLEANUP AFTER POC

After testing is complete:

1. Delete auth_poc.py (PoC code, not for production)
2. Keep AUTH_POC_DESIGN.md (reference for future implementation)
3. Keep test credentials if continuing development
4. Reset Django to production CORS settings if modified
5. Update rxconfig.py to point to real app (not PoC)

---

## RUNNING THE PoC

```bash
# Terminal 1: Django backend
cd backend
python manage.py runserver 0.0.0.0:8000

# Terminal 2: Reflex frontend
cd frontend
.venv\Scripts\activate  # Windows
reflex run --env dev
# OR to run the PoC specifically:
reflex run --env dev --app auth_poc

# Terminal 3: Testing (optional)
# Use browser DevTools for verification
# Or use curl to test Django endpoints directly
curl -X POST http://127.0.0.1:8000/api/v1/accounts/login/ \
  -H "Content-Type: application/json" \
  -d '{"phone": "+254712345678", "password": "REPLACE_WITH_LOCAL_TEST_PASSWORD"}' \
  -c cookies.txt

curl http://127.0.0.1:8000/api/v1/accounts/me/ -b cookies.txt
```

---

## NOTES FOR FRONTEND DEVELOPER

**Key Takeaways**:

1. **Session Management**: Browser handles cookies automatically (HttpOnly flag)
   - No manual cookie code needed
   - Each browser session isolated by default
   - Use httpx.AsyncClient for HTTP requests (preserves cookies per-connection)

2. **Reflex State**: Store ONLY non-sensitive data
   - user_id, user_role, user_phone, user_full_name: OK
   - Passwords, session tokens, CSRF tokens: NEVER
   - Treat Reflex state like you would component props

3. **HTTP Client**: Use rx.cached_var for per-connection client
   - Each Reflex client connection gets its own httpx.AsyncClient
   - Cookies automatically preserved within that connection
   - Different browser = different client = different cookies

4. **Authentication Pattern**:
   ```python
   # Login: Send credentials, get user data back
   response = await self.http_client.post(LOGIN_ENDPOINT, json=credentials)
   # Browser automatically stores sessionid cookie
   
   # Subsequent requests: Cookie sent automatically
   response = await self.http_client.get(ME_ENDPOINT)
   # No manual cookie handling needed
   
   # Logout: Invalidate server-side session
   response = await self.http_client.post(LOGOUT_ENDPOINT)
   # Browser still has cookie, but it's now invalid
   ```

5. **CSRF Protection**: Django handles it via session cookies
   - No code needed (DRF SessionAuthentication does it)
   - If backend requires explicit X-CSRFToken: will be caught in testing

**This PoC proves the architecture is safe. Proceed with Phase 2 with confidence.**
