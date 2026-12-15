import { FrameEvidence } from "./FrameEvidence";
import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  Check,
  ChevronLeft,
  ChevronRight,
  Columns2,
  Download,
  Loader2,
  Maximize2,
  Pause,
  Play,
  Plus,
  RefreshCw,
  Save,
  Search,
  SkipBack,
  SkipForward,
  Subtitles,
  Trash2,
  Volume2,
  VolumeX,
  X,
} from "lucide-react";
import { api, formatStamp } from "../api";
import { Timeline } from "./Timeline";
import type {
  CloudStatus,
  Cue,
  ProjectData,
  ReviewStatus,
  VoiceOption,
  WaveformResponse,
} from "../types";

interface StudioViewProps {
  project: ProjectData | null;
  cloudStatus: CloudStatus | null;
  voice: string;
  rate: number;
  fitPauses: boolean;
  onFitPauses: (fit: boolean) => void;
  onVoiceChange: (v: string) => void;
  onRateChange: (r: number) => void;
  onUpdateCues: (cues: Cue[], markDirty?: boolean) => void;
  onSaveReview: () => Promise<void>;
  onCreateCue: (at: number, text: string) => Promise<boolean>;
  onEditPhrase: (index: number, text: string) => void;
  onDeleteCue: (cueId: number) => Promise<void>;
  onRegenerateCue: (cueId: number, provider: "local" | "foundry", forceOverwrite: boolean) => Promise<{
    applied: boolean;
    human_protected: boolean;
    proposed_text: string;
    provider: string;
  }>;
  onRenderVideo: () => Promise<void>;
  onGoProjects: () => void;
  onGoExports: () => void;
  onAnnounce: (msg: string) => void;
  saving: boolean;
  rendering: boolean;
  renderStatusMsg: string | null;
}

export const StudioView: React.FC<StudioViewProps> = ({
  project,
  cloudStatus,
  voice,
  rate,
  onVoiceChange,
  onRateChange,
  fitPauses,
  onFitPauses,
  onUpdateCues,
  onSaveReview,
  onCreateCue,
  onEditPhrase,
  onDeleteCue,
  onRegenerateCue,
  onRenderVideo,
  onGoProjects,
  onGoExports,
  onAnnounce,
  saving,
  rendering,
  renderStatusMsg,
}) => {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const previewAudioRef = useRef<HTMLAudioElement | null>(null);

  const [useDescribed, setUseDescribed] = useState(false);
  const [playing, setPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [muted, setMuted] = useState(false);
  const [volume, setVolume] = useState(1);
  const [speed, setSpeed] = useState(1);
  const [captionsOn, setCaptionsOn] = useState(true);
  const [videoError, setVideoError] = useState<string | null>(null);

  const [waveform, setWaveform] = useState<WaveformResponse | null>(null);
  const [selectedCueId, setSelectedCueId] = useState<number | null>(null);
  const [query, setQuery] = useState("");
  const [searchOpen, setSearchOpen] = useState(false);
  const [filterStatus, setFilterStatus] = useState<"all" | ReviewStatus | "conflicts" | "uncertain">("all");
  const [zoomEvidence, setZoomEvidence] = useState(false);
  const [compareMode, setCompareMode] = useState<"side" | "after" | "before">("side");

  const [previewInfo, setPreviewInfo] = useState<Record<number, { duration: number; provider: string; url: string; key: string }>>({});
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [previewingId, setPreviewingId] = useState<number | null>(null);
  const [regenConfirm, setRegenConfirm] = useState<{ cueId: number; proposed: string; provider: string } | null>(null);

  const [showAddCue, setShowAddCue] = useState(false);
  const [newCueText, setNewCueText] = useState("");
  const [creatingCue, setCreatingCue] = useState(false);

  // Load waveform & strips when project opens
  useEffect(() => {
    setUseDescribed(false);
    setCurrentTime(0);
    setFilterStatus("all");
    setQuery("");
    setSearchOpen(false);
    setZoomEvidence(false);
    setPlaying(false);
    setVideoError(null);
    setRegenConfirm(null);
    setPreviewError(null);
    if (!project) {
      setWaveform(null);
      setSelectedCueId(null);
      return;
    }
    setSelectedCueId(project.cues[0]?.id ?? null);
    api.waveform(project.job).then(setWaveform).catch(() => setWaveform(null));
  }, [project?.job]);

  // Keep selectedCueId valid if cues change
  useEffect(() => {
    if (!project?.cues.length) {
      setSelectedCueId(null);
      return;
    }
    if (selectedCueId == null || !project.cues.some((c) => c.id === selectedCueId)) {
      setSelectedCueId(project.cues[0].id);
    }
  }, [project?.cues]);

  // Sync captions track visibility
  useEffect(() => {
    const v = videoRef.current;
    if (!v) return;
    for (let i = 0; i < v.textTracks.length; i++) {
      v.textTracks[i].mode = captionsOn ? "showing" : "hidden";
    }
  }, [captionsOn, useDescribed, project?.latest_export?.version]);

  useEffect(() => {
    if (!project?.latest_export) setUseDescribed(false);
  }, [project?.latest_export]);

  const previewKey = (cue: Cue) => JSON.stringify([project?.job, cue.text, voice, rate]);
  const matchingPreview = (cue: Cue) => previewInfo[cue.id]?.key === previewKey(cue) ? previewInfo[cue.id] : null;

  // Detect speech overlap / gap warning for a cue
  const getConflictInfo = (cue: Cue): string | null => {
    if (!project) return null;
    const protectedSpans = [...project.phrases, ...(project.busy || [])];
    const preview = matchingPreview(cue);
    const estLen = preview ? preview.duration : Math.max(1.2, cue.text.trim().split(/\s+/).length / 2.6);
    const inSpeech = protectedSpans.some((s) => cue.at >= s.start - 0.2 && cue.at <= s.end + 0.2);
    if (inSpeech) {
      return `Cue marker falls near active speech. The scheduler will defer up to 8s or keep text-only if no ${estLen.toFixed(1)}s gap fits.`;
    }
    if (cue.at + estLen > project.duration) {
      return `Estimated narration (${estLen.toFixed(1)}s) extends past video end.`;
    }
    return null;
  };

  const filteredCues = useMemo(() => {
    if (!project) return [];
    const term = query.trim().toLowerCase();
    return project.cues.filter((c) => {
      if (term) {
        const speech = project.phrases.filter(p => p.end >= c.at - 4 && p.start <= c.at + 4).map(p => p.text);
        const context = [c.text, ...c.ocr_after ?? [], ...c.ocr_before ?? [], ...speech];
        if (!context.some(line => line.toLowerCase().includes(term))) return false;
      }
      if (filterStatus === "all") return true;
      if (filterStatus === "uncertain") return c.alignment_confidence === "limited" || c.classification === "uncertain";
      if (filterStatus === "conflicts") return Boolean(getConflictInfo(c));
      return (c.review_status || "pending") === filterStatus;
    });
  }, [project?.cues, project?.phrases, project?.busy, filterStatus, query, previewInfo, rate, voice]);

  const activeCue = useMemo(() => {
    if (!project) return null;
    return filteredCues.find((c) => c.id === selectedCueId) ?? filteredCues[0] ?? null;
  }, [filteredCues, selectedCueId]);

  const activeIndex = project ? filteredCues.findIndex((c) => c.id === activeCue?.id) : -1;

  const seekTo = (t: number) => {
    const v = videoRef.current;
    if (!v) return;
    v.currentTime = Math.max(0, Math.min(project?.duration || 0, t));
    setCurrentTime(v.currentTime);
  };

  const togglePlay = () => {
    const v = videoRef.current;
    if (!v) return;
    if (v.paused) {
      v.play().catch(() => {});
    } else {
      v.pause();
    }
  };

  // Studio keyboard shortcuts (when not typing inside input/textarea/select)
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
      if (!project || saving || rendering || e.ctrlKey || e.metaKey || e.altKey) return;
      if (e.key === " " && ["BUTTON", "SUMMARY", "A"].includes(tag)) return;
      if (e.key === " " || e.key.toLowerCase() === "k") {
        e.preventDefault();
        togglePlay();
      } else if (e.key.toLowerCase() === "j") {
        e.preventDefault();
        seekTo(currentTime - 5);
      } else if (e.key.toLowerCase() === "l") {
        e.preventDefault();
        seekTo(currentTime + 5);
      } else if (e.key.toLowerCase() === "c" && useDescribed && project.latest_export) {
        setCaptionsOn((v) => !v);
      } else if (e.key.toLowerCase() === "a" && activeCue?.text.trim()) {
        updateCueField(activeCue.id, { review_status: "approved" });
      } else if (e.key.toLowerCase() === "r" && activeCue) {
        updateCueField(activeCue.id, { review_status: "rejected" });
      } else if (e.key === "]" && filteredCues.length) {
        const next = filteredCues[Math.min(filteredCues.length - 1, activeIndex + 1)];
        if (next) {
          setSelectedCueId(next.id);
          seekTo(next.at);
        }
      } else if (e.key === "[" && filteredCues.length) {
        const prev = filteredCues[Math.max(0, activeIndex - 1)];
        if (prev) {
          setSelectedCueId(prev.id);
          seekTo(prev.at);
        }
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [project, currentTime, activeCue, activeIndex, filteredCues, saving, rendering, useDescribed]);

  if (!project) {
    return (
      <div className="p-10 max-w-xl mx-auto text-center space-y-4">
        <h1 className="text-xl font-bold">No project open in Studio</h1>
        <p className="text-xs" style={{ color: "var(--text-secondary)" }}>
          Open a saved project, import a tutorial video, or load the bundled worked example.
        </p>
        <button
          type="button"
          onClick={onGoProjects}
          className="px-4 py-2 rounded-md text-xs font-semibold cursor-pointer"
          style={{ background: "var(--accent-primary)", color: "var(--accent-primary-ink)" }}
        >
          Open Project Library
        </button>
      </div>
    );
  }

  const updateCueField = (id: number, patch: Partial<Cue>) => {
    if (patch.text !== undefined) { setPreviewError(null); setRegenConfirm(null); }
    const next = project.cues.map((c) => {
      if (c.id !== id) return c;
      const edited = patch.text !== undefined && patch.text !== c.text ? true : c.human_edited;
      return { ...c, ...patch, human_edited: edited };
    });
    onUpdateCues(next, true);
  };

  const handlePreview = async (cue: Cue) => {
    if (!cue.text.trim()) return;
    setPreviewError(null);
    setPreviewingId(cue.id);
    try {
      const ttsMode: "local" | "azure" =
        project.mode === "azure" || project.providers?.tts === "azure"
          ? "azure"
          : "local";
      const res = await api.previewCue(project.job, cue.id, cue.text, ttsMode, voice, rate);
      setPreviewInfo((prev) => ({ ...prev, [cue.id]: { ...res, key: previewKey(cue) } }));
      if (previewAudioRef.current) {
        previewAudioRef.current.src = res.url;
        await previewAudioRef.current.play();
      }
      onAnnounce(`Preview ready (${res.duration}s via ${res.provider}).`);
    } catch (err) {
      const message = err instanceof Error ? err.message : "Preview failed.";
      setPreviewError(message);
      onAnnounce(message);
    } finally {
      setPreviewingId(null);
    }
  };

  const handleRegenerate = async (cue: Cue, provider: "local" | "foundry") => {
    try {
      const res = await onRegenerateCue(cue.id, provider, false);
      if (res.human_protected) {
        setRegenConfirm({ cueId: cue.id, proposed: res.proposed_text, provider: res.provider });
      }
    } catch (err) {
      onAnnounce(err instanceof Error ? err.message : "Regeneration failed.");
    }
  };

  const videoSrc =
    useDescribed && project.latest_export
      ? `/api/${project.job}/exports/${project.latest_export.version}/described.mp4`
      : `/api/${project.job}/media/source.mp4`;

  const approvedCount = project.cues.filter((c) => c.review_status === "approved" && c.text.trim()).length;
  const azureVoice = project.mode === "azure" || project.providers?.tts === "azure";
  const voices: VoiceOption[] = cloudStatus?.voices?.length
    ? cloudStatus.voices
    : [{ id: "en-US-JennyNeural", label: "Jenny (US English)" }];

  return (
    <div className="flex flex-col lg:h-[calc(100vh-52px)] lg:min-h-[760px]">
      <audio ref={previewAudioRef} className="hidden" />

      {/* Main Split: Video Stage + Right Inspector */}
      <div className="lg:flex-1 min-h-0 grid grid-cols-1 lg:grid-cols-12">
        {/* Central Video Stage */}
        <div className="lg:col-span-7 xl:col-span-8 flex flex-col min-w-0 min-h-0 border-r" style={{ borderColor: "var(--border-subtle)" }}>
          {/* Version Switch & Coverage Bar */}
          <div
            className="px-4 py-2 border-b flex flex-wrap items-center justify-between gap-2 text-xs"
            style={{ background: "var(--bg-surface)", borderColor: "var(--border-subtle)" }}
          >
            <div className="inline-flex rounded-md p-0.5 border" style={{ background: "var(--bg-canvas)", borderColor: "var(--border-subtle)" }}>
              <button
                type="button"
                aria-pressed={!useDescribed}
                onClick={() => setUseDescribed(false)}
                className="px-3 py-1 rounded text-xs font-semibold cursor-pointer"
                style={{
                  background: !useDescribed ? "var(--bg-elevated)" : "transparent",
                  color: !useDescribed ? "var(--text-primary)" : "var(--text-secondary)",
                }}
              >
                Original
              </button>
              <button
                type="button"
                aria-pressed={useDescribed}
                disabled={!project.latest_export}
                onClick={() => setUseDescribed(true)}
                className="px-3 py-1 rounded text-xs font-semibold cursor-pointer disabled:opacity-45"
                style={{
                  background: useDescribed ? "var(--accent-primary)" : "transparent",
                  color: useDescribed ? "var(--accent-primary-ink)" : "var(--text-secondary)",
                }}
              >
                With Descriptions
              </button>
            </div>

            <div className="flex items-center gap-3 text-[11px]" style={{ color: "var(--text-secondary)" }}>
              {project.coverage && (
                <span className="font-mono-tech">
                  Written: {project.coverage.written_percent ?? "N/A"}% · Spoken: {project.coverage.spoken_percent ?? "N/A"}%
                </span>
              )}
              {project.latest_export && (
                <button
                  type="button"
                  onClick={onGoExports}
                  className="inline-flex items-center gap-1 font-semibold hover:underline cursor-pointer"
                  style={{ color: "var(--accent-primary)" }}
                >
                  <Download className="w-3.5 h-3.5" /> View Exports
                </button>
              )}
            </div>
          </div>

          {/* Video Viewport */}
          <div className="lg:flex-1 min-h-0 flex flex-col justify-center p-3 overflow-hidden" style={{ background: "var(--bg-inset)" }}>
            <div className="relative w-full h-full max-h-full flex items-center justify-center">
              <video
                ref={videoRef}
                key={videoSrc}
                src={videoSrc}
                poster={`/api/${project.job}/media/poster.jpg`}
                playsInline
                preload="metadata"
                onTimeUpdate={() => setCurrentTime(videoRef.current?.currentTime || 0)}
                onPlay={() => setPlaying(true)}
                onPause={() => setPlaying(false)}
                onEnded={() => setPlaying(false)}
                onError={() => setVideoError("Could not decode video stream in browser.")}
                onClick={togglePlay}
                className="w-full lg:w-auto max-h-full max-w-full rounded-md bg-black aspect-video cursor-pointer"
                aria-label={`${project.title} video preview`}
              >
                {useDescribed && project.latest_export && (
                  <track
                    kind="captions"
                    label="English captions & audio descriptions"
                    srcLang="en"
                    src={`/api/${project.job}/exports/${project.latest_export.version}/captions.vtt`}
                    default
                  />
                )}
              </video>
              {videoError && (
                <div className="absolute inset-0 flex items-center justify-center bg-black/75 text-xs text-red-300 p-4 text-center">
                  {videoError}
                </div>
              )}
            </div>
          </div>

          {/* Custom Accessible Video Transport Controls */}
          <div
            className="px-4 py-2 border-t flex flex-wrap items-center justify-between gap-3 text-xs"
            style={{ background: "var(--bg-surface)", borderColor: "var(--border-subtle)" }}
          >
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={() => seekTo(currentTime - 5)}
                aria-label="Seek back 5 seconds"
                className="p-1.5 rounded hover:bg-[var(--bg-hover)] cursor-pointer"
              >
                <SkipBack className="w-4 h-4" />
              </button>
              <button
                type="button"
                onClick={togglePlay}
                aria-label={playing ? "Pause video" : "Play video"}
                className="px-3 py-1.5 rounded-md font-semibold inline-flex items-center gap-1.5 cursor-pointer"
                style={{ background: "var(--accent-primary)", color: "var(--accent-primary-ink)" }}
              >
                {playing ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5 fill-current" />}
                <span>{playing ? "Pause" : "Play"}</span>
              </button>
              <button
                type="button"
                onClick={() => seekTo(currentTime + 5)}
                aria-label="Seek forward 5 seconds"
                className="p-1.5 rounded hover:bg-[var(--bg-hover)] cursor-pointer"
              >
                <SkipForward className="w-4 h-4" />
              </button>
              <span className="font-mono-tech text-xs ml-2">
                {formatStamp(currentTime)} <span style={{ color: "var(--text-muted)" }}>/ {formatStamp(project.duration)}</span>
              </span>
            </div>

            <div className="flex items-center gap-2.5">
              <button
                type="button"
                onClick={() => {
                  const next = !muted;
                  setMuted(next);
                  if (videoRef.current) videoRef.current.muted = next;
                }}
                aria-label={muted ? "Unmute" : "Mute"}
                className="p-1.5 rounded hover:bg-[var(--bg-hover)] cursor-pointer"
              >
                {muted ? <VolumeX className="w-4 h-4" /> : <Volume2 className="w-4 h-4" />}
              </button>
              <input
                type="range"
                min={0}
                max={1}
                step={0.05}
                value={muted ? 0 : volume}
                aria-label="Volume"
                onChange={(e) => {
                  const val = Number(e.target.value);
                  setVolume(val);
                  setMuted(val === 0);
                  if (videoRef.current) {
                    videoRef.current.volume = val;
                    videoRef.current.muted = val === 0;
                  }
                }}
                className="w-20 accent-[var(--accent-primary)]"
              />
              <select
                value={speed}
                aria-label="Playback speed"
                onChange={(e) => {
                  const s = Number(e.target.value);
                  setSpeed(s);
                  if (videoRef.current) videoRef.current.playbackRate = s;
                }}
                className="px-2 py-1 rounded border text-[11px] font-mono-tech"
                style={{ background: "var(--bg-canvas)", borderColor: "var(--border-subtle)" }}
              >
                {[0.75, 1, 1.25, 1.5, 2].map((s) => (
                  <option key={s} value={s}>{s}x</option>
                ))}
              </select>
              <button
                type="button"
                disabled={!useDescribed || !project.latest_export}
                title={useDescribed ? "Toggle captions" : "Captions are available with the described export"}
                aria-pressed={useDescribed && captionsOn}
                onClick={() => setCaptionsOn((v) => !v)}
                aria-label="Toggle captions track"
                className="p-1.5 rounded border cursor-pointer"
                style={{
                  borderColor: useDescribed && captionsOn ? "var(--accent-primary)" : "var(--border-subtle)",
                  color: useDescribed && captionsOn ? "var(--accent-primary)" : "var(--text-secondary)",
                }}
              >
                <Subtitles className="w-4 h-4" />
              </button>
              <button
                type="button"
                onClick={() => videoRef.current?.requestFullscreen?.()}
                aria-label="Fullscreen video"
                className="p-1.5 rounded hover:bg-[var(--bg-hover)] cursor-pointer"
              >
                <Maximize2 className="w-4 h-4" />
              </button>
            </div>
          </div>

          {project.providers?.fallback_notice && (
            <p role="status" className="px-4 py-2 text-xs" style={{ color: "var(--accent-warn)" }}>
              {project.providers.fallback_notice}
            </p>
          )}
          {/* Transcript timing stays tied to the source. */}
          <details className="border-t text-xs" style={{ background: "var(--bg-surface)", borderColor: "var(--border-subtle)" }}>
            <summary className="px-4 py-2 font-semibold cursor-pointer select-none" style={{ color: "var(--text-secondary)" }}>
              Instructor Transcript ({project.phrases.length} segments) · Review text
            </summary>
            <div className="px-4 pb-3 lg:max-h-32 overflow-y-auto space-y-1">
              {project.phrases.length ? (
                project.phrases.map((p, idx) => (
                  <div key={idx} className="flex gap-2 items-center py-0.5">
                    <button type="button" onClick={() => seekTo(p.start)}
                      aria-label={"Seek to " + formatStamp(p.start)}
                      className="font-mono-tech shrink-0 text-left cursor-pointer hover:underline"
                      style={{ color: "var(--accent-audio)" }}>
                      {formatStamp(p.start)}
                      {p.edited && <span className="block text-[10px]">Edited</span>}
                    </button>
                    <input value={p.text} maxLength={2000}
                      aria-label={"Transcript segment " + (idx + 1)}
                      aria-invalid={!p.text.trim()}
                      onChange={e => onEditPhrase(idx, e.target.value)}
                      className="w-full min-w-0 text-xs px-2 py-1.5 rounded border"
                      style={{ background: "var(--bg-inset)", borderColor: p.text.trim() ? "var(--border-strong)" : "var(--accent-danger)" }} />
                  </div>
                ))
              ) : (
                <p style={{ color: "var(--text-muted)" }}>
                  No spoken phrases transcribed. Audible busy intervals ({project.busy.length}) are still protected on the timeline.
                </p>
              )}
            </div>
          </details>
        </div>

        {/* Right Cue Inspector */}
        <aside
          aria-label="Narration cue inspector"
          className="lg:col-span-5 xl:col-span-4 flex flex-col min-w-0 min-h-0"
          style={{ background: "var(--bg-surface)" }}
        >
          {/* Inspector Header & Filters */}
          <div className="px-4 py-2.5 border-b space-y-2" style={{ borderColor: "var(--border-subtle)" }}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <h2 className="text-sm font-bold">Cue Inspector</h2>
                <span className="font-mono-tech text-[11px] px-1.5 py-0.5 rounded" style={{ background: "var(--bg-elevated)", color: "var(--text-secondary)" }}>
                  {project.cues.length} total · {approvedCount} approved
                </span>
              </div>
              <div className="flex items-center gap-1">
              <button type="button" className="cursor-pointer rounded p-1.5" aria-label="Search cues"
                aria-expanded={searchOpen} onClick={() => { setSearchOpen(!searchOpen); setQuery(""); }}>
                <Search className="w-3.5 h-3.5" />
              </button>
              <button
                type="button"
                onClick={() => {
                  setShowAddCue((v) => !v);
                  setNewCueText("");
                }}
                className="px-2.5 py-1 rounded border text-[11px] font-semibold inline-flex items-center gap-1 cursor-pointer"
                style={{ borderColor: "var(--border-strong)", background: "var(--bg-elevated)" }}
              >
                <Plus className="w-3 h-3" /> Add Cue
              </button>
              </div>
            </div>

            {searchOpen && (
              <div className="flex items-center gap-2 text-[11px]">
                <input autoFocus type="search" className="min-w-0 flex-1 rounded px-2 py-1 border"
                  style={{background: "var(--bg-canvas)", borderColor: "var(--border-strong)"}}
                  aria-label="Find cue text, OCR or nearby speech" placeholder="Find text, OCR or nearby speech"
                  value={query} onChange={e => setQuery(e.target.value)}
                  onKeyDown={e => { if (e.key === "Escape") {setQuery(""); setSearchOpen(false);} }} />
                <span aria-live="polite">{filteredCues.length} found</span>
              </div>
            )}

            {showAddCue && (
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  setCreatingCue(true);
                  try {
                    if (!(await onCreateCue(currentTime, newCueText))) return;
                    setShowAddCue(false);
                    setFilterStatus("all");
                    setQuery("");
                    setNewCueText("");
                  } finally {
                    setCreatingCue(false);
                  }
                }}
                className="p-2.5 rounded-md border space-y-2"
                style={{ background: "var(--bg-canvas)", borderColor: "var(--accent-primary)" }}
              >
                <div className="flex items-center justify-between text-[11px]">
                  <span>New cue at playhead <strong className="font-mono-tech">{formatStamp(currentTime)}</strong></span>
                  <button type="button" onClick={() => setShowAddCue(false)} className="cursor-pointer" aria-label="Close add cue form">
                    <X className="w-3.5 h-3.5" />
                  </button>
                </div>
                <input
                  value={newCueText}
                  onChange={(e) => setNewCueText(e.target.value)}
                  maxLength={240}
                  placeholder="Optional description (leave blank for OCR template)…"
                  className="w-full px-2.5 py-1.5 rounded border text-xs"
                  style={{ background: "var(--bg-surface)", borderColor: "var(--border-subtle)" }}
                />
                <button
                  type="submit"
                  disabled={creatingCue}
                  className="px-3 py-1 rounded text-xs font-semibold cursor-pointer disabled:opacity-50"
                  style={{ background: "var(--accent-primary)", color: "var(--accent-primary-ink)" }}
                >
                  {creatingCue ? "Capturing Frames…" : "Capture & Create Cue"}
                </button>
              </form>
            )}

            <div className="flex flex-wrap gap-1">
              {(["all", "pending", "approved", "rejected", "conflicts", "uncertain"] as const).map((st) => (
                <button
                  key={st}
                  type="button"
                  aria-pressed={filterStatus === st}
                  onClick={() => setFilterStatus(st)}
                  className="px-2 py-0.5 rounded text-[11px] font-medium capitalize cursor-pointer border"
                  style={{
                    background: filterStatus === st ? "var(--bg-elevated)" : "transparent",
                    borderColor: filterStatus === st ? "var(--accent-primary)" : "var(--border-subtle)",
                    color: filterStatus === st ? "var(--text-primary)" : "var(--text-secondary)",
                  }}
                >
                  {st.charAt(0).toUpperCase() + st.slice(1)}
                </button>
              ))}
            </div>
          </div>

          {/* Cue Selector Strip */}
          <div className="px-4 py-2 border-b flex items-center gap-1.5 overflow-x-auto" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-canvas)" }}>
            {filteredCues.map((c) => {
              const sel = c.id === activeCue?.id;
              const status = c.review_status || "pending";
              const dotColor =
                status === "approved"
                  ? "var(--accent-primary)"
                  : status === "rejected"
                  ? "var(--accent-danger)"
                  : "var(--accent-warn)";
              return (
                <button
                  key={c.id}
                  type="button"
                  onClick={() => {
                    setSelectedCueId(c.id);
                    seekTo(c.at);
                  }}
                  className="px-2.5 py-1 rounded border font-mono-tech text-[11px] shrink-0 inline-flex items-center gap-1.5 cursor-pointer"
                  style={{
                    background: sel ? "var(--bg-elevated)" : "var(--bg-surface)",
                    borderColor: sel ? "var(--accent-primary)" : "var(--border-subtle)",
                  }}
                >
                  <span className="w-2 h-2 rounded-full" style={{ background: dotColor }} />
                  #{c.id} · {formatStamp(c.at)}
                </button>
              );
            })}
            {!filteredCues.length && (
              <span className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                No matching cues.{" "}
                <button className="cursor-pointer underline" onClick={() => { setQuery(""); setFilterStatus("all"); }}>Clear filters</button>
              </span>
            )}
          </div>

          {/* Active Cue Editor */}
          <div className="lg:flex-1 min-h-0 lg:overflow-y-auto p-3 space-y-2.5">
            {activeCue ? (
              <>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="font-mono-tech text-xs font-bold">Cue #{activeCue.id}</span>
                    <input
                      type="number"
                      step={0.25}
                      min={0}
                      max={project.duration}
                      value={activeCue.at}
                      aria-label="Cue timestamp in seconds"
                      onChange={(e) => {
                        const val = Number(e.target.value);
                        if (Number.isFinite(val)) {
                          updateCueField(activeCue.id, { at: Math.max(0, Math.min(project.duration, val)) });
                        }
                      }}
                      className="w-20 px-2 py-0.5 rounded border font-mono-tech text-xs"
                      style={{ background: "var(--bg-canvas)", borderColor: "var(--border-subtle)" }}
                    />
                    <span className="text-[11px]" style={{ color: "var(--text-muted)" }}>sec</span>
                  </div>

                  <div className="flex items-center gap-1">
                    <button
                      type="button"
                      disabled={activeIndex <= 0}
                      onClick={() => {
                        const p = filteredCues[activeIndex - 1];
                        if (p) {
                          setSelectedCueId(p.id);
                          seekTo(p.at);
                        }
                      }}
                      aria-label="Previous cue"
                      className="p-1 rounded border cursor-pointer disabled:opacity-40"
                      style={{ borderColor: "var(--border-subtle)" }}
                    >
                      <ChevronLeft className="w-3.5 h-3.5" />
                    </button>
                    <button
                      type="button"
                      disabled={activeIndex < 0 || activeIndex >= filteredCues.length - 1}
                      onClick={() => {
                        const n = filteredCues[activeIndex + 1];
                        if (n) {
                          setSelectedCueId(n.id);
                          seekTo(n.at);
                        }
                      }}
                      aria-label="Next cue"
                      className="p-1 rounded border cursor-pointer disabled:opacity-40"
                      style={{ borderColor: "var(--border-subtle)" }}
                    >
                      <ChevronRight className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>

                {/* Before / After Evidence Frames */}
                {activeCue.before && activeCue.after && (
                  <div className="space-y-1.5">
                    <div className="flex items-center justify-between text-[11px]">
                      <span className="font-semibold inline-flex items-center gap-1" style={{ color: "var(--text-secondary)" }}>
                        <Columns2 className="w-3.5 h-3.5" /> Visual Evidence
                      </span>
                      <div className="inline-flex gap-1">
                        {(["side", "before", "after"] as const).map((m) => (
                          <button
                            key={m}
                            type="button"
                            aria-pressed={compareMode === m}
                            onClick={() => setCompareMode(m)}
                            className="px-1.5 py-0.5 rounded capitalize border cursor-pointer"
                            style={{
                              borderColor: compareMode === m ? "var(--accent-primary)" : "var(--border-subtle)",
                              color: compareMode === m ? "var(--accent-primary)" : "var(--text-muted)",
                            }}
                          >
                            {m === "side" ? "Split" : m}
                          </button>
                        ))}
                      </div>
                    </div>

                    {activeCue.region && (
                      <button type="button" className="text-xs font-semibold underline underline-offset-2 cursor-pointer"
                        aria-pressed={zoomEvidence} onClick={() => setZoomEvidence(!zoomEvidence)}>
                        {zoomEvidence ? "Show full frames" : "Zoom to change"}
                      </button>
                    )}
                    <div className={compareMode === "side" ? "grid grid-cols-2 gap-2" : ""}>
                      {(compareMode === "side" || compareMode === "before") && (
                        <figure className="rounded border overflow-hidden" style={{ borderColor: "var(--border-subtle)" }}>
                          <FrameEvidence job={project.job} cue={activeCue} side="before" zoom={zoomEvidence} />
                          <figcaption className="px-2 py-0.5 text-[10px]" style={{ color: "var(--text-muted)", background: "var(--bg-canvas)" }}>
                            Before
                          </figcaption>
                        </figure>
                      )}
                      {(compareMode === "side" || compareMode === "after") && (
                        <figure className="rounded border overflow-hidden" style={{ borderColor: "var(--accent-primary)" }}>
                          <FrameEvidence job={project.job} cue={activeCue} side="after" zoom={zoomEvidence} />
                          <figcaption className="px-2 py-0.5 text-[10px]" style={{ color: "var(--accent-primary)", background: "var(--bg-canvas)" }}>
                            After ({formatStamp(activeCue.at)})
                          </figcaption>
                        </figure>
                      )}
                    </div>
                  </div>
                )}

                {/* Explainable AI Evidence */}
                <div className="rounded-md border p-3 space-y-2 text-[11px]" style={{ background: "var(--bg-canvas)", borderColor: "var(--border-subtle)" }}>
                  <div className="flex flex-wrap items-center justify-between gap-1">
                    <span className="font-semibold uppercase tracking-wide" style={{ color: "var(--text-secondary)" }}>
                      {activeCue.change_type?.replace(/_/g, " ") || activeCue.classification || "Visual Event"}
                    </span>
                    <span className="font-mono-tech" style={{ color: "var(--text-muted)" }}>
                      {activeCue.provider || "authored"}
                    </span>
                  </div>
                  {activeCue.alignment_confidence === "limited" && (
                    <p className="font-semibold" style={{ color: "var(--accent-warn)" }}>Limited evidence · check the frames and speech</p>
                  )}
                  {activeCue.withheld_suggestion && !activeCue.text && (
                    <div className="space-y-1">
                      <p>{activeCue.withheld_reason} The suggestion is still available for review.</p>
                      <button type="button" className="cursor-pointer font-bold underline" onClick={() =>
                        updateCueField(activeCue.id, { text: activeCue.withheld_suggestion!, review_status: "pending" })}>
                        Use suggestion
                      </button>
                    </div>
                  )}
                  {activeCue.evidence_summary?.length ? (
                    <ul className="space-y-0.5 list-disc pl-4" style={{ color: "var(--text-secondary)" }}>
                      {activeCue.evidence_summary.map((line, i) => (
                        <li key={i}>{line}</li>
                      ))}
                    </ul>
                  ) : (
                    <div style={{ color: "var(--text-secondary)" }}>
                      {activeCue.classification || activeCue.reason || "Evidence frame pair captured."}
                    </div>
                  )}
                  {activeCue.new_text?.length ? (
                    <div className="pt-1 border-t" style={{ borderColor: "var(--border-subtle)" }}>
                      <span className="font-semibold">New OCR text: </span>
                      <span className="font-mono-tech" style={{ color: "var(--accent-primary)" }}>
                        {activeCue.new_text.join(" · ")}
                      </span>
                    </div>
                  ) : null}
                </div>

                {/* Editable Description */}
                <div className="space-y-1.5">
                  <div className="flex items-center justify-between text-xs">
                    <label htmlFor="cue-desc-editor" className="font-semibold">
                      Audio Description
                    </label>
                    <span className="font-mono-tech text-[11px]" style={{ color: "var(--text-muted)" }}>
                      {activeCue.text.length}/240 {activeCue.human_edited ? "· Human edited" : ""}
                    </span>
                  </div>
                  <textarea
                    id="cue-desc-editor"
                    rows={2}
                    maxLength={240}
                    value={activeCue.text}
                    onChange={(e) => updateCueField(activeCue.id, { text: e.target.value, review_status: "pending" })}
                    placeholder="Describe the visible screen change concisely…"
                    className="w-full p-2 rounded-md border text-xs leading-relaxed"
                    style={{ background: "var(--bg-canvas)", borderColor: "var(--border-strong)" }}
                  />
                </div>

                {/* Conflict Warning */}
                {activeCue.text.trim() && project.cues.some(other =>
                  other.id !== activeCue.id && other.review_status !== "rejected" && Math.abs(other.at - activeCue.at) <= 8 &&
                  other.text.trim().toLowerCase() === activeCue.text.trim().toLowerCase()) && (
                  <p className="text-xs" style={{color: "var(--accent-warn)"}}>A nearby cue has the same line. Check for repeated narration.</p>
                )}
                {getConflictInfo(activeCue) && (
                  <div
                    className="rounded-md border p-2.5 text-[11px] flex items-start gap-2"
                    style={{ background: "rgba(248, 213, 138, 0.1)", borderColor: "var(--accent-warn)", color: "var(--accent-warn)" }}
                  >
                    <AlertTriangle className="w-3.5 h-3.5 shrink-0 mt-0.5" />
                    <span>{getConflictInfo(activeCue)}</span>
                  </div>
                )}

                {/* Human Review & Preview Actions */}
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => updateCueField(activeCue.id, { review_status: "approved" })}
                    disabled={!activeCue.text.trim()}
                    className="px-3 py-1.5 rounded-md text-xs font-semibold inline-flex items-center gap-1 cursor-pointer disabled:opacity-45"
                    style={{
                      background: activeCue.review_status === "approved" ? "var(--accent-primary)" : "var(--bg-elevated)",
                      color: activeCue.review_status === "approved" ? "var(--accent-primary-ink)" : "var(--text-primary)",
                      border: "1px solid var(--border-strong)",
                    }}
                  >
                    <Check className="w-3.5 h-3.5" /> Approve
                  </button>
                  <button
                    type="button"
                    onClick={() => updateCueField(activeCue.id, { review_status: "rejected" })}
                    className="px-3 py-1.5 rounded-md text-xs font-semibold inline-flex items-center gap-1 cursor-pointer border"
                    style={{
                      background: activeCue.review_status === "rejected" ? "var(--accent-danger)" : "var(--bg-elevated)",
                      color: activeCue.review_status === "rejected" ? "var(--accent-primary-ink)" : "var(--text-primary)",
                      borderColor: activeCue.review_status === "rejected" ? "var(--accent-danger)" : "var(--border-subtle)",
                    }}
                  >
                    <X className="w-3.5 h-3.5" /> Reject
                  </button>
                  <button
                    type="button"
                    onClick={() => void handlePreview(activeCue)}
                    disabled={!activeCue.text.trim() || previewingId === activeCue.id}
                    className="px-3 py-1.5 rounded-md text-xs font-semibold inline-flex items-center gap-1 cursor-pointer border disabled:opacity-45"
                    style={{ borderColor: "var(--border-strong)", background: "var(--bg-canvas)" }}
                  >
                    {previewingId === activeCue.id ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Volume2 className="w-3.5 h-3.5" />}
                    Preview
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleRegenerate(activeCue, "local")}
                    title="Regenerate local evidence proposal"
                    className="p-1.5 rounded-md border cursor-pointer"
                    style={{ borderColor: "var(--border-subtle)" }}
                  >
                    <RefreshCw className="w-3.5 h-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() => void onDeleteCue(activeCue.id)}
                    title="Delete cue"
                    aria-label={`Delete cue ${activeCue.id}`}
                    className="p-1.5 rounded-md border cursor-pointer ml-auto"
                    style={{ borderColor: "var(--border-subtle)", color: "var(--accent-danger)" }}
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>

                {previewError && <p role="alert" className="text-xs" style={{ color: "var(--accent-danger)" }}>{previewError}</p>}
                {matchingPreview(activeCue) && (
                  <div className="text-[11px] font-mono-tech" style={{ color: "var(--accent-audio)" }}>
                    Measured voice: {previewInfo[activeCue.id].duration}s ({previewInfo[activeCue.id].provider})
                  </div>
                )}

                {regenConfirm && regenConfirm.cueId === activeCue.id && (
                  <div className="rounded-md border p-3 space-y-2 text-xs" style={{ background: "var(--bg-elevated)", borderColor: "var(--accent-warn)" }}>
                    <div className="font-semibold" style={{ color: "var(--accent-warn)" }}>
                      Human edit protected ({regenConfirm.provider})
                    </div>
                    <p className="text-[11px]" style={{ color: "var(--text-secondary)" }}>
                      Proposed text: “{regenConfirm.proposed}”
                    </p>
                    <div className="flex gap-2">
                      <button
                        type="button"
                        onClick={async () => {
                          updateCueField(activeCue.id, { text: regenConfirm.proposed, review_status: "pending" });
                          setRegenConfirm(null);
                        }}
                        className="px-2.5 py-1 rounded text-[11px] font-semibold cursor-pointer"
                        style={{ background: "var(--accent-warn)", color: "var(--accent-primary-ink)" }}
                      >
                        Apply Proposal
                      </button>
                      <button
                        type="button"
                        onClick={() => setRegenConfirm(null)}
                        className="px-2.5 py-1 rounded border text-[11px] cursor-pointer"
                        style={{ borderColor: "var(--border-subtle)" }}
                      >
                        Keep Mine
                      </button>
                    </div>
                  </div>
                )}
              </>
            ) : (
              <div className="text-xs text-center py-8" style={{ color: "var(--text-muted)" }}>
                {project.cues.length ? "Choose a different filter to inspect more cues." : "No cues detected. Select Add Cue to capture the current frame."}
              </div>
            )}
          </div>

          {/* Voice / Rate / Save / Render Footer */}
          <div className="p-3.5 border-t space-y-2.5" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-elevated)" }}>
            <div className="grid grid-cols-2 gap-2 text-[11px]">
              <label className="space-y-1">
                <span style={{ color: "var(--text-secondary)" }}>Voice</span>
                <select
                  disabled={!azureVoice}
                  value={azureVoice ? voice : "local"}
                  onChange={(e) => onVoiceChange(e.target.value)}
                  className="w-full px-2 py-1 rounded border text-[11px]"
                  style={{ background: "var(--bg-canvas)", borderColor: "var(--border-subtle)" }}
                >
                  {!azureVoice && <option value="local">Local voice</option>}
                  {azureVoice && voices.map((v) => (
                    <option key={v.id} value={v.id}>{v.label}</option>
                  ))}
                </select>
              </label>
              <label className="space-y-1">
                <span style={{ color: "var(--text-secondary)" }}>Speaking Rate ({rate.toFixed(2)}x)</span>
                <input
                  type="range"
                  min={0.75}
                  max={1.4}
                  step={0.05}
                  value={rate}
                  onChange={(e) => onRateChange(Number(e.target.value))}
                  className="w-full accent-[var(--accent-primary)] mt-1.5"
                />
              </label>
            </div>

            <label className="flex items-center gap-2 cursor-pointer text-[11px]">
              <input type="checkbox" checked={fitPauses} disabled={saving || rendering}
                onChange={e => onFitPauses(e.target.checked)} />
              Fit short pauses · up to 20% faster, capped at 1.5×
            </label>
            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                onClick={() => void onSaveReview()}
                disabled={saving || rendering}
                className="px-3 py-2 rounded-md border text-xs font-semibold inline-flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-50"
                style={{ borderColor: "var(--border-strong)", background: "var(--bg-surface)" }}
              >
                {saving ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Save className="w-3.5 h-3.5" />}
                Save Review
              </button>
              <button
                type="button"
                onClick={() => void onRenderVideo()}
                disabled={rendering || saving || approvedCount === 0}
                className="px-3 py-2 rounded-md text-xs font-semibold inline-flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-50"
                style={{ background: "var(--accent-primary)", color: "var(--accent-primary-ink)" }}
              >
                {rendering ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Download className="w-3.5 h-3.5" />}
                {rendering ? "Rendering…" : "Generate Video"}
              </button>
            </div>

            {renderStatusMsg && (
              <div className="text-[11px] font-mono-tech truncate" style={{ color: "var(--accent-primary)" }}>
                {renderStatusMsg}
              </div>
            )}
          </div>
        </aside>
      </div>

      {/* Synchronized Multi-Track Timeline */}
      <Timeline
        duration={project.duration}
        currentTime={currentTime}
        waveform={waveform}
        phrases={project.phrases}
        busy={project.busy || []}
        cues={project.cues}
        latestExport={project.latest_export}
        selectedCueId={activeCue?.id ?? null}
        onSeek={seekTo}
        onSelectCue={(id) => { setFilterStatus("all"); setQuery(""); setSelectedCueId(id); }}
        onMoveCue={(id, at) => updateCueField(id, { at })}
      />
    </div>
  );
};
