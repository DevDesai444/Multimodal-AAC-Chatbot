import { Activity } from "lucide-react";

import { PanelCard } from "@/components/ChatScreen";
import { cn } from "@/lib/utils";
import { useSessionStore } from "@/store/session";

const CUE_STYLES: Record<string, string> = {
  smile: "bg-emerald-500/15 text-emerald-300 ring-emerald-500/30",
  head_nod_neg: "bg-amber-500/15 text-amber-300 ring-amber-500/30",
  head_shake: "bg-red-500/15 text-red-300 ring-red-500/30",
  frown: "bg-violet-500/15 text-violet-300 ring-violet-500/30",
  neutral: "bg-neutral-700/30 text-neutral-300 ring-neutral-600",
};

export function CueBadge() {
  const cue = useSessionStore((s) => s.latestCue);
  const cls = CUE_STYLES[cue.label] ?? CUE_STYLES.neutral;
  return (
    <PanelCard title="Cue">
      <div className="flex items-center gap-3">
        <Activity className="h-4 w-4 text-neutral-500" />
        <span
          className={cn(
            "inline-flex items-center rounded-full px-3 py-1.5 text-xs font-medium ring-1",
            cls,
          )}
        >
          {cue.label}
        </span>
        <span className="text-[10px] text-neutral-500 font-mono">
          age {cue.ageS.toFixed(1)}s
        </span>
      </div>
    </PanelCard>
  );
}
