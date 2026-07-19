import { Link } from "react-router-dom";

const LAYERS = [
  {
    title: "Product Identity",
    status: "Implemented",
    detail:
      "96-bit UID (brand/SKU/batch/serial) + HKDF key hierarchy + truncated MAC. Full record and Ed25519 signature live server-side in the registry, never in the printed payload.",
  },
  {
    title: "Print-Resilient Watermark",
    status: "Implemented (classical baseline)",
    detail:
      "DCT mid-band coefficient watermarking + Reed-Solomon ECC, blind decode. This is the doc's Phase-1 classical floor -- a learned StegaStamp/HiDDeN-style encoder needs real paired print-scan training data this environment doesn't have.",
  },
  {
    title: "Synchronization",
    status: "Implemented (classical substitute)",
    detail:
      "ArUco fiducials + homography rectification stand in for a learned spatial-transformer network -- same role: re-register the capture before decoding.",
  },
  {
    title: "Physical Identity (CDP)",
    status: "Implemented (Tier 1)",
    detail:
      "Per-UID copy-detection pattern. Genuine first-generation prints correlate with the registered reference far better than a reprint-of-a-reprint -- demonstrable with the built-in distortion simulator.",
  },
  {
    title: "Visual Anomaly",
    status: "Heuristic placeholder",
    detail:
      "Perceptual-hash distance vs. the enrolled reference stands in for a trained contrastive embedding network. Catches gross mismatches only, by design -- not primary authentication.",
  },
  {
    title: "Fusion Engine",
    status: "Implemented",
    detail:
      "Auditable weighted combination of every signal into Genuine / Suspicious / Counterfeit / Damaged-Unreadable / Manual Review, with a plain-language explanation of what drove the call.",
  },
  {
    title: "Ledger",
    status: "Implemented",
    detail: "Hash-chained append-only log (SQLite) -- the doc's recommended tier for a single-controlling-org deployment. No blockchain.",
  },
  {
    title: "Physical print-and-photograph validation",
    status: "Out of scope here",
    detail:
      "The doc's actual Phase-0 gate: >=99% payload recovery on real printed, photographed samples across 5+ real devices. Requires a real printer and real cameras -- cannot happen in a web demo.",
  },
];

export default function Landing() {
  return (
    <div className="mx-auto max-w-6xl px-6 py-12">
      <div className="mb-10">
        <p className="mb-2 text-sm font-medium uppercase tracking-wider text-emerald-400">
          Anti-counterfeiting platform &middot; software MVP
        </p>
        <h1 className="mb-4 text-4xl font-bold text-slate-100">DNA Gen</h1>
        <p className="max-w-3xl text-lg text-slate-400">
          A working slice of the master architecture: mint a tamper-evident product identity, embed it as an
          invisible print-resilient watermark plus a physical copy-detection pattern, then verify a (simulated)
          photograph of the printed package through a real decode + fusion pipeline. Everything below is
          functioning code, not a mockup -- run it end to end from Brand Portal to Consumer Scan.
        </p>
        <div className="mt-6 flex gap-3">
          <Link
            to="/brand"
            className="rounded-lg bg-emerald-500 px-5 py-2.5 font-semibold text-slate-950 hover:bg-emerald-400"
          >
            Enroll a product &rarr;
          </Link>
          <Link
            to="/scan"
            className="rounded-lg border border-slate-700 px-5 py-2.5 font-semibold text-slate-200 hover:bg-slate-800"
          >
            Try a consumer scan
          </Link>
        </div>
      </div>

      <h2 className="mb-4 text-xl font-semibold text-slate-100">What's real vs. what's standing in for what</h2>
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        {LAYERS.map((l) => (
          <div key={l.title} className="rounded-xl border border-slate-800 bg-slate-900/50 p-5">
            <div className="mb-2 flex items-center justify-between">
              <h3 className="font-semibold text-slate-100">{l.title}</h3>
              <span
                className={`rounded-full px-2 py-0.5 text-xs font-medium ${
                  l.status.startsWith("Out of scope")
                    ? "bg-slate-700/50 text-slate-400"
                    : l.status.includes("substitute") || l.status.includes("placeholder") || l.status.includes("classical")
                      ? "bg-amber-500/15 text-amber-400"
                      : "bg-emerald-500/15 text-emerald-400"
                }`}
              >
                {l.status}
              </span>
            </div>
            <p className="text-sm text-slate-400">{l.detail}</p>
          </div>
        ))}
      </div>
    </div>
  );
}
