export type VisualKind =
  | "answer"
  | "factsheet_redirect"
  | "insufficient"
  | "refusal";

export interface SchemeInfo {
  scheme_id: string;
  scheme_name: string;
  source_url: string;
}

export interface MetaResponse {
  disclaimer: string;
  last_updated: string | null;
  example_questions: string[];
  schemes: SchemeInfo[];
  max_query_chars: number;
}

export interface AskResponse {
  type: "answer" | "refusal";
  text: string;
  citation_url?: string | null;
  last_updated?: string | null;
  disclaimer?: string;
  visual_kind: VisualKind;
}

export interface RefreshResponse {
  ok: boolean;
  mode: "github_actions" | "local" | "cooldown" | "error";
  message: string;
  actions_url?: string | null;
  last_updated?: string | null;
}

/** Empty in dev → same-origin Vite proxy to :8000. Override with VITE_API_BASE_URL in prod. */
const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/+$/, "");

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers: {
        "Content-Type": "application/json",
        ...(init?.headers ?? {}),
      },
    });
  } catch {
    const hint =
      API_BASE.length > 0
        ? "Could not reach the FundFacts API. Check that the backend is online and CORS allows this site."
        : "Could not reach the FundFacts API. Start the backend with: python -m uvicorn src.api.main:app --port 8000";
    throw new Error(hint);
  }
  if (!res.ok) {
    const detail = await res.text().catch(() => "");
    throw new Error(detail || `Request failed (${res.status})`);
  }
  return (await res.json()) as T;
}

export function fetchMeta(): Promise<MetaResponse> {
  return request<MetaResponse>("/api/meta");
}

export function askFact(query: string): Promise<AskResponse> {
  return request<AskResponse>("/api/ask", {
    method: "POST",
    body: JSON.stringify({ query }),
  });
}

export function triggerDataRefresh(): Promise<RefreshResponse> {
  return request<RefreshResponse>("/api/refresh", {
    method: "POST",
  });
}
