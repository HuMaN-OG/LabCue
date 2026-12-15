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
  renderStatusMsg: string | null;
  onRender: () => Promise<void>;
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
  onRender,
  onGoStudio,
}) => {
  const [compareDescribed, setCompareDescribed] = useState(true);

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

  return (
    <div className="p-6 max-w-6xl mx-auto space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold tracking-tight">Export Centre · {project.title}</h1>
          <p className="text-xs mt-0.5" style={{ color: "var(--text-secondary)" }}>
            Generate and verify accessible video, separate audio description track, captions, and audit artifacts.
          </p>
        </div>
        <div className="flex items-center gap-2">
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

      {renderStatusMsg && (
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
              <div className="px-4 py-2.5 border-b flex items-center justify-between text-xs" style={{ background: "var(--bg-elevated)", borderColor: "var(--border-subtle)" }}>
                <span className="font-semibold">Comparison Player</span>
                <div className="inline-flex rounded border p-0.5" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-canvas)" }}>
                  <button
                    type="button"
                    onClick={() => setCompareDescribed(false)}
                    className="px-2.5 py-0.5 rounded text-[11px] font-semibold cursor-pointer"
                    style={{
                      background: !compareDescribed ? "var(--bg-elevated)" : "transparent",
                      color: !compareDescribed ? "var(--text-primary)" : "var(--text-secondary)",
                    }}
                  >
                    Original
                  </button>
                  <button
                    type="button"
                    onClick={() => setCompareDescribed(true)}
                    className="px-2.5 py-0.5 rounded text-[11px] font-semibold cursor-pointer"
                    style={{
                      background: compareDescribed ? "var(--accent-primary)" : "transparent",
                      color: compareDescribed ? "var(--accent-primary-ink)" : "var(--text-secondary)",
                    }}
                  >
                    Described
                  </button>
                </div>
              </div>
              <video
                key={compareDescribed ? "desc" : "orig"}
                controls
                playsInline
                poster={`/api/${project.job}/media/poster.jpg`}
                className="w-full aspect-video bg-black"
                src={
                  compareDescribed
                    ? `/api/${project.job}/exports/${latest.version}/described.mp4`
                    : `/api/${project.job}/media/source.mp4`
                }
              >
                {compareDescribed && (
                  <track
                    kind="captions"
                    label="English captions"
                    srcLang="en"
                    src={`/api/${project.job}/exports/${latest.version}/captions.vtt`}
                    default
                  />
                )}
              </video>
            </div>

            <div className="lg:col-span-5 rounded-lg border p-4 space-y-3" style={{ background: "var(--bg-surface)", borderColor: "var(--border-subtle)" }}>
              <div className="flex items-center gap-2 text-xs font-semibold" style={{ color: "var(--accent-primary)" }}>
                <CheckCircle2 className="w-4 h-4" /> Export version <span className="font-mono-tech">{latest.version.slice(0, 8)}</span>
              </div>
              <div className="grid grid-cols-2 gap-2.5 text-xs">
                <div className="p-2.5 rounded border" style={{ background: "var(--bg-canvas)", borderColor: "var(--border-subtle)" }}>
                  <div style={{ color: "var(--text-muted)" }}>Narrated Cues</div>
                  <div className="font-mono-tech text-base font-bold mt-0.5">{narratedCount} / {latest.cues.length}</div>
                </div>
                <div className="p-2.5 rounded border" style={{ background: "var(--bg-canvas)", borderColor: "var(--border-subtle)" }}>
                  <div style={{ color: "var(--text-muted)" }}>Speech Overlap</div>
                  <div className="font-mono-tech text-base font-bold mt-0.5" style={{ color: "var(--accent-primary)" }}>
                    {project.scheduler ? project.scheduler.detected_speech_overlap_seconds + "s" : "Unavailable"}
                  </div>
                </div>
              </div>

              <div className="space-y-1.5 max-h-48 overflow-y-auto text-xs pt-1">
                {latest.cues.map((c) => (
                  <div
                    key={c.id}
                    className="p-2 rounded border flex items-center justify-between gap-2"
                    style={{ background: "var(--bg-canvas)", borderColor: "var(--border-subtle)" }}
                  >
                    <div className="min-w-0">
                      <div className="font-semibold truncate">#{c.id} · {c.text}</div>
                      <div className="font-mono-tech text-[11px]" style={{ color: "var(--text-muted)" }}>
                        Event {formatStamp(c.at)}
                      </div>
                    </div>
                    <span
                      className="font-mono-tech text-[11px] shrink-0 px-2 py-0.5 rounded"
                      style={{
                        background: c.start != null ? "rgba(164,232,196,0.16)" : "rgba(248,213,138,0.16)",
                        color: c.start != null ? "var(--accent-primary)" : "var(--accent-warn)",
                      }}
                    >
                      {c.start != null ? `${formatStamp(c.start)}–${formatStamp(c.end)}` : "Text only"}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </div>

          {/* All 8 Artifact Downloads */}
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
