import React, { useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Cloud,
  Cpu,
  FileVideo,
  Loader2,
  RotateCcw,
  Upload,
  XCircle,
} from "lucide-react";
import { api, formatBytes, formatStamp } from "../api";
import type { CloudStatus, JobProgress, ProjectData } from "../types";

interface ImportViewProps {
  cloudStatus: CloudStatus | null;
  maxBytes: number;
  maxSeconds: number;
  onComplete: (project: ProjectData) => void;
}

const PIPELINE_STAGES = [
  { key: "validating", label: "1. Video validation" },
  { key: "extracting_media", label: "2. Media & waveform extraction" },
  { key: "visual_analysis", label: "3. Visual persistence analysis" },
  { key: "speech_analysis", label: "4. Speech activity & ASR" },
  { key: "text_recognition", label: "5. OCR & lexical alignment" },
  { key: "narration_generation", label: "6. Cue proposal generation" },
  { key: "review_ready", label: "7. Workspace ready" },
];

export const ImportView: React.FC<ImportViewProps> = ({
  cloudStatus,
  maxBytes,
  maxSeconds,
  onComplete,
}) => {
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [dragActive, setDragActive] = useState(false);
  const [meta, setMeta] = useState<{ duration: number; width: number; height: number } | null>(null);
  const [mode, setMode] = useState<"offline" | "hybrid" | "azure">("offline");
  const [stt, setStt] = useState<"local" | "azure">("local");
  const [tts, setTts] = useState<"local" | "azure">("local");
  const [ocr, setOcr] = useState<"local" | "azure">("local");

  const [uploadPct, setUploadPct] = useState<number>(0);
  const [job, setJob] = useState<JobProgress | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const xhrRef = useRef<XMLHttpRequest | null>(null);
  const pollRef = useRef<number | null>(null);

  useEffect(() => {
    return () => {
      if (pollRef.current) window.clearInterval(pollRef.current);
      xhrRef.current?.abort();
    };
  }, []);

  const currentFile = useRef<File | null>(null);
  const handleFile = (picked: File | null) => {
    if (busy) return;
    currentFile.current = picked;
    setError(null);
    setJob(null);
    setUploadPct(0);
    setMeta(null);
    setFile(picked);
    if (!picked) return;
    setTitle(picked.name.replace(/\.[^.]+$/, "").slice(0, 120));
    if (picked.size === 0 || picked.size > maxBytes) return;
    const url = URL.createObjectURL(picked);
    const v = document.createElement("video");
    v.preload = "metadata";
    v.onloadedmetadata = () => {
      if (currentFile.current === picked) setMeta({ duration: v.duration, width: v.videoWidth, height: v.videoHeight });
      URL.revokeObjectURL(url);
    };
    v.onerror = () => URL.revokeObjectURL(url);
    v.src = url;
  };

  const startUpload = async () => {
    if (!file || busy) return;
    if (!file.size) {
      setError("This video is empty. Choose a different MP4 or MOV.");
      return;
    }
    if (meta && Number.isFinite(meta.duration) && (meta.duration < 1 || meta.duration > maxSeconds + .06)) {
      setError("Choose a video between 1 and " + maxSeconds + " seconds.");
      return;
    }
    if (file.size > maxBytes) {
      setError(`File exceeds limit (${formatBytes(maxBytes)}).`);
      return;
    }
    setBusy(true);
    setError(null);
    setUploadPct(0);
    setJob(null);

    try {
      const effectiveStt = mode === "offline" ? "local" : mode === "azure" ? "azure" : stt;
      const effectiveTts = mode === "offline" ? "local" : mode === "azure" ? "azure" : tts;
      const effectiveOcr = mode === "offline" ? "local" : ocr;

      const started = await api.uploadWithProgress(
        file,
        {
          mode,
          stt: effectiveStt,
          tts: effectiveTts,
          ocr: effectiveOcr,
          title: title.trim() || file.name,
        },
        (pct) => setUploadPct(pct),
        (xhr) => {
          xhrRef.current = xhr;
        }
      );

      setUploadPct(100);
      pollRef.current = window.setInterval(async () => {
        try {
          const state = await api.jobStatus(started.job_id);
          setJob(state);
          if (state.status === "completed" && state.result) {
            if (pollRef.current) window.clearInterval(pollRef.current);
            setBusy(false);
            onComplete(state.result as ProjectData);
          } else if (state.status === "failed" || state.status === "cancelled") {
            if (pollRef.current) window.clearInterval(pollRef.current);
            setBusy(false);
            setError(state.error || state.message);
          }
        } catch (err) {
          if (pollRef.current) window.clearInterval(pollRef.current);
          setBusy(false);
          setError(err instanceof Error ? err.message : "Failed to track job progress.");
        }
      }, 450);
    } catch (err) {
      setBusy(false);
      setError(err instanceof Error ? err.message : "Import failed.");
    }
  };

  const cancelCurrent = async () => {
    xhrRef.current?.abort();
    if (job?.job_id) {
      try {
        await api.cancelJob(job.job_id);
      } catch {
        // ignore cancel race
      }
    }
  };

  const speechReady = Boolean(cloudStatus?.speech_available);
  const visionReady = Boolean(cloudStatus?.vision_available);
  const foundryReady = Boolean(cloudStatus?.configured);

  return (
    <div className="p-6 max-w-5xl mx-auto space-y-6">
      <div>
        <h1 className="text-xl font-bold tracking-tight">Import &amp; Analyze Video</h1>
        <p className="text-xs mt-0.5" style={{ color: "var(--text-secondary)" }}>
          MP4 or MOV up to {formatBytes(maxBytes)} and {Math.round(maxSeconds)}s. Choose offline local processing or configured Azure providers.
        </p>
      </div>

      <div className="grid lg:grid-cols-12 gap-6 items-start">
        <div className="lg:col-span-7 space-y-4">
          {/* Dropzone */}
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragActive(true);
            }}
            onDragLeave={() => setDragActive(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragActive(false);
              const f = e.dataTransfer.files?.[0] || null;
              if (f) handleFile(f);
            }}
            className="rounded-lg border-2 border-dashed p-7 text-center space-y-3 transition-colors"
            style={{
              background: dragActive ? "var(--bg-elevated)" : "var(--bg-surface)",
              borderColor: dragActive ? "var(--accent-primary)" : "var(--border-strong)",
            }}
          >
            <Upload className="w-7 h-7 mx-auto" style={{ color: "var(--accent-primary)" }} />
            <div className="text-sm font-semibold">Drop an MP4 or MOV tutorial here</div>
            <p className="text-xs" style={{ color: "var(--text-secondary)" }}>
              Normalized locally to 720p H.264 / 24 fps with 16 kHz audio before frame analysis.
            </p>
            <label
              className="inline-flex items-center gap-2 px-4 py-2 rounded-md border text-xs font-semibold cursor-pointer"
              style={{ borderColor: "var(--border-strong)", background: "var(--bg-elevated)" }}
            >
              <FileVideo className="w-3.5 h-3.5" /> Choose Video File
              <input
                type="file"
                disabled={busy}
                accept=".mp4,.mov,video/mp4,video/quicktime"
                className="sr-only"
                onChange={(e) => handleFile(e.target.files?.[0] || null)}
              />
            </label>
          </div>

          {/* File Metadata & Title */}
          {file && (
            <div
              className="rounded-lg border p-4 space-y-3"
              style={{ background: "var(--bg-surface)", borderColor: "var(--border-subtle)" }}
            >
              <div className="flex items-center justify-between gap-3">
                <div className="min-w-0">
                  <div className="text-xs font-semibold truncate">{file.name}</div>
                  <div className="font-mono-tech text-[11px] mt-0.5" style={{ color: "var(--text-secondary)" }}>
                    {formatBytes(file.size)}
                    {meta ? ` · ${formatStamp(meta.duration)} · ${meta.width}×${meta.height}` : ""}
                  </div>
                </div>
                {meta && meta.duration > maxSeconds + .06 && (
                  <span className="text-[11px] font-semibold inline-flex items-center gap-1" style={{ color: "var(--accent-danger)" }}>
                    <AlertTriangle className="w-3.5 h-3.5" /> Exceeds {maxSeconds}s limit
                  </span>
                )}
              </div>

              <label className="block space-y-1 text-xs">
                <span className="font-medium" style={{ color: "var(--text-secondary)" }}>Project title</span>
                <input
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  maxLength={120}
                  disabled={busy}
                  className="w-full px-3 py-1.5 rounded-md border text-xs"
                  style={{ background: "var(--bg-canvas)", borderColor: "var(--border-subtle)" }}
                />
              </label>
            </div>
          )}

          {/* Processing Mode */}
          <div
            className="rounded-lg border p-4 space-y-4"
            style={{ background: "var(--bg-surface)", borderColor: "var(--border-subtle)" }}
          >
            <div className="text-xs font-semibold">Processing Mode</div>
            <div className="grid grid-cols-3 gap-2">
              {[
                { id: "offline", title: "Local Offline", sub: "Zero network calls", icon: Cpu, disabled: false },
                { id: "hybrid", title: "Hybrid", sub: "Select Azure stages", icon: Cloud, disabled: !speechReady && !visionReady },
                { id: "azure", title: "Azure Foundry", sub: "Cloud STT + Vision", icon: Cloud, disabled: !foundryReady },
              ].map((m) => {
                const active = mode === m.id;
                return (
                  <button
                    key={m.id}
                    type="button"
                    disabled={busy || m.disabled}
                    onClick={() => setMode(m.id as typeof mode)}
                    className="p-2.5 rounded-md border text-left cursor-pointer disabled:opacity-45 disabled:cursor-not-allowed"
                    style={{
                      background: active ? "var(--bg-elevated)" : "var(--bg-canvas)",
                      borderColor: active ? "var(--accent-primary)" : "var(--border-subtle)",
                    }}
                  >
                    <m.icon className="w-3.5 h-3.5 mb-1" style={{ color: active ? "var(--accent-primary)" : "var(--text-secondary)" }} />
                    <div className="text-xs font-semibold">{m.title}</div>
                    <div className="text-[11px]" style={{ color: "var(--text-muted)" }}>{m.sub}</div>
                  </button>
                );
              })}
            </div>

            {mode === "hybrid" && (
              <div className="grid sm:grid-cols-3 gap-3 pt-2 border-t" style={{ borderColor: "var(--border-subtle)" }}>
                <label className="text-xs space-y-1">
                  <span style={{ color: "var(--text-secondary)" }}>Speech-to-Text</span>
                  <select
                    value={stt}
                    onChange={(e) => setStt(e.target.value as "local" | "azure")}
                    className="w-full px-2 py-1.5 rounded border text-xs"
                    style={{ background: "var(--bg-canvas)", borderColor: "var(--border-subtle)" }}
                  >
                    <option value="local">Local ASR</option>
                    <option value="azure" disabled={!speechReady}>Azure Speech F0</option>
                  </select>
                </label>
                <label className="text-xs space-y-1">
                  <span style={{ color: "var(--text-secondary)" }}>Narration Voice</span>
                  <select
                    value={tts}
                    onChange={(e) => setTts(e.target.value as "local" | "azure")}
                    className="w-full px-2 py-1.5 rounded border text-xs"
                    style={{ background: "var(--bg-canvas)", borderColor: "var(--border-subtle)" }}
                  >
                    <option value="local">Local Voice</option>
                    <option value="azure" disabled={!speechReady}>Azure Neural TTS</option>
                  </select>
                </label>
                <label className="text-xs space-y-1">
                  <span style={{ color: "var(--text-secondary)" }}>OCR Engine</span>
                  <select
                    value={ocr}
                    onChange={(e) => setOcr(e.target.value as "local" | "azure")}
                    className="w-full px-2 py-1.5 rounded border text-xs"
                    style={{ background: "var(--bg-canvas)", borderColor: "var(--border-subtle)" }}
                  >
                    <option value="local">Local Tesseract</option>
                    <option value="azure" disabled={!visionReady}>Azure Vision Read</option>
                  </select>
                </label>
              </div>
            )}

            <div className="flex items-center gap-2.5 pt-1">
              <button
                type="button"
                onClick={() => void startUpload()}
                disabled={!file || busy}
                className="px-4 py-2 rounded-md text-xs font-semibold inline-flex items-center gap-2 cursor-pointer disabled:opacity-50"
                style={{ background: "var(--accent-primary)", color: "var(--accent-primary-ink)" }}
              >
                {busy ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Upload className="w-3.5 h-3.5" />}
                {busy ? "Processing…" : "Start Analysis"}
              </button>
              {busy && (
                <button
                  type="button"
                  onClick={() => void cancelCurrent()}
                  className="px-3 py-2 rounded-md border text-xs font-semibold cursor-pointer"
                  style={{ borderColor: "var(--accent-danger)", color: "var(--accent-danger)" }}
                >
                  Cancel
                </button>
              )}
              {error && !busy && file && (
                <button
                  type="button"
                  onClick={() => void startUpload()}
                  className="px-3 py-2 rounded-md border text-xs font-semibold inline-flex items-center gap-1 cursor-pointer"
                  style={{ borderColor: "var(--border-strong)" }}
                >
                  <RotateCcw className="w-3.5 h-3.5" /> Retry
                </button>
              )}
            </div>
          </div>
        </div>

        {/* Real Pipeline Progress */}
        <div
          className="lg:col-span-5 rounded-lg border p-4 space-y-4"
          style={{ background: "var(--bg-surface)", borderColor: "var(--border-subtle)" }}
        >
          <div className="flex items-center justify-between">
            <h2 className="text-xs font-semibold uppercase tracking-wide" style={{ color: "var(--text-secondary)" }}>
              Pipeline Status
            </h2>
            {busy && <span className="font-mono-tech text-xs" style={{ color: "var(--accent-primary)" }}>{uploadPct}% uploaded</span>}
          </div>

          {busy && (
            <div className="w-full h-1.5 rounded-full overflow-hidden" style={{ background: "var(--bg-inset)" }}>
              <div
                className="h-full transition-all"
                style={{
                  width: `${job ? Math.max(uploadPct, Math.round((job.step / job.total_steps) * 100)) : uploadPct}%`,
                  background: "var(--accent-primary)",
                }}
              />
            </div>
          )}

          <ol className="space-y-2 text-xs">
            {PIPELINE_STAGES.map((stage, idx) => {
              const currentStep = job?.step ?? 0;
              const isDone = job?.status === "completed" || currentStep > idx + 1;
              const isActive = busy && job?.stage === stage.key;
              return (
                <li
                  key={stage.key}
                  className="flex items-center justify-between px-3 py-2 rounded-md border"
                  style={{
                    background: isActive ? "var(--bg-elevated)" : "var(--bg-canvas)",
                    borderColor: isActive ? "var(--accent-primary)" : "var(--border-subtle)",
                    color: isDone || isActive ? "var(--text-primary)" : "var(--text-muted)",
                  }}
                >
                  <span className="flex items-center gap-2">
                    {isDone ? (
                      <CheckCircle2 className="w-3.5 h-3.5" style={{ color: "var(--accent-primary)" }} />
                    ) : isActive ? (
                      <Loader2 className="w-3.5 h-3.5 animate-spin" style={{ color: "var(--accent-primary)" }} />
                    ) : (
                      <span className="w-3.5 h-3.5 rounded-full border inline-block" style={{ borderColor: "var(--border-strong)" }} />
                    )}
                    {stage.label}
                  </span>
                </li>
              );
            })}
          </ol>

          {job?.message && (
            <div aria-live="polite" className="text-xs px-3 py-2 rounded border" style={{ background: "var(--bg-elevated)", borderColor: "var(--border-subtle)", color: "var(--text-secondary)" }}>
              {job.message}
            </div>
          )}

          {error && (
            <div
              role="alert"
              className="text-xs px-3 py-2.5 rounded border flex items-start gap-2"
              style={{ background: "rgba(229,115,115,0.12)", borderColor: "var(--accent-danger)", color: "var(--accent-danger)" }}
            >
              <XCircle className="w-4 h-4 shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
