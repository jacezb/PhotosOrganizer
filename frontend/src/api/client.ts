export interface FsEntry {
  name: string;
  path: string;
}

export interface FsRoot {
  label: string;
  path: string;
}

export interface FsBrowseResponse {
  current: string | null;
  parent: string | null;
  roots: FsRoot[];
  entries: FsEntry[];
}

export interface Source {
  id: number;
  path: string;
}

export type ResetStep =
  | "scan"
  | "dedup"
  | "events"
  | "llm"
  | "index"
  | "path_labels"
  | "organize"
  | "all";

export interface ResetOptions {
  clear_hashes?: boolean;
  clear_cache?: boolean;
  include_rules?: boolean;
  include_sources?: boolean;
  reset_settings?: boolean;
  delete_target_files?: boolean;
}

export interface Job {
  id: number;
  kind: string;
  status: string;
  done: number;
  total: number;
  current: string | null;
  error: string | null;
}

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      detail = (await res.json()).detail ?? detail;
    } catch {
      /* not JSON */
    }
    throw new Error(detail);
  }
  return res.status === 204 ? (undefined as T) : ((await res.json()) as T);
}

export interface Asset {
  id: number;
  taken_at: string | null;
  date_source: string | null;
  media_kind: string;
  lat: number | null;
  lon: number | null;
  loc_source: string | null;
  country: string | null;
  region: string | null;
  city: string | null;
  place: string | null;
  width: number | null;
  height: number | null;
  camera: string | null;
  dup_group_id: number | null;
  event_group_id: number | null;
  thumb_url?: string;
  files: { path: string; size: number; kind: string }[];
}

export interface SearchHit {
  asset_id: number;
  score: number;
  taken_at: string | null;
  media_kind: string;
  country: string | null;
  city: string | null;
  place: string | null;
  description: string;
}

export interface PathLabelRow {
  rel_dir: string;
  file_count: number;
  label: string | null;
  origin: string;
}

export interface OrganizePreview {
  target_dir: string;
  folder_template: string;
  format_is_last: boolean;
  file_count: number;
  excluded_duplicates: number;
  total_bytes: number;
  free_bytes: number | null;
  enough_space: boolean;
  sample_files?: string[];
  folders: { folder: string; count: number }[];
}

export type Stats = Record<string, number>;

export type DupKind =
  | "exact_binary"
  | "different_format"
  | "different_resolution"
  | "graphical_adjusted";

export const DUP_KIND_OPTIONS: { value: DupKind; label: string; description: string }[] = [
  {
    value: "exact_binary",
    label: "Exact binary match",
    description: "Identical files byte-for-byte (SHA-256).",
  },
  {
    value: "different_format",
    label: "Different binary format",
    description: "Same visual content & resolution, different format or encoding (e.g. JPG vs PNG/HEIC).",
  },
  {
    value: "different_resolution",
    label: "Different resolution",
    description: "Same visual content resized to a different pixel resolution.",
  },
  {
    value: "graphical_adjusted",
    label: "Graphical adjustments",
    description: "Same geometry (no crops/flips), adjusted brightness, contrast, color, or filters.",
  },
];

export interface DupGroup {
  id: number;
  kind: DupKind;
  status: "pending" | "auto" | "manual";
  kept_asset_id: number | null;
  kept_asset_ids: number[];
  suggested_asset_id: number | null;
  rule_id: number | null;
  members: Asset[];
}

export interface DupRule {
  id: number;
  name: string;
  applies_to: string[];
  criteria: string[];
  auto_apply: boolean;
}

export interface LocationInfo {
  name?: string | null;
  country: string | null;
  region: string | null;
  city: string | null;
  place: string | null;
}

export interface EventSummary {
  id: number;
  name: string | null;
  start: string | null;
  end: string | null;
  status: string;
  location: LocationInfo | null;
  count: number;
  has_gps?: boolean;
  cover_asset_ids: number[];
  loc_sources: string[];
  source_folders?: string[];
}

export interface EventDetail {
  id: number;
  name: string | null;
  start: string | null;
  end: string | null;
  status: string;
  location: LocationInfo | null;
  total_members?: number;
  offset?: number;
  limit?: number;
  members: Asset[];
}

export interface MapPoint {
  id: number;
  lat: number;
  lon: number;
  city: string | null;
  country: string | null;
  place: string | null;
  taken_at: string | null;
}

export const api = {
  listSources: () => request<Source[]>("/api/sources"),
  addSource: (path: string) =>
    request<Source>("/api/sources", { method: "POST", body: JSON.stringify({ path }) }),
  removeSource: (id: number) => request<void>(`/api/sources/${id}`, { method: "DELETE" }),
  browseFs: (path?: string) => {
    const qs = path ? `?path=${encodeURIComponent(path)}` : "";
    return request<FsBrowseResponse>(`/api/fs/browse${qs}`);
  },
  mkdirFs: (parent: string, name: string) =>
    request<{ path: string }>("/api/fs/mkdir", {
      method: "POST",
      body: JSON.stringify({ parent, name }),
    }),
  listJobs: () => request<{ kinds: string[]; jobs: Job[] }>("/api/jobs"),
  startJob: (kind: string) =>
    request<{ id: number }>("/api/jobs", { method: "POST", body: JSON.stringify({ kind }) }),
  jobAction: (id: number, action: "pause" | "resume" | "cancel") =>
    request<{ status: string }>(`/api/jobs/${id}/${action}`, { method: "POST" }),
  restartJob: (id: number) =>
    request<{ id: number; kind: string; restarted_from: number }>(`/api/jobs/${id}/restart`, {
      method: "POST",
    }),
  resetStep: (step: ResetStep, options?: ResetOptions) =>
    request<Record<string, unknown>>(`/api/reset/${step}`, {
      method: "POST",
      body: JSON.stringify(options ?? {}),
    }),
  stats: () => request<Stats>("/api/stats"),
  assets: (offset: number, limit = 60) =>
    request<{ total: number; items: Asset[] }>(`/api/assets?offset=${offset}&limit=${limit}`),
  fetchThumbBatch: (asset_ids: number[], signal?: AbortSignal) =>
    request<{ thumbs: Record<string, string> }>("/api/thumbs/batch", {
      method: "POST",
      body: JSON.stringify({ asset_ids }),
      signal,
    }),
  listDuplicates: (params?: { status?: string; kind?: string; offset?: number; limit?: number }) => {
    const q = new URLSearchParams();
    if (params?.status) q.set("status", params.status);
    if (params?.kind) q.set("kind", params.kind);
    if (params?.offset !== undefined) q.set("offset", String(params.offset));
    if (params?.limit !== undefined) q.set("limit", String(params.limit));
    return request<{ total: number; items: DupGroup[] }>(`/api/duplicates?${q.toString()}`);
  },
  getDuplicate: (groupId: number) => request<DupGroup>(`/api/duplicates/${groupId}`),
  resolveDuplicate: (
    groupId: number,
    kept_asset_ids: number[],
    remember_rule?: {
      name: string;
      applies_to: string[];
      criteria: string[];
      auto_apply: boolean;
    },
  ) =>
    request<{ status: string; rule_id: number | null; auto_resolved: number }>(
      `/api/duplicates/${groupId}/resolve`,
      { method: "POST", body: JSON.stringify({ kept_asset_ids, remember_rule }) },
    ),
  undoDuplicate: (groupId: number) =>
    request<{ status: string }>(`/api/duplicates/${groupId}/undo`, { method: "POST" }),
  listRules: () => request<DupRule[]>("/api/rules"),
  deleteRule: (id: number) => request<void>(`/api/rules/${id}`, { method: "DELETE" }),
  applyRules: () => request<{ resolved: number }>("/api/rules/apply", { method: "POST" }),
  listEvents: (params?: { status?: string; offset?: number; limit?: number }) => {
    const q = new URLSearchParams();
    if (params?.status) q.set("status", params.status);
    if (params?.offset !== undefined) q.set("offset", String(params.offset));
    if (params?.limit !== undefined) q.set("limit", String(params.limit));
    return request<{ total: number; items: EventSummary[] }>(`/api/events?${q.toString()}`);
  },
  getEvent: (id: number, offset = 0, limit = 120) =>
    request<EventDetail>(`/api/events/${id}?offset=${offset}&limit=${limit}`),
  updateEventLocation: (id: number, loc: LocationInfo) =>
    request<{ status: string; location: LocationInfo }>(`/api/events/${id}/location`, {
      method: "PATCH",
      body: JSON.stringify(loc),
    }),
  renameEvent: (id: number, name: string) =>
    request<{ id: number; name: string }>(`/api/events/${id}/name`, {
      method: "PATCH",
      body: JSON.stringify({ name }),
    }),
  regeocodeEvent: (id: number) =>
    request<{ status: string; name: string | null; location: LocationInfo; gps_assets: number }>(
      `/api/events/${id}/geocode`,
      { method: "POST" },
    ),
  splitEvent: (id: number, asset_ids: number[]) =>
    request<{ new_group_id: number }>(`/api/events/${id}/split`, {
      method: "POST",
      body: JSON.stringify({ asset_ids }),
    }),
  mergeEvents: (id: number, target_group_id: number) =>
    request<{ merged_into: number }>(`/api/events/${id}/merge`, {
      method: "POST",
      body: JSON.stringify({ target_group_id }),
    }),
  mergeManyEvents: (
    group_ids: number[],
    opts?: { target_group_id?: number; name?: string },
  ) =>
    request<{ merged_into: number; count: number }>("/api/events/merge", {
      method: "POST",
      body: JSON.stringify({ group_ids, ...opts }),
    }),
  mapPoints: () => request<MapPoint[]>("/api/map"),
  llmEstimate: () =>
    request<{
      pending_groups: number;
      requests_planned: number;
      max_requests_per_run: number;
      provider: string;
      model: string;
    }>("/api/llm/estimate"),
  reaskEvent: (id: number, numReps = 3) =>
    request<{ guess: Record<string, unknown>; used_cache: boolean }>(
      `/api/events/${id}/reask?num_reps=${numReps}`,
      { method: "POST" },
    ),
  getSettings: () =>
    request<{
      target_dir: string | null;
      folder_template: string;
      default_folder_template: string;
      rename_files: boolean;
      filename_template: string;
      default_filename_template: string;
      use_source_path_context: boolean;
      source_path_position: "before_format" | "after_format";
      format_map: Record<string, string>;
      nominatim_enabled: boolean;
      embedding_model: string;
      grouping: {
        max_gap_days: number;
        group_by_meaningful_folder: boolean;
        use_event_start_date: boolean;
        gps_split_km: number;
        propagation_window_hours: number;
      };
      dedup: {
        enabled_criteria: DupKind[];
        phash_max_distance: number;
        geometry_min_similarity: number;
        content_max_rgb_mae: number;
        aspect_tolerance: number;
      };
      llm: {
        provider: string;
        model: string;
        max_requests_per_run: number;
        min_confidence: number;
        representatives_per_group: number;
      };
      keys_configured: { gemini: boolean; openai: boolean };
    }>("/api/settings"),
  updateSettings: (body: Record<string, unknown>) =>
    request("/api/settings", { method: "PATCH", body: JSON.stringify(body) }),
  saveApiKey: (provider: "gemini" | "openai", api_key: string) =>
    request<{ saved: boolean }>("/api/settings/api-key", {
      method: "POST",
      body: JSON.stringify({ provider, api_key }),
    }),
  search: (params: { q: string; country?: string; media_kind?: string }) => {
    const qs = new URLSearchParams({ q: params.q });
    if (params.country) qs.set("country", params.country);
    if (params.media_kind) qs.set("media_kind", params.media_kind);
    return request<{ total: number; items: SearchHit[] }>(`/api/search?${qs.toString()}`);
  },
  previewOrganize: (body?: {
    target_dir?: string;
    folder_template?: string;
    use_source_path_context?: boolean;
    rename_files?: boolean;
    filename_template?: string;
  }) =>
    request<OrganizePreview>("/api/organize/preview", {
      method: "POST",
      body: JSON.stringify(body ?? {}),
    }),
  executeOrganize: () => request<{ id: number }>("/api/organize/execute", { method: "POST" }),
  listPathLabels: () => request<PathLabelRow[]>("/api/path-labels"),
  updatePathLabel: (rel_dir: string, label: string | null) =>
    request<{ rel_dir: string; label: string | null; origin: string }>("/api/path-labels", {
      method: "PATCH",
      body: JSON.stringify({ rel_dir, label }),
    }),
};
