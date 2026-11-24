"""PDF Cad Layout — ตัด (J) / ยืด (N) / ออฟเซ็ต (O) / ส่งออก DXF
    CHROME=/usr/bin/google-chrome python dev/test_edit.py
Creates a blank document, draws lines in code, then trims / extends / offsets with the real click handler
and exports DXF (current page). Must end with ALL PASS, page errors: none, outside requests: none.
"""
import asyncio, http.server, os, threading, functools
from playwright.async_api import async_playwright
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'dev', 'out'); os.makedirs(OUT, exist_ok=True)
PORT = 8767
fails = []
def check(n, ok, extra=''):
    print(('PASS ' if ok else 'FAIL ') + n + (f'  [{extra}]' if extra != '' else '')); fails.append(n) if not ok else None
def serve():
    class Q(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a): pass
    http.server.ThreadingHTTPServer(('localhost', PORT), functools.partial(Q, directory=ROOT)).serve_forever()
async def main():
    threading.Thread(target=serve, daemon=True).start()
    async with async_playwright() as p:
        exe = os.environ.get('CHROME')
        b = await p.chromium.launch(executable_path=exe, args=['--no-sandbox']) if exe else await p.chromium.launch()
        ctx = await b.new_context(viewport={'width': 1366, 'height': 768}, accept_downloads=True)
        pg = await ctx.new_page(); errs, ext = [], []
        pg.on('pageerror', lambda e: errs.append(str(e)))
        pg.on('request', lambda r: ext.append(r.url) if not r.url.startswith(f'http://localhost:{PORT}') and not r.url.startswith('data:') and not r.url.startswith('blob:') else None)
        await ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith(f'http://localhost:{PORT}') or r.request.url.startswith('data:') or r.request.url.startswith('blob:') else r.abort())
        await pg.goto(f'http://localhost:{PORT}/layout.html'); await pg.wait_for_timeout(800)
        await pg.evaluate("indexedDB.deleteDatabase('pdfcad'); localStorage.clear()")
        await pg.reload(); await pg.wait_for_timeout(800)
        await pg.click('#ndCreate')
        await pg.wait_for_function('S.pdf && S.n >= 1', timeout=15000)
        await pg.wait_for_timeout(500)
        # a cross: horizontal line 100..500 at y=300, vertical at x=300 from 200..400, and a short vertical at x=600 (extend target)
        await pg.evaluate("""() => {
          const L = (x1,y1,x2,y2) => { const a = newAnn('line', {x1,y1,x2,y2}); a.page = S.page; a.layer = S.curLayer; commit(a); return a; };
          window._h = L(100,300,500,300); L(300,200,300,400); L(600,250,600,350); redraw(); }""")
        n0 = await pg.evaluate("S.anns.filter(a=>a.type==='line').length")
        # trim right part of horizontal line (click at x=400)
        await pg.evaluate("edStart('trim')"); await pg.wait_for_timeout(100)
        await pg.evaluate("edClick(400, 300)")
        h = await pg.evaluate("(()=>{const a=S.anns.find(a=>a.id===_h.id); return a?[a.x1,a.x2]:null})()")
        check('trim keeps left part to the crossing', h is not None and abs(h[0]-100) < 0.01 and abs(h[1]-300) < 0.01, h)
        await pg.evaluate("edEnd()")
        # extend the trimmed line back towards x=600 line: click near its right end (300,300)
        await pg.evaluate("S.anns.find(a=>a.id===_h.id).x2 = 450; edStart('extend')")
        await pg.evaluate("edClick(449, 300)")
        h2 = await pg.evaluate("S.anns.find(a=>a.id===_h.id).x2")
        check('extend reaches next line (x=600)', abs(h2-600) < 0.01, h2)
        await pg.evaluate("edEnd()")
        # offset: stub the ask() prompt with 1 m (1:100 → 1 m = 10 mm paper ≈ 28.35 pt)
        await pg.evaluate("window._ask = ask; ask = async () => '1'; 0")
        await pg.evaluate("edStart('offset')"); await pg.wait_for_timeout(200)
        await pg.evaluate("edClick(200, 300)"); await pg.evaluate("edClick(200, 340)")
        off = await pg.evaluate("(()=>{const ls=S.anns.filter(a=>a.type==='line'&&Math.abs(a.y1-a.y2)<0.01&&a.y1>301); return ls.map(a=>a.y1)})()")
        exp = await pg.evaluate("300 + ptsPerM(S.page)")
        check('offset 1 m to the clicked side', len(off) == 1 and abs(off[0]-exp) < 0.01, (off, exp))
        await pg.evaluate("edEnd(); ask = window._ask; 0")
        # trim a rectangle side (explode)
        await pg.evaluate("""() => { const r = newAnn('rectl', {x: 700, y: 200, w: 200, h: 150}); r.page = S.page; r.layer = S.curLayer; commit(r);
          const v = newAnn('line', {x1: 800, y1: 150, x2: 800, y2: 400}); v.page = S.page; v.layer = S.curLayer; commit(v); }""")
        await pg.evaluate("edStart('trim'); 0")
        await pg.evaluate("edClick(850, 200)")
        await pg.evaluate("edEnd()")
        st = await pg.evaluate("[S.anns.filter(a=>a.type==='rectl').length, S.anns.filter(a=>a.type==='line'&&a.x1>=699).length]")
        check('trim on rectangle explodes it into lines', st[0] == 0 and st[1] >= 5, st)
        # undo works
        await pg.evaluate("undo()"); r = await pg.evaluate("S.anns.filter(a=>a.type==='rectl').length")
        check('undo restores rectangle', r == 1, r)
        # DXF export (download) — Thai text must be written as \U+XXXX (R12 ASCII)
        await pg.evaluate("""() => { const t = newAnn('text', {x: 300, y: 500, text: 'ห้องนอน 1'}); t.page = S.page; t.layer = S.curLayer; commit(t); }""")
        async with pg.expect_download() as dl:
            await pg.evaluate("exportDxf(false)")
        d = await dl.value; path = os.path.join(OUT, 'edit_test.dxf'); await d.save_as(path)
        txt = open(path, encoding='utf-8').read()
        check('DXF has entities', txt.count('\nLINE\n') >= 5 and 'EOF' in txt, txt.count('\nLINE\n'))
        check('DXF Thai text encoded', '\\U+0E2B' in txt and 'ห้อง' not in txt, [l for l in txt.split('\n') if 'U+' in l or 'ห' in l][:2])
        await pg.screenshot(path=os.path.join(OUT, 'edit_test.png'))
        print('page errors:', errs or 'none'); print('outside requests:', ext or 'none')
        if errs or ext: fails.append('errors')
        print('ALL PASS' if not fails else 'FAILED: ' + ', '.join(fails))
        await b.close()
asyncio.run(main())
