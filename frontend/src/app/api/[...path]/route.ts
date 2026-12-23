/** Passes /api calls to the backend, so the session cookie stays on one origin and replies can stream. */
const BACKEND = process.env.API_URL ?? "http://localhost:8000";
const FORWARDED = ["content-type", "cookie", "authorization", "x-member-id", "accept"];

async function forward(request: Request): Promise<Response> {
  const { pathname, search } = new URL(request.url);
  const headers = new Headers();
  for (const name of FORWARDED) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }
  const hasBody = request.method !== "GET" && request.method !== "HEAD";
  try {
    const upstream = await fetch(`${BACKEND}${pathname}${search}`, {
      method: request.method,
      headers,
      body: hasBody ? await request.arrayBuffer() : undefined,
      cache: "no-store",
      redirect: "manual",
      signal: request.signal,
    });
    const out = new Headers(upstream.headers);
    for (const name of ["content-encoding", "content-length", "transfer-encoding", "connection"]) out.delete(name);
    return new Response(upstream.body, { status: upstream.status, headers: out });
  } catch {
    if (request.signal.aborted) return new Response(null, { status: 499 });
    return Response.json({ code: "BACKEND_DOWN", message: "Twiggy's kitchen is offline. Try again shortly." }, { status: 502 });
  }
}

export const dynamic = "force-dynamic";
export { forward as DELETE, forward as GET, forward as PATCH, forward as POST, forward as PUT };
