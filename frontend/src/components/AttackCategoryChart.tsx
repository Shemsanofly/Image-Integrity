import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { CategoryStats } from "../types/api";

// Categorical slots 1-3 of the reference palette (validated: adjacent CVD ΔE ≥ 12.6, normal-vision ΔE ≥ 28.1).
// Slots 2-3 are below 3:1 contrast on white, so a table view is always offered (relief rule).
const SERIES = [
  { key: "success", label: "Success", color: "#257de0" },
  { key: "corrupted_output", label: "Corrupted output", color: "#f47230" },
  { key: "failed", label: "Failed", color: "#00b894" },
] as const;

const SURFACE = "#ffffff";
const TEXT_SECONDARY = "#666666";
const GRID = "#e5e7eb";

type TooltipProps = { active?: boolean; payload?: { payload: CategoryStats }[] };

/** Values and labels in text colours; the swatch carries series identity. Rows follow the stack order. */
function CategoryTooltip({ active, payload }: TooltipProps) {
  const row = active ? payload?.[0]?.payload : undefined;
  if (!row) return null;
  return (
    <div className="rounded-md border border-slate-200 bg-white px-3 py-2 text-xs shadow-md">
      <p className="mb-1 font-semibold text-slate-900">{row.title}</p>
      <table className="tabular-nums">
        <tbody>
          {SERIES.map((s) => (
            <tr key={s.key}>
              <td className="pr-2"><span className="inline-block h-2.5 w-2.5 rounded-sm" style={{ background: s.color }} /></td>
              <td className="pr-4 text-slate-600">{s.label}</td>
              <td className="text-right font-medium text-slate-900">{row[s.key]}</td>
            </tr>
          ))}
          <tr className="border-t border-slate-200">
            <td />
            <td className="pr-4 pt-1 text-slate-600">Total</td>
            <td className="pt-1 text-right font-semibold text-slate-900">{row.total}</td>
          </tr>
        </tbody>
      </table>
    </div>
  );
}

export function AttackCategoryChart({ data }: { data: CategoryStats[] }) {
  const [view, setView] = useState<"chart" | "table">("chart");
  const narrow = typeof window !== "undefined" && window.innerWidth < 640;
  const total = data.reduce((sum, c) => sum + c.total, 0);
  const rows = data.map((c) => ({ ...c, name: c.title }));

  return (
    <div>
      <div className="mb-3 flex items-center justify-between gap-2">
        <p className="text-xs text-slate-500">Experiments per attack category, by execution status ({total} total)</p>
        <div className="inline-flex rounded-md border border-slate-300 text-xs" role="group" aria-label="View">
          {(["chart", "table"] as const).map((v) => (
            <button key={v} type="button" onClick={() => setView(v)} aria-pressed={view === v} className={`px-3 py-1 capitalize ${view === v ? "bg-slate-900 text-white" : "bg-white text-slate-700"}`}>
              {v}
            </button>
          ))}
        </div>
      </div>
      {view === "chart" ? (
        total === 0 ? (
          <p className="text-sm text-slate-500">No experiments yet.</p>
        ) : (
          <div className="h-72" role="img" aria-label="Stacked bar chart of experiments per attack category and status">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={rows} layout="vertical" margin={{ left: 8, right: 16, top: 4, bottom: 4 }} barCategoryGap="28%">
                <CartesianGrid horizontal={false} stroke={GRID} />
                <XAxis type="number" allowDecimals={false} tick={{ fill: TEXT_SECONDARY, fontSize: 12 }} axisLine={false} tickLine={false} />
                <YAxis type="category" dataKey="name" width={narrow ? 110 : 190} tick={{ fill: TEXT_SECONDARY, fontSize: 12 }} axisLine={false} tickLine={false} />
                <Tooltip cursor={{ fill: "rgba(15,23,42,0.04)" }} content={<CategoryTooltip />} isAnimationActive={false} />
                <Legend
                  itemSorter={null}
                  wrapperStyle={{ fontSize: 12 }}
                  formatter={(value: string) => <span style={{ color: TEXT_SECONDARY }}>{value}</span>}
                />
                {SERIES.map((s, i) => (
                  <Bar
                    key={s.key}
                    dataKey={s.key}
                    name={s.label}
                    stackId="status"
                    fill={s.color}
                    stroke={SURFACE}
                    strokeWidth={2}
                    radius={i === SERIES.length - 1 ? [0, 4, 4, 0] : 0}
                    maxBarSize={22}
                    isAnimationActive={false}
                  />
                ))}
              </BarChart>
            </ResponsiveContainer>
          </div>
        )
      ) : (
        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-200 text-xs uppercase tracking-wide text-slate-500">
            <tr>
              <th className="py-2 pr-4 font-medium">Category</th>
              {SERIES.map((s) => <th key={s.key} className="py-2 pr-4 text-right font-medium">{s.label}</th>)}
              <th className="py-2 text-right font-medium">Total</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 tabular-nums">
            {data.map((c) => (
              <tr key={c.category}>
                <td className="py-2 pr-4">{c.title}</td>
                <td className="py-2 pr-4 text-right">{c.success}</td>
                <td className="py-2 pr-4 text-right">{c.corrupted_output}</td>
                <td className="py-2 pr-4 text-right">{c.failed}</td>
                <td className="py-2 text-right font-medium">{c.total}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
