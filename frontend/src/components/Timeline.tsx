import React, { useEffect, useRef, useState } from "react";
import { ZoomIn, ZoomOut } from "lucide-react";
import { formatStamp } from "../api";
import type { BusySpan, Cue, ExportVersion, Phrase, WaveformResponse } from "../types";

interface TimelineProps {
  duration: number;
  currentTime: number;
  waveform: WaveformResponse | null;
  phrases: Phrase[];
  busy: BusySpan[];
  cues: Cue[];
  latestExport?: ExportVersion;
  selectedCueId: number | null;
  onSeek: (time: number) => void;
  onSelectCue: (id: number) => void;
  onMoveCue: (id: number, at: number) => void;
}

export const Timeline: React.FC<TimelineProps> = ({
  duration,
  currentTime,
  waveform,
  phrases,
  busy,
  cues,
  latestExport,
  selectedCueId,
  onSeek,
  onSelectCue,
  onMoveCue,
}) => {
  const [zoom, setZoom] = useState(1);
  const [draggingId, setDraggingId] = useState<number | null>(null);
  const trackRef = useRef<HTMLDivElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  const safeDuration = Math.max(duration || 1, 0.5);
  const speechSpans = phrases.length ? phrases : busy;
  const placedMap = new Map<number, Cue>(
    (latestExport?.cues || []).map((c) => [c.id, c])
  );

  // Draw real audio waveform + speech spans onto Canvas
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const width = Math.max(640, Math.round(920 * zoom));
    const height = 54;
    const dpr = window.devicePixelRatio || 1;
    canvas.width = width * dpr;
    canvas.height = height * dpr;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.scale(dpr, dpr);
    ctx.clearRect(0, 0, width, height);

    // Speech interval bands (audio accent)
    ctx.fillStyle = "rgba(134, 153, 207, 0.22)";
    for (const s of speechSpans) {
      const x1 = (s.start / safeDuration) * width;
      const x2 = (s.end / safeDuration) * width;
      ctx.fillRect(x1, 0, Math.max(2, x2 - x1), height);
    }

    // Center line
    ctx.strokeStyle = "rgba(153, 165, 184, 0.25)";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(0, height / 2);
    ctx.lineTo(width, height / 2);
    ctx.stroke();

    // Real RMS peaks from speech.wav
    const peaks = waveform?.peaks || [];
    if (peaks.length) {
      const step = width / peaks.length;
      ctx.fillStyle = "#8699CF";
      for (let i = 0; i < peaks.length; i++) {
        const amp = Math.max(0.04, Math.min(1, peaks[i]));
        const barH = amp * (height - 8);
        const x = i * step;
        ctx.fillRect(x, (height - barH) / 2, Math.max(1.2, step - 0.6), barH);
      }
    }
  }, [waveform, speechSpans, safeDuration, zoom]);

  const timeFromClientX = (clientX: number) => {
    const el = trackRef.current;
    if (!el) return 0;
    const rect = el.getBoundingClientRect();
    const ratio = Math.max(0, Math.min(1, (clientX - rect.left) / rect.width));
    return Math.round(ratio * safeDuration * 4) / 4; // 0.25s grid snap
  };

  useEffect(() => {
    if (draggingId == null) return;
    const handleMove = (e: PointerEvent) => {
      const nextAt = timeFromClientX(e.clientX);
      onMoveCue(draggingId, Math.max(0, Math.min(safeDuration - 0.1, nextAt)));
    };
    const handleUp = () => setDraggingId(null);
    window.addEventListener("pointermove", handleMove);
    window.addEventListener("pointerup", handleUp);
    return () => {
      window.removeEventListener("pointermove", handleMove);
      window.removeEventListener("pointerup", handleUp);
    };
  }, [draggingId, safeDuration]);

  const tickCount = Math.min(24, Math.max(6, Math.round((safeDuration / 2) * zoom)));
  const ticks = Array.from({ length: tickCount + 1 }, (_, i) => (i * safeDuration) / tickCount);
  const playheadPct = Math.max(0, Math.min(100, (currentTime / safeDuration) * 100));

  return (
    <section
      aria-label="Synchronized multi-track timeline"
      className="border-t flex flex-col shrink-0"
      style={{ background: "var(--bg-surface)", borderColor: "var(--border-subtle)" }}
    >
      {/* Timeline toolbar */}
      <div
        className="px-4 py-1.5 border-b flex flex-wrap items-center justify-between gap-3 text-[11px]"
        style={{ background: "var(--bg-elevated)", borderColor: "var(--border-subtle)" }}
      >
        <div className="flex items-center gap-4">
          <span className="font-semibold uppercase tracking-wider" style={{ color: "var(--text-secondary)" }}>
            Timeline
          </span>
          <div className="hidden sm:flex items-center gap-3" style={{ color: "var(--text-secondary)" }}>
            <span className="inline-flex items-center gap-1.5">
              <span className="w-2.5 h-2.5 rounded-sm inline-block" style={{ background: "var(--accent-audio)" }} />
              Speech / Busy
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="w-2.5 h-2.5 rounded-sm inline-block" style={{ background: "var(--accent-primary)" }} />
              Approved Cue
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="w-2.5 h-2.5 rounded-sm inline-block" style={{ background: "var(--accent-warn)" }} />
              Pending Cue
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="w-2.5 h-2.5 rounded-sm inline-block" style={{ background: "var(--accent-danger)" }} />
              Rejected
            </span>
          </div>
        </div>

        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => setZoom((z) => Math.max(1, Number((z - 0.5).toFixed(1))))}
            disabled={zoom <= 1}
            aria-label="Zoom out timeline"
            className="p-1 rounded border cursor-pointer disabled:opacity-40"
            style={{ borderColor: "var(--border-subtle)", background: "var(--bg-surface)" }}
          >
            <ZoomOut className="w-3.5 h-3.5" />
          </button>
          <span className="font-mono-tech w-10 text-center">{zoom.toFixed(1)}x</span>
          <button
            type="button"
            onClick={() => setZoom((z) => Math.min(6, Number((z + 0.5).toFixed(1))))}
            disabled={zoom >= 6}
            aria-label="Zoom in timeline"
            className="p-1 rounded border cursor-pointer disabled:opacity-40"
            style={{ borderColor: "var(--border-subtle)", background: "var(--bg-surface)" }}
          >
            <ZoomIn className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {/* Scrollable multi-track area */}
      <div className="overflow-x-auto px-4 py-2">
        <div
          ref={trackRef}
          className="relative select-none"
          style={{ width: `${Math.max(100, zoom * 100)}%`, minWidth: "680px" }}
        >
          {/* Ruler (click to seek) */}
          <div
            role="slider"
            tabIndex={0}
            aria-label="Timeline playhead position"
            aria-valuemin={0}
            aria-valuemax={Math.round(safeDuration * 10) / 10}
            aria-valuenow={Math.round(currentTime * 10) / 10}
            aria-valuetext={formatStamp(currentTime)}
            onClick={(e) => onSeek(timeFromClientX(e.clientX))}
            onKeyDown={(e) => {
              if (e.key === "ArrowRight") {
                e.preventDefault();
                onSeek(Math.min(safeDuration, currentTime + (e.shiftKey ? 2 : 0.5)));
              } else if (e.key === "ArrowLeft") {
                e.preventDefault();
                onSeek(Math.max(0, currentTime - (e.shiftKey ? 2 : 0.5)));
              }
            }}
            className="h-6 relative border-b cursor-pointer flex items-end"
            style={{ borderColor: "var(--border-subtle)" }}
          >
            {ticks.map((t, idx) => (
              <span
                key={idx}
                className="absolute bottom-1 font-mono-tech text-[10px] -translate-x-1/2 pointer-events-none"
                style={{
                  left: `${(t / safeDuration) * 100}%`,
                  color: "var(--text-muted)",
                  display: idx === 0 || idx === ticks.length - 1 ? "none" : "block",
                }}
              >
                {formatStamp(t)}
              </span>
            ))}
          </div>

          {/* Track 1: Video Strip Thumbnails */}
          <div
            onClick={(e) => onSeek(timeFromClientX(e.clientX))}
            className="h-9 mt-1 rounded border overflow-hidden flex cursor-pointer"
            style={{ background: "var(--bg-inset)", borderColor: "var(--border-subtle)" }}
          >
            {waveform?.strips?.length ? (
              waveform.strips.map((src, i) => (
                <img
                  key={i}
                  src={src}
                  alt=""
                  draggable={false}
                  className="h-full flex-1 object-cover border-r last:border-r-0 opacity-85"
                  style={{ borderColor: "var(--border-subtle)" }}
                />
              ))
            ) : (
              <div className="w-full h-full flex items-center px-3 text-[11px]" style={{ color: "var(--text-muted)" }}>
                Video frames track
              </div>
            )}
          </div>

          {/* Track 2: Real Waveform + Protected Speech */}
          <div
            onClick={(e) => onSeek(timeFromClientX(e.clientX))}
            className="h-[54px] mt-1 rounded border relative overflow-hidden cursor-pointer"
            style={{ background: "var(--bg-inset)", borderColor: "var(--border-subtle)" }}
          >
            <canvas ref={canvasRef} className="w-full h-full block" />
          </div>

          {/* Track 3: Cue Markers & Placed Narration Spans */}
          <div
            className="h-10 mt-1 rounded border relative"
            style={{ background: "var(--bg-inset)", borderColor: "var(--border-subtle)" }}
          >
            {cues.map((cue) => {
              const placed = placedMap.get(cue.id);
              const leftPct = Math.max(0, Math.min(99, (cue.at / safeDuration) * 100));
              const isSelected = cue.id === selectedCueId;
              const status = cue.review_status || "pending";
              const color =
                status === "approved"
                  ? "var(--accent-primary)"
                  : status === "rejected"
                  ? "var(--accent-danger)"
                  : "var(--accent-warn)";

              const spanLeft =
                placed?.start != null ? Math.max(0, Math.min(100, (placed.start / safeDuration) * 100)) : null;
              const spanWidth =
                placed?.start != null && placed?.end != null
                  ? Math.max(1.2, ((placed.end - placed.start) / safeDuration) * 100)
                  : null;

              return (
                <React.Fragment key={cue.id}>
                  {spanLeft != null && spanWidth != null && (
                    <div
                      title={`Narrated ${formatStamp(placed?.start)} – ${formatStamp(placed?.end)}`}
                      className="absolute top-1.5 bottom-1.5 rounded-sm opacity-35 pointer-events-none"
                      style={{ left: `${spanLeft}%`, width: `${spanWidth}%`, background: color }}
                    />
                  )}
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      onSelectCue(cue.id);
                      onSeek(cue.at);
                    }}
                    onPointerDown={(e) => {
                      e.stopPropagation();
                      onSelectCue(cue.id);
                      setDraggingId(cue.id);
                    }}
                    onKeyDown={(e) => {
                      if (e.key === "ArrowRight") {
                        e.preventDefault();
                        onMoveCue(cue.id, Math.min(safeDuration - 0.1, cue.at + (e.shiftKey ? 1.0 : 0.25)));
                      } else if (e.key === "ArrowLeft") {
                        e.preventDefault();
                        onMoveCue(cue.id, Math.max(0, cue.at - (e.shiftKey ? 1.0 : 0.25)));
                      }
                    }}
                    aria-label={`Cue ${cue.id} at ${formatStamp(cue.at)}, status ${status}. Use Left/Right arrows to adjust timestamp.`}
                    className="absolute top-1/2 -translate-y-1/2 -translate-x-1/2 h-6 min-w-6 px-1.5 rounded font-mono-tech text-[10px] font-bold flex items-center justify-center cursor-grab active:cursor-grabbing transition-transform"
                    style={{
                      left: `${leftPct}%`,
                      background: color,
                      color: status === "rejected" ? "#FFFFFF" : "#082016",
                      boxShadow: isSelected ? "0 0 0 2px var(--bg-canvas), 0 0 0 4px var(--focus-ring)" : "none",
                      zIndex: isSelected ? 20 : 10,
                    }}
                  >
                    #{cue.id}
                  </button>
                </React.Fragment>
              );
            })}
          </div>

          {/* Playhead vertical cursor */}
          <div
            className="absolute top-0 bottom-0 w-0.5 pointer-events-none z-30"
            style={{ left: `${playheadPct}%`, background: "var(--accent-primary)" }}
          >
            <div
              className="w-2.5 h-2.5 -ml-[4px] rounded-b-sm"
              style={{ background: "var(--accent-primary)" }}
            />
          </div>
        </div>
      </div>
    </section>
  );
};
