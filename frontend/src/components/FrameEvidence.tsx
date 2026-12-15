import type { Cue } from "../types";

interface Props {
  job: string;
  cue: Cue;
  side: "before" | "after";
  zoom: boolean;
}

export function FrameEvidence({ job, cue, side, zoom }: Props) {
  const [x1, y1, x2, y2] = cue.region ?? [0, 0, 1, 1];
  const scale = zoom ? Math.max(1, Math.min(6, .74 / Math.max(x2 - x1, y2 - y1))) : 1;
  const offset = (center: number) => Math.min(0, Math.max(1 - scale, .5 - center * scale));
  return (
    <div className="relative overflow-hidden">
      <div style={{
        transformOrigin: "top left",
        transform: `translate(${offset((x1+x2)/2)*100}%, ${offset((y1+y2)/2)*100}%) scale(${scale})`,
      }}>
        <img src={`/api/${job}/media/${cue[side]}`} alt={`${side} frame for cue ${cue.id}`} className="block w-full h-auto" />
      </div>
      {cue.detection_method === "local_strokes" && (
        <span aria-hidden className="absolute pointer-events-none rounded-sm" style={{
          left: "calc(" + 100 * (x1 * scale + offset((x1+x2)/2)) + "% - 6px)",
          top: "calc(" + 100 * (y1 * scale + offset((y1+y2)/2)) + "% - 6px)",
          width: "calc(" + 100 * (x2-x1) * scale + "% + 12px)",
          height: "calc(" + 100 * (y2-y1) * scale + "% + 12px)",
          border: "2px solid #f7b34e",
          boxShadow: "0 0 0 1px #101622a8",
        }} />
      )}
    </div>
  );
}
