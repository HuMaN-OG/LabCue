import React, { useEffect, useState } from "react";
import { AlertTriangle, BarChart3, Loader2 } from "lucide-react";
import { api } from "../api";
import type { EvaluationData } from "../types";

export const EvaluationView: React.FC = () => {
  const [data, setData] = useState<EvaluationData | null>(null);
  const [loading, setLoading] = useState(true);

  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    setLoading(true);
    api
      .evaluation()
      .then(setData)
      .catch(() => setData(null))
      .finally(() => setLoading(false));
  }, [attempt]);

  if (loading) {
    return (
      <div className="p-8 text-xs flex items-center gap-2" style={{ color: "var(--text-secondary)" }}>
        <Loader2 className="w-4 h-4 animate-spin" /> Loading benchmark and evaluation metrics…
      </div>
    );
  }

  if (!data) {
    return <div role="alert" className="p-6 text-sm">Unable to load evaluation data.{" "}
      <button className="cursor-pointer underline" onClick={() => setAttempt(v => v + 1)}>Retry</button>
    </div>;
  }
  const bench = data.benchmark;

  return (
    <div className="p-6 max-w-6xl mx-auto space-y-6">
      <div>
        <h1 className="text-xl font-bold tracking-tight flex items-center gap-2">
          <BarChart3 className="w-5 h-5" style={{ color: "var(--accent-primary)" }} />
          Evaluation &amp; Engineering Insights
        </h1>
        <p className="text-xs mt-0.5" style={{ color: "var(--text-secondary)" }}>
          Reproducible synthetic detector and scheduler benchmarks from <code>benchmark/run.py</code>.
        </p>
      </div>

      {/* Explicit Honesty Notice */}
      <div
        className="rounded-lg border p-3.5 text-xs flex items-start gap-2.5"
        style={{ background: "rgba(248, 213, 138, 0.08)", borderColor: "var(--accent-warn)", color: "var(--text-primary)" }}
      >
        <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" style={{ color: "var(--accent-warn)" }} />
        <div>
          <strong>Scope &amp; Limitations:</strong>{" "}
          {bench?.limitations ||
            "Synthetic benchmark fixtures measure controlled transitions with clean frames; high synthetic F1 does not represent general real-world video accuracy."}
        </div>
      </div>

      {!bench ? (
        <div className="rounded-lg border p-6 text-xs" style={{ background: "var(--bg-surface)", borderColor: "var(--border-subtle)" }}>
          No benchmark results file found yet. Run <code>python benchmark/run.py</code> to generate real evaluation metrics.
        </div>
      ) : (
        <>
          {/* Summary Comparison Cards */}
          <div className="grid md:grid-cols-3 gap-4">
            <div className="rounded-lg border p-4 space-y-2" style={{ background: "var(--bg-surface)", borderColor: "var(--border-subtle)" }}>
              <div className="text-xs font-semibold" style={{ color: "var(--text-secondary)" }}>
                Baseline (1 Hz Thumbnail Diff)
              </div>
              <div className="font-mono-tech text-2xl font-bold">
                F1 {bench.baseline.f1 != null ? bench.baseline.f1.toFixed(3) : "N/A"}
              </div>
              <div className="font-mono-tech text-[11px]" style={{ color: "var(--text-muted)" }}>
                P: {bench.baseline.precision?.toFixed(3)} · R: {bench.baseline.recall?.toFixed(3)} · TP {bench.baseline.tp} / FP {bench.baseline.fp} / FN {bench.baseline.fn}
              </div>
            </div>

            <div className="rounded-lg border p-4 space-y-2" style={{ background: "var(--bg-surface)", borderColor: "var(--accent-primary)" }}>
              <div className="text-xs font-semibold" style={{ color: "var(--accent-primary)" }}>
                {bench.previous ? "4 Hz with local text changes" : "4 Hz with structural similarity"}
              </div>
              <div className="font-mono-tech text-2xl font-bold" style={{ color: "var(--accent-primary)" }}>
                F1 {bench.enhanced.f1 != null ? bench.enhanced.f1.toFixed(3) : "N/A"}
              </div>
              <div className="font-mono-tech text-[11px]" style={{ color: "var(--text-secondary)" }}>
                P: {bench.enhanced.precision?.toFixed(3)} · R: {bench.enhanced.recall?.toFixed(3)} · TP {bench.enhanced.tp} / FP {bench.enhanced.fp} / FN {bench.enhanced.fn}
              </div>
            </div>

            <div className="rounded-lg border p-4 space-y-2" style={{ background: "var(--bg-surface)", borderColor: "var(--border-subtle)" }}>
              <div className="text-xs font-semibold" style={{ color: "var(--text-secondary)" }}>
                Execution &amp; Workspace
              </div>
              <div className="font-mono-tech text-2xl font-bold">{bench.wall_seconds}s</div>
              <div className="font-mono-tech text-[11px]" style={{ color: "var(--text-muted)" }}>
                {bench.clips.length + (bench.additional?.clips.length ?? 0)} synthetic clips · {bench.azure_requests} Azure calls · {data?.workspace_projects ?? 0} saved projects
              </div>
            </div>
          </div>

          {bench.previous && (
            <section className="rounded-lg border p-4 space-y-3 text-xs leading-relaxed" style={{borderColor: "var(--border-subtle)", background: "var(--bg-surface)"}}>
              <h2 className="text-sm font-semibold">What changed at the same sampling rate?</h2>
              <p>Across {bench.clips.length} original clips, 4 Hz detection moved from F1 {bench.previous.f1?.toFixed(3) ?? "N/A"} to {bench.enhanced.f1?.toFixed(3) ?? "N/A"}. Missed transitions went from {bench.previous.fn} to {bench.enhanced.fn}. Tolerance ±{bench.tolerance_seconds}s.</p>
              {bench.additional && (
                <div className="grid gap-3 sm:grid-cols-2">
                  <div className="rounded p-3" style={{background: "var(--bg-canvas)"}}>
                    <h3 className="font-bold mb-1">Separate set · {bench.additional.clips.length} synthetic clips</h3>
                    {bench.additional.enhanced.tp} changes found · {bench.additional.enhanced.fp} false alarms · {bench.additional.enhanced.fn} misses
                  </div>
                  {bench.additional.ocr_full_line && (
                    <div className="rounded p-3" style={{background: "var(--bg-canvas)"}}>
                      <h3 className="font-bold mb-1">OCR · {bench.additional.ocr_full_line.matched}/{bench.additional.ocr_full_line.expected} complete lines</h3>
                      <details>
                        <summary className="underline cursor-pointer">Inspect mismatches</summary>
                        {bench.additional.clips.filter(c => c.ocr && !c.ocr.exact_line).map(c => (
                          <p key={c.case}>{c.case} · expected “{c.ocr!.expected}” · read “{c.ocr!.observed.join(" / ") || "no text"}”</p>
                        ))}
                      </details>
                    </div>
                  )}
                </div>
              )}
            </section>
          )}

          {/* Per-Clip Table */}
          <div tabIndex={0} role="region" aria-label="Per-clip metrics" className="rounded-lg border overflow-x-auto" style={{ background: "var(--bg-surface)", borderColor: "var(--border-subtle)" }}>
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="border-b" style={{ background: "var(--bg-elevated)", borderColor: "var(--border-subtle)", color: "var(--text-secondary)" }}>
                  <th className="py-2.5 px-3 font-semibold">Fixture</th>
                  <th className="py-2.5 px-3 font-semibold">Category</th>
                  <th className="py-2.5 px-3 font-semibold">Ref Events</th>
                  <th className="py-2.5 px-3 font-semibold">Baseline (TP/FP/FN)</th>
                  <th className="py-2.5 px-3 font-semibold">Enhanced (TP/FP/FN)</th>
                  <th className="py-2.5 px-3 font-semibold">{bench.previous ? "New detector" : "Time"}</th>
                </tr>
              </thead>
              <tbody>
                {bench.clips.map((c) => (
                  <tr key={c.case} className="border-b last:border-b-0" style={{ borderColor: "var(--border-subtle)" }}>
                    <td className="py-2 px-3 font-medium">{c.case}</td>
                    <td className="py-2 px-3 font-mono-tech text-[11px]" style={{ color: "var(--text-secondary)" }}>{c.category || "ui"}</td>
                    <td className="py-2 px-3 font-mono-tech text-[11px]">{c.reference.join(", ") || "none"}</td>
                    <td className="py-2 px-3 font-mono-tech text-[11px]">{c.baseline.tp} / {c.baseline.fp} / {c.baseline.fn}</td>
                    <td className="py-2 px-3 font-mono-tech text-[11px]" style={{ color: "var(--accent-primary)" }}>
                      {c.enhanced.tp} / {c.enhanced.fp} / {c.enhanced.fn}
                    </td>
                    <td className="py-2 px-3 font-mono-tech text-[11px]" style={{ color: "var(--text-muted)" }}>{c.enhanced_seconds ?? c.seconds}s</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
};
