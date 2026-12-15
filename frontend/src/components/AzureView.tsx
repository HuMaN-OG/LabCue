import React, { useEffect, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  Cloud,
  Cpu,
  KeyRound,
  Loader2,
  RefreshCw,
  ShieldAlert,
} from "lucide-react";
import { api } from "../api";
import type { AzureOverview, AzureServiceState } from "../types";

const STATUS_LABELS: Record<string, { label: string; color: string }> = {
  connected: { label: "Probe succeeded", color: "var(--accent-primary)" },
  configured_untested: { label: "Configured (Untested)", color: "var(--accent-warn)" },
  disabled: { label: "Disabled (Consent/Tier Off)", color: "var(--text-secondary)" },
  not_configured: { label: "Not Configured", color: "var(--text-muted)" },
  auth_failed: { label: "Authentication Failed", color: "var(--accent-danger)" },
  quota_exceeded: { label: "Quota Exceeded", color: "var(--accent-danger)" },
  unavailable: { label: "Temporarily Unavailable", color: "var(--accent-danger)" },
};

export const AzureView: React.FC<{ onStatusRefresh?: () => void }> = ({ onStatusRefresh }) => {
  const [overview, setOverview] = useState<AzureOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [testing, setTesting] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      setOverview(await api.azureOverview());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load Azure overview.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
  }, []);

  const runTest = async (service: "speech" | "vision" | "foundry") => {
    setTesting(service);
    setError(null);
    try {
      await api.azureTest(service);
      await load();
      onStatusRefresh?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Verification request failed.");
    } finally {
      setTesting(null);
    }
  };

  const renderCard = (
    title: string,
    subtitle: string,
    state: AzureServiceState,
    testKey: "speech" | "vision" | "foundry" | null
  ) => {
    const meta = STATUS_LABELS[state.status] || { label: state.status, color: "var(--text-secondary)" };
    const isTesting = testKey !== null && testing === testKey;
    return (
      <article
        className="rounded-lg border p-4 flex flex-col justify-between gap-3"
        style={{ background: "var(--bg-surface)", borderColor: "var(--border-subtle)" }}
      >
        <div className="space-y-1.5">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-sm font-bold">{title}</h2>
            <span className="text-[11px] font-semibold inline-flex items-center gap-1" style={{ color: meta.color }}>
              {state.status === "connected" ? <CheckCircle2 className="w-3.5 h-3.5" /> : <AlertCircle className="w-3.5 h-3.5" />}
              {state.status === "connected" && testKey === "speech" ? "Voice list reached" : state.status === "connected" && testKey === "foundry" ? "Text chat reached" : meta.label}
            </span>
          </div>
          <p className="text-[11px]" style={{ color: "var(--text-secondary)" }}>{subtitle}</p>
          <p className="text-xs pt-1" style={{ color: "var(--text-primary)" }}>{state.message}</p>
        </div>

        <div className="pt-2 border-t flex items-center justify-between gap-2 text-[11px]" style={{ borderColor: "var(--border-subtle)" }}>
          <span className="font-mono-tech" style={{ color: "var(--text-muted)" }}>
            {state.checked_at ? `Checked: ${state.checked_at.slice(0, 19)}Z` : "Never live-tested"}
          </span>
          {testKey && <button
            type="button"
            disabled={isTesting || state.status === "not_configured" || state.status === "disabled"}
            onClick={() => void runTest(testKey)}
            className="px-2.5 py-1 rounded border text-[11px] font-semibold inline-flex items-center gap-1 cursor-pointer disabled:opacity-45 disabled:cursor-not-allowed"
            style={{ borderColor: "var(--border-strong)", background: "var(--bg-elevated)" }}
          >
            {isTesting ? <Loader2 className="w-3 h-3 animate-spin" /> : <RefreshCw className="w-3 h-3" />}
            {testKey === "speech" ? "Check voice list" : testKey === "foundry" ? "Check text chat" : "Check sample OCR"}
          </button>}
        </div>
      </article>
    );
  };

  return (
    <div className="p-6 max-w-6xl mx-auto space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold tracking-tight">Azure AI Services &amp; Cloud Guard</h1>
          <p className="text-xs mt-0.5" style={{ color: "var(--text-secondary)" }}>
            Last probe results and local quotas. Each probe checks only the operation named on its button.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void load()}
          className="px-3 py-1.5 rounded-md border text-xs font-semibold inline-flex items-center gap-1.5 cursor-pointer"
          style={{ borderColor: "var(--border-strong)", background: "var(--bg-surface)" }}
        >
          <RefreshCw className="w-3.5 h-3.5" /> Refresh Status
        </button>
      </div>

      {error && (
        <div role="alert" className="p-3 rounded-md border text-xs" style={{ borderColor: "var(--accent-danger)", color: "var(--accent-danger)" }}>
          {error}
        </div>
      )}

      {loading || !overview ? (
        <div className="p-8 text-xs flex items-center gap-2" style={{ color: "var(--text-secondary)" }}>
          <Loader2 className="w-4 h-4 animate-spin" /> Checking server Azure configuration…
        </div>
      ) : (
        <>
          {/* Consent & Active Provider Summary */}
          <div className="grid sm:grid-cols-3 gap-4">
            <div className="rounded-lg border p-4 space-y-1" style={{ background: "var(--bg-surface)", borderColor: "var(--border-subtle)" }}>
              <div className="text-[11px] font-semibold flex items-center gap-1.5" style={{ color: "var(--text-secondary)" }}>
                <ShieldAlert className="w-3.5 h-3.5" /> Cloud Processing Consent
              </div>
              <div className="text-sm font-bold" style={{ color: overview.consent ? "var(--accent-primary)" : "var(--accent-warn)" }}>
                {overview.consent ? "Explicitly Enabled" : "Off (Local Fallback Active)"}
              </div>
              <div className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                Speech F0: {overview.speech_f0_confirmed ? "Confirmed" : "Off"} · Foundry: {overview.foundry_approved ? "Approved" : "Off"}
              </div>
            </div>

            <div className="rounded-lg border p-4 space-y-1" style={{ background: "var(--bg-surface)", borderColor: "var(--border-subtle)" }}>
              <div className="text-[11px] font-semibold flex items-center gap-1.5" style={{ color: "var(--text-secondary)" }}>
                <Cloud className="w-3.5 h-3.5" /> Active Resource Target
              </div>
              <div className="font-mono-tech text-sm font-bold">
                {overview.region || "None"} · {overview.foundry_deployment || "No Foundry deployment"}
              </div>
              <div className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                Response cache entries: {overview.cache_entries}
              </div>
            </div>

            <div className="rounded-lg border p-4 space-y-1" style={{ background: "var(--bg-surface)", borderColor: "var(--border-subtle)" }}>
              <div className="text-[11px] font-semibold flex items-center gap-1.5" style={{ color: "var(--text-secondary)" }}>
                <Cpu className="w-3.5 h-3.5" /> Local Fallback Engine
              </div>
              <div className="text-sm font-bold" style={{ color: "var(--accent-primary)" }}>
                Available Offline
              </div>
              <div className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                OpenCV + Tesseract + PocketSphinx / Whisper + flite/espeak-ng
              </div>
            </div>
          </div>

          {/* Per-service cards */}
          <div className="grid md:grid-cols-2 gap-4">
            {renderCard(
              "Azure Speech-to-Text (Short Audio REST)",
              "For recognition and synthesis, run tools/check_azure.py --provider speech --live after approving cloud use.",
              overview.services.speech_stt,
              null
            )}
            {renderCard(
              "Azure Neural Text-to-Speech (SSML)",
              "Synthesizes natural descriptions with voice & speaking-rate control.",
              overview.services.speech_tts,
              "speech"
            )}
            {renderCard(
              "Azure Vision 4.0 Read (Legacy OCR)",
              "Optional cloud OCR (2024-02-01). Deprecated 2028; local Tesseract recommended.",
              overview.services.vision,
              "vision"
            )}
            {renderCard(
              "Microsoft Foundry GPT-Vision (v1 REST)",
              "Batched multimodal before/after comparison; metered inference, off by default.",
              overview.services.foundry,
              "foundry"
            )}
          </div>

          {/* Monthly Quota Meters */}
          <div className="rounded-lg border p-4 space-y-3" style={{ background: "var(--bg-surface)", borderColor: "var(--border-subtle)" }}>
            <div className="flex items-center justify-between text-xs">
              <span className="font-semibold">Local Monthly Quota Reservations ({overview.month})</span>
              <span style={{ color: "var(--text-muted)" }}>Conservative local guardrails; check Azure Cost Management for billing.</span>
            </div>
            <div className="grid sm:grid-cols-4 gap-3 text-xs">
              {Object.entries(overview.limits).map(([kind, limit]) => {
                const used = overview.usage[kind] || 0;
                const pct = Math.min(100, Math.round((used / limit) * 100));
                return (
                  <div key={kind} className="p-3 rounded border space-y-1.5" style={{ background: "var(--bg-canvas)", borderColor: "var(--border-subtle)" }}>
                    <div className="flex justify-between font-mono-tech">
                      <span className="uppercase font-semibold">{kind}</span>
                      <span>{used} / {limit}</span>
                    </div>
                    <div className="h-1.5 rounded-full overflow-hidden" style={{ background: "var(--bg-elevated)" }}>
                      <div className="h-full" style={{ width: `${pct}%`, background: pct > 85 ? "var(--accent-danger)" : "var(--accent-primary)" }} />
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Setup Instructions */}
          <div className="rounded-lg border p-4 space-y-2 text-xs" style={{ background: "var(--bg-surface)", borderColor: "var(--border-subtle)" }}>
            <div className="font-semibold inline-flex items-center gap-1.5">
              <KeyRound className="w-3.5 h-3.5" style={{ color: "var(--accent-primary)" }} />
              Secure Server-Side Setup (.env)
            </div>
            <p style={{ color: "var(--text-secondary)" }}>
              Copy <code>.env.example</code> to <code>.env</code> in the workspace root, configure your Azure Speech Free F0 key/region
              (and optional Foundry deployment only if approved), set <code>LABCUE_CLOUD_CONSENT=yes</code> and{" "}
              <code>LABCUE_SPEECH_F0_CONFIRMED=yes</code>, then restart the server. Secrets are never returned to the browser.
            </p>
          </div>
        </>
      )}
    </div>
  );
};
