# TruthLens

AI-powered fake news, link, and deepfake checker built with FastAPI (backend), React + Vite (frontend), and a Manifest V3 Chrome extension.

## Features

- **Text check (`POST /check-text`)**: Writing-style heuristics (or optional Hugging Face `TEXT_MODEL`), Wikipedia + NLI claim verification (`MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli`), and Google Fact Check Tools API.
- **Image & video deepfake check (`POST /check-media`)**: Pretrained Hugging Face classifier (`Organika/sdxl-detector` by default), EXIF / PNG metadata clues, resolution & JPEG compression clues, optional Google Cloud Vision reverse image search (`GOOGLE_VISION_KEY`), and video analysis that samples up to 8 frames evenly, crops detected faces with OpenCV YuNet (`FaceDetectorYN` / Haar cascade fallback, or full frame when no face is found), and returns average score, max score, and fake-frame count.
- **URL article check (`POST /check-url`)**: Extracts page title and main article text (`requests` + `BeautifulSoup`) and runs credibility + claim verification.
- **Multilingual support**: Detects English, Hindi, and Kannada inputs (`langdetect` + Unicode script checks), translates non-English claims to English for verification while keeping the original text, and includes an **English / हिन्दी / ಕನ್ನಡ** UI switcher.
- **Voice input and output**: Dictate text checks in English, Hindi, or Kannada and read result summaries aloud in the browser.
- **Community reports (`POST /report`, `GET /reports`)**: Report checked items and view the recent community log in the **Reports** view.
- **Accounts and history**: Optional registration/login adds a profile and private check history; checking remains available to guests.
- **Shareable result cards**: Generate a revocable public link and 1080x1080 PNG for a result. Cards include the claim by default for text checks; media claim text is omitted unless enabled.
- **Chrome extension (`extension/`)**: Right-click menu **"Check with TruthLens"** for selected text and images, plus popup results and configurable backend URL.

---

## Setup (Windows PowerShell)

### 1. Backend
```powershell
cd truthlens\backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
uvicorn main:app --reload --port 8000
```
API docs: http://localhost:8000/docs

### 2. Frontend
```powershell
cd truthlens\frontend
npm install
npm run dev
```
Open the URL printed by Vite (usually http://localhost:5173).

### 3. Chrome Extension (Unpacked)
See [extension/README.md](extension/README.md) to load `truthlens/extension` via `chrome://extensions` → **Developer mode** → **Load unpacked**.

---

## Environment Variables (`backend/.env`)

| Variable | Default | Description |
| :--- | :--- | :--- |
| `TEXT_MODEL` | *(empty)* | Optional Hugging Face text-classification model ID. Empty = heuristic check. |
| `FAKE_LABELS` | `fake,label_1` | Comma-separated lowercase labels treated as fake for `TEXT_MODEL`. |
| `IMAGE_MODEL` | `Organika/sdxl-detector` | Hugging Face image-classification model ID (`none` to disable). |
| `AI_LABELS` | `artificial,ai,fake,deepfake` | Comma-separated lowercase labels treated as AI-generated for `IMAGE_MODEL`. |
| `FACTCHECK_API_KEY` | *(empty)* | Optional Google Fact Check Tools API key. |
| `GOOGLE_VISION_KEY` | *(empty)* | Optional Google Cloud Vision API key for reverse image Web Detection. |
| `TRANSLATION_MODEL` | *(empty)* | Optional Hugging Face translation model; empty uses `deep-translator`. |
| `CORS_ORIGINS` | `*` | Comma-separated allowed CORS origins (e.g. `https://your-app.vercel.app`). |
| `MAX_UPLOAD_MB` | `25` | Maximum upload size in megabytes for `/check-media`. |
| `MAX_VIDEO_MB` | `25` | Maximum video upload size in megabytes for `analyze_video`. |
| `MAX_VIDEO_SECONDS` | `60` | Maximum allowed video duration in seconds. |
| `VIDEO_FAKE_THRESHOLD` | `0.5` | Per-frame AI probability threshold above which a frame counts as fake. |
| `NLI_MODEL` | `MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli` | Hugging Face NLI model used for Wikipedia claim verification. |
| `NLI_SUPPORT` | `0.85` | Minimum NLI entailment score to mark a claim as supported. |
| `NLI_CONTRA` | `0.85` | Minimum NLI contradiction score to mark a claim as contradicted. |
| `REQUEST_TIMEOUT` | `10` | HTTP request timeout in seconds for external lookups. |
| `RATE_LIMIT_REQUESTS` | `60` | Per-IP request limit per window (`0` disables rate limiting). |
| `RATE_LIMIT_WINDOW_SEC` | `60` | Rate limit window duration in seconds. |
| `LOG_LEVEL` | `INFO` | Python logging level (`DEBUG`, `INFO`, `WARNING`, `ERROR`). |
| `DATABASE_URL` | `reports.db` | SQLite database path or `sqlite:///` URL; other database engines are not supported. |
| `PUBLIC_BASE_URL` | *(request host)* | Public backend base URL used in card, share-page, and Open Graph links (e.g. `https://truthlens-api.example.com`). |
| `ENV` | `development` | Set to `production` when deployed; production refuses the development JWT secret. |
| `JWT_SECRET` | development-only fallback | JWT signing secret; set a unique strong value in production. |
| `JWT_EXPIRE_MINUTES` | `120` | Access-token lifetime in minutes. |
| `ADMIN_EMAIL` | *(empty)* | Email that receives the admin role when registering. |
| `AUTH_RATE_LIMIT_REQUESTS` | `5` | Register/login attempts allowed per IP during the auth rate-limit window. |
| `AUTH_RATE_LIMIT_WINDOW_SEC` | `60` | Register/login rate-limit window in seconds. |

Frontend variable (`frontend/.env`):
- `VITE_API`: Backend base URL (defaults to `http://localhost:8000`).

## Shareable Result Cards

- `POST /card` saves result metadata and returns a random public ID, a share-page URL, and a PNG URL. Guest requests also receive a one-time delete token; keep it private because it is required to revoke that guest link.
- `GET /card/{public_id}.png` returns a 1080x1080 PNG. `GET /r/{public_id}` returns the public preview page with Open Graph metadata. A signed-in owner can revoke a report with `DELETE /r/{public_id}`; guests must submit their delete token in the request body.
- Uploaded image and video files are never included in the card request or saved. The claim text can be excluded; media checks default to excluding it.
- Bundled Noto Sans Latin, Devanagari, and Kannada fonts are in `backend/fonts/`, with their SIL Open Font License notices alongside them. English, Hindi, and Kannada sample PNGs are in `samples/`.

---

## Running Tests & Demo

### Unit Tests (`pytest`)
```powershell
cd truthlens\backend
.\venv\Scripts\python.exe -m pytest -v
```

### 10-Sample Demo Script
```powershell
cd truthlens
.\backend\venv\Scripts\python.exe demo_check.py
```
Or against a running backend server:
```powershell
.\backend\venv\Scripts\python.exe demo_check.py --url http://localhost:8000
```

---

## Deployment Notes

### Backend on Render (Docker)
1. Push the repository to GitHub.
2. In Render, create a new **Web Service** pointing to your repo, set **Root Directory** to `truthlens/backend`, and choose **Docker** (uses `backend/Dockerfile`).
3. Set environment variables in Render (`CORS_ORIGINS=https://your-frontend.vercel.app`, `IMAGE_MODEL=Organika/sdxl-detector`, and any optional API keys).
4. Note: CPU-only free/starter instances with low RAM (512 MB) may not fit PyTorch + Swin + DeBERTa together in memory; choose a plan with ≥2 GB RAM or set `IMAGE_MODEL=none` / lighter models for constrained tiers.
5. Set `ENV=production` and a unique, strong `JWT_SECRET`. Set `PUBLIC_BASE_URL` to the public backend URL so share previews use a stable absolute URL. The database currently uses SQLite only; Render's local filesystem is ephemeral and the database is wiped on redeploy, so share links and accounts can disappear. If your Render plan provides a persistent disk mounted at `/var/data`, set `DATABASE_URL=sqlite:////var/data/reports.db`. PostgreSQL connection strings are not supported by this backend yet.

### Frontend on Vercel
1. In Vercel, import the repository and set **Root Directory** to `truthlens/frontend`.
2. Framework preset: **Vite** (`npm run build`, output directory `dist`).
3. Add environment variable `VITE_API=https://your-render-backend.onrender.com`.

---

## Limitations

- **Image detector accuracy & false positives**: On a 20-image CPU benchmark (10 real photos + 10 AI-generated images from 10 generators), `Organika/sdxl-detector` achieved **80% (16/20)** overall accuracy (10/10 AI detected, 6/10 real correct, with 4 false positives on compressed/no-EXIF photos). Treat the score as one signal, never definitive proof.
- **CPU latency & cold starts**: First inference loads ~348 MB (`Organika/sdxl-detector`) and ~738 MB (`DeBERTa-v3-base-mnli-fever-anli`) on CPU, taking several seconds on initial load.
- **Text heuristic fallback**: Without `TEXT_MODEL` set, text style scoring relies on sensational keyword/capitalization heuristics.
- **Wikipedia NLI sensitivity**: `claim_verify.py` searches English Wikipedia top 3 results; if the top search result discusses a misconception (e.g. *Geocentrism* for *"the earth goes around the sun"*), NLI can misinterpret context.
- **Optional external APIs**: Fact Check Tools API (`FACTCHECK_API_KEY`) and Reverse Image Search (`GOOGLE_VISION_KEY`) are skipped when keys are absent, and free translation services (`MyMemory` / `GoogleTranslator`) can rate-limit or fail offline.
- **Video detection scope**: `analyze_video` runs the same still-image detector (`Organika/sdxl-detector`) on up to 8 evenly sampled frames (cropping the largest OpenCV-detected face when found). It does not evaluate temporal motion/lip-sync consistency across frames, and face detection can miss extreme angles or occluded faces (falling back to the full frame).
- **Single-process SQLite & in-memory rate limiting**: `reports.db` and the per-IP rate limiter are local to a single process and do not share state across multiple workers.

## Privacy

- When you register, TruthLens stores your name, email, password hash, role, and account timestamps. Plain-text passwords are not stored or logged.
- Signed-in checks and reports may be stored in your private history, including submitted claim text, verdict, reasons, source links, and timestamps. Guest checking does not create account history. Community reports submitted through **Report this** remain visible in the community report list.
- Uploaded image and video files are analyzed in memory and are not stored. For media checks, history may contain the caption and analysis result, but not the uploaded file.
- Voice recognition is performed by the browser and TruthLens sends only the resulting text with a normal text check; audio is not uploaded to the TruthLens backend. Chrome's speech recognizer may use Google's online service.
- Shared results store verdict metadata, reasons, sources, timestamps, and (only when selected) claim text. Anyone with a public share URL can view its card; signed-in owners can delete their share, and guest shares require the returned delete token. The share token is not stored in plain text.
- Delete individual or all history from **My History**. Delete your account from **Profile** to remove the account and its associated history and user-linked report records. Guest community reports remain in the community report list.
