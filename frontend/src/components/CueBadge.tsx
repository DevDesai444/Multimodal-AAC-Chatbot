import { Activity, Check, X } from "lucide-react";

import { PanelCard } from "@/components/ChatScreen";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { useSessionStore } from "@/store/session";

const POSITIVE_LABELS = new Set(["thumbs_up", "smile"]);
const NEGATIVE_LABELS = new Set([
  "thumbs_down",
  "head_shake",
  "head_nod_neg",
  "frown",
]);

const STALE_AFTER_S = 5; // matches backend CUE_FRESHNESS_MS (5000)

export function CueBadge() {
  const cue = useSessionStore((s) => s.latestCue);
  const intent = useSessionStore((s) => s.userSpokenIntent);
  const setSpokenIntent = useSessionStore((s) => s.setSpokenIntent);

  const hasFired = cue.receivedAt > 0 && cue.label !== "" && cue.label !== "—";
  const stale = cue.ageS >= STALE_AFTER_S;
  const neutral = cue.label === "neutral";

  return (
    <PanelCard title="Cue">
      <div className="space-y-3">
        <div className="flex items-center gap-3">
          <Activity className="h-4 w-4 text-neutral-500" />
          {!hasFired ? (
            <BadgePill className={cueColor("__waiting__")}>
              cue: — waiting
            </BadgePill>
          ) : stale || neutral ? (
            <BadgePill className={cueColor("neutral")}>
              cue: {cue.label} {stale ? "· stale" : ""}
            </BadgePill>
          ) : (
            <BadgePill className={cueColor(cue.label)}>
              cue: {cue.label} @ {cue.ageS.toFixed(1)}s
            </BadgePill>
          )}
        </div>

        <div className="flex items-center gap-2">
          <p className="text-[10px] uppercase tracking-widest text-neutral-500 mr-1">
            BON-04
          </p>
          <Button
            size="sm"
            variant={intent === "yes" ? "default" : "outline"}
            onClick={() => setSpokenIntent(intent === "yes" ? null : "yes")}
            className={cn(
              "h-7 text-xs",
              intent === "yes"
                ? "bg-emerald-500 hover:bg-emerald-400 text-emerald-950"
                : "border-neutral-800 bg-neutral-900/60 text-neutral-300 hover:bg-neutral-800",
            )}
          >
            <Check className="mr-1 h-3 w-3" />
            I said yes
          </Button>
          <Button
            size="sm"
            variant={intent === "no" ? "default" : "outline"}
            onClick={() => setSpokenIntent(intent === "no" ? null : "no")}
            className={cn(
              "h-7 text-xs",
              intent === "no"
                ? "bg-red-500 hover:bg-red-400 text-red-950"
                : "border-neutral-800 bg-neutral-900/60 text-neutral-300 hover:bg-neutral-800",
            )}
          >
            <X className="mr-1 h-3 w-3" />
            I said no
          </Button>
        </div>
      </div>
    </PanelCard>
  );
}

function BadgePill({
  children,
  className,
}: {
  children: React.ReactNode;
  className: string;
}) {
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full px-3 py-1.5 text-xs font-medium ring-1 font-mono",
        className,
      )}
    >
      {children}
    </span>
  );
}

function cueColor(label: string): string {
  if (POSITIVE_LABELS.has(label))
    return "bg-emerald-500/15 text-emerald-300 ring-emerald-500/30";
  if (NEGATIVE_LABELS.has(label))
    return "bg-red-500/15 text-red-300 ring-red-500/30";
  return "bg-neutral-700/40 text-neutral-300 ring-neutral-600";
}
