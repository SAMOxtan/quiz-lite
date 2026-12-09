#!/usr/bin/env python3
"""Zero-dependency supply-chain gate. Always runs, never needs a third-party action."""
import glob, os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
errs = []

def read(rel):
    with open(os.path.join(ROOT, rel), encoding='utf-8', errors='ignore') as f:
        return f.read()

# 1) no live credential material anywhere in tracked text files
SECRETS = [
    re.compile(r'github_pat_[A-Za-z0-9_]{20,}'),
    re.compile(r'\bghp_[A-Za-z0-9]{30,}'),
    re.compile(r'\bgho_[A-Za-z0-9]{30,}'),
    re.compile(r'\bsk-[A-Za-z0-9]{32,}'),
    re.compile(r'\bAKIA[A-Z0-9]{16}\b'),
]
SKIP_DIRS = ('.git/', 'build/', '.gradle/')
for p in sorted(glob.glob(os.path.join(ROOT, '**', '*'), recursive=True)):
    if not os.path.isfile(p):
        continue
    rel = os.path.relpath(p, ROOT).replace(os.sep, '/')
    if any(rel.startswith(d) or ('/' + d) in rel for d in SKIP_DIRS):
        continue
    if not rel.endswith(('.java', '.xml', '.gradle', '.py', '.md', '.yml', '.yaml',
                         '.sh', '.json', '.toml', '.js', '.mjs', '.html', '.txt')):
        continue
    try:
        s = read(rel)
    except OSError:
        continue
    for pat in SECRETS:
        m = pat.search(s)
        if m:
            errs.append('%s contains a live-looking credential (%s...)' % (rel, m.group(0)[:12]))

# 2) the main APK must stay third-party-dependency-free
app = read('app/build.gradle')
deps = re.search(r'dependencies\s*\{(.*?)\}', app, re.S)
if deps:
    impl = re.findall(r"""^\s*(implementation|api|compileOnly|runtimeOnly)\s+['"]""",
                      deps.group(1), re.M)
    if impl:
        errs.append('app/build.gradle has runtime dependencies: %s' % impl)
if 'testImplementation' not in app:
    errs.append('app/build.gradle lost its JUnit test dependency')

# 3) signing material must stay out of the repo
ign = read('.gitignore')
for token in ('*.jks', '*.keystore', 'app/release.keystore'):
    if token not in ign:
        errs.append('.gitignore must exclude %s' % token)
if os.path.exists(os.path.join(ROOT, 'app/release.keystore')):
    errs.append('app/release.keystore exists in the workspace')

# 4) the engine + plugin pins must be explicit (no floating '+' versions)
ct = read('rust/ql-xberg-bridge/Cargo.toml')
if re.search(r'version\s*=\s*"\+', ct):
    errs.append('Cargo.toml has a floating dependency version')
wf = read('.github/workflows/build.yml')
if 'MOONSEEK_REF:' not in wf:
    errs.append('moonseek commit pin missing')

if errs:
    print('SECURITY_GATE_FAILED')
    for e in errs:
        print('  - ' + e)
    sys.exit(1)
print('SECURITY_GATE_OK no credentials, zero runtime deps, pins present')
