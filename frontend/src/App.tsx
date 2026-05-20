import { useState } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

import { FolderPicker } from "@/components/FolderPicker";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      refetchOnWindowFocus: false,
      retry: 1,
    },
  },
});

function ChatPlaceholder({
  slug,
  onUnbind,
}: {
  slug: string;
  onUnbind: () => void;
}) {
  return (
    <div className="min-h-screen flex items-center justify-center bg-gradient-to-b from-neutral-950 via-neutral-900 to-neutral-950 px-4">
      <div className="max-w-xl w-full text-center space-y-4">
        <p className="text-xs uppercase tracking-widest text-sky-300/80">
          Bound
        </p>
        <h1 className="text-4xl font-semibold tracking-tight">
          <span className="bg-gradient-to-r from-sky-200 to-violet-300 bg-clip-text text-transparent">
            {slug}
          </span>
        </h1>
        <p className="text-neutral-400">
          Chat shell lands in the next prompt. For now this is just a stub
          confirming the bind handoff.
        </p>
        <button
          type="button"
          onClick={onUnbind}
          className="text-sm text-neutral-400 hover:text-neutral-200 underline underline-offset-4"
        >
          ← Pick another folder
        </button>
      </div>
    </div>
  );
}

export default function App() {
  const [activeSlug, setActiveSlug] = useState<string | null>(null);

  return (
    <QueryClientProvider client={queryClient}>
      {activeSlug ? (
        <ChatPlaceholder
          slug={activeSlug}
          onUnbind={() => setActiveSlug(null)}
        />
      ) : (
        <FolderPicker onBound={setActiveSlug} />
      )}
    </QueryClientProvider>
  );
}
