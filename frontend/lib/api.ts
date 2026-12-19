export const API = (process.env.NEXT_PUBLIC_API || "/api").replace(/\/$/, "");

export function token() {
  return typeof window !== "undefined" ? localStorage.getItem("sam_token") : null;
}

export class ApiError extends Error {
  status: number;
  data: any;
  constructor(status: number, data: any) {
    super(errText(data));
    this.status = status;
    this.data = data;
  }
}

function errText(d: any): string {
  if (!d) return "Error";
  if (typeof d === "string") return d.slice(0, 300);
  if (d.detail) return String(d.detail);
  return Object.entries(d)
    .map(([k, v]) => `${k}: ${Array.isArray(v) ? v.map((x) => (typeof x === "object" ? JSON.stringify(x) : x)).join(", ") : typeof v === "object" ? JSON.stringify(v) : v}`)
    .join(" | ");
}

export async function api(path: string, opts: { method?: string; body?: any; raw?: boolean } = {}) {
  const headers: Record<string, string> = {};
  const t = token();
  if (t) headers["Authorization"] = "Token " + t;
  let body: any = undefined;
  if (opts.body instanceof FormData) body = opts.body;
  else if (opts.body !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(opts.body);
  }
  const res = await fetch(API + path, { method: opts.method || (body ? "POST" : "GET"), headers, body });
  if (res.status === 401) {
    localStorage.removeItem("sam_token");
    if (!location.pathname.startsWith("/login")) location.href = "/login/";
    throw new ApiError(401, { detail: "Unauthorized" });
  }
  if (opts.raw) {
    if (!res.ok) throw new ApiError(res.status, await res.text());
    return res;
  }
  const text = await res.text();
  let data: any = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = text;
  }
  if (!res.ok) throw new ApiError(res.status, data);
  return data;
}

export async function download(path: string) {
  const res = (await api(path, { raw: true })) as Response;
  const blob = await res.blob();
  const cd = res.headers.get("Content-Disposition") || "";
  const m = /filename="?([^"]+)"?/.exec(cd);
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = m ? m[1] : "download";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}

export function qs(params: Record<string, any>) {
  const p = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "" && v !== false) p.set(k, String(v));
  });
  const s = p.toString();
  return s ? "?" + s : "";
}
