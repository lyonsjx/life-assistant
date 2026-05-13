export type SortOption = {
  value: string;
  label: string;
};

export function SortSelect({
  label = "Sort",
  value,
  options,
  onChange,
}: {
  label?: string;
  value: string;
  options: SortOption[];
  onChange: (value: string) => void;
}) {
  return (
    <label className="grid gap-1 text-sm font-semibold text-slate-700">
      <span>{label}</span>
      <select
        className="min-h-10 rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-medium text-slate-800 outline-none transition focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100"
        value={value}
        onChange={(event) => onChange(event.target.value)}
      >
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </label>
  );
}
