import { cn } from "@/lib/utils";
import { lastNTurns, useSessionStore, type HistoryTurn } from "@/store/session";

const TURNS_TO_SHOW = 4;

export function Conversation() {
  const history = useSessionStore((s) => s.history);
  const turns = lastNTurns(history, TURNS_TO_SHOW);

  if (turns.length === 0) {
    return (
      <div className="rounded-lg border border-dashed border-neutral-800 px-4 py-6 text-center">
        <p className="text-sm text-neutral-500">
          Bound. Type what your partner said below to start.
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-3">
      {turns.map((t, i) => (
        <TurnBubbles key={`${i}-${t.partner.slice(0, 8)}`} turn={t} />
      ))}
    </div>
  );
}

function TurnBubbles({ turn }: { turn: HistoryTurn }) {
  return (
    <div className="space-y-1.5">
      <Bubble role="partner" text={turn.partner} />
      <Bubble role="aac" text={turn.aac} />
    </div>
  );
}

function Bubble({
  role,
  text,
}: {
  role: "partner" | "aac";
  text: string;
}) {
  const isPartner = role === "partner";
  return (
    <div
      className={cn(
        "flex",
        isPartner ? "justify-start" : "justify-end",
      )}
    >
      <div
        className={cn(
          "max-w-[80%] rounded-2xl px-4 py-2 text-sm leading-relaxed shadow-sm",
          isPartner
            ? "bg-neutral-800/80 text-neutral-100 rounded-bl-sm"
            : "bg-gradient-to-r from-sky-500/90 to-violet-500/90 text-neutral-950 rounded-br-sm font-medium",
        )}
      >
        <p className="text-[10px] uppercase tracking-widest opacity-70 mb-0.5">
          {isPartner ? "partner" : "you"}
        </p>
        <p>{text}</p>
      </div>
    </div>
  );
}
