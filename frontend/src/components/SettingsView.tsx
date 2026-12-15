import React, { useEffect, useState } from "react";
import { CheckCircle2, Keyboard, Moon, Settings2, Sun, XCircle } from "lucide-react";
import { api } from "../api";
import type { HealthInfo, ThemeMode } from "../types";

interface SettingsViewProps {
  theme: ThemeMode;
  highContrast: boolean;
  reducedMotion: boolean;
  onThemeChange: (t: ThemeMode) => void;
  onHighContrastChange: (v: boolean) => void;
  onReducedMotionChange: (v: boolean) => void;
}

const SHORTCUTS = [
  ["Space / K", "Play or pause video"],
  ["J / L", "Seek backward / forward 5 seconds"],
  ["[ / ]", "Jump to previous / next cue"],
  ["A / R", "Approve or reject selected cue"],
  ["C", "Toggle captions track"],
  ["Ctrl + S", "Save cue review"],
  ["Ctrl + Z / Ctrl + Shift + Z", "Undo / redo cue edits"],
  ["ArrowLeft / ArrowRight (Timeline)", "Nudge focused cue timestamp ±0.25s (Shift ±1s)"],
];

export const SettingsView: React.FC<SettingsViewProps> = ({
  theme,
  highContrast,
  reducedMotion,
  onThemeChange,
  onHighContrastChange,
  onReducedMotionChange,
}) => {
  const [health, setHealth] = useState<HealthInfo | null>(null);

  const [problem, setProblem] = useState(false);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    setProblem(false);
    api.health().then(setHealth).catch(() => setProblem(true));
  }, [attempt]);

  return (
    <div className="p-3 md:p-6 max-w-4xl mx-auto space-y-6">
      <div>
        <h1 className="text-xl font-bold tracking-tight flex items-center gap-2">
          <Settings2 className="w-5 h-5" style={{ color: "var(--accent-primary)" }} />
          Settings &amp; Accessibility
        </h1>
        <p className="text-xs mt-0.5" style={{ color: "var(--text-secondary)" }}>
          Appearance, accessibility preferences, runtime diagnostics, and keyboard shortcuts.
        </p>
      </div>

      {/* Appearance & Accessibility */}
      <section className="rounded-lg border p-4 space-y-4" style={{ background: "var(--bg-surface)", borderColor: "var(--border-subtle)" }}>
        <h2 className="text-sm font-bold">Display &amp; Accessibility</h2>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="text-xs font-semibold">Studio Theme</div>
            <div className="text-[11px]" style={{ color: "var(--text-secondary)" }}>Dark-first studio palette or crisp light mode.</div>
          </div>
          <div className="inline-flex gap-2">
            <button
              type="button"
              aria-pressed={theme === "dark"}
              onClick={() => onThemeChange("dark")}
              className="px-3 py-1.5 rounded border text-xs font-semibold inline-flex items-center gap-1.5 cursor-pointer"
              style={{
                background: theme === "dark" ? "var(--accent-primary)" : "var(--bg-canvas)",
                color: theme === "dark" ? "var(--accent-primary-ink)" : "var(--text-primary)",
                borderColor: "var(--border-strong)",
              }}
            >
              <Moon className="w-3.5 h-3.5" /> Dark
            </button>
            <button
              type="button"
              aria-pressed={theme === "light"}
              onClick={() => onThemeChange("light")}
              className="px-3 py-1.5 rounded border text-xs font-semibold inline-flex items-center gap-1.5 cursor-pointer"
              style={{
                background: theme === "light" ? "var(--accent-primary)" : "var(--bg-canvas)",
                color: theme === "light" ? "var(--accent-primary-ink)" : "var(--text-primary)",
                borderColor: "var(--border-strong)",
              }}
            >
              <Sun className="w-3.5 h-3.5" /> Light
            </button>
          </div>
        </div>

        <label className="flex items-center justify-between gap-3 pt-3 border-t cursor-pointer" style={{ borderColor: "var(--border-subtle)" }}>
          <div>
            <div className="text-xs font-semibold">High-Contrast Borders &amp; Labels</div>
            <div className="text-[11px]" style={{ color: "var(--text-secondary)" }}>Increases divider and secondary text contrast.</div>
          </div>
          <input
            type="checkbox"
            checked={highContrast}
            onChange={(e) => onHighContrastChange(e.target.checked)}
            className="w-4 h-4 accent-[var(--accent-primary)]"
          />
        </label>

        <label className="flex items-center justify-between gap-3 pt-3 border-t cursor-pointer" style={{ borderColor: "var(--border-subtle)" }}>
          <div>
            <div className="text-xs font-semibold">Reduce Motion</div>
            <div className="text-[11px]" style={{ color: "var(--text-secondary)" }}>Disables transitions and animated indicators.</div>
          </div>
          <input
            type="checkbox"
            checked={reducedMotion}
            onChange={(e) => onReducedMotionChange(e.target.checked)}
            className="w-4 h-4 accent-[var(--accent-primary)]"
          />
        </label>
      </section>

      {/* Runtime Health */}
      <section className="rounded-lg border p-4 space-y-3" style={{ background: "var(--bg-surface)", borderColor: "var(--border-subtle)" }}>
        <h2 className="text-sm font-bold">Local Media Runtime Health</h2>
        {health ? (
          <div className="grid sm:grid-cols-3 gap-2.5 text-xs">
            {[
              ["FFmpeg", health.ffmpeg],
              ["FFprobe", health.ffprobe],
              ["Tesseract OCR", health.tesseract],
              ["eSpeak-ng TTS", health.espeak_ng],
              ["Whisper Model", health.whisper_model_configured],
              ["Data Dir Writable", health.data_dir_writable],
            ].map(([label, ok]) => (
              <div key={String(label)} className="p-2.5 rounded border flex items-center justify-between" style={{ background: "var(--bg-canvas)", borderColor: "var(--border-subtle)" }}>
                <span>{label}<span className="sr-only">{ok ? " available" : " unavailable"}</span></span>
                {ok ? (
                  <CheckCircle2 className="w-4 h-4" style={{ color: "var(--accent-primary)" }} />
                ) : (
                  <XCircle className="w-4 h-4" style={{ color: "var(--text-muted)" }} />
                )}
              </div>
            ))}
          </div>
        ) : problem ? (
          <div role="alert" className="text-xs">Could not reach the local server.{" "}
            <button className="underline cursor-pointer" onClick={() => setAttempt(v => v+1)}>Retry</button>
          </div>
        ) : (
          <div className="text-xs" style={{ color: "var(--text-muted)" }}>Checking runtime health…</div>
        )}
      </section>

      {/* Keyboard Shortcuts */}
      <section className="rounded-lg border p-4 space-y-3" style={{ background: "var(--bg-surface)", borderColor: "var(--border-subtle)" }}>
        <h2 className="text-sm font-bold flex items-center gap-2">
          <Keyboard className="w-4 h-4" style={{ color: "var(--accent-primary)" }} />
          Studio Keyboard Shortcuts
        </h2>
        <div className="grid sm:grid-cols-2 gap-2 text-xs">
          {SHORTCUTS.map(([keys, desc]) => (
            <div key={keys} className="min-w-0 flex flex-wrap items-center justify-between gap-2 p-2 rounded border" style={{ background: "var(--bg-canvas)", borderColor: "var(--border-subtle)" }}>
              <span style={{ color: "var(--text-secondary)" }}>{desc}</span>
              <kbd className="font-mono-tech text-[11px] px-2 py-0.5 rounded border max-w-full whitespace-normal" style={{ background: "var(--bg-elevated)", borderColor: "var(--border-strong)" }}>
                {keys}
              </kbd>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
};
