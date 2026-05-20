import { useState } from "react";
import { FolderOpen, FolderPlus, Loader2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { cn } from "@/lib/utils";
import { useFolders } from "@/hooks/useFolders";

type FolderPickerProps = {
  onBound: (slug: string) => void;
};

function slugify(input: string): string {
  return input
    .toLowerCase()
    .trim()
    .replace(/[^a-z0-9-_]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 64);
}

function defaultSlugFromPath(absPath: string): string {
  const trimmed = absPath.replace(/[\\/]+$/, "");
  const tail = trimmed.split(/[\\/]/).pop() ?? "";
  return slugify(tail);
}

export function FolderPicker({ onBound }: FolderPickerProps) {
  const { folders, bind } = useFolders();
  const [absPath, setAbsPath] = useState("");
  const [slug, setSlug] = useState("");
  const [touched, setTouched] = useState(false);

  const effectiveSlug = touched ? slug : defaultSlugFromPath(absPath);
  const canSubmit =
    absPath.trim().length > 0 && effectiveSlug.length > 0 && !bind.isPending;

  function handleSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!canSubmit) return;
    bind.mutate(
      { abs_path: absPath.trim(), folder_slug: effectiveSlug },
      { onSuccess: (res) => onBound(res.folder_slug) },
    );
  }

  const registered = folders.data ?? [];

  return (
    <div className="min-h-screen w-full flex items-center justify-center px-4 py-12 bg-gradient-to-b from-neutral-950 via-neutral-900 to-neutral-950">
      <Card className="w-full max-w-xl border-neutral-800/80 bg-neutral-900/60 backdrop-blur shadow-2xl">
        <CardHeader className="space-y-3 pb-2">
          <div className="flex items-center gap-2 text-xs uppercase tracking-widest text-sky-300/80">
            <FolderOpen className="h-3.5 w-3.5" />
            <span>AAC</span>
          </div>
          <CardTitle className="text-3xl font-semibold tracking-tight bg-gradient-to-r from-sky-200 to-violet-300 bg-clip-text text-transparent">
            Bind a folder to start
          </CardTitle>
          <CardDescription className="text-neutral-400">
            Point at a directory of notes, transcripts, or memories. We ingest
            it locally and route every conversation through that context.
          </CardDescription>
        </CardHeader>
        <CardContent className="pt-6">
          <form onSubmit={handleSubmit} className="space-y-5">
            <div className="space-y-2">
              <Label htmlFor="abs-path" className="text-neutral-300">
                Folder path
              </Label>
              <Input
                id="abs-path"
                placeholder="/Users/you/aac-notes"
                value={absPath}
                onChange={(e) => setAbsPath(e.target.value)}
                className="bg-neutral-950/80 border-neutral-800 focus-visible:ring-sky-500/40"
                autoFocus
                autoComplete="off"
                spellCheck={false}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="slug" className="text-neutral-300">
                Slug
                <span className="ml-2 text-xs text-neutral-500">
                  derived from the folder name; tweak if you like
                </span>
              </Label>
              <Input
                id="slug"
                placeholder="my-aac"
                value={effectiveSlug}
                onChange={(e) => {
                  setTouched(true);
                  setSlug(slugify(e.target.value));
                }}
                className="bg-neutral-950/80 border-neutral-800 focus-visible:ring-sky-500/40"
                autoComplete="off"
                spellCheck={false}
              />
            </div>
            <Button
              type="submit"
              size="lg"
              disabled={!canSubmit}
              className={cn(
                "w-full font-medium",
                "bg-gradient-to-r from-sky-500 to-violet-500 hover:from-sky-400 hover:to-violet-400",
                "text-neutral-950",
              )}
            >
              {bind.isPending ? (
                <>
                  <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                  Binding…
                </>
              ) : (
                <>
                  <FolderPlus className="mr-2 h-4 w-4" />
                  Bind folder
                </>
              )}
            </Button>
            {bind.isError && (
              <p className="text-sm text-red-400">
                Bind failed: {bind.error.message}
              </p>
            )}
          </form>

          <div className="mt-8 border-t border-neutral-800 pt-5">
            <p className="text-xs uppercase tracking-widest text-neutral-500 mb-3">
              Recently bound
            </p>
            {folders.isLoading ? (
              <p className="text-sm text-neutral-500">Loading…</p>
            ) : registered.length === 0 ? (
              <p className="text-sm text-neutral-500">
                Nothing yet. Bind a folder above to see it here.
              </p>
            ) : (
              <ul className="space-y-1">
                {registered.map((entry) => (
                  <li key={entry.folder_slug}>
                    <button
                      type="button"
                      onClick={() => onBound(entry.folder_slug)}
                      className={cn(
                        "w-full text-left rounded-md px-3 py-2",
                        "hover:bg-neutral-800/60 transition-colors",
                        "flex items-center justify-between gap-3",
                      )}
                    >
                      <span className="font-medium text-neutral-200">
                        {entry.folder_slug}
                      </span>
                      <span
                        className="text-xs text-neutral-500 font-mono truncate"
                        title={entry.abs_path}
                      >
                        {entry.abs_path}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
