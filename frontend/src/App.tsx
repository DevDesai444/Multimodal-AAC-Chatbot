import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

import { BucketPriorChart } from "@/components/BucketPriorChart";
import { CandidateRow } from "@/components/CandidateRow";
import { ChatScreen } from "@/components/ChatScreen";
import { Conversation } from "@/components/Conversation";
import { CueBadge } from "@/components/CueBadge";
import { FolderPicker } from "@/components/FolderPicker";
import { Inspector } from "@/components/Inspector";
import { PartnerInput } from "@/components/PartnerInput";
import { ResetButton } from "@/components/ResetButton";
import { WebcamTile } from "@/components/WebcamTile";
import { useSessionStore } from "@/store/session";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: { refetchOnWindowFocus: false, retry: 1 },
  },
});

function ChatRoute() {
  const folderSlug = useSessionStore((s) => s.folderSlug);
  const displayName = useSessionStore((s) => s.displayName);
  const setFolder = useSessionStore((s) => s.setFolder);
  const resetSession = useSessionStore((s) => s.resetSession);

  if (!folderSlug) {
    return (
      <FolderPicker
        onBound={(slug) => {
          resetSession();
          setFolder(slug);
        }}
      />
    );
  }

  return (
    <ChatScreen
      slug={folderSlug}
      displayName={displayName}
      onSwitchFolder={() => setFolder(null)}
      left={
        <>
          <WebcamTile />
          <CueBadge />
          <BucketPriorChart slug={folderSlug} />
          <ResetButton />
        </>
      }
      right={
        <>
          <Conversation />
          <PartnerInput />
          <CandidateRow />
          <Inspector />
        </>
      }
    />
  );
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <ChatRoute />
    </QueryClientProvider>
  );
}
