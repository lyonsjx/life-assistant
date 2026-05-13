import { useEffect, useState } from "react";
import { Lightbulb, Loader2 } from "lucide-react";

import { getActiveInsights } from "./api";
import { EmptyState, LoadingState, SectionCard, SeverityBadge, StatusBadge } from "./components/ui";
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
    <SectionCard
      title={title}
      description="Active rule-based signals for this module."
      actions={
        isLoading ? <Loader2 className="h-4 w-4 animate-spin text-stone-500" aria-hidden="true" /> : <Lightbulb className="h-4 w-4 text-cyan-700" aria-hidden="true" />
      }
      bodyClassName="grid gap-2"
    >
      {isLoading ? (
        <LoadingState label="Loading insights" className="py-4" />
      ) : !insights.length ? (
        <EmptyState title="No active insights." description="This module has no current rule-based signals." className="py-6" />
      ) : (
        <div className="grid gap-2">
          {insights.map((insight) => (
            <article key={insight.id} className="rounded-md border border-stone-200 bg-stone-50 px-3 py-2">
              <div className="mb-1 flex flex-wrap items-center gap-2">
                <SeverityBadge severity={insight.severity} />
                <StatusBadge status={insight.insight_type} />
              </div>
              <p className="font-semibold text-slate-950">{insight.title}</p>
              {insight.description ? <p className="mt-1 text-sm leading-6 text-stone-600">{insight.description}</p> : null}
            </article>
          ))}
        </div>
      )}
    </SectionCard>
  );
}
