"""Run all 10 demo inputs in samples/ and print a summary table.

Usage (from truthlens/ folder):
    .\\backend\\venv\\Scripts\\python.exe demo_check.py
    .\\backend\\venv\\Scripts\\python.exe demo_check.py --url http://localhost:8000
"""
import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
SAMPLES_DIR = os.path.join(ROOT, "samples")
BACKEND_DIR = os.path.join(ROOT, "backend")


def _run_in_process(items):
    sys.path.insert(0, BACKEND_DIR)
    os.chdir(BACKEND_DIR)

    import fusion
    import main
    import media_engine
    import verify

    results = []
    for item in items:
        path = os.path.join(SAMPLES_DIR, item["file"])
        kind = item["type"]
        try:
            if kind == "text":
                text = open(path, encoding="utf-8").read().strip()
                res = main.check_text(main.TextIn(text=text))
            elif kind == "url":
                url = open(path, encoding="utf-8").read().strip()
                res = main.check_url(main.UrlIn(url=url))
            elif kind == "image":
                data = open(path, "rb").read()
                m = media_engine.analyze_image(data)
                rev = verify.reverse_image_lookup(data, "")
                fc = verify.fact_check("")
                m["reasons"] = list(m.get("reasons", [])) + rev["reasons"] + fc["reasons"]
                res = fusion.fuse({"media": m})
                res["sources"] = fc["matches"] + rev["sources"]
            elif kind == "video":
                data = open(path, "rb").read()
                m = media_engine.analyze_video(data)
                res = fusion.fuse({"media": m})
                res["sources"] = []
            else:
                res = {"verdict": "Uncertain", "confidence": 0, "fake_score": 0.5, "reasons": ["Unknown type"]}
        except Exception as e:
            res = {"verdict": "Error", "confidence": 0, "fake_score": 0.0, "reasons": [f"{type(e).__name__}: {e}"]}
        results.append((item, res))
    return results


def _run_http(items, base_url):
    import requests

    base = base_url.rstrip("/")
    results = []
    for item in items:
        path = os.path.join(SAMPLES_DIR, item["file"])
        kind = item["type"]
        try:
            if kind == "text":
                text = open(path, encoding="utf-8").read().strip()
                r = requests.post(f"{base}/check-text", json={"text": text}, timeout=120)
            elif kind == "url":
                url = open(path, encoding="utf-8").read().strip()
                r = requests.post(f"{base}/check-url", json={"url": url}, timeout=120)
            else:
                mime = "video/mp4" if kind == "video" else "image/jpeg"
                with open(path, "rb") as f:
                    r = requests.post(f"{base}/check-media", files={"file": (item["file"], f, mime)}, timeout=120)
            res = r.json() if r.ok else {"verdict": f"HTTP {r.status_code}", "confidence": 0, "fake_score": 0.0, "reasons": [r.text[:80]]}
        except Exception as e:
            res = {"verdict": "Error", "confidence": 0, "fake_score": 0.0, "reasons": [f"{type(e).__name__}: {e}"]}
        results.append((item, res))
    return results


def _print_table(rows):
    header = f"{'#':<3} {'Sample':<21} {'Type':<6} {'Verdict':<10} {'Conf':<6} {'Score':<6} Top Reason"
    print(header)
    print("-" * 105)
    for idx, (item, res) in enumerate(rows, 1):
        verdict = str(res.get("verdict", "?"))
        conf = f"{res.get('confidence', 0)}%"
        score = f"{res.get('fake_score', 0):.2f}"
        reason = (res.get("reasons") or [""])[0].replace("\n", " ")
        if len(reason) > 52:
            reason = reason[:49] + "..."
        print(f"{idx:<3} {item['name']:<21} {item['type']:<6} {verdict:<10} {conf:<6} {score:<6} {reason}")


def main():
    parser = argparse.ArgumentParser(description="Run TruthLens demo checks on all samples.")
    parser.add_argument("--url", help="Optional live backend URL (e.g. http://localhost:8000)")
    args = parser.parse_args()

    manifest_path = os.path.join(SAMPLES_DIR, "manifest.json")
    with open(manifest_path, encoding="utf-8") as f:
        items = json.load(f)

    rows = _run_http(items, args.url) if args.url else _run_in_process(items)
    _print_table(rows)


if __name__ == "__main__":
    main()
