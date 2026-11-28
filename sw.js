/* 줍줍스토어 서비스 워커.
   하는 일은 하나: 다운로드 버튼을 누르면 APK 조각을 받아 풀면서 그대로 크롬 다운로드로 흘려보낸다.
   그래서 다 받을 때까지 화면에서 기다리거나 저장하기를 한 번 더 누를 필요가 없다.
   다른 요청은 건드리지 않고(캐시도 안 함), 키는 페이지가 메시지로 넘겨준 것을 한 번만 쓰고 버린다. */
'use strict';
const JOBS = new Map();
const te = new TextEncoder();

self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));

self.addEventListener('message', e => {
  const d = e.data, port = e.ports && e.ports[0];
  if (!d || d.type !== 'dl' || !port) return;
  const now = Date.now();
  for (const [k, v] of JOBS) if (now - v.t > 120000) JOBS.delete(k);
  const ok = typeof d.job === 'string' && /^[\w-]{8,64}$/.test(d.job) && Array.isArray(d.parts) && d.parts.length > 0 && d.key;
  if (ok) JOBS.set(d.job, {...d, t: now});
  port.postMessage({ok: !!ok});
});

self.addEventListener('fetch', e => {
  const u = new URL(e.request.url);
  if (u.origin !== self.location.origin) return;
  const m = u.pathname.match(/\/dl\/([\w-]{8,64})\/[^/]*$/);
  if (!m) return;
  const job = JOBS.get(m[1]);
  JOBS.delete(m[1]);
  if (!job) {
    e.respondWith(new Response('다운로드 링크가 지났어요. 스토어에서 다운로드를 다시 눌러 주세요.', {status: 410, headers: {'Content-Type': 'text/plain; charset=utf-8'}}));
    return;
  }
  e.respondWith(stream(job));
});

function stream(job) {
  let i = 0;
  const body = new ReadableStream({
    async pull(ctrl) {
      if (i >= job.parts.length) { ctrl.close(); return; }
      const p = job.parts[i++];
      try {
        const r = await fetch(new URL(p.src, self.registration.scope), {cache: 'default'});
        if (!r.ok) throw new Error('HTTP ' + r.status);
        const u = new Uint8Array(await r.arrayBuffer());
        if (u[0] !== 1) throw new Error('format');
        const out = await crypto.subtle.decrypt({name: 'AES-GCM', iv: u.subarray(1, 13), additionalData: te.encode(p.src)}, job.key, u.subarray(13));
        ctrl.enqueue(new Uint8Array(out));
        if (i === 1) tell(job, 'start');
        if (i === job.parts.length) { tell(job, 'done'); ctrl.close(); }
      } catch (err) {
        tell(job, 'fail');
        ctrl.error(err);
      }
    }
  });
  const name = String(job.name || 'app.apk');
  const ascii = (String(job.id || '').replace(/[^\w-]/g, '') || 'app') + '.apk';
  const headers = {
    'Content-Type': 'application/vnd.android.package-archive',
    'Content-Disposition': `attachment; filename="${ascii}"; filename*=UTF-8''${encodeURIComponent(name)}`,
    'Cache-Control': 'no-store',
    'X-Content-Type-Options': 'nosniff'
  };
  if (job.size > 0) headers['Content-Length'] = String(job.size);
  return new Response(body, {headers});
}

async function tell(job, state) {
  try {
    for (const c of await self.clients.matchAll({type: 'window', includeUncontrolled: true})) c.postMessage({type: 'dl', job: job.job, id: job.id, state});
  } catch {}
}
