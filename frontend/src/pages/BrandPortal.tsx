import { useEffect, useState } from "react";
import { enroll, listEnrollments, revokeEnrollment, b64ToDataUrl, type EnrollResponse, type Enrollment } from "../api";

export default function BrandPortal() {
  const [brandName, setBrandName] = useState("Acme Beverages");
  const [skuName, setSkuName] = useState("Cola 330ml");
  const [batchLabel, setBatchLabel] = useState("BATCH-2026-07");
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [result, setResult] = useState<EnrollResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [enrollments, setEnrollments] = useState<Enrollment[]>([]);

  function refresh() {
    listEnrollments().then(setEnrollments).catch(() => {});
  }
  useEffect(refresh, []);

  function onFile(f: File | null) {
    setFile(f);
    setResult(null);
    if (f) setPreview(URL.createObjectURL(f));
  }

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!file) return;
    setLoading(true);
    setError(null);
    try {
      const res = await enroll(brandName, skuName, batchLabel, file);
      setResult(res);
      refresh();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  }

  async function onRevoke(uid: string) {
    await revokeEnrollment(uid);
    refresh();
  }

  return (
    <div className="mx-auto max-w-6xl px-6 py-10">
      <h1 className="mb-1 text-2xl font-bold text-slate-100">Brand Portal</h1>
      <p className="mb-8 text-slate-400">
        Enroll a product: mints a UID, derives the batch line-key MAC, embeds the invisible watermark and the
        physical copy-detection pattern into your artwork, and signs the record into the registry + ledger.
      </p>

      <div className="grid grid-cols-1 gap-8 lg:grid-cols-2">
        <form onSubmit={onSubmit} className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/50 p-6">
          <div>
            <label className="mb-1 block text-sm font-medium text-slate-300">Brand name</label>
            <input
              value={brandName}
              onChange={(e) => setBrandName(e.target.value)}
              required
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-100 outline-none focus:border-emerald-500"
            />
          </div>
          <div>
            <label className="mb-1 block text-sm font-medium text-slate-300">SKU name</label>
            <input
              value={skuName}
              onChange={(e) => setSkuName(e.target.value)}
              required
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-100 outline-none focus:border-emerald-500"
            />
          </div>
          <div>
            <label className="mb-1 block text-sm font-medium text-slate-300">Batch label</label>
            <input
              value={batchLabel}
              onChange={(e) => setBatchLabel(e.target.value)}
              required
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-100 outline-none focus:border-emerald-500"
            />
          </div>
          <div>
            <label className="mb-1 block text-sm font-medium text-slate-300">Product artwork (image)</label>
            <input
              type="file"
              accept="image/*"
              onChange={(e) => onFile(e.target.files?.[0] ?? null)}
              required
              className="w-full text-sm text-slate-400 file:mr-3 file:rounded-lg file:border-0 file:bg-slate-800 file:px-3 file:py-2 file:text-slate-200"
            />
          </div>
          {preview && !result && (
            <img src={preview} alt="preview" className="max-h-56 rounded-lg border border-slate-800" />
          )}
          <button
            type="submit"
            disabled={!file || loading}
            className="w-full rounded-lg bg-emerald-500 px-4 py-2.5 font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-40"
          >
            {loading ? "Embedding watermark..." : "Enroll product"}
          </button>
          {error && <p className="text-sm text-red-400">{error}</p>}
        </form>

        <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-6">
          {!result ? (
            <div className="flex h-full items-center justify-center text-slate-500">
              Enrollment output appears here
            </div>
          ) : (
            <div className="space-y-4">
              <h3 className="font-semibold text-slate-100">Enrolled</h3>
              <img
                src={b64ToDataUrl(result.watermarked_image_png_b64)}
                alt="watermarked"
                className="w-full rounded-lg border border-slate-800"
              />
              <a
                href={b64ToDataUrl(result.watermarked_image_png_b64)}
                download={`dnagen-${result.uid}.png`}
                className="inline-block rounded-lg border border-slate-700 px-3 py-1.5 text-sm text-slate-200 hover:bg-slate-800"
              >
                Download watermarked artwork
              </a>
              <dl className="grid grid-cols-2 gap-2 text-sm">
                <dt className="text-slate-500">UID</dt>
                <dd className="font-mono text-slate-300 break-all">{result.uid}</dd>
                <dt className="text-slate-500">Brand / SKU / Batch</dt>
                <dd className="text-slate-300">
                  {result.brand_id} / {result.sku_id} / {result.batch_id}
                </dd>
                <dt className="text-slate-500">Unit serial</dt>
                <dd className="text-slate-300">{result.unit_serial}</dd>
                <dt className="text-slate-500">MAC (4-bit)</dt>
                <dd className="font-mono text-slate-300">{result.mac4}</dd>
                <dt className="text-slate-500">Watermark PSNR / SSIM</dt>
                <dd className="text-slate-300">
                  {result.psnr_db} dB / {result.ssim}
                </dd>
              </dl>
              <p className="text-xs text-slate-500">
                PSNR/SSIM measure only the invisible watermark region -- the sync markers and CDP patch are
                deliberately visible per the architecture doc.
              </p>
            </div>
          )}
        </div>
      </div>

      <h2 className="mb-3 mt-10 text-lg font-semibold text-slate-100">Enrolled products</h2>
      <div className="overflow-x-auto rounded-xl border border-slate-800">
        <table className="w-full text-sm">
          <thead className="bg-slate-900 text-left text-slate-400">
            <tr>
              <th className="px-4 py-2">UID</th>
              <th className="px-4 py-2">SKU</th>
              <th className="px-4 py-2">Batch</th>
              <th className="px-4 py-2">Serial</th>
              <th className="px-4 py-2">Status</th>
              <th className="px-4 py-2"></th>
            </tr>
          </thead>
          <tbody>
            {enrollments.map((en) => (
              <tr key={en.uid} className="border-t border-slate-800 text-slate-300">
                <td className="max-w-[220px] truncate px-4 py-2 font-mono">{en.uid}</td>
                <td className="px-4 py-2">{en.sku_name}</td>
                <td className="px-4 py-2">{en.batch_label}</td>
                <td className="px-4 py-2">{en.unit_serial}</td>
                <td className="px-4 py-2">
                  {en.revoked ? (
                    <span className="text-red-400">Revoked</span>
                  ) : (
                    <span className="text-emerald-400">Active</span>
                  )}
                </td>
                <td className="px-4 py-2 text-right">
                  {!en.revoked && (
                    <button
                      onClick={() => onRevoke(en.uid)}
                      className="rounded-md border border-slate-700 px-2 py-1 text-xs text-slate-300 hover:bg-slate-800"
                    >
                      Revoke
                    </button>
                  )}
                </td>
              </tr>
            ))}
            {enrollments.length === 0 && (
              <tr>
                <td colSpan={6} className="px-4 py-6 text-center text-slate-500">
                  No products enrolled yet.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
