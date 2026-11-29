// Tiny fetch wrapper. The prototype has no login: the role picker sets X-Actor.
export function getActor(): string {
  try {
    return localStorage.getItem("didi.actor") || "leader";
  } catch {
    return "leader";
  }
}

export function setActor(a: string) {
  try {
    localStorage.setItem("didi.actor", a);
  } catch {
    /* private mode */
  }
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function handle<T>(r: Response): Promise<T> {
  if (!r.ok) {
    let msg = `${r.status}`;
    try {
      const j = await r.json();
      msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail ?? j);
    } catch {
      /* not json */
    }
    throw new ApiError(r.status, msg);
  }
  const ct = r.headers.get("content-type") || "";
  return (ct.includes("json") ? r.json() : r.text()) as Promise<T>;
}

// GETs time out after 15 s and retry twice, so a dropped connection never leaves a page stuck on "loading".
export async function get<T = any>(path: string, attempts = 3): Promise<T> {
  let last: unknown;
  for (let i = 0; i < attempts; i++) {
    const ctl = new AbortController();
    const timer = window.setTimeout(() => ctl.abort(), 15000);
    try {
      return await handle<T>(await fetch(path, { headers: { "X-Actor": getActor() }, signal: ctl.signal, cache: "no-store" }));
    } catch (e) {
      last = e;
      if (e instanceof ApiError && e.status < 500) throw e;
      await new Promise((r) => setTimeout(r, 600 * (i + 1)));
    } finally {
      window.clearTimeout(timer);
    }
  }
  throw last instanceof Error ? last : new Error("network error");
}

export async function post<T = any>(path: string, body?: unknown, extraHeaders: Record<string, string> = {}): Promise<T> {
  return handle<T>(
    await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Actor": getActor(), ...extraHeaders },
      body: body === undefined ? undefined : JSON.stringify(body),
    }),
  );
}

export async function put<T = any>(path: string, body: unknown, method = "PUT"): Promise<T> {
  return handle<T>(
    await fetch(path, {
      method,
      headers: { "Content-Type": "application/json", "X-Actor": getActor() },
      body: JSON.stringify(body),
    }),
  );
}

export async function postForm<T = any>(path: string, form: FormData): Promise<T> {
  return handle<T>(await fetch(path, { method: "POST", body: form, headers: { "X-Actor": getActor() } }));
}
