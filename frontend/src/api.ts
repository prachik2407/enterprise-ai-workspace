export type User = { id: string; full_name: string; email: string };
export type Info = {
  public_demo: boolean;
  invite_required: boolean;
  answer_mode: string;
  semantic: boolean;
  max_mb: number;
  portfolio: boolean;
  max_docs: number;
  retention_hours: number | null;
  daily_ai_limit: number | null;
};
export type Doc = {
  id: string;
  filename: string;
  size: number;
  created: number;
  chunks: number;
  columns: string[];
  rows: number;
};
export type Passage = { text: string; location: string };
export type Preview = Doc & { passages: Passage[]; page: number };
export type Source = Passage & { document: string; document_id: string };
export type Reply = {
  question: string;
  answer: string;
  sources: Source[];
  mode: string;
};

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
  ) {
    super(message);
  }
}

export async function api<T>(
  path: string,
  body?: object,
  method?: string,
): Promise<T> {
  const form = body instanceof FormData;
  const response = await fetch("/api/v1" + path, {
    method: method || (body ? "POST" : "GET"),
    headers: body && !form ? { "Content-Type": "application/json" } : {},
    body: form ? body : body ? JSON.stringify(body) : undefined,
  });
  if (response.status === 204) return undefined as T;
  const json = await response.json().catch(() => ({}));
  if (!response.ok)
    throw new ApiError(
      json.detail || "Request failed. Please try again.",
      response.status,
    );
  return json;
}

export function prettySize(n: number) {
  if (n < 1024) return n + " B";
  return n < 1024 ** 2
    ? Math.ceil(n / 1024) + " KB"
    : (n / 1024 ** 2).toFixed(1) + " MB";
}
