"""Django management command for CSRF verification"""
from django.core.management.base import BaseCommand
from django.middleware.csrf import CSRF_COOKIE_NAME
from django.test import Client


class Command(BaseCommand):
    help = 'CSRF Runtime Verification Test'
    
    def handle(self, *args, **options):
        self.stdout.write("\n" + "="*70)
        self.stdout.write("PHASE 1 CSRF RUNTIME VERIFICATION TEST")
        self.stdout.write("="*70)
        
        # TEST A
        self.stdout.write("\n[TEST A] GET /api/v1/accounts/csrf-token/")
        self.stdout.write("-"*70)
        try:
            client = Client()
            response = client.get('/api/v1/accounts/csrf-token/')
            self.stdout.write(f"Status Code: {response.status_code}")
            
            has_token = False
            has_cookie = False
            
            if response.status_code == 200:
                try:
                    data = response.json()
                    has_token = 'csrfToken' in data and bool(data['csrfToken'])
                    self.stdout.write(f"Response csrfToken: {'YES' if has_token else 'NO'}")
                except ValueError:
                    self.stdout.write("Response csrfToken: NO (parse error)")
            
            has_cookie = CSRF_COOKIE_NAME in response.cookies
            self.stdout.write(f"Sets {CSRF_COOKIE_NAME} cookie: {'YES' if has_cookie else 'NO'}")
            
            result = "PASS" if (response.status_code == 200 and has_token and has_cookie) else "FAIL"
            self.stdout.write(f"RESULT: [{result}]")
        except Exception as e:
            self.stdout.write(f"RESULT: [FAIL] Exception: {e}")
        
        # TEST B
        self.stdout.write("\n[TEST B] POST login without CSRF token")
        self.stdout.write("-"*70)
        try:
            client = Client(enforce_csrf_checks=True)
            response = client.post('/api/v1/accounts/login/', 
                                 {"phone": "+27123456789", "password": "test"},
                                 content_type='application/json')
            self.stdout.write(f"Status Code: {response.status_code}")
            result = "PASS" if response.status_code == 403 else "FAIL"
            self.stdout.write(f"RESULT: [{result}]")
        except Exception as e:
            result = "PASS" if "CSRF" in str(e) else "FAIL"
            self.stdout.write(f"RESULT: [{result}] Exception: {str(e)[:50]}")
        
        # TEST C
        self.stdout.write("\n[TEST C] POST login with valid CSRF token")
        self.stdout.write("-"*70)
        try:
            client = Client()
            cr = client.get('/api/v1/accounts/csrf-token/')
            token = cr.json()['csrfToken']
            cookie = cr.cookies.get('csrftoken').value
            self.stdout.write("Token acquired: YES")
            
            client_csrf = Client(enforce_csrf_checks=True)
            client_csrf.cookies['csrftoken'] = cookie
            response = client_csrf.post(
                '/api/v1/accounts/login/',
                {"phone": "+27123456789", "password": "wrong"},
                HTTP_X_CSRFTOKEN=token,
                content_type='application/json'
            )
            self.stdout.write(f"Status Code: {response.status_code}")
            
            result = "PASS" if response.status_code != 403 else "FAIL"
            self.stdout.write(f"RESULT: [{result}]")
        except Exception as e:
            result = "FAIL" if "CSRF" in str(e) else "PARTIAL"
            self.stdout.write(f"RESULT: [{result}] {str(e)[:50]}")
        
        # TEST D
        self.stdout.write("\n[TEST D] POST login with invalid CSRF token")
        self.stdout.write("-"*70)
        try:
            client_csrf = Client(enforce_csrf_checks=True)
            client_csrf.cookies['csrftoken'] = 'fake123'
            response = client_csrf.post(
                '/api/v1/accounts/login/',
                {"phone": "+27123456789", "password": "test"},
                HTTP_X_CSRFTOKEN='faketoken',
                content_type='application/json'
            )
            self.stdout.write(f"Status Code: {response.status_code}")
            result = "PASS" if response.status_code == 403 else "FAIL"
            self.stdout.write(f"RESULT: [{result}]")
        except Exception as e:
            result = "PASS" if "CSRF" in str(e) else "FAIL"
            self.stdout.write(f"RESULT: [{result}] Exception: {str(e)[:50]}")
        
        self.stdout.write("\n" + "="*70)
        self.stdout.write("TEST COMPLETE")
        self.stdout.write("="*70 + "\n")
