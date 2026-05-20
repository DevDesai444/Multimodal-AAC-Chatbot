import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { Send } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { respond, type RespondRequest, type RespondResponse } from "@/lib/api";
import {
  lastNTurns,
  turnsToConversationHistory,
  useSessionStore,
  type ResponseSnapshot,
} from "@/store/session";

const CONV_WINDOW = 4;

export function PartnerInput() {
  const [text, setText] = useState("");
  const folderSlug = useSessionStore((s) => s.folderSlug);
  const history = useSessionStore((s) => s.history);
  const userSpokenIntent = useSessionStore((s) => s.userSpokenIntent);
  const latestCue = useSessionStore((s) => s.latestCue);
  const setLastResponse = useSessionStore((s) => s.setLastResponse);
  const clearSpokenIntent = useSessionStore((s) => s.clearSpokenIntent);

  const mutation = useMutation<RespondResponse, Error, RespondRequest>({
    mutationFn: respond,
  });

  function handleSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!folderSlug) return;
    const trimmed = text.trim();
    if (!trimmed || mutation.isPending) return;
    // BON-02 session-preferred pairs live on the server (per-folder dict
    // populated by /api/chat/accept). The respond payload does not carry
    // them — the backend reads them out of its own store.
    const cueEvent = latestCue.label.trim() || "neutral";
    const payload: RespondRequest = {
      persona_id: folderSlug,
      partner_utterance: trimmed,
      cue_event: cueEvent,
      conversation_history: turnsToConversationHistory(
        lastNTurns(history, CONV_WINDOW),
      ),
      user_spoken_intent: userSpokenIntent ?? undefined,
    };
    mutation.mutate(payload, {
      onSuccess: (data) => {
        const snapshot: ResponseSnapshot = {
          ...data,
          query: trimmed,
        };
        setLastResponse(snapshot);
        setText("");
        clearSpokenIntent();
      },
    });
  }

  return (
    <div className="space-y-3">
      <form onSubmit={handleSubmit} className="flex gap-2">
        <Input
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="What did your partner just say?"
          className="bg-neutral-950/80 border-neutral-800 focus-visible:ring-sky-500/40"
          disabled={!folderSlug || mutation.isPending}
          autoComplete="off"
          spellCheck={false}
        />
        <Button
          type="submit"
          disabled={!folderSlug || !text.trim() || mutation.isPending}
          className="bg-gradient-to-r from-sky-500 to-violet-500 hover:from-sky-400 hover:to-violet-400 text-neutral-950 font-medium"
        >
          <Send className="h-4 w-4" />
          <span className="sr-only">Send</span>
        </Button>
      </form>
      {mutation.isPending && <PartnerInputSkeleton />}
      {mutation.isError && (
        <p className="text-sm text-red-400">
          respond failed: {mutation.error.message}
        </p>
      )}
    </div>
  );
}

export function PartnerInputSkeleton() {
  return (
    <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
      {Array.from({ length: 3 }).map((_, i) => (
        <Skeleton key={i} className="h-28 w-full rounded-lg bg-neutral-800/60" />
      ))}
    </div>
  );
}
