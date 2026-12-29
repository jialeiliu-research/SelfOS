export type Locale = "en" | "zh-CN";
export type Category =
  "all" | "projects" | "lessons" | "personal_facts" | "preferences" | "history";
export interface AuthStatus {
  state: string;
  authenticated: boolean;
}
export interface Context {
  id: string;
  title: string;
  title_known?: boolean;
}
export interface RecordItem {
  id: string;
  category: Category;
  title: string;
  summary: string;
  date?: string;
  status?: string;
  kind?: string;
  verified?: boolean;
  conflict?: boolean;
  source_count?: number;
  missing_source_count?: number;
  source_scope?: string;
  project_contexts?: Context[];
  match_excerpt?: string;
  match_ranges?: [number, number][];
  evidence?: string;
  decisions?: string[];
  blockers?: string[];
  next_steps?: string[];
  user_corrected?: boolean;
}
export interface Source {
  id: string;
  file: string;
  source?: string;
  text?: string;
  offset?: number;
  next_offset?: number;
  total?: number;
  has_more?: boolean;
}
export interface LibraryPage {
  items: RecordItem[];
  total: number;
  filtered_counts?: Record<string, number>;
  filters?: { projects: Context[]; sources: string[] };
}
export interface Detail {
  item: RecordItem;
  sources: Source[];
  source_count: number;
  source_offset: number;
}
export interface Summary {
  counts: Record<string, number>;
  saved_checkpoints: number;
}
export interface Model {
  provider: "anthropic" | "openai";
  model: string;
  base_url: string;
  has_api_key: boolean;
  proxy_mode: string;
  proxy_url?: string;
}
export interface Reference extends RecordItem {
  revision: string;
  sources?: Source[];
  historical?: boolean;
  source_coverage?: string;
}
export interface Answer {
  reply: string;
  answer_kind?: string;
  references?: Reference[];
  inferences?: { text: string; record_ids: string[] }[];
}
export interface Job {
  running: boolean;
  phase?: string;
  completed?: number;
  total?: number;
  job_id?: string;
  result?: { ok: boolean; cancelled: boolean };
}
export interface Preview {
  id: string;
  sessions?: unknown[];
  tier?: string;
  [key: string]: unknown;
}
export interface Onboarding {
  sources: { roots: string[]; exclusions: string[] };
  preview?: Preview | null;
  budget?: { remaining?: number };
  stream_url?: string;
  progress?: { preview_id?: string };
  model?: Model;
  [key: string]: unknown;
}
export interface ImportCenter {
  sources: { path: string; available: boolean; excluded?: boolean }[];
  uploads?: {
    items: { id: string; original_filename: string; status: string }[];
    has_more: boolean;
  };
  job: Job;
  model: Model;
  diagnostics?: string[];
}
