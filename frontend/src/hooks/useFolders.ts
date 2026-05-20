import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  bindFolder,
  listFolders,
  type BindFolderRequest,
  type BindFolderResponse,
  type FolderEntry,
} from "@/lib/api";

export const FOLDERS_QUERY_KEY = ["folders"] as const;

export function useFolders() {
  const qc = useQueryClient();

  const folders = useQuery<FolderEntry[]>({
    queryKey: FOLDERS_QUERY_KEY,
    queryFn: listFolders,
    staleTime: 5_000,
  });

  const bind = useMutation<BindFolderResponse, Error, BindFolderRequest>({
    mutationFn: bindFolder,
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: FOLDERS_QUERY_KEY });
    },
  });

  return { folders, bind };
}
