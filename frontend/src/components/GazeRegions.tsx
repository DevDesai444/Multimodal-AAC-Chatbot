/**
 * Visual scaffolding for sustained-gaze cue (BON-03).
 *
 * Five equal 20% vertical strips mirror perception/config.py
 * BON03_GAZE_REGIONS so the user can aim their gaze at a labeled
 * area. Actual detection happens server-side: the MediaPipe iris
 * landmarks land inside one of these regions for ~1.5s and the
 * cue label fires as 'gaze_hit:<bucket>'.
 */
import { cn } from "@/lib/utils";

const REGIONS = [
  { bucket: "family", label: "Family", accent: "ring-pink-500/40" },
  { bucket: "medical", label: "Medical", accent: "ring-red-500/40" },
  { bucket: "daily_routine", label: "Daily routine", accent: "ring-blue-500/40" },
  { bucket: "preferences", label: "Preferences", accent: "ring-purple-500/40" },
  { bucket: "social", label: "Social", accent: "ring-green-500/40" },
] as const;

export function GazeRegions({ activeBucket }: { activeBucket?: string | null }) {
  return (
    <div className="px-6 pb-6">
      <p className="text-[10px] uppercase tracking-widest text-neutral-500 mb-2">
        Gaze regions
      </p>
      <div className="grid grid-cols-5 gap-2">
        {REGIONS.map((r) => {
          const active = activeBucket === r.bucket;
          return (
            <div
              key={r.bucket}
              className={cn(
                "rounded-lg border border-neutral-800 bg-neutral-900/40 backdrop-blur",
                "py-4 px-3 text-center transition-colors",
                active ? `ring-2 ${r.accent} bg-neutral-800/60` : "",
              )}
            >
              <p className="text-sm font-medium text-neutral-200">{r.label}</p>
              <p className="text-[10px] font-mono text-neutral-500 mt-0.5">
                {r.bucket}
              </p>
            </div>
          );
        })}
      </div>
    </div>
  );
}
