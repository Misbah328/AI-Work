import { NavLink } from "react-router-dom";

const links = [
  { to: "/", label: "Overview", end: true },
  { to: "/brand", label: "Brand Portal" },
  { to: "/scan", label: "Consumer Scan" },
  { to: "/dashboard", label: "Dashboard" },
];

export default function Nav() {
  return (
    <header className="border-b border-slate-800 bg-slate-950/80 backdrop-blur sticky top-0 z-10">
      <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-4">
        <div className="flex items-center gap-2">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-emerald-400 to-teal-600 font-bold text-slate-950">
            D
          </div>
          <span className="font-semibold text-slate-100">DNA Gen</span>
          <span className="rounded-full border border-slate-700 px-2 py-0.5 text-xs text-slate-400">MVP</span>
        </div>
        <nav className="flex gap-1">
          {links.map((l) => (
            <NavLink
              key={l.to}
              to={l.to}
              end={l.end}
              className={({ isActive }) =>
                `rounded-md px-3 py-1.5 text-sm font-medium transition-colors ${
                  isActive ? "bg-slate-800 text-slate-100" : "text-slate-400 hover:text-slate-200"
                }`
              }
            >
              {l.label}
            </NavLink>
          ))}
        </nav>
      </div>
    </header>
  );
}
