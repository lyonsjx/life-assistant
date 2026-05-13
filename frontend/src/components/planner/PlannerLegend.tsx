const legendItems = [
  ["fitness", "Fitness"],
  ["meals", "Meals"],
  ["housework", "Housework"],
  ["finance", "Finance"],
  ["admin", "Admin"],
  ["work", "Work"],
  ["school", "School"],
  ["review", "Review"],
  ["calendar", "Calendar"],
  ["sleep", "Sleep"],
];

export function PlannerLegend() {
  return (
    <div className="flex flex-wrap gap-2 text-xs">
      {legendItems.map(([key, label]) => (
        <span key={key} className={`planner-legend-chip planner-legend-${key}`}>
          {label}
        </span>
      ))}
      <span className="planner-legend-chip border-rose-300 bg-rose-50 text-rose-900">Conflict</span>
      <span className="planner-legend-chip border-amber-300 bg-amber-50 text-amber-900">Sync issue</span>
    </div>
  );
}
