import { useMutation, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Check } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { cn } from "@/lib/utils";
import { accept as acceptApi, type AcceptRequest } from "@/lib/api";
import { useSessionStore } from "@/store/session";

const PRIORS_QUERY_KEY = ["priors"] as const;

export function CandidateRow() {
  const folderSlug = useSessionStore((s) => s.folderSlug);
  const last = useSessionStore((s) => s.lastResponse);
  const appendTurn = useSessionStore((s) => s.appendTurn);
  const clearLastResponse = useSessionStore((s) => s.clearLastResponse);
  const addSessionPair = useSessionStore((s) => s.addSessionPair);
  const qc = useQueryClient();

  const acceptMutation = useMutation<
    { new_prior: number; session_pair_appended: boolean },
    Error,
    AcceptRequest
  >({
    mutationFn: acceptApi,
    onSuccess: () => {
      if (folderSlug) {
        void qc.invalidateQueries({ queryKey: [...PRIORS_QUERY_KEY, folderSlug] });
      }
    },
  });

  if (!last) return null;

  const bucket = pickTopBucket(last.evidence) ?? "preferences";
  const conflict = Boolean(last.conflict_detected);
  const candidates = last.candidates;

  function handleAccept(responseText: string) {
    if (!folderSlug) return;
    acceptMutation.mutate(
      {
        folder_slug: folderSlug,
        bucket,
        query: last!.query,
        response_text: responseText,
      },
      {
        onSuccess: () => {
          appendTurn({ partner: last!.query, aac: responseText });
          addSessionPair({ query: last!.query, response: responseText });
          clearLastResponse();
        },
      },
    );
  }

  const visibleCandidates = conflict ? candidates.slice(1) : candidates;
  const clarification = conflict ? candidates[0] : null;

  return (
    <div className="space-y-3">
      {clarification && (
        <ClarificationBanner
          text={clarification}
          disabled={acceptMutation.isPending}
          onAccept={() => handleAccept(clarification)}
        />
      )}

      <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
        {visibleCandidates.map((c, i) => (
          <Card
            key={`${i}-${c.slice(0, 12)}`}
            className="border-neutral-800/80 bg-neutral-900/60 backdrop-blur shadow-lg"
          >
            <CardContent className="p-4 flex flex-col gap-3 min-h-[8rem]">
              <p className="text-sm leading-relaxed text-neutral-100">{c}</p>
              <Button
                size="sm"
                variant="secondary"
                disabled={acceptMutation.isPending}
                onClick={() => handleAccept(c)}
                className="self-end bg-neutral-800/80 hover:bg-neutral-700 text-neutral-100"
              >
                <Check className="mr-1.5 h-3.5 w-3.5" />
                Accept
              </Button>
            </CardContent>
          </Card>
        ))}
      </div>

      {acceptMutation.isError && (
        <p className="text-sm text-red-400">
          accept failed: {acceptMutation.error.message}
        </p>
      )}
    </div>
  );
}

function ClarificationBanner({
  text,
  disabled,
  onAccept,
}: {
  text: string;
  disabled: boolean;
  onAccept: () => void;
}) {
  return (
    <div
      className={cn(
        "rounded-lg border-2 border-amber-500 bg-amber-100/95",
        "px-4 py-3 flex items-start gap-3 shadow-md",
      )}
    >
      <AlertTriangle className="h-5 w-5 mt-0.5 shrink-0 text-amber-900" />
      <div className="flex-1 min-w-0">
        <p className="text-xs uppercase tracking-widest text-amber-900/80 mb-1">
          Did you mean…?
        </p>
        <p className="text-sm font-medium text-amber-950 break-words">{text}</p>
      </div>
      <Button
        size="sm"
        onClick={onAccept}
        disabled={disabled}
        className="shrink-0 bg-amber-900 text-amber-50 hover:bg-amber-800"
      >
        Accept clarification
      </Button>
    </div>
  );
}

function pickTopBucket(
  evidence: Array<{ bucket: string; score: number }> | undefined,
): string | null {
  if (!evidence || evidence.length === 0) return null;
  let top = evidence[0];
  for (const e of evidence) {
    if (e.score > top.score) top = e;
  }
  return top.bucket;
}
