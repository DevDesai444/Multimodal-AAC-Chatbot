import { useQuery } from "@tanstack/react-query";
import {
  Bar,
  BarChart,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { PanelCard } from "@/components/ChatScreen";
import { getPriors, type PriorsSnapshot } from "@/lib/api";

export const BUCKET_ORDER = [
  "family",
  "medical",
  "daily_routine",
  "preferences",
  "social",
] as const;

const BUCKET_COLORS: Record<(typeof BUCKET_ORDER)[number], string> = {
  family: "#ec4899",
  medical: "#ef4444",
  daily_routine: "#3b82f6",
  preferences: "#a855f7",
  social: "#22c55e",
};

type ChartDatum = {
  bucket: (typeof BUCKET_ORDER)[number];
  prior: number;
};

export function BucketPriorChart({ slug }: { slug: string | null }) {
  const q = useQuery<PriorsSnapshot>({
    queryKey: ["priors", slug],
    queryFn: () => getPriors(slug!),
    enabled: Boolean(slug),
    staleTime: 2_000,
  });

  const data: ChartDatum[] = BUCKET_ORDER.map((b) => ({
    bucket: b,
    prior: Number(q.data?.priors?.[b] ?? 1.0),
  }));

  return (
    <PanelCard title="Bucket priors">
      <div className="h-44">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            data={data}
            layout="vertical"
            margin={{ top: 4, right: 12, left: 8, bottom: 4 }}
          >
            <XAxis
              type="number"
              tick={{ fill: "#737373", fontSize: 10 }}
              axisLine={{ stroke: "#404040" }}
              tickLine={{ stroke: "#404040" }}
              domain={[0, "dataMax + 0.5"]}
            />
            <YAxis
              type="category"
              dataKey="bucket"
              tick={{ fill: "#a3a3a3", fontSize: 11 }}
              axisLine={{ stroke: "#404040" }}
              tickLine={false}
              width={92}
            />
            <Tooltip
              cursor={{ fill: "rgba(255,255,255,0.04)" }}
              contentStyle={{
                background: "#0a0a0a",
                border: "1px solid #262626",
                borderRadius: 6,
                color: "#e5e5e5",
                fontSize: 12,
              }}
              formatter={(v: unknown) => [Number(v).toFixed(2), "prior"]}
            />
            <Bar dataKey="prior" radius={[0, 4, 4, 0]}>
              {data.map((d) => (
                <Cell key={d.bucket} fill={BUCKET_COLORS[d.bucket]} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </PanelCard>
  );
}
