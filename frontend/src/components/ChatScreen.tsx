import { ArrowLeftRight, Camera } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { cn } from "@/lib/utils";

type ChatScreenProps = {
  slug: string;
  displayName?: string | null;
  onSwitchFolder: () => void;
  left: React.ReactNode;
  right: React.ReactNode;
  bottom?: React.ReactNode;
};

export function ChatScreen({
  slug,
  displayName,
  onSwitchFolder,
  left,
  right,
  bottom,
}: ChatScreenProps) {
  const heading = displayName ?? slug;
  return (
    <div className="min-h-screen w-full bg-gradient-to-b from-neutral-950 via-neutral-900 to-neutral-950">
      <header className="flex items-center justify-between border-b border-neutral-800/80 px-6 py-4">
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2 text-xs uppercase tracking-widest text-sky-300/80">
            <Camera className="h-3.5 w-3.5" />
            <span>AAC</span>
          </div>
          <span className="text-neutral-700">/</span>
          <h2 className="text-lg font-semibold tracking-tight text-neutral-100">
            {heading}
          </h2>
          <span className="text-xs font-mono text-neutral-500">{slug}</span>
        </div>
        <Button
          variant="ghost"
          size="sm"
          onClick={onSwitchFolder}
          className="text-neutral-300 hover:text-neutral-100"
        >
          <ArrowLeftRight className="mr-2 h-4 w-4" />
          Switch folder
        </Button>
      </header>

      <div className="grid grid-cols-1 lg:grid-cols-5 gap-6 px-6 py-6">
        <aside className={cn("lg:col-span-2 space-y-6")}>{left}</aside>
        <section className={cn("lg:col-span-3 space-y-6")}>{right}</section>
      </div>
      {bottom}
    </div>
  );
}

export function PanelCard({
  title,
  children,
  className,
}: {
  title?: string;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <Card
      className={cn(
        "border-neutral-800/80 bg-neutral-900/60 backdrop-blur shadow-xl",
        className,
      )}
    >
      {title ? (
        <CardHeader className="pb-3">
          <CardTitle className="text-xs uppercase tracking-widest text-neutral-400">
            {title}
          </CardTitle>
        </CardHeader>
      ) : null}
      <CardContent className={cn(title ? "pt-0" : "pt-6")}>
        {children}
      </CardContent>
    </Card>
  );
}
