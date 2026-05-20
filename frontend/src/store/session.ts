/**
 * Session store. One bound folder at a time; chat trail, last response,
 * BON-02 session-preferred pairs, BON-04 spoken intent, and the latest
 * cue from the WebSocket all live here so any component can read them
 * without prop-drilling.
 *
 * BON-02 pairs are opaque blobs in flight (the server embeds the text);
 * the frontend just keeps a chronological list and sends it through on
 * every respond() call.
 */
import { create } from "zustand";

import type {
  EvidenceItem,
  LatencyBreakdown,
  RespondResponse,
  TokenCounts,
} from "@/lib/api";

export type HistoryTurn = {
  partner: string;
  aac: string;
};

export type SessionPreferredPair = {
  query: string;
  response: string;
};

export type CueSnapshot = {
  label: string;
  ageS: number;
  receivedAt: number;
};

export type SpokenIntent = "yes" | "no" | null;

export type ResponseSnapshot = RespondResponse & {
  query: string;
  evidence: EvidenceItem[];
  latency_ms: LatencyBreakdown;
  tokens: TokenCounts;
};

export type SessionState = {
  folderSlug: string | null;
  displayName: string | null;
  history: HistoryTurn[];
  lastResponse: ResponseSnapshot | null;
  sessionPreferred: SessionPreferredPair[];
  userSpokenIntent: SpokenIntent;
  latestCue: CueSnapshot;
};

export type SessionActions = {
  setFolder: (slug: string | null, displayName?: string | null) => void;
  appendTurn: (turn: HistoryTurn) => void;
  setLastResponse: (snapshot: ResponseSnapshot | null) => void;
  clearLastResponse: () => void;
  addSessionPair: (pair: SessionPreferredPair) => void;
  setSpokenIntent: (intent: SpokenIntent) => void;
  clearSpokenIntent: () => void;
  setLatestCue: (cue: CueSnapshot) => void;
  resetSession: () => void;
};

const INITIAL_CUE: CueSnapshot = { label: "neutral", ageS: 0, receivedAt: 0 };

export const useSessionStore = create<SessionState & SessionActions>((set) => ({
  folderSlug: null,
  displayName: null,
  history: [],
  lastResponse: null,
  sessionPreferred: [],
  userSpokenIntent: null,
  latestCue: INITIAL_CUE,

  setFolder: (slug, displayName = null) =>
    set({
      folderSlug: slug,
      displayName: slug ? (displayName ?? slug) : null,
    }),

  appendTurn: (turn) =>
    set((s) => ({ history: [...s.history, turn].slice(-12) })),

  setLastResponse: (snapshot) => set({ lastResponse: snapshot }),
  clearLastResponse: () => set({ lastResponse: null }),

  addSessionPair: (pair) =>
    set((s) => ({
      sessionPreferred: [...s.sessionPreferred, pair].slice(-10),
    })),

  setSpokenIntent: (intent) => set({ userSpokenIntent: intent }),
  clearSpokenIntent: () => set({ userSpokenIntent: null }),

  setLatestCue: (cue) => set({ latestCue: cue }),

  resetSession: () =>
    set({
      history: [],
      lastResponse: null,
      sessionPreferred: [],
      userSpokenIntent: null,
      latestCue: INITIAL_CUE,
    }),
}));

export function lastNTurns(history: HistoryTurn[], n: number): HistoryTurn[] {
  return history.slice(Math.max(0, history.length - n));
}

export function turnsToConversationHistory(
  turns: HistoryTurn[],
): Array<{ role: "partner" | "user"; text: string }> {
  const out: Array<{ role: "partner" | "user"; text: string }> = [];
  for (const t of turns) {
    out.push({ role: "partner", text: t.partner });
    out.push({ role: "user", text: t.aac });
  }
  return out;
}
