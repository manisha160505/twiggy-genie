export class ApiError extends Error {
  constructor(
    public code: string,
    message: string,
    public status: number,
  ) {
    super(message);
  }
}

async function toError(response: Response): Promise<ApiError> {
  const body = await response.json().catch(() => null);
  const wrong = Array.isArray(body?.detail) ? body.detail[0] : undefined;
  const detail = wrong && `Check the ${String(wrong.loc?.at(-1) ?? "form").replaceAll("_", " ")}: ${wrong.msg}`;
  return new ApiError(
    body?.code ?? "ERROR",
    body?.message ?? detail ?? "Twiggy didn't respond. Check your connection and try again.",
    response.status,
  );
}

export async function api<T>(
  path: string,
  { json, audio, ...init }: Omit<RequestInit, "body"> & { json?: unknown; audio?: Blob } = {},
): Promise<T> {
  const response = await fetch(`/api${path}`, {
    ...init,
    method: init.method ?? (json === undefined ? "GET" : "POST"),
    headers: { ...(json === undefined ? {} : { "Content-Type": "application/json" }), ...init.headers },
    body: json === undefined ? audio : JSON.stringify(json),
  });
  if (!response.ok) throw await toError(response);
  return response.status === 204 ? (undefined as T) : response.json();
}

/** POST and read the reply as server-sent events. */
export async function* streamEvents<T>(path: string, json: unknown): AsyncGenerator<T> {
  const response = await fetch(`/api${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(json),
  });
  if (!response.ok || !response.body) throw await toError(response);
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  while (true) {
    const { value, done } = await reader.read();
    if (done) return;
    buffer += value;
    const blocks = buffer.split("\n\n");
    buffer = blocks.pop() ?? "";
    for (const block of blocks) if (block.startsWith("data: ")) yield JSON.parse(block.slice(6));
  }
}

export const rupees = (n: number) => `₹${n.toLocaleString("en-IN")}`;
export const messageOf = (e: unknown) => (e instanceof Error ? e.message : "Something went wrong. Try again.");
