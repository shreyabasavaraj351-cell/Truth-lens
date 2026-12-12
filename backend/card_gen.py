"""Shareable 1080x1080 PNG result card renderer (Pillow) and Open Graph HTML page."""
import datetime
import html
import io
import os
import re
from urllib.parse import urlparse

from PIL import Image, ImageDraw, ImageFont

FONTS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")
FONT_LATIN = os.path.join(FONTS_DIR, "NotoSans-Regular.ttf")
FONT_DEVANAGARI = os.path.join(FONTS_DIR, "NotoSansDevanagari-Regular.ttf")
FONT_KANNADA = os.path.join(FONTS_DIR, "NotoSansKannada-Regular.ttf")

BLACK = (17, 17, 17)
GOLD = (212, 175, 55)
CREAM = (245, 240, 230)
CHARCOAL = (41, 41, 41)
MUTED = (184, 180, 173)

VERDICT_STYLES = {
    "Real": {"color": (34, 197, 94), "bg": (20, 83, 45), "label": "REAL"},
    "Fake": {"color": (239, 68, 68), "bg": (127, 29, 29), "label": "FAKE"},
    "Uncertain": {"color": (245, 158, 11), "bg": (120, 53, 15), "label": "UNCERTAIN"},
}


def _select_font_path(text: str) -> str | None:
    if re.search(r"[\u0900-\u097F]", text or "") and os.path.exists(FONT_DEVANAGARI):
        return FONT_DEVANAGARI
    if re.search(r"[\u0C80-\u0CFF]", text or "") and os.path.exists(FONT_KANNADA):
        return FONT_KANNADA
    if os.path.exists(FONT_LATIN):
        return FONT_LATIN
    return None


def _get_font(size: int, text: str = "", bold: bool = False):
    path = _select_font_path(text)
    if not path:
        raise RuntimeError("Bundled Noto Sans font files are missing")
    try:
        font = ImageFont.truetype(path, size)
    except OSError as exc:
        raise RuntimeError(f"Could not load bundled Noto Sans font: {os.path.basename(path)}") from exc
    if bold and hasattr(font, "set_variation_by_name"):
        try:
            font.set_variation_by_name("Bold")
        except OSError:
            pass
    return font


def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font, max_width: int, max_lines: int) -> list[str]:
    clean = re.sub(r"\s+", " ", (text or "")).strip()
    if not clean:
        return []

    words = clean.split(" ")
    lines = []
    cur = ""
    for word in words:
        candidate = f"{cur} {word}".strip() if cur else word
        bbox = draw.textbbox((0, 0), candidate, font=font)
        if bbox[2] - bbox[0] <= max_width:
            cur = candidate
        else:
            if cur:
                lines.append(cur)
                if len(lines) >= max_lines:
                    break
            # Hard-break an extra-long single word
            if draw.textbbox((0, 0), word, font=font)[2] > max_width:
                trimmed = word
                while len(trimmed) > 3 and draw.textbbox((0, 0), trimmed + "...", font=font)[2] > max_width:
                    trimmed = trimmed[:-1]
                cur = trimmed + "..."
            else:
                cur = word
    if cur and len(lines) < max_lines:
        lines.append(cur)

    # Add ellipsis if we truncated words
    joined_len = sum(len(l) for l in lines)
    if len(lines) == max_lines and joined_len < len(clean) - 2:
        last = lines[-1]
        while len(last) > 3 and draw.textbbox((0, 0), last + "...", font=font)[2] > max_width:
            last = last[:-1]
        if not last.endswith("..."):
            lines[-1] = last.rstrip(" .,") + "..."
    return lines


def _top_source_domain(sources: list | None) -> str:
    for s in sources or []:
        if not isinstance(s, dict):
            continue
        url = (s.get("url") or "").strip()
        if url:
            host = urlparse(url).netloc.replace("www.", "")
            if host:
                return host
        pub = (s.get("publisher") or "").strip()
        if pub:
            return pub[:40]
    return "No external source matched"


def render_result_card_png(
    *,
    verdict: str,
    confidence: int,
    reasons: list[str] | None = None,
    sources: list[dict] | None = None,
    claim_text: str = "",
    include_claim: bool = True,
    created_at: str = "",
) -> bytes:
    """Render a 1080x1080 PNG shareable verdict card and return PNG bytes."""
    W, H = 1080, 1080
    img = Image.new("RGB", (W, H), BLACK)
    draw = ImageDraw.Draw(img)

    style = VERDICT_STYLES.get(verdict, VERDICT_STYLES["Uncertain"])
    accent = style["color"]
    badge_bg = style["bg"]

    # Outer card container
    draw.rounded_rectangle([40, 40, W - 40, H - 40], radius=28, fill=CHARCOAL, outline=GOLD, width=3)

    # Header: TruthLens + Date
    f_brand = _get_font(44, "TruthLens", bold=True)
    f_date = _get_font(24, "2026-12-12")
    draw.text((88, 78), "TruthLens", font=f_brand, fill=GOLD)
    date_str = (created_at or "")[:10] or datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
    d_box = draw.textbbox((0, 0), date_str, font=f_date)
    draw.text((W - 88 - (d_box[2] - d_box[0]), 90), date_str, font=f_date, fill=MUTED)

    draw.line([(88, 150), (W - 88, 150)], fill=GOLD, width=2)

    # Verdict badge (colour AND word) + confidence percentage
    f_verdict = _get_font(42, style["label"], bold=True)
    v_box = draw.textbbox((0, 0), style["label"], font=f_verdict)
    vw = v_box[2] - v_box[0]
    vh = v_box[3] - v_box[1]
    pad_x, pad_y = 32, 18
    draw.rounded_rectangle(
        [88, 182, 88 + vw + pad_x * 2, 182 + vh + pad_y * 2 + 8],
        radius=40,
        fill=badge_bg,
        outline=accent,
        width=3,
    )
    draw.text((88 + pad_x, 182 + pad_y - 4), style["label"], font=f_verdict, fill=accent)

    conf_val = max(0, min(100, int(confidence or 0)))
    conf_label = f"{conf_val}% Confidence"
    f_conf = _get_font(32, conf_label, bold=True)
    c_box = draw.textbbox((0, 0), conf_label, font=f_conf)
    draw.text((W - 88 - (c_box[2] - c_box[0]), 200), conf_label, font=f_conf, fill=CREAM)

    # Confidence progress bar
    bar_x1, bar_y1, bar_x2, bar_y2 = 88, 286, W - 88, 310
    draw.rounded_rectangle([bar_x1, bar_y1, bar_x2, bar_y2], radius=12, fill=BLACK)
    fill_w = max(16, int((bar_x2 - bar_x1) * (conf_val / 100.0))) if conf_val > 0 else 0
    if fill_w > 0:
        draw.rounded_rectangle([bar_x1, bar_y1, bar_x1 + fill_w, bar_y2], radius=12, fill=GOLD)

    y = 342
    max_text_w = W - 176

    # Claim box (optional)
    f_sec = _get_font(22, "CLAIM CHECKED", bold=True)
    if include_claim and (claim_text or "").strip():
        draw.text((88, y), "CLAIM CHECKED", font=f_sec, fill=GOLD)
        y += 34
        f_claim = _get_font(30, claim_text)
        claim_lines = _wrap_text(draw, claim_text, f_claim, max_text_w - 40, max_lines=3)
        box_h = max(78, len(claim_lines) * 40 + 28)
        draw.rounded_rectangle([88, y, W - 88, y + box_h], radius=16, fill=BLACK, outline=GOLD, width=2)
        cy = y + 14
        for line in claim_lines:
            draw.text((108, cy), line, font=f_claim, fill=CREAM)
            cy += 40
        y += box_h + 26
    else:
        draw.rounded_rectangle([88, y, W - 88, y + 64], radius=16, fill=BLACK, outline=GOLD, width=2)
        f_muted = _get_font(24, "Claim text omitted")
        draw.text((108, y + 18), "Claim text omitted for privacy", font=f_muted, fill=MUTED)
        y += 90

    # Top 3 reasons
    draw.text((88, y), "TOP REASONS", font=f_sec, fill=GOLD)
    y += 36
    top_reasons = [r for r in (reasons or []) if r and str(r).strip()][:3]
    if not top_reasons:
        top_reasons = ["No detailed reasons recorded."]

    for reason in top_reasons:
        if y > 840:
            break
        f_reason = _get_font(26, str(reason))
        r_lines = _wrap_text(draw, f"• {reason}", f_reason, max_text_w, max_lines=2)
        for rl in r_lines:
            draw.text((88, y), rl, font=f_reason, fill=CREAM)
            y += 34
        y += 8

    # Top source domain
    y = max(y + 10, 860)
    if y > 900:
        y = 890
    domain = _top_source_domain(sources)
    source_label = f"Top source: {domain}"
    f_src = _get_font(24, source_label)
    source_lines = _wrap_text(draw, source_label, f_src, max_text_w - 40, max_lines=1)
    draw.rounded_rectangle([88, y, W - 88, y + 60], radius=14, fill=BLACK, outline=GOLD, width=2)
    if source_lines:
        draw.text((108, y + 16), source_lines[0], font=f_src, fill=GOLD)

    # Footer
    draw.line([(88, H - 108), (W - 88, H - 108)], fill=GOLD, width=2)
    f_footer = _get_font(24, "Checked with TruthLens")
    draw.text((88, H - 88), "Checked with TruthLens", font=f_footer, fill=MUTED)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def render_share_html(report: dict, base_url: str, frontend_url: str = "") -> str:
    """Render an HTML page with Open Graph tags pointing to /card/{public_id}.png."""
    pub_id = html.escape(str(report.get("public_id") or report.get("id") or ""), quote=True)
    verdict = html.escape(str(report.get("verdict") or "Uncertain"), quote=True)
    conf = int(report.get("confidence") or 0)
    include_claim = bool(report.get("include_claim", True))
    claim_raw = (report.get("content") or "") if include_claim else ""
    claim_short = html.escape(
        (claim_raw[:140] + "...") if len(claim_raw) > 140 else claim_raw,
        quote=True,
    )
    reasons = report.get("reasons") or []
    top_reason = html.escape(str(reasons[0])[:160], quote=True) if reasons else "Checked with TruthLens"

    base = base_url.rstrip("/")
    card_img_url = f"{base}/card/{pub_id}.png"
    share_page_url = f"{base}/r/{pub_id}"
    card_img_attr = html.escape(card_img_url, quote=True)
    share_page_attr = html.escape(share_page_url, quote=True)
    title = f"TruthLens Verdict: {verdict} ({conf}% confidence)"
    desc = f"{claim_short} — {top_reason}" if claim_short else top_reason
    app_link = html.escape(frontend_url or base, quote=True)

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{title}</title>
  <meta property="og:type" content="website" />
  <meta property="og:title" content="{title}" />
  <meta property="og:description" content="{desc}" />
  <meta property="og:image" content="{card_img_attr}" />
  <meta property="og:image:width" content="1080" />
  <meta property="og:image:height" content="1080" />
  <meta property="og:url" content="{share_page_attr}" />
  <meta name="twitter:card" content="summary_large_image" />
  <meta name="twitter:title" content="{title}" />
  <meta name="twitter:description" content="{desc}" />
  <meta name="twitter:image" content="{card_img_attr}" />
  <style>
    body {{ margin: 0; font-family: system-ui, sans-serif; background: #111111; color: #F5F0E6; display: flex; justify-content: center; padding: 24px 16px; }}
    .wrap {{ max-width: 640px; width: 100%; display: flex; flex-direction: column; gap: 16px; }}
    img {{ width: 100%; border-radius: 16px; border: 1px solid #D4AF37; }}
    .btn {{ display: inline-block; padding: 12px 18px; border-radius: 10px; background: #D4AF37; color: #111111; text-decoration: none; font-weight: 700; text-align: center; }}
  </style>
</head>
<body>
  <main class="wrap">
    <h1 style="margin:0;color:#D4AF37;">TruthLens Check Result</h1>
    <img src="{card_img_attr}" alt="TruthLens result card: {verdict} ({conf}% confidence)" />
    <a class="btn" href="{app_link}">Open TruthLens</a>
  </main>
</body>
</html>
"""
