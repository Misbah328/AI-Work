export default function SignalBar({
  label,
  value,
  invert = false,
  suffix,
}: {
  label: string;
  value: number;
  invert?: boolean;
  suffix?: string;
}) {
  const pct = Math.max(0, Math.min(1, value)) * 100;
  const good = invert ? 1 - value : value;
  const color = good >= 0.75 ? "bg-emerald-500" : good >= 0.5 ? "bg-amber-500" : "bg-red-500";
  return (
    <div>
      <div className="mb-1 flex items-center justify-between text-sm">
        <span className="text-slate-300">{label}</span>
        <span className="font-mono text-slate-400">{suffix ?? `${Math.round(value * 100)}%`}</span>
      </div>
      <div className="h-2 w-full overflow-hidden rounded-full bg-slate-800">
        <div className={`h-full rounded-full ${color} transition-all`} style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}
