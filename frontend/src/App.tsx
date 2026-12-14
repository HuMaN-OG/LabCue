import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  BarChart3,
  Cloud,
  Download,
  Film,
  FolderKanban,
  Moon,
  PanelLeftClose,
  PanelLeftOpen,
  Redo2,
  Settings,
  Sun,
  Undo2,
  Upload,
} from "lucide-react";
import { api } from "./api";
import { AzureView } from "./components/AzureView";
import { BrandLogo } from "./components/BrandLogo";
import { EvaluationView } from "./components/EvaluationView";
import { ExportsView } from "./components/ExportsView";
import { ImportView } from "./components/ImportView";
import { LandingView } from "./components/LandingView";
import { ProjectLibraryView } from "./components/ProjectLibraryView";
import { SettingsView } from "./components/SettingsView";
import { StudioView } from "./components/StudioView";
import type {
  AppView,
  CloudStatus,
  Cue,
  ExportVersion,
  HealthInfo,
  ProjectData,
  ProjectSummary,
  ThemeMode,
} from "./types";

export const App: React.FC = () => {
  const [theme, setTheme] = useState<ThemeMode>(() => (localStorage.getItem("labcue-theme") === "light" ? "light" : "dark"));
  const [highContrast, setHighContrast] = useState(() => localStorage.getItem("labcue-hc") === "1");
  const [reducedMotion, setReducedMotion] = useState(() => localStorage.getItem("labcue-rm") === "1");
  const [view, setView] = useState<AppView>("landing");
  const [sidebarOpen, setSidebarOpen] = useState(true);

  const [cloudStatus, setCloudStatus] = useState<CloudStatus | null>(null);
  const [health, setHealth] = useState<HealthInfo | null>(null);
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [project, setProject] = useState<ProjectData | null>(null);

  const [pastCues, setPastCues] = useState<Cue[][]>([]);
  const [futureCues, setFutureCues] = useState<Cue[][]>([]);
  const [dirty, setDirty] = useState(false);

  const [voice, setVoice] = useState("en-US-JennyNeural");
  const [rate, setRate] = useState(1.0);

  const [busyDemo, setBusyDemo] = useState(false);
  const [saving, setSaving] = useState(false);
  const [rendering, setRendering] = useState(false);
  const [renderStatusMsg, setRenderStatusMsg] = useState<string | null>(null);
  const [liveMessage, setLiveMessage] = useState("");
  const [errorBanner, setErrorBanner] = useState<string | null>(null);
  const renderPollRef = useRef<number | null>(null);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem("labcue-theme", theme);
  }, [theme]);

  useEffect(() => {
    if (highContrast) document.documentElement.dataset.contrast = "high";
    else delete document.documentElement.dataset.contrast;
    localStorage.setItem("labcue-hc", highContrast ? "1" : "0");
  }, [highContrast]);

  useEffect(() => {
    if (reducedMotion) document.documentElement.dataset.reducedMotion = "true";
    else delete document.documentElement.dataset.reducedMotion;
    localStorage.setItem("labcue-rm", reducedMotion ? "1" : "0");
  }, [reducedMotion]);

  const refreshMeta = useCallback(async () => {
    try {
      const [st, list, hl] = await Promise.all([api.status(), api.listProjects(), api.health()]);
      setCloudStatus(st);
      setProjects(list);
      setHealth(hl);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Unable to reach LabCue backend.");
    }
  }, []);

  useEffect(() => {
    void refreshMeta();
    return () => {
      if (renderPollRef.current) window.clearInterval(renderPollRef.current);
    };
  }, [refreshMeta]);

  const announce = (msg: string) => {
    setLiveMessage(msg);
  };

  const loadProject = async (job: string) => {
    setErrorBanner(null);
    try {
      const data = await api.getProject(job);
      setProject(data);
      setPastCues([]);
      setFutureCues([]);
      setDirty(false);
      setRenderStatusMsg(null);
      setView("studio");
      announce(`Opened project ${data.title}.`);
      void refreshMeta();
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Failed to open project.");
    }
  };

  const handleOpenSample = async () => {
    setBusyDemo(true);
    setErrorBanner(null);
    try {
      const data = await api.openSample();
      setProject(data);
      setPastCues([]);
      setFutureCues([]);
      setDirty(false);
      setView("studio");
      announce("Worked example opened in Studio.");
      void refreshMeta();
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Could not open example.");
    } finally {
      setBusyDemo(false);
    }
  };

  const updateCues = (nextCues: Cue[], markDirty = true) => {
    if (!project) return;
    setPastCues((prev) => [...prev.slice(-24), project.cues]);
    setFutureCues([]);
    setProject({ ...project, cues: nextCues });
    if (markDirty) setDirty(true);
  };

  const undo = () => {
    if (!project || !pastCues.length) return;
    const prev = pastCues[pastCues.length - 1];
    setPastCues((p) => p.slice(0, -1));
    setFutureCues((f) => [project.cues, ...f]);
    setProject({ ...project, cues: prev });
    setDirty(true);
    announce("Undid cue change.");
  };

  const redo = () => {
    if (!project || !futureCues.length) return;
    const next = futureCues[0];
    setFutureCues((f) => f.slice(1));
    setPastCues((p) => [...p, project.cues]);
    setProject({ ...project, cues: next });
    setDirty(true);
    announce("Redid cue change.");
  };

  const saveReview = async (): Promise<ProjectData | null> => {
    if (!project) return null;
    setSaving(true);
    setErrorBanner(null);
    try {
      const rows = project.cues.map((c) => ({
        id: c.id,
        text: c.text.trim(),
        review_status: c.review_status || "pending",
        at: c.at,
      }));
      const updated = await api.saveReview(project.job, rows);
      setProject(updated);
      setDirty(false);
      announce("Review saved.");
      void refreshMeta();
      return updated;
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to save review.";
      setErrorBanner(msg);
      return null;
    } finally {
      setSaving(false);
    }
  };

  const handleRender = async () => {
    if (!project) return;
    const saved = dirty ? await saveReview() : project;
    const target = saved || project;
    const approved = target.cues
      .filter((c) => c.review_status === "approved" && c.text.trim())
      .map((c) => ({ id: c.id, text: c.text.trim() }));
    if (!approved.length) {
      setErrorBanner("Approve at least one non-empty cue before generating the described video.");
      return;
    }
    setRendering(true);
    setErrorBanner(null);
    setRenderStatusMsg("Starting synthesis and scheduling…");

    try {
      const started = await api.renderAsync(target.job, approved, voice, rate);
      renderPollRef.current = window.setInterval(async () => {
        try {
          const st = await api.jobStatus(started.job_id);
          setRenderStatusMsg(st.message);
          if (st.status === "completed" && st.result) {
            if (renderPollRef.current) window.clearInterval(renderPollRef.current);
            const exp = st.result as ExportVersion;
            const refreshed = await api.getProject(target.job);
            setProject(refreshed);
            setRendering(false);
            setRenderStatusMsg(`Export ready (${exp.cues.filter((c) => c.start != null).length} narrated).`);
            announce("Described video export ready.");
            void refreshMeta();
          } else if (st.status === "failed" || st.status === "cancelled") {
            if (renderPollRef.current) window.clearInterval(renderPollRef.current);
            setRendering(false);
            setRenderStatusMsg(null);
            setErrorBanner(st.error || st.message);
          }
        } catch (err) {
          if (renderPollRef.current) window.clearInterval(renderPollRef.current);
          setRendering(false);
          setErrorBanner(err instanceof Error ? err.message : "Failed to check render progress.");
        }
      }, 450);
    } catch (err) {
      setRendering(false);
      setRenderStatusMsg(null);
      setErrorBanner(err instanceof Error ? err.message : "Render failed to start.");
    }
  };

  // Global Ctrl+S / Ctrl+Z / Ctrl+Shift+Z
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
        if (project && view === "studio") {
          e.preventDefault();
          void saveReview();
        }
      } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z" && view === "studio") {
        const tag = (e.target as HTMLElement)?.tagName;
        if (tag === "INPUT" || tag === "TEXTAREA") return;
        e.preventDefault();
        if (e.shiftKey) redo();
        else undo();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [project, view, pastCues, futureCues, dirty]);

  if (view === "landing") {
    return (
      <>
        <div role="status" aria-live="polite" className="sr-only">
          {liveMessage}
        </div>
        <LandingView
          theme={theme}
          onToggleTheme={() => setTheme((t) => (t === "dark" ? "light" : "dark"))}
          onLaunchStudio={() => setView(project ? "studio" : "projects")}
          onTryDemo={() => void handleOpenSample()}
          onOpenAzure={() => setView("azure")}
          onOpenEval={() => setView("evaluation")}
          busyDemo={busyDemo}
        />
      </>
    );
  }

  const navItems: Array<{ id: AppView; label: string; icon: React.ComponentType<{ className?: string }> }> = [
    { id: "projects", label: "Projects", icon: FolderKanban },
    { id: "studio", label: "Studio", icon: Film },
    { id: "import", label: "Import Video", icon: Upload },
    { id: "exports", label: "Exports", icon: Download },
    { id: "azure", label: "AI Services", icon: Cloud },
    { id: "evaluation", label: "Evaluation", icon: BarChart3 },
    { id: "settings", label: "Settings", icon: Settings },
  ];

  return (
    <div className="min-h-screen flex flex-col" style={{ background: "var(--bg-canvas)", color: "var(--text-primary)" }}>
      <div role="status" aria-live="polite" className="sr-only">
        {liveMessage}
      </div>

      {/* Top Workspace Bar */}
      <header
        className="h-[52px] px-3 border-b flex items-center justify-between gap-3 shrink-0"
        style={{ background: "var(--bg-surface)", borderColor: "var(--border-subtle)" }}
      >
        <div className="flex items-center gap-2.5 min-w-0">
          <button
            type="button"
            onClick={() => setSidebarOpen((v) => !v)}
            aria-label={sidebarOpen ? "Collapse navigation sidebar" : "Expand navigation sidebar"}
            className="p-1.5 rounded hover:bg-[var(--bg-hover)] cursor-pointer"
            style={{ color: "var(--text-secondary)" }}
          >
            {sidebarOpen ? <PanelLeftClose className="w-4 h-4" /> : <PanelLeftOpen className="w-4 h-4" />}
          </button>

          <button
            type="button"
            onClick={() => setView("landing")}
            className="cursor-pointer rounded focus-visible:outline-offset-4"
            title="Back to LabCue overview"
          >
            <BrandLogo size={26} />
          </button>

          {project && (
            <div className="hidden md:flex items-center gap-2 pl-3 ml-1 border-l min-w-0" style={{ borderColor: "var(--border-subtle)" }}>
              <span className="text-xs font-semibold truncate max-w-[260px]" title={project.title}>
                {project.title}
              </span>
              <span
                className="text-[11px] px-2 py-0.5 rounded font-mono-tech"
                style={{
                  background: dirty ? "rgba(248,213,138,0.16)" : "var(--bg-elevated)",
                  color: dirty ? "var(--accent-warn)" : "var(--text-secondary)",
                }}
              >
                {saving ? "Saving…" : dirty ? "Unsaved" : "Saved"}
              </span>
              <span className="text-[11px] px-2 py-0.5 rounded uppercase font-mono-tech" style={{ background: "var(--bg-elevated)", color: "var(--accent-audio)" }}>
                {project.mode}
              </span>
            </div>
          )}
        </div>

        <div className="flex items-center gap-2">
          {view === "studio" && project && (
            <div className="hidden sm:flex items-center gap-1 mr-1">
              <button
                type="button"
                onClick={undo}
                disabled={!pastCues.length}
                aria-label="Undo cue edit"
                className="p-1.5 rounded border cursor-pointer disabled:opacity-35"
                style={{ borderColor: "var(--border-subtle)" }}
              >
                <Undo2 className="w-3.5 h-3.5" />
              </button>
              <button
                type="button"
                onClick={redo}
                disabled={!futureCues.length}
                aria-label="Redo cue edit"
                className="p-1.5 rounded border cursor-pointer disabled:opacity-35"
                style={{ borderColor: "var(--border-subtle)" }}
              >
                <Redo2 className="w-3.5 h-3.5" />
              </button>
            </div>
          )}

          <button
            type="button"
            onClick={() => setView("azure")}
            className="hidden sm:inline-flex items-center gap-1.5 px-2.5 py-1 rounded border text-[11px] font-medium cursor-pointer"
            style={{ borderColor: "var(--border-subtle)", background: "var(--bg-canvas)", color: "var(--text-secondary)" }}
          >
            <span
              className="w-2 h-2 rounded-full"
              style={{
                background: cloudStatus?.speech_available ? "var(--accent-primary)" : "var(--text-muted)",
              }}
            />
            {cloudStatus?.speech_available ? "Azure Configured" : "Local Offline"}
          </button>

          <button
            type="button"
            onClick={() => setTheme((t) => (t === "dark" ? "light" : "dark"))}
            aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}
            className="p-1.5 rounded border cursor-pointer"
            style={{ borderColor: "var(--border-subtle)", background: "var(--bg-canvas)", color: "var(--text-secondary)" }}
          >
            {theme === "dark" ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
          </button>

          {project && (
            <button
              type="button"
              onClick={() => setView("exports")}
              className="px-3 py-1.5 rounded-md text-xs font-semibold inline-flex items-center gap-1.5 cursor-pointer"
              style={{ background: "var(--accent-primary)", color: "var(--accent-primary-ink)" }}
            >
              <Download className="w-3.5 h-3.5" /> Export
            </button>
          )}
        </div>
      </header>

      {/* Error banner */}
      {errorBanner && (
        <div
          role="alert"
          className="px-4 py-2 text-xs flex items-center justify-between gap-3 border-b"
          style={{ background: "rgba(229,115,115,0.14)", borderColor: "var(--accent-danger)", color: "var(--accent-danger)" }}
        >
          <span>{errorBanner}</span>
          <button type="button" onClick={() => setErrorBanner(null)} className="font-semibold underline cursor-pointer">
            Dismiss
          </button>
        </div>
      )}

      {/* Workspace Body */}
      <div className="flex-1 flex min-h-0">
        {sidebarOpen && (
          <aside
            aria-label="Primary workspace navigation"
            className="w-52 shrink-0 border-r p-2.5 flex flex-col justify-between"
            style={{ background: "var(--bg-surface)", borderColor: "var(--border-subtle)" }}
          >
            <nav className="space-y-1">
              {navItems.map((item) => {
                const active = view === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => setView(item.id)}
                    aria-current={active ? "page" : undefined}
                    className="w-full px-3 py-2 rounded-md text-xs font-semibold flex items-center gap-2.5 cursor-pointer"
                    style={{
                      background: active ? "var(--bg-elevated)" : "transparent",
                      color: active ? "var(--accent-primary)" : "var(--text-secondary)",
                    }}
                  >
                    <item.icon className="w-4 h-4 shrink-0" />
                    <span>{item.label}</span>
                  </button>
                );
              })}
            </nav>

            <div className="p-2.5 rounded-md border text-[11px] space-y-1" style={{ background: "var(--bg-canvas)", borderColor: "var(--border-subtle)", color: "var(--text-muted)" }}>
              <div className="font-semibold" style={{ color: "var(--text-secondary)" }}>Workspace</div>
              <div className="font-mono-tech">{projects.length} saved projects</div>
              <div className="font-mono-tech">Max {health ? Math.round(health.max_seconds) : 300}s video</div>
            </div>
          </aside>
        )}

        <main className="flex-1 min-w-0 overflow-y-auto">
          {view === "projects" && (
            <ProjectLibraryView
              projects={projects}
              activeJobId={project?.job}
              loading={busyDemo}
              onOpenProject={(job) => void loadProject(job)}
              onOpenSample={() => void handleOpenSample()}
              onGoImport={() => setView("import")}
              onRename={async (job, title) => {
                const updated = await api.renameProject(job, title);
                if (project?.job === job) setProject(updated);
                await refreshMeta();
              }}
              onDuplicate={async (job) => {
                await api.duplicateProject(job);
                await refreshMeta();
              }}
              onDelete={async (job) => {
                await api.deleteProject(job);
                if (project?.job === job) setProject(null);
                await refreshMeta();
              }}
            />
          )}

          {view === "import" && (
            <ImportView
              cloudStatus={cloudStatus}
              maxBytes={health?.max_bytes ?? 200 * 1024 * 1024}
              maxSeconds={health?.max_seconds ?? 300}
              onComplete={(loaded) => {
                setProject(loaded);
                setPastCues([]);
                setFutureCues([]);
                setDirty(false);
                setView("studio");
                void refreshMeta();
              }}
            />
          )}

          {view === "studio" && (
            <StudioView
              project={project}
              cloudStatus={cloudStatus}
              voice={voice}
              rate={rate}
              onVoiceChange={setVoice}
              onRateChange={setRate}
              onUpdateCues={updateCues}
              onSaveReview={async () => {
                await saveReview();
              }}
              onCreateCue={async (at, text) => {
                if (!project) return;
                const updated = await api.createCue(project.job, at, text);
                setProject(updated);
                setDirty(false);
                announce("Created cue at playhead.");
              }}
              onDeleteCue={async (cueId) => {
                if (!project) return;
                const updated = await api.deleteCue(project.job, cueId);
                setProject(updated);
                setDirty(false);
                announce(`Deleted cue #${cueId}.`);
              }}
              onRegenerateCue={async (cueId, provider, forceOverwrite) => {
                if (!project) throw new Error("No project open.");
                const res = await api.regenerateCue(project.job, cueId, provider, forceOverwrite);
                if (res.applied) {
                  setProject(res.project);
                  setDirty(false);
                }
                return res;
              }}
              onRenderVideo={handleRender}
              onGoProjects={() => setView("projects")}
              onGoExports={() => setView("exports")}
              onAnnounce={announce}
              saving={saving}
              rendering={rendering}
              renderStatusMsg={renderStatusMsg}
            />
          )}

          {view === "exports" && (
            <ExportsView
              project={project}
              rendering={rendering}
              renderStatusMsg={renderStatusMsg}
              onRender={handleRender}
              onGoStudio={() => setView("studio")}
            />
          )}

          {view === "azure" && <AzureView onStatusRefresh={() => void refreshMeta()} />}

          {view === "evaluation" && <EvaluationView />}

          {view === "settings" && (
            <SettingsView
              theme={theme}
              highContrast={highContrast}
              reducedMotion={reducedMotion}
              onThemeChange={setTheme}
              onHighContrastChange={setHighContrast}
              onReducedMotionChange={setReducedMotion}
            />
          )}
        </main>
      </div>
    </div>
  );
};
