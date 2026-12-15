import React, { useCallback, useEffect, useState } from "react";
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
  const [sidebarOpen, setSidebarOpen] = useState(() => window.innerWidth >= 1024);

  useEffect(() => {
    const desktop = window.matchMedia("(min-width: 1024px)");
    const resize = () => setSidebarOpen(desktop.matches);
    desktop.addEventListener("change", resize);
    return () => desktop.removeEventListener("change", resize);
  }, []);

  useEffect(() => {
    if (window.innerWidth < 1024) setSidebarOpen(false);
  }, [view]);

  const [cloudStatus, setCloudStatus] = useState<CloudStatus | null>(null);
  const [health, setHealth] = useState<HealthInfo | null>(null);
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [project, setProject] = useState<ProjectData | null>(null);

  const [pastCues, setPastCues] = useState<Cue[][]>([]);
  const [futureCues, setFutureCues] = useState<Cue[][]>([]);
  const [dirty, setDirty] = useState(false);

  const [voice, setVoice] = useState("en-US-JennyNeural");
  const [fitPauses, setFitPauses] = useState(false);
  const [rate, setRate] = useState(1.0);

  const [busyDemo, setBusyDemo] = useState(false);
  const [saving, setSaving] = useState(false);
  const [rendering, setRendering] = useState(false);
  const [renderStatusMsg, setRenderStatusMsg] = useState<string | null>(null);
  const [liveMessage, setLiveMessage] = useState("");
  const [errorBanner, setErrorBanner] = useState<string | null>(null);
  const [renderJob, setRenderJob] = useState<string | null>(null);
  const [cancelling, setCancelling] = useState(false);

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
  }, [refreshMeta]);

  useEffect(() => {
    if (!dirty) return;
    const warn = (event: BeforeUnloadEvent) => {
      event.preventDefault();
      event.returnValue = true;
    };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  const announce = (msg: string) => {
    setLiveMessage(msg);
  };

  const navigate = (to: AppView) => {
    if (saving || rendering) return;
    if (to === "import" && dirty) {
      setErrorBanner("Save your review in the studio before importing another project.");
      return;
    }
    setView(to);
    if (window.innerWidth < 1024) setSidebarOpen(false);
  };

  const loadProject = async (job: string) => {
    if (saving || rendering || (dirty && !(await saveReview()))) return;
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
    if (saving || rendering || (dirty && !(await saveReview()))) return;
    setBusyDemo(true);
    setErrorBanner(null);
    try {
      const data = await api.openSample();
      setProject(data);
      setPastCues([]);
      setFutureCues([]);
      setDirty(false);
      setRenderStatusMsg(null);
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
    setRenderStatusMsg(null);
    setPastCues((prev) => [...prev.slice(-24), project.cues]);
    setFutureCues([]);
    setProject({ ...project, latest_export: undefined, scheduler: undefined, coverage: null, cues: nextCues });
    if (markDirty) setDirty(true);
  };

  const undo = () => {
    if (!project || !pastCues.length) return;
    const prev = pastCues[pastCues.length - 1];
    setPastCues((p) => p.slice(0, -1));
    setFutureCues((f) => [project.cues, ...f]);
    setRenderStatusMsg(null);
    setProject({ ...project, latest_export: undefined, scheduler: undefined, coverage: null, cues: prev });
    setDirty(true);
    announce("Undid cue change.");
  };

  const redo = () => {
    if (!project || !futureCues.length) return;
    const next = futureCues[0];
    setFutureCues((f) => f.slice(1));
    setPastCues((p) => [...p, project.cues]);
    setRenderStatusMsg(null);
    setProject({ ...project, latest_export: undefined, scheduler: undefined, coverage: null, cues: next });
    setDirty(true);
    announce("Redid cue change.");
  };

  const saveReview = async (): Promise<ProjectData | null> => {
    if (!project || saving || rendering) return null;
    setSaving(true);
    setErrorBanner(null);
    try {
      const rows = project.cues.map((c) => ({
        id: c.id,
        text: c.text.trim(),
        review_status: c.review_status || "pending",
        at: c.at,
      }));
      const updated = await api.saveReview(project.job, rows, project.revision, project.phrases.map(p => p.text));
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

  // A structural edit returns a whole project. Persist pending changes first.
  const changeCues = async (apply: (saved: ProjectData) => Promise<ProjectData | null>) => {
    if (saving || rendering || !project) return false;
    const saved = dirty ? await saveReview() : project;
    if (!saved) return false;
    setSaving(true);
    setErrorBanner(null);
    try {
      const updated = await apply(saved);
      if (updated) {
        setProject(updated);
        setPastCues([]);
        setFutureCues([]);
        setDirty(false);
        setRenderStatusMsg(null);
        void refreshMeta();
      }
      return true;
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Could not update the cue.");
      return false;
    } finally {
      setSaving(false);
    }
  };

  const cancelRender = async () => {
    if (!renderJob || cancelling) return;
    setCancelling(true);
    try {
      await api.cancelJob(renderJob);
    } catch (err) {
      setCancelling(false);
      setErrorBanner(err instanceof Error ? err.message : "Could not request cancellation.");
    }
  };

  const handleRender = async (extend = false) => {
    if (!project || saving || rendering) return;
    if (extend && (dirty || !project.latest_export)) {
      setErrorBanner("Generate a standard export for these edits first.");
      return;
    }
    const target = dirty ? await saveReview() : project;
    if (!target) return;
    const approved = target.cues
      .filter((c) => c.review_status === "approved" && c.text.trim())
      .map((c) => ({ id: c.id, text: c.text.trim() }));
    if (!approved.length) {
      setErrorBanner("Approve at least one non-empty cue before generating the described video.");
      return;
    }
    setRendering(true);
    setErrorBanner(null);
    setRenderStatusMsg(extend ? "Preparing the longer copy…" : "Starting synthesis and scheduling…");
    try {
      const started = extend && target.latest_export
        ? await api.extendExport(target.job, target.latest_export.version, target.revision)
        : await api.renderAsync(target.job, approved, voice, rate, target.revision, fitPauses);
      setRenderJob(started.job_id);
      // Wait for each status response before polling again on slower connections.
      for (;;) {
        await new Promise(resolve => window.setTimeout(resolve, 450));
        const st = await api.jobStatus(started.job_id);
        setRenderStatusMsg(st.message);
        if (st.status === "completed") {
          const refreshed = await api.getProject(target.job);
          const exp = refreshed.latest_export;
          if (!exp || !st.result || !("version" in st.result) || exp.version !== st.result.version || (extend && !exp.extended_ready)) {
            throw new Error("The project changed. Reopen it to check the latest export.");
          }
          setProject(refreshed);
          setRenderStatusMsg(extend ? "Extended copy ready. Use its matching captions." :
            `Export ready (${exp.cues.filter(c => c.start != null).length} of ${exp.cues.length} narrated in MP4).`);
          announce(extend ? "Extended copy ready." : "Described video export ready.");
          void refreshMeta();
          return;
        }
        if (st.status === "cancelled") {
          setRenderStatusMsg("Export cancelled. Your review is saved.");
          announce("Export cancelled.");
          return;
        }
        if (st.status === "failed") throw new Error(st.error || st.message);
      }
    } catch (err) {
      setRenderStatusMsg(null);
      setErrorBanner(err instanceof Error ? err.message : "Reopen the project to check the latest export.");
    } finally {
      setRendering(false);
      setRenderJob(null);
      setCancelling(false);
    }
  };

  // Global Ctrl+S / Ctrl+Z / Ctrl+Shift+Z
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (saving || rendering) return;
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
  }, [project, view, pastCues, futureCues, dirty, saving, rendering]);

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
    <div className="h-dvh flex flex-col" style={{ background: "var(--bg-canvas)", color: "var(--text-primary)" }}>
      <div role="status" aria-live="polite" className="sr-only">
        {liveMessage}
      </div>

      {/* Top Workspace Bar */}
      <header
        className="h-[52px] px-2 sm:px-3 border-b flex items-center justify-between gap-1 sm:gap-3 shrink-0"
        style={{ background: "var(--bg-surface)", borderColor: "var(--border-subtle)" }}
      >
        <div className="flex items-center gap-2.5 min-w-0">
          <button
            type="button"
            onClick={() => setSidebarOpen((v) => !v)}
            aria-expanded={sidebarOpen}
            aria-label={sidebarOpen ? "Collapse navigation sidebar" : "Expand navigation sidebar"}
            className="p-1.5 rounded hover:bg-[var(--bg-hover)] cursor-pointer"
            style={{ color: "var(--text-secondary)" }}
          >
            {sidebarOpen ? <PanelLeftClose className="w-4 h-4" /> : <PanelLeftOpen className="w-4 h-4" />}
          </button>

          <button
            type="button"
            onClick={() => navigate("landing")}
            className="cursor-pointer rounded focus-visible:outline-offset-4"
            title="Back to LabCue overview"
          >
            <BrandLogo size={26} />
          </button>

          {project && (
            <div className="hidden lg:flex items-center gap-2 pl-3 ml-1 border-l min-w-0" style={{ borderColor: "var(--border-subtle)" }}>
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
          {dirty && <span className="lg:hidden text-[10px]" style={{color:"var(--accent-warn)"}}>Unsaved</span>}
          {view === "studio" && project && (
            <div className="hidden sm:flex items-center gap-1 mr-1">
              <button
                type="button"
                onClick={undo}
                disabled={saving || rendering || !pastCues.length}
                aria-label="Undo cue edit"
                className="p-1.5 rounded border cursor-pointer disabled:opacity-35"
                style={{ borderColor: "var(--border-subtle)" }}
              >
                <Undo2 className="w-3.5 h-3.5" />
              </button>
              <button
                type="button"
                onClick={redo}
                disabled={saving || rendering || !futureCues.length}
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
            onClick={() => navigate("azure")}
            className="hidden lg:inline-flex items-center gap-1.5 px-2.5 py-1 rounded border text-[11px] font-medium cursor-pointer"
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
              onClick={() => navigate("exports")}
              className="px-3 py-1.5 rounded-md text-xs font-semibold inline-flex items-center gap-1.5 cursor-pointer"
              style={{ background: "var(--accent-primary)", color: "var(--accent-primary-ink)" }}
            >
              <Download className="w-3.5 h-3.5" /> Export
            </button>
          )}
        </div>
      </header>

      {rendering && (
        <div className="px-4 py-2 flex flex-wrap items-center justify-between gap-2 border-b text-xs"
             style={{ background: "var(--bg-surface)", borderColor: "var(--border-subtle)" }}>
          <span role="status">{cancelling ? "Stopping after the current media step…" : renderStatusMsg}</span>
          <button type="button" className="underline cursor-pointer p-1" disabled={!renderJob || cancelling}
                  onClick={() => void cancelRender()}>Cancel export</button>
        </div>
      )}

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
            className="fixed top-[52px] bottom-0 left-0 z-40 lg:static overflow-y-auto w-52 shrink-0 border-r p-2.5 flex flex-col justify-between"
            style={{ background: "var(--bg-surface)", borderColor: "var(--border-subtle)" }}
          >
            <nav className="space-y-1">
              {navItems.map((item) => {
                const active = view === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => navigate(item.id)}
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

        <main className="flex-1 min-w-0 overflow-y-auto" inert={saving || rendering} aria-busy={saving || rendering}>
          {view === "projects" && (
            <ProjectLibraryView
              projects={projects}
              activeJobId={project?.job}
              loading={busyDemo}
              onOpenProject={(job) => void loadProject(job)}
              onOpenSample={() => void handleOpenSample()}
              onGoImport={() => navigate("import")}
              onRename={async (job, title) => {
                if (project?.job === job && dirty && !(await saveReview())) return;
                const updated = await api.renameProject(job, title);
                if (project?.job === job) setProject(updated);
                await refreshMeta();
              }}
              onDuplicate={async (job) => {
                if (project?.job === job && dirty && !(await saveReview())) return;
                await api.duplicateProject(job);
                await refreshMeta();
              }}
              onDelete={async (job) => {
                await api.deleteProject(job);
                if (project?.job === job) { setProject(null); setDirty(false); }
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
                setRenderStatusMsg(null);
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
              fitPauses={fitPauses}
              onFitPauses={setFitPauses}
              onUpdateCues={updateCues}
              onSaveReview={async () => {
                await saveReview();
              }}
              onEditPhrase={(index, text) => {
                if (!project || saving || rendering) return;
                const phrases = project.phrases.map((p, i) => i === index ? { ...p, text, edited: true } : p);
                setProject({ ...project, phrases, latest_export: undefined, scheduler: undefined, coverage: null });
                setRenderStatusMsg(null);
                setDirty(true);
              }}
              onCreateCue={async (at, text) => {
                const ok = await changeCues(p => api.createCue(p.job, at, text, p.revision));
                if (ok) announce("Created cue at playhead.");
                return ok;
              }}
              onDeleteCue={async (cueId) => {
                if (!window.confirm("Delete this cue and its review? This cannot be undone.")) return;
                if (await changeCues(p => api.deleteCue(p.job, cueId, p.revision))) announce("Cue deleted.");
              }}
              onRegenerateCue={async (cueId, provider, forceOverwrite) => {
                let result: Awaited<ReturnType<typeof api.regenerateCue>> | undefined;
                await changeCues(async p => {
                  result = await api.regenerateCue(p.job, cueId, provider, forceOverwrite, p.revision);
                  return result.applied ? result.project : null;
                });
                if (!result) throw new Error("Regeneration cancelled. Review the error above.");
                return result;
              }}
              onRenderVideo={() => handleRender()}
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
              onRender={() => handleRender()}
              onExtend={() => handleRender(true)}
              key={project?.latest_export?.version}
              onGoStudio={() => setView("studio")}
              fitPauses={fitPauses}
              onFitPauses={setFitPauses}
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
