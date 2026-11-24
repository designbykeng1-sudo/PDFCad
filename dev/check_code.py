"""Fast static check before every push (no browser):
  - common.js + each page's own <script> parse (node --check)
  - no top-level function name is defined twice across common.js + a page
    (a second `function x` silently replaces the first — this broke DXF export Thai text once: dxfStr)
Run: python3 dev/check_code.py"""
import os, re, subprocess, tempfile, sys
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
bad = []
common = open(os.path.join(R, 'common.js'), encoding='utf-8').read()
TOP = re.compile(r'^(?:async\s+)?function\s+(\w+)\s*\(', re.M)
for page in ('index.html', 'layout.html'):
    html = open(os.path.join(R, page), encoding='utf-8').read()
    st = html.rindex('<script>') + 8
    code = html[st:html.index('</script>', st)]
    if 'common.js' not in html[:st]:
        bad.append(f'{page}: does not load common.js')
    for name, src in ((page, code), ('common.js', common)):
        with tempfile.NamedTemporaryFile('w', suffix='.js', delete=False, encoding='utf-8') as f:
            f.write(src)
        r = subprocess.run(['node', '--check', f.name], capture_output=True, text=True)
        os.remove(f.name)
        if r.returncode:
            bad.append(f'{name}: {r.stderr.strip()[:300]}')
    names = TOP.findall(common) + TOP.findall(code)
    dup = sorted({n for n in names if names.count(n) > 1})
    if dup:
        bad.append(f'{page} + common.js: function defined twice: {", ".join(dup)}')
print('\n'.join(bad) if bad else 'ALL OK')
sys.exit(1 if bad else 0)
