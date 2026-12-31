export type MaskedSpan = {
  start: number;
  end: number;
  kind: string;
  token: string;
};

export type ChatResponse = {
  reply: string;
  decision: string;
  tokensCount: number;
  maskingMs: number;
  spans: MaskedSpan[];
};

export type AuditEntry = {
  ownerUserId: string;
  apiKeyId: string;
  endUserId: string | null;
  purpose: string | null;
  consentRef: string | null;
  provider: string;
  model: string;
  piiCounts: Record<string, number>;
  status: "sent" | "blocked" | "failed";
  reasonCode: string | null;
  timestamp: string;
};

export type EvalResult = {
  tp: number;
  fp: number;
  fn: number;
  precision: number;
  recall: number;
  f1: number;
};

export type EvalsResponse = {
  set: string;
  results: Record<string, EvalResult>;
};

export type UserDataResponse = {
  userId: string;
  data: Record<string, unknown>[];
};

export type ErasureReceipt = {
  deleted: string[];
  retained: { what: string; why: string; untilWhen: string }[];
};

const BASE = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

export class ApiError extends Error {
  code?: string;
  constructor(message: string, code?: string) {
    super(message);
    this.code = code;
  }
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(BASE + path, {
      ...init,
      headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    });
  } catch {
    throw new ApiError("Could not reach the server.");
  }

  const body = await res.json().catch(() => null);
  if (!res.ok) {
    const message = body?.error?.message ?? body?.detail?.error?.message ?? body?.detail ?? "Request failed.";
    const code = body?.error?.code ?? body?.detail?.error?.code;
    throw new ApiError(typeof message === "string" ? message : "Request failed.", code);
  }
  return body as T;
}

export const api = {
  chat: (b: { endUserId: string; message: string; purpose: string; consentRef: string }) =>
    call<ChatResponse>("/api/chat", { method: "POST", body: JSON.stringify(b) }),

  users: () => call<string[]>("/api/users"),

  userData: (userId: string) =>
    call<UserDataResponse>(`/api/users/${encodeURIComponent(userId)}/data`),

  erase: (userId: string) =>
    call<ErasureReceipt>(`/api/users/${encodeURIComponent(userId)}`, { method: "DELETE" }),

  audit: (endUserId?: string) =>
    call<AuditEntry[]>(
      endUserId
        ? `/api/audit?endUserId=${encodeURIComponent(endUserId)}`
        : "/api/audit",
    ),

  evals: () => call<EvalsResponse>("/api/evals/latest"),
};
