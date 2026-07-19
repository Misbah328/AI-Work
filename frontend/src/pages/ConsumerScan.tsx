import { useState } from "react";
import { simulateDistortion, verify, b64ToBlob, b64ToDataUrl, type VerifyResponse } from "../api";
import VerdictBadge from "../components/VerdictBadge";
import SignalBar from "../components/SignalBar";

const LEVELS = ["none", "light", "moderate", "heavy"] as const;

export default function ConsumerScan() {
  const [file, setFile] = useState<File | null>(null);
  const [sourcePreview, setSourcePreview] = useState<string | null>(null);

  const [level, setLevel] = useState<(typeof LEVELS)[number]>("moderate");
  const [generations, setGenerations] = useState(1);
  const [distortedB64, setDistortedB64] = useState<string | null>(null);
  const [distorting, setDistorting] = useState(false);

  const [location, setLocation] = useState("Riyadh, SA");
  const [result, setResult] = useState<VerifyResponse | null>(null);
  const [verifying, setVerifying] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function onFile(f: File | null) {
    setFile(f);
    setDistortedB64(null);
    setResult(null);
    setError(null);
    if (f) setSourcePreview(URL.createObjectURL(f));
  }

  async function onSimulate() {
    if (!file) return;
    setDistorting(true);
    setError(null);
    try {
      const res = await simulateDistortion(file, level, generations);
      setDistortedB64(res.image_png_b64);
      setResult(null);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setDistorting(false);
    }
  }

  async function onVerify() {
    if (!file) return;
    setVerifying(true);
    setError(null);
    try {
      const blob = distortedB64 ? b64ToBlob(distortedB64) : file;
      const res = await verify(blob, location);
      setResult(res);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setVerifying(false);
    }
  }

  const capturedImageSrc = distortedB64 ? b64ToDataUrl(distortedB64) : sourcePreview;

  return (
    <div className="mx-auto max-w-6xl px-6 py-10">
      <h1 className="mb-1 text-2xl font-bold text-slate-100">Consumer Scan</h1>
      <p className="mb-8 text-slate-400">
        Upload a watermarked product image (from Brand Portal), optionally simulate a real print+scan photo, then
        run the full verification pipeline: rectify &rarr; decode watermark &rarr; match CDP &rarr; visual check
        &rarr; fuse.
      </p>

      <div className="grid grid-cols-1 gap-8 lg:grid-cols-2">
        <div className="space-y-5">
          <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-6">
            <label className="mb-1 block text-sm font-medium text-slate-300">1. Upload a product image</label>
            <input
              type="file"
              accept="image/*"
              onChange={(e) => onFile(e.target.files?.[0] ?? null)}
              className="w-full text-sm text-slate-400 file:mr-3 file:rounded-lg file:border-0 file:bg-slate-800 file:px-3 file:py-2 file:text-slate-200"
            />
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-6">
            <label className="mb-2 block text-sm font-medium text-slate-300">
              2. Simulate a print + scan photo (optional)
            </label>
            <div className="mb-3 flex flex-wrap gap-2">
              {LEVELS.map((l) => (
                <button
                  key={l}
                  onClick={() => setLevel(l)}
                  className={`rounded-md px-3 py-1.5 text-sm capitalize ${
                    level === l ? "bg-emerald-500 text-slate-950" : "border border-slate-700 text-slate-300"
                  }`}
                >
                  {l}
                </button>
              ))}
            </div>
            <div className="mb-3 flex items-center gap-3 text-sm text-slate-300">
              <span>Generations (reprint-of-a-reprint):</span>
              {[1, 2].map((g) => (
                <label key={g} className="flex items-center gap-1">
                  <input
                    type="radio"
                    checked={generations === g}
                    onChange={() => setGenerations(g)}
                    className="accent-emerald-500"
                  />
                  {g}
                </label>
              ))}
            </div>
            <button
              onClick={onSimulate}
              disabled={!file || distorting}
              className="w-full rounded-lg border border-slate-700 px-4 py-2 text-sm font-semibold text-slate-200 hover:bg-slate-800 disabled:opacity-40"
            >
              {distorting ? "Simulating..." : "Simulate degradation"}
            </button>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-6">
            <label className="mb-1 block text-sm font-medium text-slate-300">3. Scan location (for replay/geo-velocity demo)</label>
            <input
              value={location}
              onChange={(e) => setLocation(e.target.value)}
              className="mb-3 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-100 outline-none focus:border-emerald-500"
            />
            <button
              onClick={onVerify}
              disabled={!file || verifying}
              className="w-full rounded-lg bg-emerald-500 px-4 py-2.5 font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-40"
            >
              {verifying ? "Verifying..." : "Verify"}
            </button>
            {error && <p className="mt-2 text-sm text-red-400">{error}</p>}
          </div>

          {capturedImageSrc && (
            <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4">
              <p className="mb-2 text-xs font-medium uppercase tracking-wide text-slate-500">
                {distortedB64 ? "Simulated captured photo" : "Source image"}
              </p>
              <img src={capturedImageSrc} alt="captured" className="w-full rounded-lg" />
            </div>
          )}
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-6">
          {!result ? (
            <div className="flex h-full min-h-[300px] items-center justify-center text-slate-500">
              Verification result appears here
            </div>
          ) : (
            <div className="space-y-5">
              <div className="flex items-center justify-between">
                <VerdictBadge verdict={result.verdict} large />
                <span className="font-mono text-2xl text-slate-200">{Math.round(result.confidence * 100)}%</span>
              </div>

              {result.product && (
                <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 text-sm">
                  <p className="text-slate-200 font-medium">{result.product.sku_name}</p>
                  <p className="text-slate-500">
                    Batch {result.product.batch_label} &middot; Unit #{result.product.unit_serial}
                  </p>
                  <p className="mt-1 break-all font-mono text-xs text-slate-500">UID {result.uid}</p>
                </div>
              )}

              <div>
                <p className="mb-2 text-sm font-medium text-slate-300">Why:</p>
                <ul className="space-y-1 text-sm text-slate-400">
                  {result.explanation.map((e, i) => (
                    <li key={i} className="flex gap-2">
                      <span className="text-slate-600">&bull;</span>
                      {e}
                    </li>
                  ))}
                </ul>
              </div>

              <div className="space-y-3">
                <SignalBar label="Watermark decode confidence" value={result.signals.decode_confidence} />
                <SignalBar
                  label={`ECC status: ${result.signals.ecc_status}`}
                  value={result.signals.ecc_status === "clean" ? 1 : result.signals.ecc_status === "corrected" ? 0.55 : 0}
                />
                <SignalBar label="Synchronization confidence" value={result.signals.sync_confidence} />
                <SignalBar label="Physical CDP similarity" value={result.signals.cdp_similarity} />
                <SignalBar label="Visual anomaly" value={result.signals.visual_anomaly} invert />
                <SignalBar label="Replay / geo-velocity risk" value={result.signals.replay_risk} invert />
              </div>

              <details className="text-xs text-slate-500">
                <summary className="cursor-pointer text-slate-400">Rectified image (what the decoder actually saw)</summary>
                <img
                  src={b64ToDataUrl(result.rectified_preview_png_b64)}
                  alt="rectified"
                  className="mt-2 w-full rounded-lg border border-slate-800"
                />
              </details>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
