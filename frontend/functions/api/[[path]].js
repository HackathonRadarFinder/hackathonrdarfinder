export async function onRequest({ request, env }) {
  let backend;
  try {
    backend = new URL(env.RENDER_BACKEND_URL);
  } catch {
    return new Response('Backend routing is not configured', { status: 503 });
  }
  if (backend.protocol !== 'https:' || backend.username || backend.password) {
    return new Response('Backend routing is not configured', { status: 503 });
  }

  const incoming = new URL(request.url);
  const apiPath = incoming.pathname.replace(/^\/api(?=\/|$)/, '') || '/';
  const target = new URL(`${apiPath}${incoming.search}`, backend.origin);
  try {
    return await fetch(new Request(target, request));
  } catch {
    return new Response('Backend is unavailable', { status: 502 });
  }
}