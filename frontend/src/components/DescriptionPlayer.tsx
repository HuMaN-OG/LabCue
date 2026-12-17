import { useEffect, useImperativeHandle, useRef, useState, type Ref } from "react";
import type { Cue, ExportVersion } from "../types";

export interface PlaybackControls {
  playFrom: (start: number) => void;
}

interface Props {
  ref: Ref<PlaybackControls>;
  onPosition: (time: number) => void;
  job: string;
  latest: ExportVersion;
  view: "Original" | "Described" | "Extended";
}

export function DescriptionPlayer({ ref, onPosition, job, latest, view }: Props) {
  const video = useRef<HTMLVideoElement>(null);
  const audio = useRef<HTMLAudioElement | null>(null);
  const heard = useRef(new Set<number>());
  const [pauseEnabled, setPauseEnabled] = useState(false);
  const [speaking, setSpeaking] = useState<Cue | null>(null);
  const [warning, setWarning] = useState("");
  const base = "/api/" + job + "/exports/" + latest.version + "/";
  const source = view === "Original" ? "/api/" + job + "/media/source.mp4" :
    base + (view === "Extended" ? "extended/extended.mp4" : "described.mp4");
  const captions = base + (view === "Extended" ? "extended/extended.vtt" : "captions.vtt");
  const remaining = latest.extended_issue === "missing_source" ? [] :
    latest.cues.filter(c => c.start == null && c.pause_audio);

  useEffect(() => () => {
    audio.current?.pause();
    audio.current = null;
  }, []);

  function stop(resume = false) {
    audio.current?.pause();
    audio.current = null;
    setSpeaking(null);
    if (resume && video.current) {
      if (video.current.ended) checkCue();
      else void video.current.play().catch(() => setWarning("Press Play to resume the lesson."));
    }
  }

  function resetAfterSeek() {
    stop();
    const time = video.current?.currentTime ?? 0;
    heard.current = new Set(remaining.filter(c => c.at < time - .05).map(c => c.id));
  }

  useImperativeHandle(ref, () => ({
    playFrom(start) {
      const player = video.current;
      if (!player) return;
      stop();
      setWarning("");
      player.currentTime = Math.max(0, start - 1);
      player.scrollIntoView({ block: "nearest" });
      void player.play().catch(error => {
        if (error.name !== "AbortError") setWarning("Press Play to listen from this point.");
      });
    },
  }));

  function checkCue() {
    const player = video.current;
    if (!player || !pauseEnabled || audio.current || player.seeking || (player.paused && !player.ended)) return;
    const cue = remaining.find(c => !heard.current.has(c.id) && c.at <= player.currentTime);
    if (!cue) return;
    heard.current.add(cue.id);
    player.pause();
    const line = new Audio(base + cue.pause_audio);
    line.volume = player.volume;
    line.muted = player.muted;
    audio.current = line;
    setSpeaking(cue);
    setWarning("");
    line.onended = () => { if (audio.current === line) stop(true); };
    const failed = () => {
      if (audio.current !== line) return;
      stop();
      setWarning("Description unavailable. Read the cue below or press Play to continue.");
    };
    line.onerror = failed;
    void line.play().catch(failed);
  }

  return (
    <>
      <video
        ref={video} controls playsInline
        aria-label={view + " lesson"}
        poster={"/api/" + job + "/media/poster.jpg"}
        className="w-full aspect-video bg-black"
        src={source}
        onTimeUpdate={e => {
          onPosition(e.currentTarget.currentTime);
          checkCue();
        }}
        onEnded={checkCue}
        onSeeking={resetAfterSeek}
        onPlay={() => { if (audio.current) stop(); }}
        onVolumeChange={e => {
          if (audio.current) {
            audio.current.volume = e.currentTarget.volume;
            audio.current.muted = e.currentTarget.muted;
          }
        }}
        onError={() => setWarning("Video unavailable. Reopen the project or regenerate the export.")}
      >
        {view !== "Original" && <track kind="captions" label="English captions" srcLang="en" src={captions} default />}
      </video>
      {view === "Described" && remaining.length > 0 && (
        <div className="px-4 py-3 space-y-1.5 text-xs">
          <label className="flex items-center gap-2 cursor-pointer font-semibold">
            <input type="checkbox" checked={pauseEnabled} onChange={e => {
              if (audio.current) stop(!video.current?.ended);
              setPauseEnabled(e.target.checked);
              resetAfterSeek();
            }} />
            Pause to read missed descriptions ({remaining.length})
          </label>
          <p style={{ color: "var(--text-secondary)" }}>
            During playback the lesson pauses for each extra line, then resumes. This setting affects the player only.
          </p>
          <div aria-live="polite">
            {speaking && (
              <div className="space-y-1">
                <p>Reading cue #{speaking.id} · {speaking.text}</p>
                <button type="button" className="underline cursor-pointer p-1" onClick={() => stop(true)}>
                  Skip description
                </button>
              </div>
            )}
          </div>
        </div>
      )}
      {warning && <p role="alert" className="text-xs p-3">{warning}</p>}
    </>
  );
}
