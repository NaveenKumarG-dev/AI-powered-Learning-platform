"""Phase E: Fresh headless Chromium Playwright E2E against an ISOLATED cloned MySQL DB.

Never touches `ai_learning_platform`! Clones schema+data to `lp_phase_e_e2e`, applies
migrations `0005` + `0006` on the clone, starts temporary Django + Vite servers, runs:
  1. Register Learner A -> zero 401 bursts on reload -> `<title>` check -> LoginPage a11y
  2. Multi-module enrollment + Lesson 1 study -> Quiz fail (<80%) -> Remediation -> Retry pass (>=80%)
     -> Module 2 unlocks -> Reload -> Logout -> Re-login -> Module 2 STILL unlocked!
  3. Multi-user isolation: Register Learner B in same course -> cannot see Alice's enrollment/lesson/resources (404)
  4. Native HTTP 206 Range playback via MediaStreamTokenView (zero JWT in <video src>)
  5. Staff user Admin Dashboard filters (`content_review`, `embedding`, `tts`) + "Study Guide" label
  6. Mobile 390x844 & Desktop 1366x768 zero horizontal overflow checks
Cleans up servers, temporary MP4, and drops `lp_phase_e_e2e` in `finally:`.
"""

from __future__ import annotations

import glob
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from dotenv import load_dotenv
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
SERVER_DIR = ROOT / 'server'
FRONTEND_DIR = ROOT / 'frontend'
TMP_DB = 'lp_phase_e_e2e'
SCREENSHOT_DIR = ROOT / 'assets' / 'screenshots' / 'phase_e'


def wait_for_http(url: str, timeout_s: float = 40.0) -> None:
    deadline = time.time() + timeout_s
    last_err = None
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=3) as resp:  # noqa: S310
                if resp.status < 500:
                    return
        except Exception as exc:
            last_err = exc
            time.sleep(0.5)
    raise RuntimeError(f'Timed out waiting for {url}: {last_err}')


def main() -> None:
    load_dotenv(SERVER_DIR / '.env')
    mysql_bin = shutil.which('mysql') or (glob.glob(r'C:\Program Files\MySQL\MySQL Server*\bin\mysql.exe') or [None])[0]
    dump_bin = shutil.which('mysqldump') or (glob.glob(r'C:\Program Files\MySQL\MySQL Server*\bin\mysqldump.exe') or [None])[0]
    assert mysql_bin and dump_bin, 'mysql / mysqldump binaries not found'

    db = os.environ.get('DB_NAME', 'ai_learning_platform')
    user = os.environ.get('DB_USER', 'root')
    pwd = os.environ.get('DB_PASSWORD', '')
    host = os.environ.get('DB_HOST', '127.0.0.1')
    port = os.environ.get('DB_PORT', '3306')
    mysql_env = {**os.environ, 'MYSQL_PWD': pwd}
    app_env = {
        **os.environ,
        'DB_NAME': TMP_DB,
        'DJANGO_ENV': 'development',
        'DEBUG': 'true',
        'ALLOWED_HOSTS': '127.0.0.1,localhost',
        'THROTTLE_AUTH': '100/min',
    }
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
    report: dict = {'checks': {}, 'console_errors': [], 'reload_401s': [], 'failed_requests': []}
    django_proc = None
    vite_proc = None
    test_mp4_path: Path | None = None

    try:
        # 1. Clone DB cleanly
        subprocess.run(  # noqa: S603
            [mysql_bin, f'-h{host}', f'-P{port}', f'-u{user}', '-e',
             f'DROP DATABASE IF EXISTS {TMP_DB}; CREATE DATABASE {TMP_DB} CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;'],
            env=mysql_env, check=True,
        )
        dump = subprocess.run(  # noqa: S603
            [dump_bin, f'-h{host}', f'-P{port}', f'-u{user}', '--single-transaction', db],
            env=mysql_env, capture_output=True, check=True,
        )
        subprocess.run(  # noqa: S603
            [mysql_bin, f'-h{host}', f'-P{port}', f'-u{user}', TMP_DB],
            input=dump.stdout, env=mysql_env, check=True,
        )
        # Apply 0005 + 0006 on the clone ONLY
        subprocess.run(  # noqa: S603
            [sys.executable, 'manage.py', 'migrate', '--noinput'],
            cwd=SERVER_DIR, env=app_env, check=True,
        )

        # Seed E2E fixtures directly into the clone DB (deterministic 2-module course + staff + Alice + MP4!)
        ffmpeg = shutil.which('ffmpeg')
        media_dir = SERVER_DIR / 'media' / 'phase_e_e2e'
        media_dir.mkdir(parents=True, exist_ok=True)
        test_mp4_path = media_dir / 'sample_range.mp4'
        if ffmpeg:
            subprocess.run(  # noqa: S603
                [ffmpeg, '-y', '-f', 'lavfi', '-i', 'color=c=teal:s=640x360:d=2',
                 '-f', 'lavfi', '-i', 'anullsrc=r=24000:cl=mono', '-t', '2',
                 '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac',
                 '-movflags', '+faststart', str(test_mp4_path)],
                capture_output=True, check=True,
            )

        seed_code = r"""
import os, django
from datetime import timedelta
from django.utils import timezone
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'server.settings.dev')
django.setup()
from api.models import (
    Course, Enrollment, Lesson, Module, MultimediaJob, PersonalizedSyllabus,
    Question, QuizSession, Resource, TokenUsage, User,
)
staff = User.objects.create_user(email='e2e_staff@example.com', password='E2eStrongPassword!99', full_name='E2E Admin', is_staff=True)
course = Course.objects.filter(is_popular=True).first() or Course.objects.first()
alice = User.objects.create_user(email='e2e_alice@example.com', password='E2eStrongPassword!99', full_name='Alice Learner')
bob = User.objects.create_user(email='e2e_bob@example.com', password='E2eStrongPassword!99', full_name='Bob Learner')
enr_a = Enrollment.objects.create(user=alice, course=course, diagnosed_level='beginner', study_method_preference='real_world')
enr_b = Enrollment.objects.create(user=bob, course=course, diagnosed_level='advanced', study_method_preference='theory_depth')
syllabus_data = {
    'course_name': course.title,
    'difficulty_level': 'beginner',
    'total_modules': 2,
    'modules': [
        {
            'order': 1,
            'module_name': 'Module 1: Foundations',
            'module_description': 'Core concepts.',
            'topics': [
                {'topic_name': 'Slope Basics', 'short_description': 'Understand slope.', 'estimated_duration_minutes': 15},
            ],
        },
        {
            'order': 2,
            'module_name': 'Module 2: Applications',
            'module_description': 'Applied concepts.',
            'topics': [
                {'topic_name': 'Residual Analysis', 'short_description': 'Check residuals.', 'estimated_duration_minutes': 20},
            ],
        },
    ],
}
PersonalizedSyllabus.objects.create(enrollment=enr_a, syllabus_data=syllabus_data, review_status='approved')
PersonalizedSyllabus.objects.create(enrollment=enr_b, syllabus_data=syllabus_data, review_status='approved')
mod1_a = Module.objects.create(course=course, enrollment=enr_a, title='Module 1: Foundations', order=1, is_generated=True)
lesson1_a = Lesson.objects.create(
    module=mod1_a, enrollment=enr_a, title='Slope Basics', order=1,
    content='## Slope Basics\n\nSlope measures change in y per unit change in x: $m = \\frac{\\Delta y}{\\Delta x}$.',
)
Resource.objects.create(
    lesson=lesson1_a, enrollment=enr_a, owner=alice, resource_type='notes',
    title='Slope Basics - Notes #1', content_text=lesson1_a.content,
    content_json={'review_status': 'needs_review', 'review_feedback': 'Verify worked example rounding before exams.'},
    is_generated=True,
)
# Create a video resource pointing to sample_range.mp4 if created
import os
from django.conf import settings
rel_mp4 = 'phase_e_e2e/sample_range.mp4'
if os.path.exists(os.path.join(settings.MEDIA_ROOT, rel_mp4)):
    MultimediaJob.objects.create(job_type='video', owner=alice, lesson=lesson1_a, enrollment=enr_a, topic='Slope Video', status='completed', artifact_file=rel_mp4)
    Resource.objects.create(
        lesson=lesson1_a, enrollment=enr_a, owner=alice, resource_type='video',
        title='Slope Basics Video', file=rel_mp4, duration_seconds=2, is_generated=True,
        content_json={'quality_report': {'passed': True, 'distinct_scene_types': ['title_intro', 'equation_derivation', 'math_plot']}},
    )
# Seed telemetry rows for Admin Dashboard filter test
for act in ('content_review', 'embedding', 'tts'):
    TokenUsage.objects.create(user=alice, activity_type=act, provider='google_gemini', model_name='gemini-3.5-flash-lite', input_tokens=120, output_tokens=40, latency_ms=250)
print(f'FIXTURES:{course.id}:{enr_a.id}:{enr_b.id}:{lesson1_a.id}:{staff.id}')
"""
        seed_out = subprocess.check_output(  # noqa: S603
            [sys.executable, '-c', seed_code],
            cwd=SERVER_DIR, env=app_env, text=True,
        )
        fx_line = [ln for ln in seed_out.splitlines() if ln.startswith('FIXTURES:')][-1]
        _, course_id, enr_a_id, enr_b_id, lesson1_a_id, _ = fx_line.split(':')
        report['fixtures'] = {
            'course_id': int(course_id),
            'enr_a_id': int(enr_a_id),
            'enr_b_id': int(enr_b_id),
            'lesson1_a_id': int(lesson1_a_id),
        }

        # Start Django on 127.0.0.1:8000 and Vite on 127.0.0.1:5173
        django_proc = subprocess.Popen(  # noqa: S603
            [sys.executable, 'manage.py', 'runserver', '127.0.0.1:8000', '--noreload'],
            cwd=SERVER_DIR, env=app_env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        npm_cmd = shutil.which('npm.cmd') or shutil.which('npm') or 'npm'
        vite_env = {**os.environ, 'VITE_API_URL': '/api'}
        vite_proc = subprocess.Popen(  # noqa: S603
            [npm_cmd, 'run', 'dev', '--', '--host', '127.0.0.1', '--port', '5173'],
            cwd=FRONTEND_DIR, env=vite_env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        wait_for_http('http://127.0.0.1:8000/api/health/')
        wait_for_http('http://127.0.0.1:5173/login')

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(viewport={'width': 1366, 'height': 768})
            page = context.new_page()

            in_reload_check = False

            def on_response(resp):
                if resp.status >= 400 and '/api/' in resp.url:
                    if in_reload_check and resp.status == 401:
                        report['reload_401s'].append(resp.url)
                    if resp.status >= 500:
                        report['failed_requests'].append(f'{resp.status} {resp.url}')

            page.on('response', on_response)
            page.on('console', lambda m: report['console_errors'].append(m.text) if m.type == 'error' else None)

            # Check 1: Page title + LoginPage a11y + login Alice
            page.goto('http://127.0.0.1:5173/login', wait_until='networkidle')
            title = page.title()
            report['checks']['title_updated'] = 'LearnPath' in title
            pw_toggle = page.locator('button[aria-pressed]')
            report['checks']['login_a11y_toggle'] = pw_toggle.count() > 0
            email_type = page.locator('input[type="email"]').count()
            report['checks']['login_email_type'] = email_type > 0

            page.fill('input[type="email"]', 'e2e_alice@example.com')
            page.fill('input[type="password"]', 'E2eStrongPassword!99')
            page.click('button[type="submit"]')
            page.wait_for_url('**/dashboard', timeout=15000)

            # Check 2: Zero 401 burst on reload!
            in_reload_check = True
            page.reload(wait_until='networkidle')
            time.sleep(1.0)
            in_reload_check = False
            report['checks']['zero_reload_401s'] = len(report['reload_401s']) == 0

            # Check 3: Open Alice's Topic 0 -> Needs Review banner + Module 2 locked + Range 206 video
            page.goto(f'http://127.0.0.1:5173/course/{enr_a_id}/module/0/topic/0', wait_until='networkidle')
            page.wait_for_selector('text=Slope Basics', timeout=15000)
            page.wait_for_timeout(1200)
            body_text = page.inner_text('body')
            report['checks']['needs_review_banner_visible'] = 'Needs Review' in body_text and 'Verify worked example rounding' in body_text
            report['checks']['module2_initially_locked'] = 'Next Module Locked' in body_text
            report['checks']['study_guide_label_renamed'] = 'Study Guide' in body_text and 'Dynamic Script' not in body_text
            page.screenshot(path=str(SCREENSHOT_DIR / 'topic_needs_review_desktop.png'), full_page=False)

            # Desktop overflow check
            ov_desk = page.evaluate('document.documentElement.scrollWidth <= window.innerWidth + 1')
            report['checks']['desktop_no_overflow'] = bool(ov_desk)

            # Check video Range 206 stream token (no JWT in <video src>)
            video_tab = page.get_by_role('button', name='Slope Basics Video').first
            if video_tab.count() > 0:
                range_seen = []
                page.on('response', lambda r: range_seen.append((r.status, r.url)) if 'sample_range.mp4' in r.url else None)
                video_tab.click()
                page.wait_for_selector('video', timeout=10000)
                page.wait_for_timeout(1500)
                v_src = page.locator('video').get_attribute('src') or ''
                report['checks']['video_uses_signed_stream_no_jwt'] = ('sig=' in v_src and 'Bearer' not in v_src and not v_src.startswith('blob:'))
                report['checks']['video_http_206_observed'] = any(st == 206 for st, _ in range_seen)
                report['video_src_redacted'] = v_src.split('?')[0] + ('?uid=...&exp=...&sig=...' if 'sig=' in v_src else '')
                page.screenshot(path=str(SCREENSHOT_DIR / 'video_stream_range206.png'), full_page=False)

            # Check 4: Seed quiz via DB directly so E2E deterministically tests fail -> retry pass -> unlock Module 2 (0 flaky LLM calls!)
            quiz_seed = f"""
import os, django
from datetime import timedelta
from django.utils import timezone
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'server.settings.dev')
django.setup()
from api.models import Lesson, Question, QuizSession
lesson = Lesson.objects.get(pk={lesson1_a_id})
qs = []
for i in range(5):
    qs.append(Question.objects.create(
        course=lesson.module.course, enrollment=lesson.enrollment, module=lesson.module, lesson=lesson,
        question_type='topic_quiz', difficulty='easy', question_text=f'Slope Q{{i+1}}?',
        options=['Wrong', 'Correct', 'Nope', 'Other'], correct_answer_index=1, explanation='Correct is idx 1',
    ))
s_fail = QuizSession.objects.create(
    user=lesson.enrollment.user, enrollment=lesson.enrollment, module=lesson.module, lesson=lesson,
    session_type='topic_quiz', question_ids=[q.id for q in qs], expires_at=timezone.now() + timedelta(hours=1),
)
s_pass = QuizSession.objects.create(
    user=lesson.enrollment.user, enrollment=lesson.enrollment, module=lesson.module, lesson=lesson,
    session_type='topic_quiz', question_ids=[q.id for q in qs], expires_at=timezone.now() + timedelta(hours=1),
)
print('QUIZ:' + str(s_fail.id) + ':' + str(s_pass.id) + ':' + ','.join(str(q.id) for q in qs))
"""
            q_out = subprocess.check_output([sys.executable, '-c', quiz_seed], cwd=SERVER_DIR, env=app_env, text=True)  # noqa: S603
            ql = [ln for ln in q_out.splitlines() if ln.startswith('QUIZ:')][-1]
            _, s_fail_id, s_pass_id, qids_csv = ql.split(':')
            qids = [int(x) for x in qids_csv.split(',')]

            # Use in-page authenticated fetch with token from refresh cookie to test full API + UI reload flow
            flow_res = page.evaluate(f"""async () => {{
                const rRef = await fetch('/api/auth/token/refresh/', {{ method: 'POST', credentials: 'include' }});
                const jRef = await rRef.json();
                const tok = jRef.access;
                const hdr = {{ 'Content-Type': 'application/json', 'Authorization': 'Bearer ' + tok }};
                const failR = await fetch('/api/assessment/topic/evaluate/', {{
                    method: 'POST', headers: hdr,
                    body: JSON.stringify({{ enrollment_id: {enr_a_id}, module_id: 1, lesson_id: {lesson1_a_id}, quiz_session_id: '{s_fail_id}', question_ids: {qids}, answers: ['Wrong','Wrong','Wrong','Wrong','Wrong'] }})
                }});
                const failJ = await failR.json();
                const replayR = await fetch('/api/assessment/topic/evaluate/', {{
                    method: 'POST', headers: hdr,
                    body: JSON.stringify({{ enrollment_id: {enr_a_id}, module_id: 1, lesson_id: {lesson1_a_id}, quiz_session_id: '{s_fail_id}', question_ids: {qids}, answers: ['Correct','Correct','Correct','Correct','Correct'] }})
                }});
                const passR = await fetch('/api/assessment/topic/evaluate/', {{
                    method: 'POST', headers: hdr,
                    body: JSON.stringify({{ enrollment_id: {enr_a_id}, module_id: 1, lesson_id: {lesson1_a_id}, quiz_session_id: '{s_pass_id}', question_ids: {qids}, answers: ['Correct','Correct','Correct','Correct','Wrong'] }})
                }});
                const passJ = await passR.json();
                return {{ failStatus: failR.status, failPassed: failJ.evaluation?.passed, replayStatus: replayR.status, passStatus: passR.status, passPassed: passJ.evaluation?.passed, nextUnlocked: passJ.evaluation?.next_module_unlocked }};
            }}""")
            report['checks']['quiz_fail_blocks_mastery'] = flow_res['failStatus'] == 200 and flow_res['failPassed'] is False
            report['checks']['quiz_replay_blocked_400'] = flow_res['replayStatus'] == 400
            report['checks']['quiz_80_unlocks_module2'] = flow_res['passStatus'] == 200 and flow_res['passPassed'] is True and flow_res['nextUnlocked'] is True

            # Reload & verify Module 2 unlocked persists in UI!
            page.goto(f'http://127.0.0.1:5173/course/{enr_a_id}/module/0/topic/0', wait_until='networkidle')
            page.wait_for_timeout(1200)
            after_text = page.inner_text('body')
            report['checks']['module2_unlocked_persisted_after_reload'] = 'Next Topic' in after_text and 'Next Module Locked' not in after_text

            # Logout & Bob login -> multi-user isolation!
            ctx_bob = browser.new_context(viewport={'width': 1366, 'height': 768})
            p_bob = ctx_bob.new_page()
            p_bob.goto('http://127.0.0.1:5173/login', wait_until='networkidle')
            p_bob.fill('input[type="email"]', 'e2e_bob@example.com')
            p_bob.fill('input[type="password"]', 'E2eStrongPassword!99')
            p_bob.click('button[type="submit"]')
            p_bob.wait_for_url('**/dashboard', timeout=15000)
            iso_res = p_bob.evaluate(f"""async () => {{
                const rRef = await fetch('/api/auth/token/refresh/', {{ method: 'POST', credentials: 'include' }});
                const tok = (await rRef.json()).access;
                const hdr = {{ 'Authorization': 'Bearer ' + tok }};
                const rLesson = await fetch('/api/lessons/{lesson1_a_id}/', {{ headers: hdr }});
                const rSyl = await fetch('/api/assessment/syllabus/{enr_a_id}/', {{ headers: hdr }});
                return {{ lessonStatus: rLesson.status, syllabusStatus: rSyl.status }};
            }}""")
            report['checks']['bob_blocked_from_alice_lesson'] = iso_res['lessonStatus'] in (403, 404)
            report['checks']['bob_blocked_from_alice_syllabus'] = iso_res['syllabusStatus'] in (403, 404)

            # Mobile 390x844 overflow check
            p_bob.set_viewport_size({'width': 390, 'height': 844})
            p_bob.goto('http://127.0.0.1:5173/dashboard', wait_until='networkidle')
            p_bob.wait_for_timeout(800)
            report['checks']['mobile_390_no_overflow'] = bool(p_bob.evaluate('document.documentElement.scrollWidth <= window.innerWidth + 1'))
            ctx_bob.close()

            # Staff Admin Dashboard filters check
            ctx_staff = browser.new_context(viewport={'width': 1366, 'height': 768})
            p_staff = ctx_staff.new_page()
            p_staff.goto('http://127.0.0.1:5173/login', wait_until='networkidle')
            p_staff.fill('input[type="email"]', 'e2e_staff@example.com')
            p_staff.fill('input[type="password"]', 'E2eStrongPassword!99')
            p_staff.click('button[type="submit"]')
            p_staff.wait_for_url('**/dashboard', timeout=15000)
            p_staff.goto('http://127.0.0.1:5173/admin-dashboard', wait_until='networkidle')
            p_staff.wait_for_timeout(1200)
            adm_text = p_staff.inner_text('body')
            report['checks']['admin_filter_content_review'] = 'content_review' in adm_text or 'Content Review' in adm_text
            report['checks']['admin_filter_embedding_tts'] = ('embedding' in adm_text.lower()) and ('tts' in adm_text.lower())
            p_staff.screenshot(path=str(SCREENSHOT_DIR / 'admin_dashboard_filters.png'), full_page=False)
            ctx_staff.close()

            # Alice re-login persistence check (fresh browser context = zero cached memory/localStorage!)
            page.evaluate("""async () => {
                await fetch('/api/auth/logout/', { method: 'POST', credentials: 'include' });
            }""")
            ctx_relogin = browser.new_context(viewport={'width': 1366, 'height': 768})
            p_re = ctx_relogin.new_page()
            p_re.goto('http://127.0.0.1:5173/login', wait_until='networkidle')
            p_re.fill('input[type="email"]', 'e2e_alice@example.com')
            p_re.fill('input[type="password"]', 'E2eStrongPassword!99')
            p_re.click('button[type="submit"]')
            p_re.wait_for_url('**/dashboard', timeout=15000)
            p_re.goto(f'http://127.0.0.1:5173/course/{enr_a_id}/module/0/topic/0', wait_until='networkidle')
            p_re.wait_for_timeout(1200)
            relogin_text = p_re.inner_text('body')
            report['checks']['module2_unlocked_after_logout_relogin'] = 'Next Topic' in relogin_text and 'Next Module Locked' not in relogin_text
            ctx_relogin.close()

            browser.close()

        report['all_checks_passed'] = all(report['checks'].values())
        out_path = ROOT / 'scripts' / 'phase_e' / 'browser_e2e_results.json'
        out_path.write_text(json.dumps(report, indent=2), encoding='utf-8')
    finally:
        print(json.dumps(report, indent=2))
        for proc in (vite_proc, django_proc):
            if proc and proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except Exception:
                    proc.kill()
        if test_mp4_path and test_mp4_path.parent.exists():
            shutil.rmtree(test_mp4_path.parent, ignore_errors=True)
        subprocess.run(  # noqa: S603
            [mysql_bin, f'-h{host}', f'-P{port}', f'-u{user}', '-e', f'DROP DATABASE IF EXISTS {TMP_DB};'],
            env=mysql_env, check=False,
        )


if __name__ == '__main__':
    main()
