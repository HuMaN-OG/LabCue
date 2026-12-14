import React, { useMemo, useState } from "react";
import {
  CheckCircle2,
  Copy,
  Edit3,
  Film,
  FolderOpen,
  Plus,
  Search,
  Sparkles,
  Trash2,
} from "lucide-react";
import { formatStamp } from "../api";
import type { ProjectSummary } from "../types";

interface ProjectLibraryViewProps {
  projects: ProjectSummary[];
  activeJobId?: string | null;
  loading: boolean;
  onOpenProject: (job: string) => void;
  onOpenSample: () => void;
  onGoImport: () => void;
  onRename: (job: string, title: string) => Promise<void>;
  onDuplicate: (job: string) => Promise<void>;
  onDelete: (job: string) => Promise<void>;
}

export const ProjectLibraryView: React.FC<ProjectLibraryViewProps> = ({
  projects,
  activeJobId,
  loading,
  onOpenProject,
  onOpenSample,
  onGoImport,
  onRename,
  onDuplicate,
  onDelete,
}) => {
  const [query, setQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState<"all" | "exported" | "reviewed" | "ready">("all");
  const [sortBy, setSortBy] = useState<"updated" | "title" | "duration" | "cues">("updated");
  const [renamingId, setRenamingId] = useState<string | null>(null);
  const [renameText, setRenameText] = useState("");
  const [confirmDelete, setConfirmDelete] = useState<ProjectSummary | null>(null);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    const list = projects.filter((p) => {
      if (statusFilter !== "all" && p.status !== statusFilter) return false;
      if (q && !p.title.toLowerCase().includes(q) && !(p.mode || "").toLowerCase().includes(q)) return false;
      return true;
    });
    return [...list].sort((a, b) => {
      if (sortBy === "title") return a.title.localeCompare(b.title);
      if (sortBy === "duration") return (b.duration || 0) - (a.duration || 0);
      if (sortBy === "cues") return b.cue_count - a.cue_count;
      return (b.updated || "").localeCompare(a.updated || "");
    });
  }, [projects, query, statusFilter, sortBy]);

  const submitRename = async (job: string) => {
    const clean = renameText.trim();
    if (!clean) return;
    await onRename(job, clean);
    setRenamingId(null);
  };

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold tracking-tight">Project Library</h1>
          <p className="text-xs mt-0.5" style={{ color: "var(--text-secondary)" }}>
            Saved local projects backed by SQLite catalog and atomic workspace records.
          </p>
        </div>
        <div className="flex items-center gap-2.5">
          <button
            type="button"
            onClick={onOpenSample}
            disabled={loading}
            className="px-3.5 py-2 rounded-md border text-xs font-semibold inline-flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
            style={{ borderColor: "var(--border-strong)", background: "var(--bg-surface)" }}
          >
            <Sparkles className="w-3.5 h-3.5" style={{ color: "var(--accent-warn)" }} /> Open Example
          </button>
          <button
            type="button"
            onClick={onGoImport}
            className="px-4 py-2 rounded-md text-xs font-semibold inline-flex items-center gap-1.5 cursor-pointer"
            style={{ background: "var(--accent-primary)", color: "var(--accent-primary-ink)" }}
          >
            <Plus className="w-3.5 h-3.5" /> Import Video
          </button>
        </div>
      </div>

      {/* Search, filter, sort */}
      <div
        className="flex flex-wrap items-center gap-3 p-3 rounded-lg border"
        style={{ background: "var(--bg-surface)", borderColor: "var(--border-subtle)" }}
      >
        <div className="relative flex-1 min-w-[200px]">
          <Search className="w-3.5 h-3.5 absolute left-3 top-1/2 -translate-y-1/2" style={{ color: "var(--text-muted)" }} />
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search projects by title or mode…"
            aria-label="Search projects"
            className="w-full pl-8 pr-3 py-1.5 rounded-md border text-xs"
            style={{ background: "var(--bg-canvas)", borderColor: "var(--border-subtle)", color: "var(--text-primary)" }}
          />
        </div>

        <label className="inline-flex items-center gap-1.5 text-xs">
          <span style={{ color: "var(--text-secondary)" }}>Status</span>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value as typeof statusFilter)}
            className="px-2.5 py-1.5 rounded-md border text-xs"
            style={{ background: "var(--bg-canvas)", borderColor: "var(--border-subtle)", color: "var(--text-primary)" }}
          >
            <option value="all">All ({projects.length})</option>
            <option value="exported">Exported</option>
            <option value="reviewed">Reviewed</option>
            <option value="ready">Needs Review</option>
          </select>
        </label>

        <label className="inline-flex items-center gap-1.5 text-xs">
          <span style={{ color: "var(--text-secondary)" }}>Sort</span>
          <select
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value as typeof sortBy)}
            className="px-2.5 py-1.5 rounded-md border text-xs"
            style={{ background: "var(--bg-canvas)", borderColor: "var(--border-subtle)", color: "var(--text-primary)" }}
          >
            <option value="updated">Last Modified</option>
            <option value="title">Title</option>
            <option value="duration">Duration</option>
            <option value="cues">Cue Count</option>
          </select>
        </label>
      </div>

      {filtered.length === 0 ? (
        <div
          className="rounded-lg border p-10 text-center space-y-3"
          style={{ background: "var(--bg-surface)", borderColor: "var(--border-subtle)" }}
        >
          <Film className="w-8 h-8 mx-auto" style={{ color: "var(--text-muted)" }} />
          <div className="text-sm font-semibold">
            {projects.length === 0 ? "No saved projects yet" : "No projects match your filter"}
          </div>
          <p className="text-xs max-w-md mx-auto" style={{ color: "var(--text-secondary)" }}>
            Import an MP4 or MOV tutorial to run local scene/OCR/ASR analysis, or load the bundled example project.
          </p>
          <div className="pt-2 flex justify-center gap-2.5">
            <button
              type="button"
              onClick={onOpenSample}
              className="px-3.5 py-2 rounded-md border text-xs font-semibold cursor-pointer"
              style={{ borderColor: "var(--border-strong)", background: "var(--bg-elevated)" }}
            >
              Open Example
            </button>
            <button
              type="button"
              onClick={onGoImport}
              className="px-3.5 py-2 rounded-md text-xs font-semibold cursor-pointer"
              style={{ background: "var(--accent-primary)", color: "var(--accent-primary-ink)" }}
            >
              Import Video
            </button>
          </div>
        </div>
      ) : (
        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {filtered.map((p) => {
            const isActive = p.job === activeJobId;
            return (
              <article
                key={p.job}
                className="rounded-lg border overflow-hidden flex flex-col transition-colors"
                style={{
                  background: "var(--bg-surface)",
                  borderColor: isActive ? "var(--accent-primary)" : "var(--border-subtle)",
                }}
              >
                <div className="relative aspect-video overflow-hidden" style={{ background: "var(--bg-inset)" }}>
                  {p.poster ? (
                    <img src={p.poster} alt={`Thumbnail for ${p.title}`} className="w-full h-full object-cover" />
                  ) : (
                    <div className="w-full h-full flex items-center justify-center">
                      <Film className="w-7 h-7" style={{ color: "var(--text-muted)" }} />
                    </div>
                  )}
                  <div className="absolute top-2 left-2 flex items-center gap-1.5">
                    <span
                      className="px-2 py-0.5 rounded text-[11px] font-medium uppercase tracking-wide"
                      style={{ background: "rgba(12,16,24,0.82)", color: "#EDF2F7" }}
                    >
                      {p.mode || "local"}
                    </span>
                    {p.has_export && (
                      <span
                        className="px-2 py-0.5 rounded text-[11px] font-medium inline-flex items-center gap-1"
                        style={{ background: "rgba(17,107,76,0.92)", color: "#FFFFFF" }}
                      >
                        <CheckCircle2 className="w-3 h-3" /> Exported
                      </span>
                    )}
                  </div>
                  {p.duration != null && (
                    <span
                      className="absolute bottom-2 right-2 px-1.5 py-0.5 rounded font-mono-tech text-[11px]"
                      style={{ background: "rgba(12,16,24,0.85)", color: "#EDF2F7" }}
                    >
                      {formatStamp(p.duration)}
                    </span>
                  )}
                </div>

                <div className="p-4 flex-1 flex flex-col justify-between gap-3">
                  <div className="space-y-1.5">
                    {renamingId === p.job ? (
                      <form
                        onSubmit={(e) => {
                          e.preventDefault();
                          void submitRename(p.job);
                        }}
                        className="flex gap-1.5"
                      >
                        <input
                          value={renameText}
                          onChange={(e) => setRenameText(e.target.value)}
                          maxLength={120}
                          autoFocus
                          aria-label="New project title"
                          className="flex-1 px-2 py-1 rounded border text-xs"
                          style={{ background: "var(--bg-canvas)", borderColor: "var(--border-strong)" }}
                        />
                        <button
                          type="submit"
                          className="px-2.5 py-1 rounded text-xs font-semibold cursor-pointer"
                          style={{ background: "var(--accent-primary)", color: "var(--accent-primary-ink)" }}
                        >
                          Save
                        </button>
                      </form>
                    ) : (
                      <h2 className="text-sm font-semibold truncate" title={p.title}>
                        {p.title}
                      </h2>
                    )}

                    <div className="flex items-center justify-between text-[11px]" style={{ color: "var(--text-secondary)" }}>
                      <span className="font-mono-tech">
                        {p.cue_count} cues · {p.approved_count} approved
                      </span>
                      <span>{p.updated}</span>
                    </div>
                  </div>

                  <div className="flex items-center justify-between pt-2 border-t" style={{ borderColor: "var(--border-subtle)" }}>
                    <button
                      type="button"
                      onClick={() => onOpenProject(p.job)}
                      className="px-3 py-1.5 rounded-md text-xs font-semibold inline-flex items-center gap-1.5 cursor-pointer"
                      style={{ background: "var(--accent-primary)", color: "var(--accent-primary-ink)" }}
                    >
                      <FolderOpen className="w-3.5 h-3.5" /> Open
                    </button>
                    <div className="flex items-center gap-1">
                      <button
                        type="button"
                        onClick={() => {
                          setRenamingId(p.job);
                          setRenameText(p.title);
                        }}
                        title="Rename project"
                        aria-label={`Rename ${p.title}`}
                        className="p-1.5 rounded hover:bg-[var(--bg-hover)] cursor-pointer"
                        style={{ color: "var(--text-secondary)" }}
                      >
                        <Edit3 className="w-3.5 h-3.5" />
                      </button>
                      <button
                        type="button"
                        onClick={() => void onDuplicate(p.job)}
                        title="Duplicate project"
                        aria-label={`Duplicate ${p.title}`}
                        className="p-1.5 rounded hover:bg-[var(--bg-hover)] cursor-pointer"
                        style={{ color: "var(--text-secondary)" }}
                      >
                        <Copy className="w-3.5 h-3.5" />
                      </button>
                      <button
                        type="button"
                        onClick={() => setConfirmDelete(p)}
                        title="Delete project"
                        aria-label={`Delete ${p.title}`}
                        className="p-1.5 rounded hover:bg-[var(--bg-hover)] cursor-pointer"
                        style={{ color: "var(--accent-danger)" }}
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>
                </div>
              </article>
            );
          })}
        </div>
      )}

      {confirmDelete && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="delete-modal-title"
          className="fixed inset-0 z-50 flex items-center justify-center p-4"
          style={{ background: "rgba(0,0,0,0.65)" }}
        >
          <div
            className="max-w-md w-full rounded-lg border p-5 space-y-4"
            style={{ background: "var(--bg-surface)", borderColor: "var(--border-strong)" }}
          >
            <h2 id="delete-modal-title" className="text-base font-bold">Delete project?</h2>
            <p className="text-xs leading-relaxed" style={{ color: "var(--text-secondary)" }}>
              This permanently removes <strong>{confirmDelete.title}</strong>, its uploaded video, evidence frames,
              and exported files from local storage.
            </p>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setConfirmDelete(null)}
                className="px-3.5 py-1.5 rounded-md border text-xs font-semibold cursor-pointer"
                style={{ borderColor: "var(--border-subtle)" }}
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={() => {
                  const target = confirmDelete;
                  setConfirmDelete(null);
                  void onDelete(target.job);
                }}
                className="px-3.5 py-1.5 rounded-md text-xs font-semibold cursor-pointer"
                style={{ background: "var(--accent-danger)", color: "var(--accent-primary-ink)" }}
              >
                Delete Permanently
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
