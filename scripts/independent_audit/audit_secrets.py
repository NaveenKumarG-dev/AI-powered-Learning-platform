"""Redacted secret scanner for HEAD tracked files and git history (never prints secret values)."""
import re
import subprocess
import sys

PATTERNS = {
    'mongo_uri_creds': re.compile(r'mongodb(?:\+srv)?://[^:\s/]+:[^@\s]{4,}@'),
    'google_api_key': re.compile(r'AIza[0-9A-Za-z\-_]{35}'),
    'aws_access_key': re.compile(r'AKIA[0-9A-Z]{16}'),
    'private_key_pem': re.compile(r'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----'),
    'supabase_key': re.compile(r'sb_(?:publishable|secret)_[0-9A-Za-z_\-]{12,}'),
    'jwt_literal': re.compile(r'eyJ[A-Za-z0-9_\-]{15,}\.eyJ[A-Za-z0-9_\-]{15,}\.[A-Za-z0-9_\-]{15,}'),
    'hardcoded_db_or_secret': re.compile(
        r'''(?i)(?:MYSQL_ROOT_PASSWORD|DB_PASSWORD|SECRET_KEY)\s*[:=]\s*['"](?!\s*['"])[A-Za-z0-9!@#$%^&*_+=.\-]{8,}['"]'''
    ),
}

SKIP_EXTS = ('.png', '.jpg', '.jpeg', '.mp4', '.mp3', '.wav', '.woff2', '.woff', '.ttf', '.ico', '.pdf')


def scan_head():
    files = subprocess.check_output(['git', 'ls-files'], text=True).splitlines()
    hits = []
    scanned = 0
    for f in files:
        if f.lower().endswith(SKIP_EXTS):
            continue
        scanned += 1
        try:
            txt = open(f, encoding='utf-8', errors='ignore').read()
        except Exception:
            continue
        for pname, rx in PATTERNS.items():
            for m in rx.finditer(txt):
                ln = txt.count('\n', 0, m.start()) + 1
                hits.append((pname, f, ln))
    print(f'HEAD_TRACKED_TOTAL: {len(files)}, SCANNED_TEXT: {scanned}, HITS: {len(hits)}')
    for pname, f, ln in hits:
        print(f'  HIT [{pname}] {f}:{ln}')


def scan_history():
    # Use git log -E -G with regexes compatible with POSIX ERE
    ere_patterns = {
        'mongo_uri_creds': r'mongodb(\+srv)?://[^:/[:space:]]+:[^@[:space:]]{4,}@',
        'google_api_key': r'AIza[0-9A-Za-z_-]{35}',
        'aws_access_key': r'AKIA[0-9A-Z]{16}',
        'supabase_key': r'sb_(publishable|secret)_[0-9A-Za-z_-]{12,}',
        'private_key_pem': r'-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----',
    }
    total_commits = len(subprocess.check_output(['git', 'log', '--all', '--oneline'], text=True).splitlines())
    print(f'ALL_REFS_COMMIT_COUNT: {total_commits}')
    for name, pat in ere_patterns.items():
        res = subprocess.run(
            ['git', 'log', '--all', '-E', '-G', pat, '--format=%h %ad %s', '--date=short'],
            text=True, capture_output=True,
        )
        lines = [l for l in res.stdout.splitlines() if l.strip()]
        print(f'HISTORY[{name}]: {len(lines)} commits')
        for l in lines[:10]:
            print(f'  {l}')


if __name__ == '__main__':
    scan_head()
    if '--history' in sys.argv:
        scan_history()
