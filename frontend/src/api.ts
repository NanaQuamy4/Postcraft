// ============================================================
//  Typed client for the Postcraft API (web/app.py)
// ============================================================

/** Every setting name. Keep in sync with SCHEMA in core/settings.py:
 *  the app checks this list against the server when it loads. */
export const SETTING_KEYS = [
  "BRAND_NAME", "BRAND_NICHE", "BRAND_LOCATION", "BRAND_INSTAGRAM", "BRAND_TIKTOK", "BRAND_FACEBOOK",
  "BRAND_TONE", "TARGET_AUDIENCE",
  "GEMINI_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY",
  "GEMINI_MODEL", "GROQ_VISION_MODEL", "GROQ_TEXT_MODEL", "OPENROUTER_MODEL",
  "META_APP_ID", "META_APP_SECRET", "FACEBOOK_PAGE_ID", "FACEBOOK_PAGE_TOKEN", "INSTAGRAM_BUSINESS_ID",
  "IMGBB_API_KEY",
  "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID",
  "WATCH_FOLDER", "PROJECT_BATCH_WINDOW_SECONDS", "PROJECT_GROUPING_LOOKBACK_MINUTES",
] as const;

export type SettingKey = (typeof SETTING_KEYS)[number];
export type SettingGroup = "brand" | "ai" | "meta" | "telegram" | "engine";
export type Connection = "gemini" | "groq" | "openrouter" | "facebook" | "instagram" | "telegram";

export interface SettingItem {
  key: SettingKey;
  group: SettingGroup;
  label: string;
  help: string;
  kind: "text" | "int" | "list";
  secret: boolean;
  is_set: boolean;
  /** Masked for secrets ("abcd••••wxyz"), the real value otherwise. */
  value: string;
  default: string;
}

export interface Status {
  version: string;
  /** Setting names still required, or "AI_KEY" when no AI key is saved. */
  needs_setup: (SettingKey | "AI_KEY")[];
  brand: {
    brand_name: string;
    brand_niche: string;
    brand_location: string;
    brand_instagram: string;
    target_audience: string;
  };
  connections: Record<Connection, boolean>;
  watch_folder: { path: string; exists: boolean };
}

export interface SettingsResponse {
  settings: SettingItem[];
  testable: SettingKey[];
}

export interface TestResult {
  ok: boolean;
  message: string;
}

export type FieldErrors = Partial<Record<SettingKey, string>>;

export interface SaveResponse {
  saved: SettingKey[];
  needs_setup: Status["needs_setup"];
  /** Things the server did on save worth telling the user (e.g. swapped a Facebook token). */
  notices: string[];
}

export class ApiError extends Error {
  status: number;
  data: unknown;
  constructor(status: number, data: unknown) {
    super(`Request failed (${status})`);
    this.status = status;
    this.data = data;
  }
  /** Per-field messages from a 422 validation response, if any. */
  get fieldErrors(): FieldErrors | null {
    const detail = (this.data as { detail?: { errors?: FieldErrors } } | null)?.detail;
    return this.status === 422 && detail?.errors ? detail.errors : null;
  }
}

async function request<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  const res = await fetch("/api" + path, {
    method,
    headers: body !== undefined ? { "Content-Type": "application/json" } : undefined,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  const data: unknown = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(res.status, data);
  return data as T;
}

export const api = {
  status: () => request<Status>("/status"),
  settings: () => request<SettingsResponse>("/settings"),
  save: (values: Partial<Record<SettingKey, string>>, clear: SettingKey[] = []) =>
    request<SaveResponse>("/settings", "PUT", { values, clear }),
  test: (key: SettingKey, value?: string) => request<TestResult>(`/test/${key}`, "POST", { value: value ?? null }),
};

// ------------------------------------------------------------
//  Bucket
// ------------------------------------------------------------

export type DesignState =
  | "waiting"    // uploaded, waiting a few seconds for related files
  | "analyzing"  // AI is reading it
  | "ready"      // captioned and grouped, ready to review
  | "scheduled"
  | "posted"
  | "rejected"
  | "failed";    // couldn't be analyzed

export interface BucketItem {
  id: number;
  name: string;
  state: DesignState;
  project: string | null;
  project_id: number | null;
  added: string;
  source: "bucket" | "folder";
}

export interface BucketList {
  items: BucketItem[];
  busy: boolean;
  waiting_seconds: number;
}

export interface UploadResult {
  name: string;
  result: "added" | "duplicate" | "rejected";
  reason?: string;
  id?: number;
}

export const bucketApi = {
  list: () => request<BucketList>("/bucket"),
  retry: (id: number) => request<BucketList>(`/bucket/${id}/retry`, "POST", {}),
  remove: (id: number) => request<BucketList>(`/bucket/${id}`, "DELETE"),
  thumb: (id: number) => `/api/designs/${id}/thumb`,

  /** Uploads with progress (fetch can't report upload progress). */
  upload(files: File[], onProgress: (fraction: number) => void): Promise<BucketList & { results: UploadResult[] }> {
    return new Promise((resolve, reject) => {
      const form = new FormData();
      files.forEach(f => form.append("files", f, f.name));
      const xhr = new XMLHttpRequest();
      xhr.open("POST", "/api/bucket");
      xhr.setRequestHeader("X-Postcraft", "1");
      xhr.responseType = "json";
      xhr.upload.onprogress = e => { if (e.lengthComputable) onProgress(e.loaded / e.total); };
      xhr.onload = () => (xhr.status < 300 ? resolve(xhr.response) : reject(new ApiError(xhr.status, xhr.response)));
      xhr.onerror = () => reject(new ApiError(0, null));
      xhr.send(form);
    });
  },
};
