import { useMutation, useQueryClient } from "@tanstack/react-query";
import { RotateCcw } from "lucide-react";

import { Button } from "@/components/ui/button";
import { resetPriors } from "@/lib/api";
import { useSessionStore } from "@/store/session";

export function ResetButton() {
  const slug = useSessionStore((s) => s.folderSlug);
  const resetSession = useSessionStore((s) => s.resetSession);
  const qc = useQueryClient();

  const mutation = useMutation({
    mutationFn: (s: string) => resetPriors(s),
    onSuccess: () => {
      resetSession();
      if (slug) {
        void qc.invalidateQueries({ queryKey: ["priors", slug] });
      }
    },
  });

  return (
    <Button
      variant="outline"
      size="sm"
      disabled={!slug || mutation.isPending}
      onClick={() => slug && mutation.mutate(slug)}
      className="w-full border-neutral-800 bg-neutral-900/60 text-neutral-300 hover:bg-neutral-800 hover:text-neutral-100"
    >
      <RotateCcw className="mr-2 h-3.5 w-3.5" />
      {mutation.isPending ? "Resetting…" : "Reset priors + session"}
    </Button>
  );
}
