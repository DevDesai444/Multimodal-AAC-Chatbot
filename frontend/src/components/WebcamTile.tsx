import { useCallback, useEffect, useRef, useState } from "react";
import { Play, Square } from "lucide-react";

import { PanelCard } from "@/components/ChatScreen";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { cn } from "@/lib/utils";
import { useCueStream } from "@/hooks/useCueStream";
import { useSessionStore } from "@/store/session";

const FRAME_HZ = 8;
const FRAME_W = 320;
const FRAME_H = 240;
const JPEG_QUALITY = 0.7;

export function WebcamTile() {
  const folderSlug = useSessionStore((s) => s.folderSlug);
  const cue = useCueStream(folderSlug);

  const videoRef = useRef<HTMLVideoElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const [devices, setDevices] = useState<MediaDeviceInfo[]>([]);
  const [deviceId, setDeviceId] = useState<string>("");
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Enumerate cameras on mount. Labels are blank until permission is granted;
  // we still get deviceIds so the dropdown is populated; after the first
  // getUserMedia() success we re-enumerate to fill the labels.
  const refreshDevices = useCallback(async () => {
    if (!navigator.mediaDevices?.enumerateDevices) {
      setError("This browser does not expose enumerateDevices()");
      return;
    }
    try {
      const list = await navigator.mediaDevices.enumerateDevices();
      const cams = list.filter((d) => d.kind === "videoinput");
      setDevices(cams);
      setDeviceId((prev) => prev || cams[0]?.deviceId || "");
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }, []);

  useEffect(() => {
    void refreshDevices();
  }, [refreshDevices]);

  const start = useCallback(async () => {
    setError(null);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: deviceId
          ? { deviceId: { exact: deviceId }, width: FRAME_W, height: FRAME_H }
          : { width: FRAME_W, height: FRAME_H },
        audio: false,
      });
      streamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play().catch(() => undefined);
      }
      // Now that permission was granted, labels populate on a re-enumerate.
      void refreshDevices();

      cue.connect();
      setRunning(true);

      intervalRef.current = setInterval(() => {
        const video = videoRef.current;
        const canvas = canvasRef.current;
        if (!video || !canvas) return;
        if (video.readyState < HTMLMediaElement.HAVE_CURRENT_DATA) return;
        const ctx = canvas.getContext("2d");
        if (!ctx) return;
        ctx.drawImage(video, 0, 0, FRAME_W, FRAME_H);
        canvas.toBlob(
          (blob) => {
            if (blob) cue.sendFrame(blob);
          },
          "image/jpeg",
          JPEG_QUALITY,
        );
      }, Math.round(1000 / FRAME_HZ));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      stop();
    }
  }, [cue, deviceId, refreshDevices]);

  const stop = useCallback(() => {
    if (intervalRef.current !== null) {
      clearInterval(intervalRef.current);
      intervalRef.current = null;
    }
    cue.disconnect();
    const stream = streamRef.current;
    if (stream) {
      for (const t of stream.getTracks()) t.stop();
      streamRef.current = null;
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
    setRunning(false);
  }, [cue]);

  useEffect(() => {
    return () => {
      // Component unmount: tear everything down without setState (the
      // component is gone). Inline the same cleanup as stop() without
      // its setState call.
      if (intervalRef.current !== null) clearInterval(intervalRef.current);
      cue.disconnect();
      const stream = streamRef.current;
      if (stream) for (const t of stream.getTracks()) t.stop();
    };
    // We deliberately want this only on unmount; `cue` is stable across
    // renders by virtue of useCallback identities inside the hook.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <PanelCard title="Webcam">
      <div className="space-y-3">
        <div className="grid grid-cols-1 gap-2">
          <Label className="text-xs text-neutral-400">Camera</Label>
          <Select
            value={deviceId}
            onValueChange={(v) => setDeviceId(v)}
            disabled={running || devices.length === 0}
          >
            <SelectTrigger className="bg-neutral-950/80 border-neutral-800">
              <SelectValue placeholder="Choose camera" />
            </SelectTrigger>
            <SelectContent className="bg-neutral-950 border-neutral-800">
              {devices.length === 0 && (
                <SelectItem value="none" disabled>
                  No cameras detected
                </SelectItem>
              )}
              {devices.map((d, i) => (
                <SelectItem key={d.deviceId || `cam-${i}`} value={d.deviceId}>
                  {d.label || `Camera ${i + 1}`}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>

        <div className="relative aspect-video w-full overflow-hidden rounded-md border border-neutral-800 bg-neutral-950">
          <video
            ref={videoRef}
            playsInline
            muted
            className={cn(
              "w-full h-full object-cover scale-x-[-1]",
              running ? "opacity-100" : "opacity-30",
            )}
          />
          <canvas
            ref={canvasRef}
            width={FRAME_W}
            height={FRAME_H}
            className="hidden"
          />
          <div className="absolute top-2 right-2 flex items-center gap-1.5 text-[10px] font-mono">
            <span
              className={cn(
                "inline-block h-1.5 w-1.5 rounded-full",
                cue.connected ? "bg-emerald-400" : "bg-neutral-600",
              )}
            />
            <span className="text-neutral-400">
              {cue.connected ? "WS open" : "WS closed"}
            </span>
          </div>
        </div>

        <div className="flex gap-2">
          {!running ? (
            <Button
              size="sm"
              onClick={() => void start()}
              disabled={!folderSlug || devices.length === 0}
              className="flex-1 bg-gradient-to-r from-sky-500 to-violet-500 hover:from-sky-400 hover:to-violet-400 text-neutral-950 font-medium"
            >
              <Play className="mr-1.5 h-3.5 w-3.5" />
              Start
            </Button>
          ) : (
            <Button
              size="sm"
              variant="outline"
              onClick={stop}
              className="flex-1 border-neutral-800 bg-neutral-900/60 hover:bg-neutral-800 text-neutral-100"
            >
              <Square className="mr-1.5 h-3.5 w-3.5" />
              Stop
            </Button>
          )}
        </div>

        {error && <p className="text-xs text-red-400">{error}</p>}
      </div>
    </PanelCard>
  );
}
