// EGL-BENCH-01 CDP helper. node eb-cdp.js <port> nav <url> | res | info <out.json>
// nav: navigate the first page target and wait for the load event. res: print window.__result once done (10 s max).
const [port, cmd, arg] = process.argv.slice(2);
const fs = require('fs');
async function target(kind) {
  if (kind === 'browser') return (await (await fetch(`http://127.0.0.1:${port}/json/version`)).json()).webSocketDebuggerUrl;
  const l = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
  const p = l.find((t) => t.type === 'page'); if (!p) throw new Error('no page target'); return p.webSocketDebuggerUrl;
}
function session(url) {
  const ws = new WebSocket(url); let id = 0; const wait = new Map(); const ev = [];
  ws.onmessage = (m) => { const d = JSON.parse(m.data); if (d.id && wait.has(d.id)) { wait.get(d.id)(d); wait.delete(d.id); } else ev.push(d); };
  const open = new Promise((ok, bad) => { ws.onopen = ok; ws.onerror = bad; });
  const send = (method, params = {}) => new Promise((ok) => { const i = ++id; wait.set(i, ok); ws.send(JSON.stringify({id: i, method, params})); });
  return {open, send, ev, close: () => ws.close()};
}
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
// Amendment 2: a hard 25 s limit, so a browser that stops answering ends this helper with an error line instead of
// hanging the whole cell (EGL-BENCH-01 run-02 hung here until the runner's 300 s limit).
setTimeout(() => { console.log(JSON.stringify({error: 'cdp_timeout_25s', cmd})); process.exit(0); }, 25000).unref();
(async () => {
  const s = session(await target(cmd === 'info' ? 'browser' : 'page')); await s.open;
  if (cmd === 'nav') {
    await s.send('Page.enable'); await s.send('Page.navigate', {url: arg});
    for (let i = 0; i < 100 && !s.ev.some((e) => e.method === 'Page.loadEventFired'); i++) await sleep(100);
    console.log(JSON.stringify({nav: arg, load: s.ev.some((e) => e.method === 'Page.loadEventFired')}));
  } else if (cmd === 'res') {
    let r = null;
    for (let i = 0; i < 100; i++) {
      const d = await s.send('Runtime.evaluate', {expression: 'JSON.stringify(window.__result||null)', returnByValue: true});
      r = JSON.parse(((d.result || {}).result || {}).value || 'null'); if (r && r.done) break; await sleep(100);
    }
    console.log(JSON.stringify(r));
  } else if (cmd === 'info') {
    const d = await s.send('SystemInfo.getInfo'); fs.writeFileSync(arg, JSON.stringify(d, null, 1));
    const g = (d.result || {}).gpu || {}; const a = g.auxAttributes || {};
    console.log(JSON.stringify({glRenderer: a.glRenderer || null, glImplementationParts: a.glImplementationParts || null,
      gpu_compositing: (g.featureStatus || {}).gpu_compositing || null, webgl2: (g.featureStatus || {}).webgl2 || null,
      rasterization: (g.featureStatus || {}).rasterization || null, canvas2d: (g.featureStatus || {})['2d_canvas'] || null}));
  }
  s.close();
})().catch((e) => { console.log(JSON.stringify({error: String(e)})); process.exit(0); });
