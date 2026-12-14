import React, { useState } from "react";
import {
  ArrowRight,
  CheckCircle2,
  Eye,
  FileAudio,
  Github,
  Layers,
  Lock,
  Moon,
  Play,
  ShieldCheck,
  Sparkles,
  Sun,
  Volume2,
} from "lucide-react";
import { BrandLogo } from "./BrandLogo";
import type { ThemeMode } from "../types";

interface LandingViewProps {
  theme: ThemeMode;
  onToggleTheme: () => void;
  onLaunchStudio: () => void;
  onTryDemo: () => void;
  onOpenAzure: () => void;
  onOpenEval: () => void;
  busyDemo: boolean;
}

const DEMO_MOMENTS = [
  {
    id: 1,
    time: "00:04.0",
    label: "Table filter applied",
    speech: "00:00.2 — \"Let's isolate the entries that need attention.\"",
    ocrDelta: "+ Filter: Needs review · 2 stations shown",
    cue: "The Needs review filter shows two stations.",
    gap: "Fits in 4.2s pause (03.4s – 08.2s)",
    changePct: "18.4% region delta · SSIM 0.892",
  },
  {
    id: 2,
    time: "00:11.0",
    label: "Export dropdown opened",
    speech: "00:08.2 — \"Next, I'll export this view.\"",
    ocrDelta: "+ Choose format · CSV spreadsheet",
    cue: "The export menu offers CSV spreadsheet.",
    gap: "Fits in 5.1s pause (10.9s – 16.1s)",
    changePct: "6.8% region delta · SSIM 0.961",
  },
  {
    id: 3,
    time: "00:19.0",
    label: "Download toast rendered",
    speech: "00:16.1 — \"Here's the result.\"",
    ocrDelta: "+ Downloaded: review-queue.csv",
    cue: "The confirmation reads: Downloaded, review-queue.csv.",
    gap: "Fits in 6.6s pause (17.3s – 24.0s)",
    changePct: "4.1% region delta · SSIM 0.974",
  },
];

export const LandingView: React.FC<LandingViewProps> = ({
  theme,
  onToggleTheme,
  onLaunchStudio,
  onTryDemo,
  onOpenAzure,
  onOpenEval,
  busyDemo,
}) => {
  const [selectedMoment, setSelectedMoment] = useState(0);
  const active = DEMO_MOMENTS[selectedMoment];

  return (
    <div className="min-h-screen flex flex-col" style={{ background: "var(--bg-canvas)", color: "var(--text-primary)" }}>
      <a href="#landing-main" className="sr-only-focusable px-4 py-2 font-semibold" style={{ background: "var(--accent-primary)", color: "var(--accent-primary-ink)" }}>
        Skip to content
      </a>

      <header
        className="sticky top-0 z-30 border-b backdrop-blur-md"
        style={{ background: "color-mix(in srgb, var(--bg-canvas) 88%, transparent)", borderColor: "var(--border-subtle)" }}
      >
        <div className="max-w-7xl mx-auto px-5 h-15 flex items-center justify-between gap-4">
          <BrandLogo />
          <nav aria-label="Landing navigation" className="hidden md:flex items-center gap-6 text-[13px] font-medium" style={{ color: "var(--text-secondary)" }}>
            <a href="#workflow" className="hover:underline underline-offset-4">Workflow</a>
            <button type="button" onClick={onOpenAzure} className="hover:underline underline-offset-4 cursor-pointer">
              Azure AI
            </button>
            <button type="button" onClick={onOpenEval} className="hover:underline underline-offset-4 cursor-pointer">
              Evaluation
            </button>
            <a
              href="https://github.com/HuMaN-OG/LabCue"
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 hover:underline underline-offset-4"
            >
              <Github className="w-3.5 h-3.5" /> GitHub
            </a>
          </nav>

          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={onToggleTheme}
              aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}
              className="p-2 rounded-md border cursor-pointer transition-colors shrink-0"
              style={{ borderColor: "var(--border-subtle)", background: "var(--bg-surface)", color: "var(--text-secondary)" }}
            >
              {theme === "dark" ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
            </button>
            <button
              type="button"
              onClick={onTryDemo}
              disabled={busyDemo}
              className="hidden sm:inline-flex px-3.5 py-2 rounded-md text-[13px] font-semibold border cursor-pointer disabled:opacity-60 whitespace-nowrap"
              style={{ borderColor: "var(--border-strong)", background: "var(--bg-surface)", color: "var(--text-primary)" }}
            >
              {busyDemo ? "Loading Demo…" : "Try Demo"}
            </button>
            <button
              type="button"
              onClick={onLaunchStudio}
              className="px-3.5 sm:px-4 py-2 rounded-md text-[13px] font-semibold inline-flex items-center gap-1.5 cursor-pointer whitespace-nowrap"
              style={{ background: "var(--accent-primary)", color: "var(--accent-primary-ink)" }}
            >
              Launch Studio <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </header>

      <main id="landing-main" className="flex-1">
        {/* Hero */}
        <section className="max-w-7xl mx-auto px-5 pt-14 pb-12 lg:pt-20 lg:pb-16">
          <div className="grid lg:grid-cols-12 gap-10 items-start">
            <div className="lg:col-span-6 space-y-6">
              <div
                className="inline-flex items-center gap-2 px-3 py-1 rounded-md border text-[12px] font-medium"
                style={{ borderColor: "var(--border-subtle)", background: "var(--bg-surface)", color: "var(--text-secondary)" }}
              >
                <span className="w-2 h-2 rounded-full" style={{ background: "var(--accent-primary)" }} />
                Local-first accessibility engineering · Microsoft AI-901
              </div>
              <h1 className="text-4xl sm:text-5xl font-bold tracking-tight leading-[1.08]" style={{ color: "var(--text-primary)" }}>
                Make every visual moment accessible.
              </h1>
              <p className="text-base sm:text-[17px] leading-relaxed max-w-xl" style={{ color: "var(--text-secondary)" }}>
                Transform educational videos into accessible learning experiences with intelligent visual understanding,
                synchronized audio descriptions and human-controlled AI narration.
              </p>

              <div className="flex flex-wrap items-center gap-3 pt-1">
                <button
                  type="button"
                  onClick={onLaunchStudio}
                  className="px-5 py-2.5 rounded-md text-sm font-semibold inline-flex items-center gap-2 cursor-pointer"
                  style={{ background: "var(--accent-primary)", color: "var(--accent-primary-ink)" }}
                >
                  <Play className="w-4 h-4 fill-current" /> Launch Studio
                </button>
                <button
                  type="button"
                  onClick={onTryDemo}
                  disabled={busyDemo}
                  className="px-5 py-2.5 rounded-md text-sm font-semibold border inline-flex items-center gap-2 cursor-pointer disabled:opacity-60"
                  style={{ borderColor: "var(--border-strong)", background: "var(--bg-surface)", color: "var(--text-primary)" }}
                >
                  {busyDemo ? "Opening Worked Example…" : "Try Worked Example"}
                </button>
                <a
                  href="https://github.com/HuMaN-OG/LabCue"
                  target="_blank"
                  rel="noreferrer"
                  className="px-4 py-2.5 rounded-md text-sm font-medium border inline-flex items-center gap-2"
                  style={{ borderColor: "var(--border-subtle)", color: "var(--text-secondary)" }}
                >
                  <Github className="w-4 h-4" /> Source on GitHub
                </a>
              </div>

              <div className="grid grid-cols-3 gap-4 pt-4 border-t" style={{ borderColor: "var(--border-subtle)" }}>
                <div>
                  <div className="font-mono-tech text-sm font-semibold" style={{ color: "var(--accent-primary)" }}>4 Hz + SSIM</div>
                  <div className="text-xs mt-0.5" style={{ color: "var(--text-muted)" }}>Persistent frame detection</div>
                </div>
                <div>
                  <div className="font-mono-tech text-sm font-semibold" style={{ color: "var(--accent-audio)" }}>0.00s overlap</div>
                  <div className="text-xs mt-0.5" style={{ color: "var(--text-muted)" }}>Pareto gap scheduler</div>
                </div>
                <div>
                  <div className="font-mono-tech text-sm font-semibold" style={{ color: "var(--accent-warn)" }}>8 exports</div>
                  <div className="text-xs mt-0.5" style={{ color: "var(--text-muted)" }}>MP4, WAV, VTT, SRT, JSON</div>
                </div>
              </div>
            </div>

            {/* Interactive Real Product Preview */}
            <div
              className="lg:col-span-6 rounded-xl border overflow-hidden"
              style={{ background: "var(--bg-surface)", borderColor: "var(--border-strong)", boxShadow: "var(--shadow-elevated)" }}
            >
              <div
                className="px-4 py-2.5 border-b flex items-center justify-between text-xs"
                style={{ background: "var(--bg-elevated)", borderColor: "var(--border-subtle)" }}
              >
                <span className="font-semibold flex items-center gap-2">
                  <Eye className="w-3.5 h-3.5" style={{ color: "var(--accent-primary)" }} />
                  Interactive Demonstration · Export a filtered survey table
                </span>
                <span className="font-mono-tech" style={{ color: "var(--text-muted)" }}>{active.time} / 00:24.0</span>
              </div>

              <div className="p-4 space-y-4">
                {/* Moment Selector */}
                <div className="grid grid-cols-3 gap-2" role="tablist" aria-label="Demo visual transitions">
                  {DEMO_MOMENTS.map((m, i) => {
                    const isSel = i === selectedMoment;
                    return (
                      <button
                        key={m.id}
                        type="button"
                        role="tab"
                        aria-selected={isSel}
                        onClick={() => setSelectedMoment(i)}
                        className="text-left px-3 py-2 rounded-md border transition-colors cursor-pointer"
                        style={{
                          background: isSel ? "var(--bg-elevated)" : "var(--bg-canvas)",
                          borderColor: isSel ? "var(--accent-primary)" : "var(--border-subtle)",
                        }}
                      >
                        <div className="font-mono-tech text-[11px]" style={{ color: isSel ? "var(--accent-primary)" : "var(--text-muted)" }}>
                          {m.time}
                        </div>
                        <div className="text-xs font-semibold truncate mt-0.5">{m.label}</div>
                      </button>
                    );
                  })}
                </div>

                {/* Before/After Visual Evidence */}
                <div className="grid grid-cols-2 gap-3">
                  <div className="rounded-lg border overflow-hidden" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-inset)" }}>
                    <div className="px-2.5 py-1 text-[11px] font-medium border-b flex justify-between" style={{ borderColor: "var(--border-subtle)", color: "var(--text-secondary)" }}>
                      <span>Before frame</span>
                      <span className="font-mono-tech">t - 1.0s</span>
                    </div>
                    <img
                      src={`/api/demo/media/before-${active.id}.jpg`}
                      alt={`Before screen state at ${active.time}`}
                      className="w-full aspect-video object-cover block"
                    />
                    <div className="p-2.5 text-[11px] space-y-1">
                      <p style={{ color: "var(--text-muted)" }}>{active.speech}</p>
                    </div>
                  </div>

                  <div className="rounded-lg border overflow-hidden" style={{ borderColor: "var(--accent-primary)", background: "var(--bg-inset)" }}>
                    <div className="px-2.5 py-1 text-[11px] font-medium border-b flex justify-between" style={{ borderColor: "var(--border-subtle)", color: "var(--accent-primary)" }}>
                      <span>After change</span>
                      <span className="font-mono-tech">{active.time}</span>
                    </div>
                    <img
                      src={`/api/demo/media/after-${active.id}.jpg`}
                      alt={`After screen state at ${active.time}`}
                      className="w-full aspect-video object-cover block"
                    />
                    <div className="p-2.5 text-[11px] space-y-0.5">
                      <div className="font-mono-tech" style={{ color: "var(--accent-warn)" }}>{active.changePct}</div>
                      <div className="font-mono-tech truncate" style={{ color: "var(--accent-primary)" }}>{active.ocrDelta}</div>
                    </div>
                  </div>
                </div>

                {/* Output Description Cue */}
                <div className="rounded-lg border p-3.5 space-y-2" style={{ background: "var(--bg-elevated)", borderColor: "var(--border-subtle)" }}>
                  <div className="flex items-center justify-between text-xs">
                    <span className="inline-flex items-center gap-1.5 font-semibold" style={{ color: "var(--accent-primary)" }}>
                      <Volume2 className="w-3.5 h-3.5" /> Synchronized Audio Description
                    </span>
                    <span className="font-mono-tech text-[11px]" style={{ color: "var(--accent-audio)" }}>{active.gap}</span>
                  </div>
                  <p className="text-sm font-medium">{active.cue}</p>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* Accessibility Problem & Workflow */}
        <section id="workflow" className="border-t py-14" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-surface)" }}>
          <div className="max-w-7xl mx-auto px-5 space-y-8">
            <div className="max-w-2xl">
              <h2 className="text-2xl font-bold tracking-tight">Built for the silent visual gap in technical tutorials</h2>
              <p className="text-sm mt-2" style={{ color: "var(--text-secondary)" }}>
                Instructors frequently say “click here”, “filter this table”, or “you can see the output” without naming on-screen controls.
                LabCue detects what changed, checks whether speech explained it, and schedules voice descriptions only into safe pauses.
              </p>
            </div>

            <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
              {[
                {
                  step: "01",
                  icon: Layers,
                  title: "Persistent Change & OCR",
                  body: "4 Hz regional pixel-delta + approximate SSIM filters out brief flicker, then extracts new UI text via Tesseract or Azure Vision.",
                },
                {
                  step: "02",
                  icon: Sparkles,
                  title: "Speech & Lexical Alignment",
                  body: "Compares detected on-screen text against ±4s instructor ASR transcript to flag unexplained vs already-explained events.",
                },
                {
                  step: "03",
                  icon: CheckCircle2,
                  title: "Human-in-the-Loop Review",
                  body: "Reviewers inspect before/after evidence, edit or author cues manually, preview synthesized voices, and approve without silent overwrites.",
                },
                {
                  step: "04",
                  icon: FileAudio,
                  title: "Pareto Gap Scheduling",
                  body: "Synthesizes narration first, measures exact WAV duration, and schedules high-importance cues with zero protected-speech overlap.",
                },
              ].map((item) => (
                <div key={item.step} className="rounded-lg border p-5 space-y-2.5" style={{ background: "var(--bg-canvas)", borderColor: "var(--border-subtle)" }}>
                  <div className="flex items-center justify-between">
                    <item.icon className="w-4 h-4" style={{ color: "var(--accent-primary)" }} />
                    <span className="font-mono-tech text-xs" style={{ color: "var(--text-muted)" }}>{item.step}</span>
                  </div>
                  <h3 className="text-sm font-semibold">{item.title}</h3>
                  <p className="text-xs leading-relaxed" style={{ color: "var(--text-secondary)" }}>{item.body}</p>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* Azure + Privacy */}
        <section className="py-12 border-t" style={{ borderColor: "var(--border-subtle)" }}>
          <div className="max-w-7xl mx-auto px-5 grid md:grid-cols-2 gap-6">
            <div className="rounded-lg border p-6 space-y-3" style={{ background: "var(--bg-surface)", borderColor: "var(--border-subtle)" }}>
              <div className="inline-flex items-center gap-2 text-xs font-semibold" style={{ color: "var(--accent-primary)" }}>
                <Lock className="w-4 h-4" /> Privacy &amp; Local-First Default
              </div>
              <h3 className="text-lg font-semibold">Runs completely offline at ₹0 cloud spend</h3>
              <p className="text-xs leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                Local FFmpeg, OpenCV, Tesseract OCR, PocketSphinx / local Whisper, and flite/espeak-ng TTS operate without external network requests.
                Explicit consent flags and durable monthly SQLite quota guards block unintended cloud charges.
              </p>
            </div>
            <div className="rounded-lg border p-6 space-y-3" style={{ background: "var(--bg-surface)", borderColor: "var(--border-subtle)" }}>
              <div className="inline-flex items-center gap-2 text-xs font-semibold" style={{ color: "var(--accent-audio)" }}>
                <ShieldCheck className="w-4 h-4" /> Independent Azure AI Providers
              </div>
              <h3 className="text-lg font-semibold">Modular Speech, Vision &amp; Microsoft Foundry</h3>
              <p className="text-xs leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                Mix and match local stages with Azure Speech-to-Text, Azure neural Text-to-Speech (SSML prosody rate + voices),
                optional Azure Vision Read, or Microsoft Foundry GPT-Vision when explicitly enabled and verified.
              </p>
            </div>
          </div>
        </section>
      </main>

      <footer className="border-t py-6 text-xs" style={{ borderColor: "var(--border-subtle)", color: "var(--text-muted)" }}>
        <div className="max-w-7xl mx-auto px-5 flex flex-wrap items-center justify-between gap-3">
          <span>LabCue · Developed by Bhuvan Batra · Microsoft AI-901 Engineering Project</span>
          <span>Engineering preview — human review required; heuristic coverage is not WCAG certification.</span>
        </div>
      </footer>
    </div>
  );
};
