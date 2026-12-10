import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';
import { runInNewContext } from 'node:vm';

const functionSource = await readFile(new URL('../functions/api/[[path]].js', import.meta.url), 'utf8');

function createHandler(fetchImpl) {
  const context = { URL, Request, Response, fetch: fetchImpl };
  runInNewContext(
    `${functionSource.replace('export async function onRequest', 'async function onRequest')}\nglobalThis.onRequest = onRequest;`,
    context,
  );
  return context.onRequest;
}

test('Cloudflare Pages proxies API method, path, query and body to Render', async () => {
  const originalFetch = globalThis.fetch;
  let upstream;
  const onRequest = createHandler(async (request) => {
    upstream = request;
    return new Response('proxied', { status: 200 });
  });
  try {
    const request = new Request('https://radar.example.net/api/events?page=2', {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ title: 'Test event' }),
    });
    const response = await onRequest({
      request,
      env: { RENDER_BACKEND_URL: 'https://radar-api.onrender.com' },
    });
    assert.equal(response.status, 200);
    assert.equal(await response.text(), 'proxied');
    assert.equal(upstream.url, 'https://radar-api.onrender.com/events?page=2');
    assert.equal(upstream.method, 'POST');
    assert.deepEqual(await upstream.json(), { title: 'Test event' });
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test('Cloudflare Pages rejects missing or non-HTTPS Render origins', async () => {
  const onRequest = createHandler(async () => new Response('unexpected', { status: 200 }));
  const request = new Request('https://radar.example.net/api/v1/health');
  assert.equal((await onRequest({ request, env: {} })).status, 503);
  assert.equal((await onRequest({
    request,
    env: { RENDER_BACKEND_URL: 'http://localhost:8000' },
  })).status, 503);
});