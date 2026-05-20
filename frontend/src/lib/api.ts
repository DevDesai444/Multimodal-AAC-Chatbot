import axios from "axios";
import type { components } from "@/lib/types";

type Schemas = components["schemas"];

export type BindFolderRequest = Schemas["BindFolderRequest"];
export type BindFolderResponse = Schemas["BindFolderResponse"];
export type FolderEntry = Schemas["FolderEntry"];
export type IngestStatusResponse = Schemas["IngestStatusResponse"];
export type RespondRequest = Schemas["RespondRequest"];
export type RespondResponse = Schemas["RespondResponse"];
export type AcceptRequest = Schemas["AcceptRequest"];
export type PriorsSnapshot = Schemas["PriorsSnapshot"];
export type EvidenceItem = Schemas["EvidenceItemModel"];
export type LatencyBreakdown = Schemas["LatencyBreakdownModel"];
export type TokenCounts = Schemas["TokenCountsModel"];

export const API_BASE: string =
  (import.meta.env.VITE_API_BASE as string | undefined) ??
  "http://localhost:8000";

export const http = axios.create({
  baseURL: API_BASE,
  headers: { "Content-Type": "application/json" },
});

export async function listFolders(): Promise<FolderEntry[]> {
  const { data } = await http.get<FolderEntry[]>("/api/folders");
  return data;
}

export async function bindFolder(
  payload: BindFolderRequest,
): Promise<BindFolderResponse> {
  const { data } = await http.post<BindFolderResponse>(
    "/api/folders/bind",
    payload,
  );
  return data;
}

export async function ingestStatus(
  slug: string,
  jobId: string,
): Promise<IngestStatusResponse> {
  const { data } = await http.get<IngestStatusResponse>(
    `/api/folders/${slug}/ingest-status/${jobId}`,
  );
  return data;
}

export async function respond(
  payload: RespondRequest,
): Promise<RespondResponse> {
  const { data } = await http.post<RespondResponse>(
    "/api/chat/respond",
    payload,
  );
  return data;
}

export async function accept(payload: AcceptRequest): Promise<{
  new_prior: number;
  session_pair_appended: boolean;
}> {
  const { data } = await http.post("/api/chat/accept", payload);
  return data;
}

export async function getPriors(slug: string): Promise<PriorsSnapshot> {
  const { data } = await http.get<PriorsSnapshot>(`/api/priors/${slug}`);
  return data;
}

export async function resetPriors(slug: string): Promise<{ reset: boolean }> {
  const { data } = await http.post(`/api/chat/reset/${slug}`);
  return data;
}

export function cueWebSocketUrl(slug: string): string {
  const httpUrl = new URL(API_BASE);
  const wsScheme = httpUrl.protocol === "https:" ? "wss:" : "ws:";
  return `${wsScheme}//${httpUrl.host}/ws/cues/${slug}`;
}
