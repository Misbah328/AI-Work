const BASE = import.meta.env.VITE_API_URL || "http://localhost:8000";

// Wraps fetch() so a raw network failure (backend not running, wrong port,
// crashed process) surfaces as an actionable message instead of the browser's
// bare "Failed to fetch" -- which gives no clue *why* the request didn't land.
async function apiFetch(path: string, init?: RequestInit): Promise<Response> {
  try {
    return await fetch(`${BASE}${path}`, init);
  } catch {
    throw new Error(
      `Could not reach the DNA Gen backend at ${BASE}. Is it running? ` +
        `(cd backend && uvicorn app.main:app --port 8000 -- see README)`
    );
  }
}

async function handle<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = body.detail || detail;
    } catch {
      /* ignore */
    }
    throw new Error(detail);
  }
  return res.json();
}

export interface EnrollResponse {
  uid: string;
  uid_hex: string;
  brand_id: number;
  brand_name: string;
  sku_id: number;
  sku_name: string;
  batch_id: number;
  batch_label: string;
  unit_serial: number;
  mac4: number;
  signature: string;
  psnr_db: number;
  ssim: number;
  watermarked_image_png_b64: string;
}

export function enroll(
  brandName: string,
  skuName: string,
  batchLabel: string,
  file: File
): Promise<EnrollResponse> {
  const form = new FormData();
  form.append("brand_name", brandName);
  form.append("sku_name", skuName);
  form.append("batch_label", batchLabel);
  form.append("file", file);
  return apiFetch("/api/enroll", { method: "POST", body: form }).then((r) => handle<EnrollResponse>(r));
}

export interface DistortResponse {
  image_png_b64: string;
  level: string;
  generations: number;
}

export function simulateDistortion(
  file: File | Blob,
  level: string,
  generations: number
): Promise<DistortResponse> {
  const form = new FormData();
  form.append("file", file, "image.png");
  form.append("level", level);
  form.append("generations", String(generations));
  return apiFetch("/api/simulate-distortion", { method: "POST", body: form }).then((r) => handle<DistortResponse>(r));
}

export interface VerifySignals {
  decode_success: boolean;
  ecc_status: string;
  decode_confidence: number;
  sync_confidence: number;
  cdp_similarity: number;
  visual_anomaly: number;
  mac_valid: boolean;
  record_found: boolean;
  record_revoked: boolean;
  replay_risk: number;
}

export interface VerifyResponse {
  verdict: string;
  confidence: number;
  explanation: string[];
  signals: VerifySignals;
  quality_ok: boolean;
  used_fallback_rectification: boolean;
  uid: string | null;
  fields: Record<string, number> | null;
  product: {
    brand_id: number;
    sku_name: string;
    batch_label: string;
    unit_serial: number;
  } | null;
  rectified_preview_png_b64: string;
}

export function verify(file: File | Blob, location: string): Promise<VerifyResponse> {
  const form = new FormData();
  form.append("file", file, "capture.png");
  form.append("location", location);
  return apiFetch("/api/verify", { method: "POST", body: form }).then((r) => handle<VerifyResponse>(r));
}

export interface Enrollment {
  uid: string;
  brand_id: number;
  sku_id: number;
  sku_name: string;
  batch_id: number;
  batch_label: string;
  unit_serial: number;
  mac4: number;
  signature: string;
  psnr: number;
  ssim: number;
  revoked: number;
  created_at: number;
}

export function listEnrollments(): Promise<Enrollment[]> {
  return apiFetch("/api/enrollments").then((r) => handle<Enrollment[]>(r));
}

export function revokeEnrollment(uid: string): Promise<{ ok: boolean }> {
  return apiFetch(`/api/enrollments/${uid}/revoke`, { method: "POST" }).then((r) => handle<{ ok: boolean }>(r));
}

export interface Brand {
  brand_id: number;
  name: string;
  created_at: number;
}

export function listBrands(): Promise<Brand[]> {
  return apiFetch("/api/brands").then((r) => handle<Brand[]>(r));
}

export interface ScanRecord {
  id: number;
  uid: string | null;
  verdict: string;
  confidence: number;
  signals: VerifySignals;
  explanation: string[];
  location: string | null;
  created_at: number;
}

export function listScans(limit = 200): Promise<ScanRecord[]> {
  return apiFetch(`/api/scans?limit=${limit}`).then((r) => handle<ScanRecord[]>(r));
}

export interface Stats {
  total_scans: number;
  by_verdict: Record<string, number>;
  total_enrollments: number;
  total_brands: number;
}

export function getStats(): Promise<Stats> {
  return apiFetch("/api/stats").then((r) => handle<Stats>(r));
}

export interface LedgerStatus {
  valid: boolean;
  broken_at_id: number | null;
  total_entries: number;
}

export function ledgerVerify(): Promise<LedgerStatus> {
  return apiFetch("/api/ledger/verify").then((r) => handle<LedgerStatus>(r));
}

export function b64ToBlob(b64: string, mime = "image/png"): Blob {
  const bytes = atob(b64);
  const arr = new Uint8Array(bytes.length);
  for (let i = 0; i < bytes.length; i++) arr[i] = bytes.charCodeAt(i);
  return new Blob([arr], { type: mime });
}

export function b64ToDataUrl(b64: string, mime = "image/png"): string {
  return `data:${mime};base64,${b64}`;
}
