import { Camera } from "lucide-react";

import { PanelCard } from "@/components/ChatScreen";

export function WebcamTile() {
  return (
    <PanelCard title="Webcam">
      <div className="aspect-video w-full rounded-md border border-dashed border-neutral-800 bg-neutral-950/60 flex items-center justify-center text-neutral-500">
        <div className="text-center space-y-2">
          <Camera className="h-6 w-6 mx-auto opacity-50" />
          <p className="text-xs">webcam stream wires in next prompt</p>
        </div>
      </div>
    </PanelCard>
  );
}
