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
  /** Where to get it, shown as a button */
  link: string;
  link_label: string;
  /** "How to get this", as numbered steps */
  steps: string[];
  optional: boolean;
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
  counts: Record<"review" | "scheduled" | "posted" | "problems" | "rejected", number>;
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

// ------------------------------------------------------------
//  Review, scheduling, calendar, activity
// ------------------------------------------------------------

export type ProjectStatus = "ready" | "approved" | "posting" | "posted" | "failed" | "rejected";
export type ProjectList = "review" | "scheduled" | "posted" | "problems" | "rejected";

export interface Slide {
  design_id: number;
  name: string;
  label: string;
}

export interface ProjectSummary {
  id: number;
  name: string;
  type: string;
  status: ProjectStatus;
  created_at: string | null;
  /** Local time, e.g. "2026-11-04T19:00:00" */
  scheduled_time: string | null;
  approved_at: string | null;
  posted_facebook: string | null;
  posted_instagram: string | null;
  post_error: string | null;
  slides: Slide[];
  caption_preview: string;
}

export const CONTENT_FIELDS = [
  "name",
  "caption_instagram", "hashtags_instagram", "hook_instagram",
  "caption_tiktok", "hashtags_tiktok", "hook_tiktok",
  "caption_facebook", "hashtags_facebook",
  "carousel_intro_text", "story_idea",
] as const;
export type ContentField = (typeof CONTENT_FIELDS)[number];
export type ProjectContent = Record<ContentField, string>;

export interface ProjectDetail extends ProjectSummary {
  display_mode: string;
  why_grouped: string;
  posted_facebook_id: string | null;
  posted_instagram_id: string | null;
  content: ProjectContent;
  suggested_tags: string;
  best_post_time: string;
  repurpose_plan: string[];
  editable: boolean;
}

export interface Suggestion {
  time: string;
  why: string;
  context: string;
}

export interface ActivityEvent {
  kind: "ready" | "scheduled" | "posted" | "failed" | "rejected";
  time: string;
  project_id: number;
  project: string;
  design_id: number | null;
  slides: number;
  platform?: "facebook" | "instagram";
  at?: string;
  error?: string | null;
}

export interface CalendarItem extends ProjectSummary {
  when: string;
}

const post = <T,>(path: string) => request<T>(path, "POST", {});

export const reviewApi = {
  list: (view: ProjectList) => request<{ projects: ProjectSummary[]; counts: Record<ProjectList, number> }>(`/projects?view=${view}`),
  get: (id: number) => request<ProjectDetail>(`/projects/${id}`),
  edit: (id: number, content: Partial<ProjectContent>) => request<ProjectDetail>(`/projects/${id}`, "PATCH", { content }),
  approve: (id: number, time: string | null) => request<ProjectDetail>(`/projects/${id}/approve`, "POST", { time }),
  postNow: (id: number) => post<ProjectDetail>(`/projects/${id}/post-now`),
  unschedule: (id: number) => post<ProjectDetail>(`/projects/${id}/unschedule`),
  reject: (id: number) => post<ProjectDetail>(`/projects/${id}/reject`),
  restore: (id: number) => post<ProjectDetail>(`/projects/${id}/restore`),
  suggest: () => request<Suggestion>("/schedule/suggest"),
  calendar: (start: string, end: string) => request<{ items: CalendarItem[] }>(`/calendar?start=${start}&end=${end}`),
  activity: () => request<{ events: ActivityEvent[] }>("/activity"),
  image: (designId: number) => `/api/designs/${designId}/image`,
};

/** Server error message, if it sent one. */
export function errorMessage(e: unknown, fallback = "That didn't work. Try again."): string {
  const detail = e instanceof ApiError ? (e.data as { detail?: unknown } | null)?.detail : null;
  return typeof detail === "string" ? detail : fallback;
}
