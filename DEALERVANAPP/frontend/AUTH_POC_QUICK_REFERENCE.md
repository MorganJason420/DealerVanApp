# Quick Reference — Authentication PoC Commands & Checklist

## 🚀 QUICK START

### Setup (One-Time)

```bash
# 1. Create test admin account
cd backend
python manage.py create_first_administrator \
  --phone "+254712345678" \
  --name "Test Admin" \
  --password "REPLACE_WITH_LOCAL_TEST_PASSWORD"

# 2. Verify database is accessible
python manage.py check

# Output should show: System check identified no issues (0 silenced).
```

### Running the PoC

```bash
# Terminal 1: Django Backend
cd backend
python manage.py runserver 0.0.0.0:8000
# Output: Starting development server at http://0.0.0.0:8000/

# Terminal 2: Reflex Frontend
cd frontend
.venv\Scripts\activate  # Windows
reflex run --env dev
# Output: Frontend running at http://localhost:3000

# Browser: http://localhost:3000
```

---

## 📋 TEST CREDENTIALS

**Administrator**
```
Phone: +254712345678
Password: REPLACE_WITH_LOCAL_TEST_PASSWORD
Role: ADMINISTRATOR
Status: ACTIVE
```

**Brand Ambassador (Optional)**
```
Phone: +254722345678
Password: REPLACE_WITH_LOCAL_TEST_PASSWORD
Role: BRAND_AMBASSADOR
Status: ACTIVE
```

---

## ✅ PRE-TEST CHECKLIST

```
[ ] PostgreSQL running and accessible
[ ] Django migrations applied (python manage.py migrate)
[ ] Test admin account created
[ ] Django backend running (port 8000)
[ ] Reflex frontend running (port 3000)
[ ] Browser can access http://localhost:3000
[ ] No CORS errors in browser console
[ ] Developer Tools (F12) open for inspection
```

---

## 🧪 TESTING QUICK REFERENCE

### Test 1: Login Success
```
Input:
  Phone: +254712345678
  Password: REPLACE_WITH_LOCAL_TEST_PASSWORD
Expected:
  ✓ Login succeeds (200 OK)
  ✓ User info displayed
  ✓ sessionid cookie in DevTools
  ✓ is_authenticated = true
```

### Test 2: Session Persistence
```
After login, click "Check Session"
Expected:
  ✓ Returns 200 OK
  ✓ Shows "Session valid: Test Admin"
  ✓ User ID matches login response
```

### Test 3: Wrong Password
```
Input:
  Phone: +254712345678
  Password: WrongPassword123
Expected:
  ✓ Login fails (400 error)
  ✓ Error message shown
  ✓ No sessionid cookie created
```

### Test 4: Logout
```
After login, click "Logout"
Expected:
  ✓ Logout succeeds (200 OK)
  ✓ Login form displayed
  ✓ is_authenticated = false
  ✓ State cleared
```

### Test 5: No Session
```
Clear cookies (DevTools > Delete sessionid)
Click "Check Session"
Expected:
  ✓ Returns 401 Unauthorized
  ✓ Error message shown
```

### Test 6: Multiple Browsers
```
Browser 1: Login as Admin
Browser 2: Login as Ambassador (if created)
Each: Click "Check Session"
Expected:
  ✓ Browser 1 shows Admin data
  ✓ Browser 2 shows Ambassador data
  ✓ Different sessionid cookies
  ✓ No cross-contamination
```

### Test 7: Global State
```
After login, check DevTools > Application > Local Storage
Expected:
  ✓ No sessionid cookie stored
  ✓ No passwords stored
  ✓ No CSRF tokens stored
  ✓ Only non-sensitive metadata
```

### Test 8: CSRF (POST)
```
After login, click "Logout" (POST request)
Expected:
  ✓ POST succeeds (200 OK)
  ✓ No explicit X-CSRFToken header needed
  ✓ DRF handles CSRF automatically
```

### Test 9: Page Refresh
```
After login, press F5
Expected:
  ✓ Login form briefly visible (state reset)
  ✓ sessionid cookie persists
  ✓ Click "Check Session" succeeds
  ✓ Session still valid
```

---

## 🔍 BROWSER INSPECTOR CHECKS

### Cookies (DevTools > Application > Cookies)
```
Expected to see:
  Name: sessionid
  Value: [hex string]
  Domain: localhost
  Path: /
  Expires: [8 hours from login]
  HttpOnly: ✓ (checked)
  Secure: ✓ (checked in production)
  SameSite: Lax
```

### Network Tab (DevTools > Network)
```
Login POST request:
  Request:
    POST /api/v1/accounts/login/
    Body: {"phone": "...", "password": "..."}
  Response:
    Status: 200 OK
    Set-Cookie: sessionid=... (HttpOnly)
    Body: {"id": 1, "phone": "...", "role": "...", ...}

Subsequent GET /me/ request:
  Request:
    GET /api/v1/accounts/me/
    Cookie: sessionid=... (sent automatically)
  Response:
    Status: 200 OK
    Body: {"id": 1, "phone": "...", "role": "...", ...}
```

### Console (DevTools > Console)
```
Expected:
  ✓ No errors about CORS
  ✓ No warnings about cookies
  ✓ No sensitive data logged
```

---

## 🛠️ TROUBLESHOOTING

### CORS Error: "No 'Access-Control-Allow-Origin' header"
```bash
# Edit: backend/config/settings.py
CORS_ALLOWED_ORIGINS = ["http://localhost:3000"]

# Then restart Django
```

### Connection Refused (Cannot reach Django)
```
Verify:
  - Django running on port 8000
  - Firewall not blocking localhost:8000
  - PostgreSQL accessible
  - No "address already in use" error
```

### Login Fails with 500 Error
```bash
# Check Django logs for error
# Common issues:
  - Django not running
  - PostgreSQL connection failed
  - Migrations not applied: python manage.py migrate
```

### CSRF 403 Error on Logout (Unlikely)
```
Expected: CSRF handled automatically by DRF
If 403 occurs: Backend may require explicit token endpoint
  Mitigation: Document and propose CSRF endpoint
  Risk Level: LOW (should not occur)
```

### Sessionid Not Persisting
```
DevTools > Application > Cookies > Check sessionid
  - Should have HttpOnly flag
  - Should have SameSite=Lax
  - Should NOT be deleted after login
If missing:
  - Login may have failed (check Network tab)
  - Browser may have privacy mode (cookies auto-delete)
  - Try different browser/incognito
```

---

## 📊 SUCCESS CRITERIA CHECKLIST

After running all 9 tests, verify:

```
Test Results:
  [ ] Test 1: Login Success ................. PASS
  [ ] Test 2: Session Persistence .......... PASS
  [ ] Test 3: Login Failure ................ PASS
  [ ] Test 4: Logout ....................... PASS
  [ ] Test 5: Unauthenticated Access ....... PASS
  [ ] Test 6: Multiple Sessions ............ PASS
  [ ] Test 7: Global State Isolation ....... PASS
  [ ] Test 8: CSRF Handling ................ PASS
  [ ] Test 9: Page Refresh Persistence .... PASS

Security:
  [ ] No passwords visible in Network tab
  [ ] No tokens visible in state
  [ ] No cookies in Local Storage
  [ ] sessionid HttpOnly flag set
  [ ] sessionid SameSite=Lax set
  [ ] Multiple browsers isolated

Backend:
  [ ] No backend modifications required
  [ ] All existing endpoints used
  [ ] Django REST Framework handles auth
  [ ] Database session validation works

Frontend:
  [ ] No new dependencies installed
  [ ] Reflex state minimal (non-sensitive)
  [ ] Error handling complete
  [ ] No hardcoded credentials
  [ ] Per-connection httpx client works
```

**Result**: 
- All tests PASS + All security checks PASS = ✓ PROCEED TO PHASE 2A
- Any test FAIL = Document issue and determine if blocker

---

## 📚 DOCUMENTATION FILES

| File | Purpose | Read For |
|------|---------|----------|
| AUTH_POC_DESIGN.md | Detailed design & investigation | Technical deep-dive |
| AUTH_POC_TESTING.md | Complete test plan (9 scenarios) | Running tests |
| AUTH_POC_SUMMARY.md | Executive summary & reference | Overview & reference |
| auth_poc.py | Reflex implementation | Code reference |
| This file | Quick reference | Setup & troubleshooting |

**Read order**:
1. This file (quick start)
2. AUTH_POC_TESTING.md (test plan)
3. AUTH_POC_DESIGN.md (if issues arise)
4. auth_poc.py (reference implementation)

---

## 🎯 NEXT STEPS AFTER TESTING

### If All Tests Pass ✓
```
1. Document test results
2. Archive auth_poc.py as reference
3. Begin Phase 2A: Application Foundation
4. Use proven pattern for real authentication
```

### If Any Test Fails ✗
```
1. Document failure (status code, error message)
2. Run troubleshooting from this document
3. Check AUTH_POC_DESIGN.md for known limitations
4. Determine if blocker or simple fix
5. Report findings and next steps
```

---

## 📞 HELP REFERENCE

**Django Backend Issues**
→ See: backend/docs/setup-guide.md

**API Endpoints**
→ See: backend/docs/api-documentation.md

**Django Auth Models**
→ See: backend/apps/accounts/models.py

**Reflex Documentation**
→ See: https://reflex.dev/docs/

**This PoC Design**
→ See: AUTH_POC_DESIGN.md

---

## ⏱️ ESTIMATED TIMELINE

```
Setup:              5-10 minutes
  Create test admin account
  Verify connections

Test Scenario 1-5:  15-20 minutes
  Basic login, session, logout flows
  
Test Scenario 6-9:  10-15 minutes
  Multi-browser, state isolation, edge cases
  
Verification:       5-10 minutes
  DevTools inspection
  Security checks

Total:              35-55 minutes
```

**After testing**: Document results and proceed to Phase 2A

---

## 🔐 SECURITY REMINDERS

```
✓ Never commit passwords to Git
✓ Never expose DJANGO_SECRET_KEY
✓ Never store session cookies in code
✓ Never log authentication data
✓ Always use HttpOnly for cookies
✓ Always validate on server-side
✓ Always check account status (ACTIVE)
✓ Always use https in production (CSRF_COOKIE_SECURE=True)
✓ Always test with multiple users
✓ Always isolate per-connection (not global)
```

---

**Version**: 1.0  
**Last Updated**: 2026-12-04  
**Status**: Ready for Testing  

**Start with Section 🚀 QUICK START, then follow 📋 TEST CHECKLIST**
