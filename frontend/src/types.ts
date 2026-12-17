export type ThemeMode = "dark" | "light";
export type AppView = "landing" | "projects" | "import" | "studio" | "exports" | "azure" | "evaluation" | "settings";
export type ReviewStatus = "pending" | "approved" | "rejected";

export interface Phrase {
  edited?: boolean;
  start: number;
  end: number;
  text: string;
}

export interface BusySpan {
  start: number;
  end: number;
}

export interface Cue {
  id: number;
  at: number;
  text: string;
  before?: string;
  after?: string;
  changed_fraction?: number;
  detection_method?: "local_strokes" | "global_ssim";
  alignment_confidence?: "limited" | "supported";
  withheld_suggestion?: string;
  withheld_reason?: string;
  available_seconds?: number;
  pause_audio?: string;
  tempo_multiplier?: number;
  structural_similarity?: number;
  region?: [number, number, number, number];
  importance?: number;
  ocr_before?: string[];
  ocr_after?: string[];
  new_text?: string[];
  nearby_transcript?: string;
  classification?: string;
  change_type?: string;
  evidence_summary?: string[];
  match?: number;
  evidence_quality?: string;
  provider?: string;
  review_status?: ReviewStatus;
  reason?: string;
  human_edited?: boolean;
  user_created?: boolean;
  // Render placement fields
  length?: number;
  start?: number | null;
  end?: number | null;
  status?: string;
}

export interface Coverage {
  meaningful: number;
  weighted_denominator: number;
  written_percent: number | null;
  spoken_percent: number | null;
  unresolved: number;
  reviewed: number;
  method: string;
}

export interface ExportVersion {
  extended_ready?: boolean;
  extended_issue?: "missing_source" | "incomplete";
  extended_timing?: {
    duration: number;
    lines: Array<{ id: number; start: number; end: number }>;
  };
  version: string;
  cues: Cue[];
  voice?: string;
  rate?: number;
}

export interface ProjectData {
  revision: number;
  job: string;
  title: string;
  duration: number;
  mode: string;
  phrases: Phrase[];
  busy: BusySpan[];
  cues: Cue[];
  providers?: Record<string, string>;
  coverage?: Coverage | null;
  latest_export?: ExportVersion;
  scheduler?: {
    method: string;
    fit_pauses?: boolean;
    original_narrated?: number;
    detected_speech_overlap_seconds: number;
  };
}

export interface ProjectSummary {
  job: string;
  title: string;
  updated: string;
  duration: number | null;
  mode: string | null;
  cue_count: number;
  approved_count: number;
  rejected_count: number;
  has_export: boolean;
  poster: string | null;
  status: "ready" | "reviewed" | "exported";
}

export interface WaveformResponse {
  bins: number;
  duration: number;
  peaks: number[];
  strips: string[];
}

export interface VoiceOption {
  id: string;
  label: string;
}

export interface CloudStatus {
  configured: boolean;
  missing: string[];
  speech_available: boolean;
  vision_available: boolean;
  foundry_available?: boolean;
  offline: boolean;
  live_verified: boolean;
  voices?: VoiceOption[];
}

export interface AzureServiceState {
  status: string;
  message: string;
  checked_at: string | null;
  details?: Record<string, unknown>;
}

export interface AzureOverview {
  consent: boolean;
  speech_f0_confirmed: boolean;
  vision_f0_confirmed: boolean;
  foundry_approved: boolean;
  region: string | null;
  foundry_deployment: string | null;
  usage: Record<string, number>;
  limits: Record<string, number>;
  cache_entries: number;
  month: string;
  voices: VoiceOption[];
  services: {
    speech_stt: AzureServiceState;
    speech_tts: AzureServiceState;
    vision: AzureServiceState;
    foundry: AzureServiceState;
  };
}

export interface HealthInfo {
  ok: boolean;
  ffmpeg: boolean;
  ffprobe: boolean;
  tesseract: boolean;
  espeak_ng: boolean;
  whisper_model_configured: boolean;
  data_dir_writable: boolean;
  max_bytes: number;
  max_seconds: number;
}

export interface JobProgress {
  job_id: string;
  status: "queued" | "running" | "completed" | "failed" | "cancelled";
  stage: string;
  step: number;
  total_steps: number;
  message: string;
  cancel_requested?: boolean;
  project_id?: string | null;
  result?: ProjectData | ExportVersion | { version: string; cached: boolean } | null;
  error?: string | null;
}

export interface EvaluationData {
  benchmark: {
    fixture_type: string;
    previous?: { f1: number | null; tp: number; fp: number; fn: number };
    additional?: {
      clips: Array<{ case: string; ocr?: {expected: string; observed: string[]; exact_line: boolean} }>;
      enhanced: { tp: number; fp: number; fn: number };
      ocr_full_line?: { matched: number; expected: number };
    };
    limitations?: string;
    tolerance_seconds: number;
    clips: Array<{
      case: string;
      category?: string;
      duration?: number;
      reference: number[];
      baseline_times: number[];
      enhanced_times: number[];
      baseline: { tp: number; fp: number; fn: number };
      enhanced: { tp: number; fp: number; fn: number };
      seconds?: number;
      enhanced_seconds?: number;
      previous?: { tp: number; fp: number; fn: number };
    }>;
    baseline: { tp: number; fp: number; fn: number; precision: number | null; recall: number | null; f1: number | null };
    enhanced: { tp: number; fp: number; fn: number; precision: number | null; recall: number | null; f1: number | null };
    scheduling: Record<string, unknown>;
    wall_seconds: number;
    human_description_evaluation: string;
    azure_requests: number;
  } | null;
  workspace_projects: number;
  workspace_exported: number;
}
