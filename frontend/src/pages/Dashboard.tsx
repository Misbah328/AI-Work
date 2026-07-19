import { useEffect, useState } from "react";
import { getStats, ledgerVerify, listScans, type Stats, type LedgerStatus, type ScanRecord } from "../api";
import VerdictBadge from "../components/VerdictBadge";

const VERDICT_ORDER = ["Genuine", "Suspicious", "Counterfeit", "Damaged/Unreadable", "Manual Review"];

export default function Dashboard() {
  const [stats, setStats] = useState<Stats | null>(null);
  const [ledger, setLedger] = useState<LedgerStatus | null>(null);
  const [scans, setScans] = useState<ScanRecord[]>([]);

  function refresh() {
    getStats().then(setStats).catch(() => {});
    ledgerVerify().then(setLedger).catch(() => {});
    listScans(100).then(setScans).catch(() => {});
  }

  useEffect(() => {
    refresh();
    const id = setInterval(refresh, 5000);
    return () => clearInterval(id);
  }, []);

  return (
    <div className="mx-auto max-w-6xl px-6 py-10">
      <div className="mb-8 flex items-center justify-between">
        <div>
          <h1 className="mb-1 text-2xl font-bold text-slate-100">Brand Dashboard</h1>
          <p className="text-slate-400">Live scan analytics and ledger integrity.</p>
        </div>
        {ledger && (
          <span
            className={`rounded-full border px-3 py-1.5 text-sm font-medium ${
              ledger.valid
                ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-400"
                : "border-red-500/40 bg-red-500/15 text-red-400"
            }`}
          >
            Ledger {ledger.valid ? "intact" : "TAMPERED"} &middot; {ledger.total_entries} entries
          </span>
        )}
      </div>

      <div className="mb-8 grid grid-cols-2 gap-4 md:grid-cols-4">
        <StatCard label="Total scans" value={stats?.total_scans ?? "-"} />
        <StatCard label="Enrolled products" value={stats?.total_enrollments ?? "-"} />
        <StatCard label="Brands" value={stats?.total_brands ?? "-"} />
        <StatCard
          label="Counterfeit-flagged"
          value={stats ? `${stats.by_verdict["Counterfeit"] ?? 0}` : "-"}
        />
      </div>

      <div className="mb-8 rounded-xl border border-slate-800 bg-slate-900/50 p-6">
        <h2 className="mb-4 text-lg font-semibold text-slate-100">Verdict breakdown</h2>
        <div className="space-y-2">
          {VERDICT_ORDER.map((v) => {
            const count = stats?.by_verdict[v] ?? 0;
            const total = stats?.total_scans || 1;
            const pct = (count / total) * 100;
            return (
              <div key={v} className="flex items-center gap-3">
                <div className="w-56 shrink-0 whitespace-nowrap">
                  <VerdictBadge verdict={v} />
                </div>
                <div className="h-3 flex-1 overflow-hidden rounded-full bg-slate-800">
                  <div className="h-full rounded-full bg-slate-500" style={{ width: `${pct}%` }} />
                </div>
                <span className="w-10 text-right text-sm text-slate-400">{count}</span>
              </div>
            );
          })}
        </div>
      </div>

      <h2 className="mb-3 text-lg font-semibold text-slate-100">Recent scans</h2>
      <div className="overflow-x-auto rounded-xl border border-slate-800">
        <table className="w-full text-sm">
          <thead className="bg-slate-900 text-left text-slate-400">
            <tr>
              <th className="px-4 py-2">Time</th>
              <th className="px-4 py-2">UID</th>
              <th className="px-4 py-2">Verdict</th>
              <th className="px-4 py-2">Confidence</th>
              <th className="px-4 py-2">Location</th>
            </tr>
          </thead>
          <tbody>
            {scans.map((s) => (
              <tr key={s.id} className="border-t border-slate-800 text-slate-300">
                <td className="px-4 py-2 whitespace-nowrap">
                  {new Date(s.created_at * 1000).toLocaleString()}
                </td>
                <td className="max-w-[180px] truncate px-4 py-2 font-mono text-xs">{s.uid ?? "-"}</td>
                <td className="px-4 py-2">
                  <VerdictBadge verdict={s.verdict} />
                </td>
                <td className="px-4 py-2">{Math.round(s.confidence * 100)}%</td>
                <td className="px-4 py-2 text-slate-400">{s.location ?? "-"}</td>
              </tr>
            ))}
            {scans.length === 0 && (
              <tr>
                <td colSpan={5} className="px-4 py-6 text-center text-slate-500">
                  No scans yet.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function StatCard({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-5">
      <p className="text-sm text-slate-500">{label}</p>
      <p className="mt-1 text-2xl font-bold text-slate-100">{value}</p>
    </div>
  );
}
