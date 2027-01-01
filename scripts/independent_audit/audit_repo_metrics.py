"""Read-only git hygiene, license, notebooks secret check, LOC, and code-hygiene counts."""
import pathlib
import re
import subprocess

ROOT = pathlib.Path(r'd:\AI-powered-Learning-platform')
print('LICENSE_EXISTS:', any((ROOT / n).exists() for n in ('LICENSE', 'LICENSE.md', 'LICENSE.txt')))
print('GIT_COMMITS_MAIN_TO_HEAD:', subprocess.check_output(['git', 'rev-list', '--count', 'main..HEAD'], text=True).strip())
print('GIT_COMMITS_TOTAL_HEAD:', subprocess.check_output(['git', 'rev-list', '--count', 'HEAD'], text=True).strip())

msgs = subprocess.check_output(['git', 'log', 'main..HEAD', '--format=%s'], text=True).splitlines()
conv_re = re.compile(r'^(feat|fix|docs|style|refactor|perf|test|build|ci|chore|revert)(\([a-z0-9_,/-]+\))?!?: .+')
non_conv = [m for m in msgs if not conv_re.match(m)]
print(f'CONVENTIONAL_COMMITS (main..HEAD): {len(msgs) - len(non_conv)}/{len(msgs)}', 'non_conv:', non_conv)

# Notebooks redacted secret scan
nb_hits = []
for p in (ROOT / 'notebooks').glob('*'):
    if p.suffix in ('.ipynb', '.py', '.json'):
        t = p.read_text(encoding='utf-8', errors='ignore')
        for nm, rx in [
            ('mongo', r'mongodb(?:\+srv)?://[^:\s/]+:[^@\s]+@'),
            ('google', r'AIza[0-9A-Za-z\-_]{35}'),
            ('aws', r'AKIA[0-9A-Z]{16}'),
            ('sb', r'sb_(?:publishable|secret)_[0-9A-Za-z_\-]{12,}'),
        ]:
            if re.search(rx, t):
                nb_hits.append((nm, str(p.relative_to(ROOT))))
print('NOTEBOOKS_SECRET_HITS:', nb_hits)

for target in ['server/.env', 'frontend/.env.local', 'server/db.sqlite3', 'frontend/dist/index.html', 'server/media/eval_phase_c/math_bayes.mp4']:
    rc = subprocess.run(['git', 'check-ignore', '-q', target]).returncode
    print(f'  gitignored({target}): {rc == 0}')

py_text = '\n'.join(
    f.read_text(encoding='utf-8', errors='ignore')
    for f in (ROOT / 'server' / 'api').rglob('*.py')
    if 'tests' not in f.parts and 'management' not in f.parts and 'migrations' not in f.parts
)
ts_text = '\n'.join(
    f.read_text(encoding='utf-8', errors='ignore')
    for f in (ROOT / 'frontend' / 'src').rglob('*.ts*')
    if '.test.' not in f.name
)
p_cnt = len(re.findall(r'(?m)^\s*print\(', py_text))
c_cnt = len(re.findall(r'\bconsole\.(?:log|debug)\(', ts_text))
ex_cnt = len(re.findall(r'\bexcept\s+Exception\b', py_text))
print(f'CODE_HYGIENE: backend print()={p_cnt}, frontend console.log/debug()={c_cnt}, backend except Exception={ex_cnt}')

print('LARGEST_ACTIVE_FILES:')
for rel in [
    'server/api/models.py',
    'server/api/views/assessments.py',
    'server/api/services/ai/rag.py',
    'server/api/services/video_engine/renderer.py',
    'server/api/views/media.py',
    'server/api/views/coding.py',
    'server/api/tasks.py',
    'frontend/src/store/slices/syllabusSlice.ts',
    'frontend/src/app/components/StudioPanel.tsx',
    'frontend/src/app/pages/TopicPage.tsx',
    'frontend/src/services/api.ts',
    'frontend/src/app/pages/AdminDashboardPage.tsx',
    'frontend/src/app/pages/PopularCoursesPage.tsx',
    'frontend/src/app/components/ui/podcast-dialog.tsx',
    'frontend/src/app/pages/CodingAssessmentPage.tsx',
]:
    fp = ROOT / rel
    print(f'  {rel:52s}: {len(fp.read_text(encoding="utf-8").splitlines()):4d} LOC')
