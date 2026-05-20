/**
 * WebSocket cue-stream client.
 *
 * Lifecycle: connect() opens the WS to ws://.../ws/cues/{slug}. Incoming
 * JSON messages ({label, age_s}) flow into the session store via
 * setLatestCue. sendFrame(blob) pushes a JPEG to the server as a binary
 * message. disconnect() closes the socket and cancels any pending
 * reconnect timer.
 *
 * Reconnect: on unexpected close while the user still wants to be
 * connected, retry with 1s/2s/4s/8s backoff (capped at 8s). The attempt
 * counter resets on successful open.
 */
import { useCallback, useEffect, useRef, useState } from "react";

import { cueWebSocketUrl } from "@/lib/api";
import { useSessionStore } from "@/store/session";

type CueMessage = { label: string; age_s: number };

const RECONNECT_DELAYS_MS = [1000, 2000, 4000, 8000];
const RECONNECT_CAP_MS = 8000;

export type UseCueStream = {
  connected: boolean;
  connect: () => void;
  disconnect: () => void;
  sendFrame: (blob: Blob) => void;
};

export function useCueStream(slug: string | null): UseCueStream {
  const wsRef = useRef<WebSocket | null>(null);
  const reconnectTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const attemptsRef = useRef(0);
  const wantConnectedRef = useRef(false);
  const [connected, setConnected] = useState(false);

  const setLatestCue = useSessionStore((s) => s.setLatestCue);

  const cleanupSocket = useCallback(() => {
    const ws = wsRef.current;
    if (!ws) return;
    ws.onopen = null;
    ws.onclose = null;
    ws.onerror = null;
    ws.onmessage = null;
    if (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING) {
      try {
        ws.close();
      } catch {
        /* noop */
      }
    }
    wsRef.current = null;
  }, []);

  const open = useCallback(() => {
    if (!slug || !wantConnectedRef.current) return;
    cleanupSocket();

    let url: string;
    try {
      url = cueWebSocketUrl(slug);
    } catch {
      return;
    }
    const ws = new WebSocket(url);
    ws.binaryType = "arraybuffer";
    wsRef.current = ws;

    ws.onopen = () => {
      attemptsRef.current = 0;
      setConnected(true);
    };
    ws.onmessage = (ev) => {
      if (typeof ev.data !== "string") return;
      try {
        const msg = JSON.parse(ev.data) as CueMessage;
        if (typeof msg.label === "string" && typeof msg.age_s === "number") {
          setLatestCue({
            label: msg.label,
            ageS: msg.age_s,
            receivedAt: Date.now(),
          });
        }
      } catch {
        /* drop malformed frame */
      }
    };
    ws.onerror = () => {
      // The browser will fire onclose right after; reconnect logic lives there.
    };
    ws.onclose = () => {
      setConnected(false);
      wsRef.current = null;
      if (!wantConnectedRef.current) return;
      const delay =
        RECONNECT_DELAYS_MS[Math.min(attemptsRef.current, RECONNECT_DELAYS_MS.length - 1)] ??
        RECONNECT_CAP_MS;
      attemptsRef.current += 1;
      reconnectTimerRef.current = setTimeout(open, delay);
    };
  }, [slug, cleanupSocket, setLatestCue]);

  const connect = useCallback(() => {
    if (!slug) return;
    wantConnectedRef.current = true;
    attemptsRef.current = 0;
    open();
  }, [slug, open]);

  const disconnect = useCallback(() => {
    wantConnectedRef.current = false;
    if (reconnectTimerRef.current !== null) {
      clearTimeout(reconnectTimerRef.current);
      reconnectTimerRef.current = null;
    }
    cleanupSocket();
    setConnected(false);
  }, [cleanupSocket]);

  const sendFrame = useCallback((blob: Blob) => {
    const ws = wsRef.current;
    if (!ws || ws.readyState !== WebSocket.OPEN) return;
    try {
      ws.send(blob);
    } catch {
      /* socket may have raced to closed; the next reconnect will recover */
    }
  }, []);

  // If the slug changes mid-session (user switches folder while a cue
  // stream is open), tear down so the next connect targets the new path.
  useEffect(() => {
    return () => {
      wantConnectedRef.current = false;
      if (reconnectTimerRef.current !== null) {
        clearTimeout(reconnectTimerRef.current);
        reconnectTimerRef.current = null;
      }
      cleanupSocket();
    };
  }, [slug, cleanupSocket]);

  return { connected, connect, disconnect, sendFrame };
}
