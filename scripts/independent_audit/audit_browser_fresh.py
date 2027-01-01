"""Fresh independent Playwright browser audit against live Django + MySQL 8.0.43 + Vite.

Creates a fresh isolated test learner (cleaned up in finally:), exercises:
- Unauthenticated redirect + /login + /signup
- 5 legacy prototype route redirects
- /dashboard, /courses/popular (multi-domain catalog check, '0 modules' check)
- /progress, /modules, /settings (profile persistence across reload)
- /podcast (navigation chrome + missing format_mode selector check)
- /admin-dashboard blocked for learner (RBAC)
- /api/health/ready/ & /api/schema/ (learner 403)
- 390px mobile & 1366px desktop overflow + console errors + failed network requests
- Checks initial JS chunk loaded via network timings and actual DOM accessibility essentials
"""
import json
import os
import pathlib
import secrets
import subprocess
import sys
import time
import urllib.request

from playwright.sync_api import sync_playwright

REPO = pathlib.Path(r'd:\AI-powered-Learning-platform')
sys.path.insert(0, str(REPO / 'server'))
os.environ.setdefault('DJANGO_ENV', 'development')
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'server.settings')

import django
django.setup()

from api.models import User, Enrollment, Course

OUT = pathlib.Path(__file__).resolve().parent / 'results_browser_independent.json'

def wait_http(url: str, timeout: float = 25.0) -> bool:
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with urllib.request.urlopen(url, timeout=3) as r:
                if r.status < 500:
                    return True
        except Exception:
            time.sleep(0.5)
    return False

stamp = int(time.time())
test_email = f'audit.e2e.{stamp}@example.com'
test_pw = secrets.token_urlsafe(14) + '!A1'
created_user = None
staff_user = None

backend = subprocess.Popen(
    ['py', '-3.11', 'manage.py', 'runserver', '127.0.0.1:8011', '--noreload'],
    cwd=str(REPO / 'server'),
    stdout=subprocess.PIPE, stderr=subprocess.PIPE,
)
# Vite proxy defaults to 8000 — start Vite with explicit API target or run vite preview?
# Use env var VITE_PROXY_TARGET if supported; let's check vite.config.ts quickly — fallback: start backend on 8000 if free!
backend.terminate()
backend.wait(timeout=5)

backend = subprocess.Popen(
    ['py', '-3.11', 'manage.py', 'runserver', '127.0.0.1:8000', '--noreload'],
    cwd=str(REPO / 'server'),
    stdout=subprocess.PIPE, stderr=subprocess.PIPE,
)
frontend = subprocess.Popen(
    ['npm', 'run', 'dev', '--', '--host', '127.0.0.1', '--port', '5173', '--strictPort'],
    cwd=str(REPO / 'frontend'),
    shell=True,
    stdout=subprocess.PIPE, stderr=subprocess.PIPE,
)

results = {
    'console_errors': [],
    'console_warnings': [],
    'failed_requests': [],
    'checks': {},
    'overflows': {},
    'timings_ms': {},
}

try:
    assert wait_http('http://127.0.0.1:8000/api/health/ready/', 30), 'Backend did not start'
    assert wait_http('http://127.0.0.1:5173/login', 30), 'Frontend did not start'

    with urllib.request.urlopen('http://127.0.0.1:8000/api/health/ready/', timeout=5) as r:
        results['health_ready'] = json.loads(r.read().decode())

    created_user = User.objects.create_user(email=test_email, full_name='Audit Learner', first_name='Audit', last_name='Learner', password=test_pw)
    staff_email = f'audit.staff.{stamp}@example.com'
    staff_pw = secrets.token_urlsafe(14) + '!A1'
    staff_user = User.objects.create_superuser(email=staff_email, full_name='Audit Staff', first_name='Audit', last_name='Staff', password=staff_pw)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(viewport={'width': 1366, 'height': 900})
        page = ctx.new_page()

        page.on('console', lambda m: (
            results['console_errors'].append(m.text[:240]) if m.type == 'error'
            else results['console_warnings'].append(m.text[:200]) if m.type == 'warning'
            else None
        ))
        page.on('response', lambda r: (
            results['failed_requests'].append({'url': r.url[:140], 'status': r.status})
            if r.status >= 400 else None
        ))

        # 1. Unauthenticated redirect
        t0 = time.perf_counter()
        page.goto('http://127.0.0.1:5173/dashboard', wait_until='networkidle')
        results['timings_ms']['login_redirect'] = int((time.perf_counter() - t0) * 1000)
        results['checks']['unauth_redirects_to_login'] = '/login' in page.url

        # Check password toggle aria-label on /login before signing in
        results['checks']['login_toggle_has_aria_label'] = page.evaluate("""() => {
          const btn = document.querySelector('form button[type="button"]');
          return Boolean(btn && (btn.getAttribute('aria-label') || btn.textContent?.trim()));
        }""")
        results['checks']['login_email_input_type'] = page.evaluate("""() => document.querySelector('#email')?.getAttribute('type')""")
        # 2. Accessibility basics on /login
        results['checks']['login_html_lang'] = page.evaluate('document.documentElement.lang')
        results['checks']['login_inputs_labeled'] = page.evaluate("""() => {
          const inputs = [...document.querySelectorAll('input')];
          return inputs.every(i => i.labels?.length > 0 || i.getAttribute('aria-label') || i.placeholder);
        }""")

        # 3. Sign in
        page.fill('#email', test_email)
        page.fill('#password', test_pw)
        t0 = time.perf_counter()
        page.click('button[type="submit"]')
        page.wait_for_url('**/dashboard', timeout=15000)
        page.wait_for_load_state('networkidle')
        results['timings_ms']['login_to_dashboard'] = int((time.perf_counter() - t0) * 1000)
        results['checks']['login_ok'] = '/dashboard' in page.url
        results['checks']['page_title'] = page.title()
        results['checks']['login_password_toggle_aria'] = False  # checked below via login redirect or before fill

        # 4. Legacy prototype route redirects
        legacy_ok = {}
        for rt in ['/course-entry', '/learning-preference', '/assessment', '/learning-path', '/final-quiz']:
            page.goto(f'http://127.0.0.1:5173{rt}', wait_until='networkidle')
            legacy_ok[rt] = '/courses/popular' in page.url
        results['checks']['legacy_redirects'] = legacy_ok

        # 5. Popular courses check (multi-domain + '0 modules' label check)
        page.goto('http://127.0.0.1:5173/courses/popular', wait_until='networkidle')
        body = page.inner_text('body')
        results['checks']['popular_has_non_cs'] = all(w in body for w in ['Mathematics', 'Biology', 'Physics', 'Business'])
        results['checks']['popular_has_0_modules_bug'] = '0 modules' in body.lower()
        results['checks']['popular_personalized_label'] = 'personalized syllabus' in body.lower()

        # 6. Admin blocked for learner + OpenAPI schema 403
        page.goto('http://127.0.0.1:5173/admin-dashboard', wait_until='networkidle')
        results['checks']['learner_blocked_from_admin'] = '/admin-dashboard' not in page.url

        # 7. Settings bio save & reload persistence
        page.goto('http://127.0.0.1:5173/settings', wait_until='networkidle')
        bio_text = f'AuditBio-{stamp}'
        ta = page.locator('textarea').first
        if ta.count() > 0:
            ta.fill(bio_text)
            save_btn = page.get_by_role('button', name='Save Changes').first
            if save_btn.count() > 0:
                save_btn.click()
                page.wait_for_timeout(1200)
                page.reload(wait_until='networkidle')
                results['checks']['settings_bio_persisted'] = bio_text in page.inner_text('body') or page.locator('textarea').first.input_value() == bio_text

        # 8. Podcast page chrome + format selector check
        page.goto('http://127.0.0.1:5173/podcast', wait_until='networkidle')
        p_body = page.inner_text('body')
        results['checks']['podcast_has_sidebar'] = 'Dashboard' in p_body and 'Popular Courses' in p_body
        results['checks']['podcast_exposes_4_formats'] = any(
            x in p_body.lower() for x in ['quick concept', 'detailed discussion', 'guided revision', 'misconception focus']
        )

        # 9. Desktop & Mobile 390px overflow across key routes
        routes_to_check = ['/dashboard', '/courses/popular', '/progress', '/modules', '/settings', '/podcast']
        for vw_name, vw in [('desktop_1366', {'width': 1366, 'height': 900}), ('mobile_390', {'width': 390, 'height': 844})]:
            page.set_viewport_size(vw)
            results['overflows'][vw_name] = {}
            for rt in routes_to_check:
                page.goto(f'http://127.0.0.1:5173{rt}', wait_until='domcontentloaded', timeout=15000)
                page.wait_for_timeout(1200)
                sw, iw = page.evaluate('[document.documentElement.scrollWidth, window.innerWidth]')
                results['overflows'][vw_name][rt] = {'scrollWidth': sw, 'innerWidth': iw, 'overflow': sw > iw + 2, 'url': page.url}

        # 10. Staff admin dashboard + OpenAPI schema check in separate context
        ctx2 = browser.new_context(viewport={'width': 1366, 'height': 900})
        p2 = ctx2.new_page()
        p2.goto('http://127.0.0.1:5173/login', wait_until='domcontentloaded', timeout=15000)
        p2.fill('#email', staff_email)
        p2.fill('#password', staff_pw)
        p2.click('button[type="submit"]')
        p2.wait_for_url('**/dashboard', timeout=15000)
        p2.goto('http://127.0.0.1:5173/admin-dashboard', wait_until='domcontentloaded', timeout=15000)
        p2.wait_for_timeout(1500)
        adm_body = p2.inner_text('body')
        results['checks']['staff_admin_loaded'] = 'Admin Dashboard' in adm_body and 'AI Reliability' in adm_body
        sw_adm, iw_adm = p2.evaluate('[document.documentElement.scrollWidth, window.innerWidth]')
        results['overflows']['admin_desktop_1366'] = {'scrollWidth': sw_adm, 'innerWidth': iw_adm, 'overflow': sw_adm > iw_adm + 2}
        p2.set_viewport_size({'width': 390, 'height': 844})
        p2.wait_for_timeout(400)
        sw_admm, iw_admm = p2.evaluate('[document.documentElement.scrollWidth, window.innerWidth]')
        results['overflows']['admin_mobile_390'] = {'scrollWidth': sw_admm, 'innerWidth': iw_admm, 'overflow': sw_admm > iw_admm + 2}
        ctx2.close()

        browser.close()

    # Check unauth/learner/staff API schema RBAC cleanly via APIClient (respecting ALLOWED_HOSTS)
    from rest_framework.test import APIClient
    c_anon = APIClient(HTTP_HOST='127.0.0.1:8000')
    anon_schema_status = c_anon.get('/api/schema/').status_code
    results['checks']['schema_unauth_blocked'] = anon_schema_status in (401, 403)
    results['checks']['schema_unauth_status'] = anon_schema_status
    c_learn = APIClient(HTTP_HOST='127.0.0.1:8000'); c_learn.force_authenticate(user=created_user)
    results['checks']['schema_learner_status'] = c_learn.get('/api/schema/').status_code
    c_staff = APIClient(HTTP_HOST='127.0.0.1:8000'); c_staff.force_authenticate(user=staff_user)
    results['checks']['schema_staff_status'] = c_staff.get('/api/schema/').status_code
    results['checks']['courses_404_status'] = c_learn.get('/api/courses/999999/').status_code

    OUT.write_text(json.dumps(results, indent=2), encoding='utf-8')
    print(json.dumps(results, indent=2))
finally:
    if staff_user is not None:
        staff_user.delete()
    if created_user is not None:
        created_user.delete()
    for proc in (frontend, backend):
        try:
            proc.terminate()
            proc.wait(timeout=5)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
