export async function api<T>(path: string, options?: RequestInit): Promise<T> {
  const resp = await fetch("/api/" + path, { ...options, cache: "no-store" });
  if (!resp.ok) {
    const problem = await resp.json().catch(() => ({}));
    throw new Error(
      typeof problem.detail === "string" ? problem.detail : "Request failed (HTTP " + resp.status + ").",
    );
  }
  return resp.json();
}
