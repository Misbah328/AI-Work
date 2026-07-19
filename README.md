# DNA Gen — MVP

A working software slice of the DNA Gen master architecture (anti-counterfeiting
platform: print-resilient watermarking + physical unclonability + AI risk scoring
+ cryptographic trust). This is a real, runnable implementation of the pieces of
that architecture that are honestly buildable without a physical printer, a
camera rig, or a trained deep model — not a mockup.

See `backend/app/*.py` module docstrings for exactly which classical technique
stands in for which doc-recommended production component, and why. In short:

| Architecture doc layer | This MVP | Status |
|---|---|---|
| §1 Product Identity (UID, key hierarchy) | `crypto.py` | Real: HKDF key hierarchy, 96-bit UID, truncated MAC, Ed25519 registry signature |
| §2 Print-resilient watermark | `watermark.py` | Real DCT mid-band watermark + Reed-Solomon ECC (the doc's own "Phase-1 classical floor" — a learned StegaStamp/HiDDeN encoder needs real paired print-scan training data this environment doesn't have) |
| §2.3 Synchronization | `sync.py` | ArUco fiducials + homography rectification, standing in for a learned spatial-transformer network |
| §3 Print-channel digital twin | `distortion.py` | Non-differentiable demo simulator (blur/noise/JPEG/perspective/gamma) — produces believable "photo of a printed label" test images, not a training-grade twin |
| §4 Physical identity (CDP) | `cdp.py` | Real Tier-1 copy-detection pattern with generation-loss scoring |
| §5 Visual anomaly | `visual.py` | Perceptual-hash heuristic standing in for a trained contrastive embedding network |
| §7 Fusion engine | `fusion.py` | Real auditable weighted fusion → Genuine / Suspicious / Counterfeit / Damaged-Unreadable / Manual Review, with explanations |
| §8 Ledger | `db.py` | Real hash-chained append-only log (SQLite) — the doc's own recommended tier for a single-org deployment, no blockchain |
| §15/§17 Phase-0 gate (real print + photograph, ≥99% recovery across 5+ real devices) | — | **Out of scope.** Requires a real printer and real cameras; cannot happen in a web demo. |

## Repo layout

```
backend/    FastAPI service implementing the pipeline above
frontend/   React + Vite + Tailwind app: Brand Portal, Consumer Scan, Dashboard
```

## Running it

### Backend

```bash
cd backend
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

### Frontend

```bash
cd frontend
npm install
cp .env.example .env   # points VITE_API_URL at the backend
npm run dev
```

Open the printed Vite URL (default `http://localhost:5173`).

## Troubleshooting

**"Failed to fetch" when enrolling or verifying** — this is the browser's raw
error for "couldn't reach the backend at all," not a bug in the request
itself. It means:
- The backend isn't running, or was started and then crashed/exited — check
  the terminal you ran `uvicorn` in.
- It's running on a different port than the frontend expects — set
  `VITE_API_URL` in `frontend/.env` to match (default assumed:
  `http://localhost:8000`).
- Both need to be running **at the same time**, in two separate terminals.

As of this build, the frontend surfaces a clearer message for this case
("Could not reach the DNA Gen backend at ...") instead of the bare browser
error. If you still see literally "Failed to fetch", pull the latest changes.

**"Could not decode image file"** — the upload isn't a format OpenCV can
read. HEIC photos straight off an iPhone are the common case; export/convert
to JPEG or PNG first. PNG (any color mode), JPEG, BMP, and WebP all work.

**A 500 error with an actual message body** — a real bug, not a connectivity
issue; the backend logs the full traceback server-side. Please share the
message and, if possible, the backend terminal's traceback.

## Demo flow

1. **Brand Portal** (`/brand`) — upload any product artwork image, enroll it.
   The server mints a UID, embeds the invisible DCT watermark + Reed-Solomon
   ECC, adds ArUco sync markers and a per-UID copy-detection pattern, and
   signs the enrollment into the registry + ledger. Download the watermarked
   artwork.
2. **Consumer Scan** (`/scan`) — upload that watermarked image, optionally hit
   "Simulate degradation" (none/light/moderate/heavy, 1 or 2 reprint
   generations) to stand in for a real phone photo of a printed label, then
   **Verify**. Watch the verdict and per-signal breakdown change as
   distortion increases — this is the actual decode/fusion pipeline running,
   not a canned response.
3. **Dashboard** (`/dashboard`) — live scan history, verdict breakdown, and
   ledger integrity check.

## Honesty notes

- The classical DCT watermark is deliberately the doc's "Phase-1 floor to
  beat," not the final learned-encoder design (§2.2–2.4) — that requires real
  print/photograph training data this environment can't produce.
- `distortion.py` is a demo convenience, not the differentiable print-channel
  digital twin described in §3 — it exists only to generate plausible test
  images.
- `visual.py`'s anomaly score is a perceptual-hash heuristic, not the trained
  contrastive embedding network in §5, and inherits the same scope limit the
  doc calls out: it catches gross/cheap counterfeits, not a well-resourced
  forger with near-identical stock.
- Fusion weights in `fusion.py` are reasoned starting points, not weights
  calibrated via Platt scaling/isotonic regression on labeled data (§7) —
  there is no labeled scan dataset yet for a brand-new product.
