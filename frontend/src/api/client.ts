export let token = "";
export function session(t = "") {
  token = t;
}
export async function api(path: string, body?: any) {
  let response = await fetch(path === "health" ? "/health" : "/api/" + path, {
    method: body ? "POST" : "GET",
    headers: {
      ...(token ? { Authorization: "Bearer " + token } : {}),
      ...(body
        ? {
            "Content-Type": "application/json",
            ...(/^(cases|benchmarks|evaluations)/.test(path)
              ? { "Idempotency-Key": crypto.randomUUID() }
              : {}),
          }
        : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (response.status === 204) return {};
  let html = path.endsWith("format=html") && response.ok;
  if (html) return response.blob();
  let data = await response.json().catch(() => ({}));
  if (!response.ok || (path === "auth/register" && response.status !== 201)) {
    if (response.status === 401 && token)
      window.dispatchEvent(new Event("expired"));
    throw Error(
      [
        response.status,
        data.error?.code,
        data.error?.message || data.workflow || "Request unavailable. Retry.",
      ].join(" "),
    );
  }
  return data;
}
