"""Independent audit checks: prod fail-fast, missing deps in requirements.txt, unused frontend deps, ModuleProgress bug."""
import ast
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(r'd:\AI-powered-Learning-platform')

# 1. Check imports in server/api vs server/requirements.txt
req_lines = (ROOT / 'server' / 'requirements.txt').read_text(encoding='utf-8').splitlines()
req_pkgs = set()
for line in req_lines:
    line = line.strip()
    if not line or line.startswith('#'):
        continue
    pkg = re.split(r'[=<>!~]', line)[0].strip().lower().replace('_', '-')
    req_pkgs.add(pkg)

stdlib = set(sys.stdlib_module_names)
# Known package import name -> PyPI name
IMPORT_TO_PYPI = {
    'django': 'django',
    'rest_framework': 'djangorestframework',
    'rest_framework_simplejwt': 'djangorestframework-simplejwt',
    'corsheaders': 'django-cors-headers',
    'django_filters': 'django-filter',
    'drf_spectacular': 'drf-spectacular',
    'dotenv': 'python-dotenv',
    'celery': 'celery',
    'redis': 'redis',
    'langchain_core': 'langchain-core',
    'langchain_text_splitters': 'langchain-text-splitters',
    'langchain_google_genai': 'langchain-google-genai',
    'google': 'google-genai',
    'pydantic': 'pydantic',
    'numpy': 'numpy',
    'PIL': 'pillow',
    'requests': 'requests',
    'playwright': 'playwright',
    'edge_tts': 'edge-tts',
    'api': '_local',
    'server': '_local',
    'matplotlib': 'matplotlib',
    'pygments': 'pygments',
    'duckduckgo_search': 'duckduckgo-search',
}

third_party_imports: dict[str, list[str]] = {}
for py in (ROOT / 'server' / 'api').rglob('*.py'):
    if 'tests' in py.parts or 'migrations' in py.parts:
        continue
    tree = ast.parse(py.read_text(encoding='utf-8', errors='ignore'))
    for node in ast.walk(tree):
        mod = None
        if isinstance(node, ast.Import):
            for a in node.names:
                mod = a.name.split('.')[0]
                if mod not in stdlib:
                    third_party_imports.setdefault(mod, []).append(str(py.relative_to(ROOT)))
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            mod = node.module.split('.')[0]
            if mod not in stdlib:
                third_party_imports.setdefault(mod, []).append(str(py.relative_to(ROOT)))

print('=== BACKEND IMPORTS NOT IN requirements.txt ===')
for mod, files in sorted(third_party_imports.items()):
    pypi = IMPORT_TO_PYPI.get(mod, mod.lower().replace('_', '-'))
    if pypi == '_local':
        continue
    if pypi not in req_pkgs:
        print(f'  MISSING: import `{mod}` (PyPI: `{pypi}`) used in {sorted(set(files))}')

# 2. Check frontend package.json deps usage in frontend/src
pkg_json = json.loads((ROOT / 'frontend' / 'package.json').read_text(encoding='utf-8'))
deps = list(pkg_json.get('dependencies', {}).keys())
src_text = '\n'.join(
    p.read_text(encoding='utf-8', errors='ignore')
    for p in (ROOT / 'frontend' / 'src').rglob('*')
    if p.suffix in ('.ts', '.tsx', '.js', '.jsx', '.css')
)
# Also scan index.html, vite.config.ts, postcss.config.mjs
for extra in ('index.html', 'vite.config.ts', 'postcss.config.mjs'):
    ep = ROOT / 'frontend' / extra
    if ep.exists():
        src_text += '\n' + ep.read_text(encoding='utf-8', errors='ignore')

print('\n=== FRONTEND DIRECT DEPS WITH ZERO IMPORT REFS ===')
for dep in sorted(deps):
    if dep in ('react', 'react-dom', 'tw-animate-css'):
        continue
    if dep not in src_text:
        print(f'  POSSIBLY UNUSED: {dep}')

# 3. Check prod.py fail-fast with empty SECRET_KEY
print('\n=== PROD.PY FAIL-FAST CHECK (SECRET_KEY="") ===')
env = os.environ.copy()
env['DJANGO_ENV'] = 'production'
env['SECRET_KEY'] = ''
env['DJANGO_SETTINGS_MODULE'] = 'server.settings'
r = subprocess.run(
    ['py', '-3.11', '-c', 'import django; django.setup()'],
    cwd=str(ROOT / 'server'), env=env, capture_output=True, text=True,
)
print(f'  EXIT={r.returncode} STDERR_LAST={r.stderr.strip().splitlines()[-1] if r.stderr.strip() else ""}')
print(f'  Contains ImproperlyConfigured: {"ImproperlyConfigured" in r.stderr}')
