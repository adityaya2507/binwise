// Thin wrapper around the backend API.

export const NETWORK_ERROR = "BinWise couldn't reach its server. Check your connection and try again. (The Guide works offline.)";

export async function api(path, body, { signal } = {}) {
  let res;
  try {
    res = await fetch(path, {
      signal,
      method: body ? "POST" : "GET",
      headers: body ? { "Content-Type": "application/json" } : {},
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch (e) {
    if (e.name === "AbortError") throw e;
    throw new Error(NETWORK_ERROR);
  }
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try { msg = (await res.json()).detail || msg; } catch { /* not JSON */ }
    throw new Error(msg);
  }
  return res.json();
}
