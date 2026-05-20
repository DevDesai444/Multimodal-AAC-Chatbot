import { cn } from "@/lib/utils";
import { useSessionStore } from "@/store/session";
import { PanelCard } from "@/components/ChatScreen";

const INTENT_STYLES: Record<string, string> = {
  personal: "bg-sky-500/15 text-sky-300 ring-1 ring-sky-500/30",
  contextual: "bg-teal-500/15 text-teal-300 ring-1 ring-teal-500/30",
  "open-domain": "bg-neutral-700/40 text-neutral-300 ring-1 ring-neutral-600",
};

const BUCKET_BORDER: Record<string, string> = {
  family: "border-l-pink-500",
  medical: "border-l-red-500",
  daily_routine: "border-l-blue-500",
  preferences: "border-l-purple-500",
  social: "border-l-green-500",
};

export function Inspector() {
  const last = useSessionStore((s) => s.lastResponse);
  if (!last) {
    return (
      <PanelCard title="Inspector">
        <p className="text-sm text-neutral-500">
          Once a response lands, the routing breakdown shows up here.
        </p>
      </PanelCard>
    );
  }
  const lat = last.latency_ms;
  return (
    <PanelCard title="Inspector">
      <div className="space-y-5">
        <IntentSection
          intent={last.intent_class}
          confidence={last.intent_confidence}
          fallback={last.intent_fallback_used}
        />
        <CueSection constraint={last.cue_constraint} />
        <EvidenceSection evidence={last.evidence} />
        <LatencySection
          router={lat.router}
          retrieve={lat.retrieve}
          rerank={lat.rerank}
          generate={lat.generate}
          total={lat.total}
        />
        {last.fallback && (
          <FallbackSection model={last.fallback_model ?? "unknown"} />
        )}
      </div>
    </PanelCard>
  );
}

function IntentSection({
  intent,
  confidence,
  fallback,
}: {
  intent: string;
  confidence: number;
  fallback: boolean;
}) {
  const cls = INTENT_STYLES[intent] ?? INTENT_STYLES["open-domain"];
  return (
    <section
      className={cn(
        "rounded-md pl-3 pr-1 py-2",
        fallback ? "border-l-2 border-amber-500" : "",
      )}
    >
      <p className="text-[10px] uppercase tracking-widest text-neutral-500 mb-1.5">
        Intent
      </p>
      <div className="flex items-center gap-2 flex-wrap">
        <span
          className={cn(
            "inline-flex items-center rounded-full px-2.5 py-1 text-xs font-medium",
            cls,
          )}
        >
          {intent}
        </span>
        <span className="text-xs text-neutral-500">
          confidence {(confidence * 100).toFixed(0)}%
        </span>
        {fallback && (
          <span className="text-[10px] uppercase tracking-widest text-amber-400">
            heuristic fallback
          </span>
        )}
      </div>
    </section>
  );
}

function CueSection({ constraint }: { constraint: string }) {
  return (
    <section>
      <p className="text-[10px] uppercase tracking-widest text-neutral-500 mb-1.5">
        Cue → constraint
      </p>
      <p className="text-xs text-neutral-300 leading-relaxed">{constraint}</p>
    </section>
  );
}

function EvidenceSection({
  evidence,
}: {
  evidence: Array<{ bucket: string; text: string; score: number }>;
}) {
  return (
    <section>
      <p className="text-[10px] uppercase tracking-widest text-neutral-500 mb-2">
        Top evidence
      </p>
      {evidence.length === 0 ? (
        <p className="text-xs text-neutral-500">No evidence used.</p>
      ) : (
        <ul className="space-y-2">
          {evidence.slice(0, 3).map((e, i) => (
            <li
              key={i}
              className={cn(
                "rounded-md bg-neutral-950/60 border border-neutral-800 border-l-4 pl-3 pr-2 py-2",
                BUCKET_BORDER[e.bucket] ?? "border-l-neutral-600",
              )}
            >
              <div className="flex items-center justify-between gap-2 mb-1">
                <span className="text-[10px] uppercase tracking-widest text-neutral-400">
                  {e.bucket}
                </span>
                <span className="text-[10px] font-mono text-neutral-500">
                  {e.score.toFixed(2)}
                </span>
              </div>
              <p className="text-xs text-neutral-300 line-clamp-3 leading-relaxed">
                {e.text}
              </p>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function LatencySection({
  router,
  retrieve,
  rerank,
  generate,
  total,
}: {
  router: number;
  retrieve: number;
  rerank: number;
  generate: number;
  total: number;
}) {
  const totalColor = latencyClass(total);
  return (
    <section>
      <p className="text-[10px] uppercase tracking-widest text-neutral-500 mb-2">
        Latency (ms)
      </p>
      <div className="flex flex-wrap gap-1.5">
        <Chip label="router" value={router} className={latencyClass(router)} />
        <Chip
          label="retrieve"
          value={retrieve}
          className={latencyClass(retrieve)}
        />
        <Chip label="rerank" value={rerank} className={latencyClass(rerank)} />
        <Chip
          label="generate"
          value={generate}
          className={latencyClass(generate)}
        />
        <Chip label="total" value={total} className={totalColor} />
      </div>
    </section>
  );
}

function FallbackSection({ model }: { model: string }) {
  return (
    <section>
      <p className="text-[10px] uppercase tracking-widest text-neutral-500 mb-1.5">
        BON-01 fallback
      </p>
      <span className="inline-flex items-center rounded-md bg-amber-500/15 text-amber-300 ring-1 ring-amber-500/30 px-2 py-1 text-xs font-mono">
        {model}
      </span>
    </section>
  );
}

function Chip({
  label,
  value,
  className,
}: {
  label: string;
  value: number;
  className: string;
}) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-md px-2 py-1 text-[11px] font-mono",
        className,
      )}
    >
      <span className="opacity-70">{label}</span>
      <span className="font-semibold tabular-nums">{value}</span>
    </span>
  );
}

function latencyClass(ms: number): string {
  if (ms < 6000) return "bg-emerald-500/15 text-emerald-300 ring-1 ring-emerald-500/30";
  if (ms <= 8000) return "bg-amber-500/15 text-amber-300 ring-1 ring-amber-500/30";
  return "bg-red-500/20 text-red-300 ring-1 ring-red-500/40";
}
