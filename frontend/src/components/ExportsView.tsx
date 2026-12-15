import { DescriptionPlayer } from "./DescriptionPlayer";
import React, { useState } from "react";
import {
  CheckCircle2,
  Download,
  FileAudio,
  FileCode2,
  FileSpreadsheet,
  FileText,
  Film,
  Loader2,
  Subtitles,
} from "lucide-react";
import { formatStamp } from "../api";
import type { ProjectData } from "../types";

interface ExportsViewProps {
  project: ProjectData | null;
  rendering: boolean;
  fitPauses: boolean;
  onFitPauses: (value: boolean) => void;
  renderStatusMsg: string | null;
  onRender: () => Promise<void>;
  onExtend: () => Promise<void>;
  onGoStudio: () => void;
}

const EXPORT_ITEMS = [
  { file: "described.mp4", label: "Accessible MP4", desc: "H.264 video with mixed audio descriptions", icon: Film },
  { file: "description-track.wav", label: "Description Track (WAV)", desc: "Isolated timeline-aligned narration audio", icon: FileAudio },
  { file: "captions.vtt", label: "WebVTT Captions", desc: "HTML5 & accessible player caption track", icon: Subtitles },
  { file: "captions.srt", label: "SRT Subtitles", desc: "Standard SubRip track for video editors", icon: Subtitles },
  { file: "transcript.txt", label: "Written Transcript", desc: "Merged instructor + audio description log", icon: FileText },
  { file: "events.csv", label: "Events CSV", desc: "Spreadsheet export with formula-injection guard", icon: FileSpreadsheet },
  { file: "review.json", label: "Review JSON", desc: "Full provenance, scheduler & cue metadata", icon: FileCode2 },
  { file: "report.html", label: "Accessibility Report", desc: "Standalone printable review summary", icon: FileText },
];

export const ExportsView: React.FC<ExportsViewProps> = ({
  project,
  rendering,
  renderStatusMsg,
  fitPauses,
  onFitPauses,
  onRender,
  onExtend,
  onGoStudio,
}) => {
  const [view, setView] = useState<"Original" | "Described" | "Extended">("Described");

  if (!project) {
    return (
      <div className="p-10 max-w-xl mx-auto text-center space-y-3">
        <h1 className="text-xl font-bold">Export Centre</h1>
        <p className="text-xs" style={{ color: "var(--text-secondary)" }}>
          Open a project in Studio to synthesize narration and generate exports.
        </p>
      </div>
    );
  }

  const latest = project.latest_export;
  const approvedCount = project.cues.filter((c) => c.review_status === "approved" && c.text.trim()).length;
  const narratedCount = latest ? latest.cues.filter((c) => c.start != null).length : 0;
  const missed = (latest?.cues.length ?? 0) - narratedCount;
  const canExtend = missed > 0 && latest?.cues.every(c => c.start != null || c.pause_audio);
  const views = ["Original", "Described", "Extended"] as const;

  return (
    <div className="p-3 md:p-6 max-w-6xl mx-auto space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold tracking-tight">Export Centre · {project.title}</h1>
          <p className="text-xs mt-0.5" style={{ color: "var(--text-secondary)" }}>
            Compare narration and download the version that works for your audience.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={onGoStudio}
            className="px-3.5 py-2 rounded-md border text-xs font-semibold cursor-pointer"
            style={{ borderColor: "var(--border-strong)", background: "var(--bg-surface)" }}
          >
            Back to Studio
          </button>
          <button
            type="button"
            onClick={() => void onRender()}
            disabled={rendering || approvedCount === 0}
            className="px-4 py-2 rounded-md text-xs font-semibold inline-flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
            style={{ background: "var(--accent-primary)", color: "var(--accent-primary-ink)" }}
          >
            {rendering ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Download className="w-3.5 h-3.5" />}
            {rendering ? "Rendering…" : latest ? "Re-generate Export" : "Generate Export"}
          </button>
        </div>
      </div>

      <label className="flex items-center gap-2 text-xs cursor-pointer">
        <input type="checkbox" checked={fitPauses} disabled={rendering} onChange={e => onFitPauses(e.target.checked)} />
        Fit short pauses on the next export · speed up missed lines by at most 20%, capped at 1.5×
      </label>

      {renderStatusMsg && !rendering && (
        <div className="px-4 py-2.5 rounded-md border text-xs font-mono-tech" style={{ background: "var(--bg-surface)", borderColor: "var(--accent-primary)", color: "var(--accent-primary)" }}>
          {renderStatusMsg}
        </div>
      )}

      {!latest ? (
        <div className="rounded-lg border p-8 text-center space-y-2" style={{ background: "var(--bg-surface)", borderColor: "var(--border-subtle)" }}>
          <div className="text-sm font-semibold">No export generated for the current review state yet</div>
          <p className="text-xs" style={{ color: "var(--text-secondary)" }}>
            {approvedCount > 0
              ? `${approvedCount} cue(s) approved. Click "Generate Export" to synthesize speech and build all 8 files.`
              : "Approve at least one cue in Studio before generating a described video."}
          </p>
        </div>
      ) : (
        <>
          {/* Summary + A/B Video Player */}
          <div className="grid lg:grid-cols-12 gap-5">
            <div className="lg:col-span-7 rounded-lg border overflow-hidden" style={{ background: "var(--bg-surface)", borderColor: "var(--border-subtle)" }}>
              <div className="px-4 py-2.5 border-b flex flex-wrap gap-2 items-center justify-between text-xs" style={{ background: "var(--bg-elevated)", borderColor: "var(--border-subtle)" }}>
                <span className="font-semibold">Comparison Player</span>
                <div className="inline-flex rounded border p-0.5" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-canvas)" }}>
                  {views.filter(v => v !== "Extended" || latest.extended_ready).map(v => (
                    <button key={v} type="button" aria-pressed={view === v} onClick={() => setView(v)}
                      className="px-2.5 py-1.5 rounded text-[11px] font-semibold cursor-pointer"
                      style={{
                        background: view === v ? "var(--accent-primary)" : "transparent",
                        color: view === v ? "var(--accent-primary-ink)" : "var(--text-secondary)",
                      }}>
                      {v}
                    </button>
                  ))}
                </div>
              </div>
              <DescriptionPlayer job={project.job} latest={latest} view={view} key={latest.version + view} />
            </div>

            <div className="lg:col-span-5 min-w-0 rounded-lg border p-4 space-y-3" style={{ background: "var(--bg-surface)", borderColor: "var(--border-subtle)" }}>
              <div className="flex items-center gap-2 text-xs font-semibold" style={{ color: "var(--accent-primary)" }}>
                <CheckCircle2 className="w-4 h-4" /> Export version <span className="font-mono-tech">{latest.version.slice(0, 8)}</span>
              </div>
              <div className="grid grid-cols-2 gap-2.5 text-xs">
                <div className="p-2.5 rounded border" style={{ background: "var(--bg-canvas)", borderColor: "var(--border-subtle)" }}>
                  <div style={{ color: "var(--text-muted)" }}>Standard MP4</div>
                  <div className="font-mono-tech text-base font-bold mt-0.5">{narratedCount} / {latest.cues.length}</div>
                </div>
                <div className="p-2.5 rounded border" style={{ background: "var(--bg-canvas)", borderColor: "var(--border-subtle)" }}>
                  <div style={{ color: "var(--text-muted)" }}>Standard overlap</div>
                  <div className="font-mono-tech text-base font-bold mt-0.5" style={{ color: "var(--accent-primary)" }}>
                    {project.scheduler ? project.scheduler.detected_speech_overlap_seconds + "s" : "Unavailable"}
                  </div>
                </div>
              </div>

              {missed > 0 && (
                <p className="text-xs leading-relaxed" style={{color: "var(--text-secondary)"}}>
                  {missed} approved {missed === 1 ? "line" : "lines"} could not fit in the standard MP4.
                  {!canExtend && " Generate a fresh export to save audio for these lines."}
                </p>
              )}
              {project.scheduler?.fit_pauses && project.scheduler.original_narrated != null && narratedCount > project.scheduler.original_narrated && (
                <p className="text-xs">Extra lines fitted into short pauses · {narratedCount - project.scheduler.original_narrated}</p>
              )}
              <div tabIndex={0} role="region" aria-label="Narration timing" className="space-y-1.5 max-h-56 overflow-y-auto text-xs pt-1">
                {latest.cues.map((c) => (
                  <div
                    key={c.id}
                    className="p-2 rounded border flex items-center justify-between gap-2"
                    style={{ background: "var(--bg-canvas)", borderColor: "var(--border-subtle)" }}
                  >
                    <div className="min-w-0">
                      <div className="font-semibold break-words">#{c.id} · {c.text}</div>
                      <div className="font-mono-tech text-[11px]" style={{ color: "var(--text-muted)" }}>
                        Event {formatStamp(c.at)}
                        {c.tempo_multiplier && " · speed ×" + c.tempo_multiplier.toFixed(2)}
                        {c.start == null && c.available_seconds != null && c.length != null && (
                          <> · needs {c.length.toFixed(2)}s · gap {c.available_seconds.toFixed(2)}s</>
                        )}
                      </div>
                    </div>
                    <span
                      className="font-mono-tech text-[11px] shrink-0 px-2 py-0.5 rounded"
                      style={{
                        background: c.start != null ? "rgba(164,232,196,0.16)" : "rgba(248,213,138,0.16)",
                        color: c.start != null ? "var(--accent-primary)" : "var(--accent-warn)",
                      }}
                    >
                      {c.start != null ? `${formatStamp(c.start)}–${formatStamp(c.end)}` : c.pause_audio ? (latest.extended_ready ? "Extended" : "Player only") : "Text only"}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </div>

          {canExtend && (
            <section aria-label="Extended copy" className="flex flex-wrap items-center justify-between gap-3 rounded-lg border px-4 py-3"
              style={{ background: "var(--bg-surface)", borderColor: "var(--accent-primary)" }}>
              <div className="flex-1 min-w-0 basis-64">
                <h2 className="font-bold text-sm">
                  {latest.extended_ready ? `Extended copy · ${latest.cues.length} of ${latest.cues.length} lines included` :
                    `Include ${missed === 1 ? "the missed line" : "all " + missed + " missed lines"} in a longer video`}
                </h2>
                <p className="mt-1 text-xs leading-relaxed" style={{color: "var(--text-secondary)"}}>
                  {latest.extended_ready ? "The lesson pauses for each extra line. Use the extended captions with this MP4." :
                    "Pause the lesson while saved narration plays. This runs locally and keeps the standard files unchanged."}
                </p>
              </div>
              {latest.extended_ready ? (
                <div className="flex flex-wrap gap-2">
                  {[["extended.mp4", "Extended MP4"], ["extended.vtt", "Extended VTT"], ["timing.json", "Timing JSON"]].map(([file, label]) => (
                    <a key={file} download={file} href={`/api/${project.job}/exports/${latest.version}/extended/${file}`}
                       className="inline-flex gap-1.5 items-center rounded-md border px-3 py-2 text-xs font-semibold"
                       style={{color: "var(--accent-primary)", borderColor: "var(--border-strong)"}}>
                      <Download className="w-3.5 h-3.5" /> {label}
                    </a>
                  ))}
                </div>
              ) : (
                <button type="button" disabled={rendering} onClick={() => void onExtend()}
                  className="px-4 py-2 rounded-md text-xs font-bold cursor-pointer"
                  style={{background: "var(--accent-primary)", color: "var(--accent-primary-ink)"}}>
                  Create extended copy
                </button>
              )}
            </section>
          )}

          <h2 className="font-bold text-sm">Standard files · original timing</h2>
          <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3">
            {EXPORT_ITEMS.map((item) => (
              <a
                key={item.file}
                href={`/api/${project.job}/exports/${latest.version}/${item.file}`}
                download={item.file}
                className="rounded-lg border p-4 flex flex-col justify-between gap-3 transition-colors hover:border-[var(--accent-primary)]"
                style={{ background: "var(--bg-surface)", borderColor: "var(--border-subtle)" }}
              >
                <div className="flex items-start justify-between gap-2">
                  <item.icon className="w-4 h-4 shrink-0 mt-0.5" style={{ color: "var(--accent-primary)" }} />
                  <Download className="w-3.5 h-3.5" style={{ color: "var(--text-muted)" }} />
                </div>
                <div>
                  <div className="text-xs font-semibold">{item.label}</div>
                  <div className="text-[11px] mt-0.5" style={{ color: "var(--text-secondary)" }}>{item.desc}</div>
                </div>
              </a>
            ))}
          </div>
        </>
      )}
    </div>
  );
};
