import { useEffect, useState } from "react";
import { Lightbulb, Loader2 } from "lucide-react";

import { getActiveInsights } from "./api";
import type { Insight } from "./types";

type Props = {
  sourceModule?: string;
  sourceModules?: string[];
  title?: string;
  limit?: number;
};

export default function ModuleInsightsPanel({ sourceModule, sourceModules, title = "Insights", limit = 4 }: Props) {
  const [insights, setInsights] = useState<Insight[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const sourceKey = (sourceModules ?? (sourceModule ? [sourceModule] : [])).join(",");

  useEffect(() => {
    let active = true;
    const modules = sourceKey ? sourceKey.split(",") : [];
    setIsLoading(true);
    Promise.all(modules.map((module) => getActiveInsights({ source_module: module, limit })))
      .then((groups) => {
        if (!active) return;
        const byId = new Map<number, Insight>();
        groups.flat().forEach((insight) => byId.set(insight.id, insight));
        setInsights(Array.from(byId.values()).slice(0, limit));
      })
      .catch(() => {
        if (active) setInsights([]);
      })
      .finally(() => {
        if (active) setIsLoading(false);
      });
    return () => {
      active = false;
    };
  }, [limit, sourceKey]);

  return (
    <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
      <div className="mb-4 flex items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold">{title}</h2>
          <p className="mt-1 text-sm text-stone-500">Active rule-based signals for this module.</p>
        </div>
        {isLoading ? <Loader2 className="h-4 w-4 animate-spin text-stone-500" aria-hidden="true" /> : <Lightbulb className="h-4 w-4 text-cyan-700" aria-hidden="true" />}
      </div>
      {!insights.length ? (
        <p className="text-sm text-stone-500">No active insights.</p>
      ) : (
        <div className="grid gap-2">
          {insights.map((insight) => (
            <article key={insight.id} className="rounded-md border border-stone-200 bg-stone-50 px-3 py-2">
              <div className="mb-1 flex flex-wrap items-center gap-2">
                <span className="rounded-full bg-white px-2 py-0.5 text-xs font-semibold uppercase text-stone-600 ring-1 ring-stone-200">{insight.severity}</span>
                <span className="text-xs capitalize text-stone-500">{insight.insight_type.replace("_", " ")}</span>
              </div>
              <p className="font-semibold text-slate-950">{insight.title}</p>
              {insight.description ? <p className="mt-1 text-sm leading-6 text-stone-600">{insight.description}</p> : null}
            </article>
          ))}
        </div>
      )}
    </section>
  );
}
