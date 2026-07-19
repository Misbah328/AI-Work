const STYLES: Record<string, string> = {
  Genuine: "bg-emerald-500/15 text-emerald-400 border-emerald-500/40",
  Suspicious: "bg-amber-500/15 text-amber-400 border-amber-500/40",
  Counterfeit: "bg-red-500/15 text-red-400 border-red-500/40",
  "Damaged/Unreadable": "bg-slate-500/15 text-slate-300 border-slate-500/40",
  "Manual Review": "bg-sky-500/15 text-sky-400 border-sky-500/40",
};

export default function VerdictBadge({ verdict, large = false }: { verdict: string; large?: boolean }) {
  const cls = STYLES[verdict] ?? STYLES["Manual Review"];
  return (
    <span
      className={`inline-flex items-center gap-2 whitespace-nowrap rounded-full border font-semibold ${cls} ${
        large ? "px-5 py-2 text-xl" : "px-3 py-1 text-sm"
      }`}
    >
      <span className={`rounded-full bg-current ${large ? "h-2.5 w-2.5" : "h-2 w-2"}`} />
      {verdict}
    </span>
  );
}
