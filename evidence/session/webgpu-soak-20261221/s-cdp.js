// WEBGPU-SOAK-01 CDP helper, derived from webgpu-diag-20261221/eb-cdp.js (nav and info unchanged).
// node s-cdp.js <port> nav <url> | info <out.json> | probe | adapter
// probe:   one line of JSON from the page: the game's own #fps text, body class, document.hidden, first 160 chars of text
// adapter: requestAdapter({powerPreference:'high-performance'}) in the page, reported as bench.html reports it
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
setTimeout(() => { console.log(JSON.stringify({error: 'cdp_timeout_25s', cmd})); process.exit(0); }, 25000).unref();
const PROBE = `JSON.stringify({fps: (document.getElementById('fps') || {}).textContent || null,
  cls: document.body ? document.body.className : null, hidden: document.hidden,
  txt: document.body ? document.body.innerText.replace(/\\s+/g, ' ').slice(0, 160) : null})`;
const ADAPTER = `(async () => { if (!navigator.gpu) return JSON.stringify({error: 'NO_WEBGPU'});
  const ad = await navigator.gpu.requestAdapter({powerPreference: 'high-performance'});
  if (!ad) return JSON.stringify({error: 'NO_ADAPTER'}); const inf = ad.info || {};
  return JSON.stringify({vendor: inf.vendor, architecture: inf.architecture, device: inf.device, description: inf.description,
    fallback: !!(inf.isFallbackAdapter || ad.isFallbackAdapter)}); })()`;
(async () => {
  const s = session(await target(cmd === 'info' ? 'browser' : 'page')); await s.open;
  if (cmd === 'nav') {
    await s.send('Page.enable'); await s.send('Page.navigate', {url: arg});
    for (let i = 0; i < 100 && !s.ev.some((e) => e.method === 'Page.loadEventFired'); i++) await sleep(100);
    console.log(JSON.stringify({nav: arg, load: s.ev.some((e) => e.method === 'Page.loadEventFired')}));
  } else if (cmd === 'probe' || cmd === 'adapter') {
    const d = await s.send('Runtime.evaluate', {expression: cmd === 'probe' ? PROBE : ADAPTER, returnByValue: true, awaitPromise: true});
    const v = ((d.result || {}).result || {}).value;
    console.log(typeof v === 'string' ? v : JSON.stringify({error: 'no_value', detail: JSON.stringify(d.result || d).slice(0, 200)}));
  } else if (cmd === 'info') {
    const d = await s.send('SystemInfo.getInfo'); fs.writeFileSync(arg, JSON.stringify(d, null, 1));
    const g = (d.result || {}).gpu || {}; const a = g.auxAttributes || {};
    console.log(JSON.stringify({glRenderer: a.glRenderer || null, glImplementationParts: a.glImplementationParts || null,
      gpu_compositing: (g.featureStatus || {}).gpu_compositing || null, webgl2: (g.featureStatus || {}).webgl2 || null,
      rasterization: (g.featureStatus || {}).rasterization || null, canvas2d: (g.featureStatus || {})['2d_canvas'] || null}));
  }
  s.close();
})().catch((e) => { console.log(JSON.stringify({error: String(e)})); process.exit(0); });
