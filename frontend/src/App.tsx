import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

import { BucketPriorChart } from "@/components/BucketPriorChart";
import { CandidateRow } from "@/components/CandidateRow";
import { ChatScreen } from "@/components/ChatScreen";
import { Conversation } from "@/components/Conversation";
import { CueBadge } from "@/components/CueBadge";
import { FolderPicker } from "@/components/FolderPicker";
import { GazeRegions } from "@/components/GazeRegions";
import { Inspector } from "@/components/Inspector";
import { PartnerInput } from "@/components/PartnerInput";
import { ResetButton } from "@/components/ResetButton";
import { WebcamTile } from "@/components/WebcamTile";
import { useSessionStore } from "@/store/session";

const GAZE_HIT_PREFIX = "gaze_hit:";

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
  const cueLabel = useSessionStore((s) => s.latestCue.label);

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

  const gazeBucket = cueLabel.startsWith(GAZE_HIT_PREFIX)
    ? cueLabel.slice(GAZE_HIT_PREFIX.length)
    : null;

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
      bottom={<GazeRegions activeBucket={gazeBucket} />}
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
