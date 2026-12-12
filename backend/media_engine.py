"""Image / video deepfake engine.

Uses a Hugging Face image-classification model (default: Organika/sdxl-detector)
combined with EXIF metadata, image dimension, and compression clues.
Fails gracefully if the model cannot be loaded.
"""
import io
import os
import tempfile

from PIL import Image
from PIL.ExifTags import TAGS

DEFAULT_IMAGE_MODEL = "Organika/sdxl-detector"
_env_image_model = os.getenv("IMAGE_MODEL")
IMAGE_MODEL = DEFAULT_IMAGE_MODEL if _env_image_model is None else _env_image_model.strip()
if IMAGE_MODEL.lower() in ("none", "off", "disabled"):
    IMAGE_MODEL = ""

AI_LABELS = {
    x.strip().lower()
    for x in os.getenv("AI_LABELS", "artificial,ai,fake,deepfake").split(",")
    if x.strip()
}

MAX_VIDEO_MB = max(1, int(os.getenv("MAX_VIDEO_MB", "25")))
MAX_VIDEO_BYTES = MAX_VIDEO_MB * 1024 * 1024
MAX_VIDEO_SECONDS = max(1, int(os.getenv("MAX_VIDEO_SECONDS", "60")))
VIDEO_FAKE_THRESHOLD = float(os.getenv("VIDEO_FAKE_THRESHOLD", "0.5"))

AI_SOFTWARE_HINTS = (
    "midjourney", "stable diffusion", "dall-e", "dalle", "comfyui",
    "automatic1111", "invokeai", "firefly", "imagen", "flux", "novelai",
    "dreamstudio", "bing image", "leonardo",
)

COMMON_AI_DIMENSIONS = {
    (512, 512), (768, 768), (1024, 1024),
    (1024, 1792), (1792, 1024),
    (896, 1152), (1152, 896),
    (832, 1216), (1216, 832),
    (768, 1344), (1344, 768),
    (1024, 1536), (1536, 1024),
}

_pipe = None
_load_failed = False
_face_detector = None
_face_detector_checked = False
YUNET_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "models", "face_detection_yunet_2023mar.onnx")


def _get_face_cascade():
    """Return a face detector (OpenCV YuNet FaceDetectorYN or Haar Cascade) or None."""
    global _face_detector, _face_detector_checked
    if _face_detector_checked:
        return _face_detector
    _face_detector_checked = True
    try:
        import cv2

        if hasattr(cv2, "FaceDetectorYN") and os.path.exists(YUNET_PATH):
            _face_detector = cv2.FaceDetectorYN.create(YUNET_PATH, "", (320, 320), 0.6, 0.3, 5000)
            return _face_detector
        if hasattr(cv2, "CascadeClassifier") and hasattr(cv2, "data"):
            cascade_path = os.path.join(cv2.data.haarcascades, "haarcascade_frontalface_default.xml")
            if os.path.exists(cascade_path):
                cascade = cv2.CascadeClassifier(cascade_path)
                if not cascade.empty():
                    _face_detector = cascade
                    return _face_detector
    except Exception:
        _face_detector = None
    return _face_detector


def _crop_primary_face(frame):
    """Detect the largest face in a BGR OpenCV frame and return (cropped_bgr, found_face)."""
    import cv2

    detector = _get_face_cascade()
    if detector is None:
        return frame, False

    fh, fw = frame.shape[:2]
    boxes = []
    try:
        if hasattr(detector, "detect"):
            detector.setInputSize((fw, fh))
            _, faces = detector.detect(frame)
            if faces is not None and len(faces) > 0:
                boxes = [(int(f[0]), int(f[1]), int(f[2]), int(f[3])) for f in faces]
        elif hasattr(detector, "detectMultiScale"):
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            faces = detector.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=4, minSize=(40, 40))
            if faces is not None and len(faces) > 0:
                boxes = [(int(f[0]), int(f[1]), int(f[2]), int(f[3])) for f in faces]
    except Exception:
        return frame, False

    if not boxes:
        return frame, False

    x, y, w, h = max(boxes, key=lambda b: max(b[2], 0) * max(b[3], 0))
    if w <= 0 or h <= 0:
        return frame, False
    pad_x = int(w * 0.2)
    pad_y = int(h * 0.2)
    x1 = max(0, x - pad_x)
    y1 = max(0, y - pad_y)
    x2 = min(fw, x + w + pad_x)
    y2 = min(fh, y + h + pad_y)
    if x2 <= x1 or y2 <= y1:
        return frame, False
    return frame[y1:y2, x1:x2], True


def analyze_video(data: bytes, max_frames: int = 8) -> dict:
    """Sample up to 8 frames evenly, crop faces with OpenCV, and score with the image model."""
    import cv2  # imported lazily

    if not data:
        raise ValueError("Uploaded video file is empty")
    if len(data) > MAX_VIDEO_BYTES:
        raise ValueError(f"Video exceeds max size of {MAX_VIDEO_MB} MB")

    path = ""
    cap = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as f:
            f.write(data)
            path = f.name

        cap = cv2.VideoCapture(path)
        if not cap.isOpened():
            raise ValueError("Could not open video file (unsupported or corrupt format)")

        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        duration_sec = (total / fps) if (fps > 0 and total > 0) else 0.0

        if duration_sec > MAX_VIDEO_SECONDS:
            raise ValueError(
                f"Video duration ({duration_sec:.1f}s) exceeds max allowed {MAX_VIDEO_SECONDS}s"
            )

        frames = []
        if total > 0:
            sample_n = min(max_frames, total)
            for i in range(sample_n):
                idx = int(total * (i + 0.5) / sample_n)
                cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
                ok, frame = cap.read()
                if ok and frame is not None:
                    frames.append(frame)
        else:
            for _ in range(max_frames):
                ok, frame = cap.read()
                if not ok or frame is None:
                    break
                frames.append(frame)

        if not frames:
            raise ValueError("No readable video frames found (corrupt or unsupported file)")

        scores = []
        faces_detected = 0
        for frame in frames:
            crop, found_face = _crop_primary_face(frame)
            if found_face:
                faces_detected += 1
            rgb = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)
            s = _model_score(Image.fromarray(rgb))
            if s is not None:
                scores.append(float(s))
    finally:
        if cap is not None:
            cap.release()
        if path and os.path.exists(path):
            try:
                os.remove(path)
            except OSError:
                pass

    n = len(frames)
    if not scores:
        reasons = ["Video model unavailable; frames could not be scored"]
        if faces_detected > 0:
            reasons.append(f"OpenCV detected faces in {faces_detected} of {n} sampled frames")
        return {
            "fake_score": 0.4,
            "reasons": reasons,
            "engine": "none",
            "avg_score": None,
            "max_score": None,
            "fake_frames": 0,
            "total_frames": n,
            "faces_detected": faces_detected,
        }

    avg = sum(scores) / len(scores)
    mx = max(scores)
    fake_frames = sum(1 for s in scores if s >= VIDEO_FAKE_THRESHOLD)
    reasons = [
        f"{fake_frames} of {len(scores)} frames look AI-generated or manipulated (avg {avg:.0%}, max {mx:.0%})",
    ]
    if faces_detected > 0:
        reasons.append(f"OpenCV detected and cropped faces in {faces_detected} of {n} sampled frames")
    else:
        reasons.append(f"No faces detected in {n} sampled frames; analysed full frames instead")
    if duration_sec > 0:
        reasons.append(f"Video duration {duration_sec:.1f}s ({width}x{height})")

    return {
        "fake_score": round(avg, 4),
        "reasons": reasons,
        "engine": IMAGE_MODEL,
        "avg_score": round(avg, 4),
        "max_score": round(mx, 4),
        "fake_frames": fake_frames,
        "total_frames": len(scores),
        "faces_detected": faces_detected,
        "dimensions": f"{width}x{height}" if width and height else None,
    }


def _load():
    global _pipe, _load_failed
    if _pipe is None and not _load_failed and IMAGE_MODEL:
        try:
            from transformers import (
                AutoImageProcessor,
                AutoModelForImageClassification,
                pipeline,
            )

            try:
                proc = AutoImageProcessor.from_pretrained(IMAGE_MODEL, local_files_only=True)
                mdl = AutoModelForImageClassification.from_pretrained(IMAGE_MODEL, local_files_only=True)
                _pipe = pipeline("image-classification", model=mdl, image_processor=proc)
            except Exception:
                _pipe = pipeline("image-classification", model=IMAGE_MODEL)
        except Exception:
            _load_failed = True
    return _pipe


def exif_clues(img: Image.Image):
    """Return (score_adjustment, reasons, has_camera). Missing camera data is a weak clue, not proof."""
    reasons = []
    adj = 0.0
    has_camera = False

    # Check PNG text metadata chunks often written by AI generators
    info_text = " ".join(
        f"{k}: {v}"
        for k, v in (img.info or {}).items()
        if isinstance(v, (str, bytes)) and str(k).lower() not in ("icc_profile", "exif")
    )
    low_info = info_text.lower()
    ai_info_hits = [hint for hint in AI_SOFTWARE_HINTS if hint in low_info]
    if ai_info_hits or ("steps:" in low_info and "sampler:" in low_info):
        adj += 0.25
        reasons.append("Embedded generation parameters found in image metadata")

    try:
        exif = img.getexif()
        tags = {TAGS.get(k, k): v for k, v in exif.items()}
    except Exception:
        tags = {}

    if not tags:
        reasons.append("No camera metadata (EXIF) found; common for AI-generated or re-shared images")
        return adj + 0.08, reasons, False

    software = str(tags.get("Software", "")).strip()
    if software:
        if any(hint in software.lower() for hint in AI_SOFTWARE_HINTS):
            adj += 0.25
            reasons.append(f"Metadata Software tag indicates AI tool: {software}")
        else:
            reasons.append(f"Edited or created with software: {software}")

    if "Make" in tags or "Model" in tags:
        has_camera = True
        cam = f"{tags.get('Make', '')} {tags.get('Model', '')}".strip()
        reasons.append(f"Camera metadata present ({cam})")
        adj -= 0.10

    return adj, reasons, has_camera


def size_and_compression_clues(img: Image.Image, data: bytes, has_camera: bool):
    """Return (score_adjustment, reasons) from image dimensions, format, and compression density."""
    w, h = img.size
    pixels = max(w * h, 1)
    bpp = (len(data) * 8.0) / pixels
    fmt = (img.format or "unknown").upper()
    reasons = []
    adj = 0.0

    if min(w, h) < 256:
        reasons.append(f"Small image resolution ({w}x{h}); low detail can reduce detector accuracy")
    elif (w, h) in COMMON_AI_DIMENSIONS and not has_camera:
        adj += 0.05
        reasons.append(f"Image size ({w}x{h}) matches a common AI generator output resolution")
    else:
        reasons.append(f"Image resolution {w}x{h} ({fmt})")

    if fmt == "JPEG":
        if bpp < 0.4:
            reasons.append(f"Heavily compressed JPEG ({bpp:.2f} bpp); re-compression can hide or mimic artifacts")
        elif bpp > 4.0 and not has_camera:
            reasons.append(f"Unusually high JPEG bitrate ({bpp:.2f} bpp) without camera EXIF")
    elif fmt == "PNG" and not has_camera and pixels >= 512 * 512:
        reasons.append("Uncompressed/lossless PNG without camera metadata")

    return adj, reasons


def _model_score(img: Image.Image):
    pipe = _load()
    if pipe is None:
        return None
    preds = pipe(img.convert("RGB"))
    fake = sum(p["score"] for p in preds if str(p["label"]).lower() in AI_LABELS)
    return min(max(fake, 0.0), 1.0)


def analyze_image(data: bytes) -> dict:
    img = Image.open(io.BytesIO(data))
    img.load()
    w, h = img.size

    exif_adj, exif_reasons, has_camera = exif_clues(img)
    sc_adj, sc_reasons = size_and_compression_clues(img, data, has_camera)
    total_adj = max(-0.12, min(exif_adj + sc_adj, 0.30))

    reasons = exif_reasons + sc_reasons
    ms = _model_score(img)
    if ms is None:
        score = min(max(0.4 + total_adj, 0.0), 1.0)
        if IMAGE_MODEL:
            reasons.append(f"Image detector ({IMAGE_MODEL}) could not be loaded; metadata-only check ran")
        else:
            reasons.append("No image model configured (metadata-only check)")
        engine = "metadata-only"
    else:
        score = min(max(ms + total_adj, 0.0), 1.0)
        reasons.insert(0, f"Detector gives {ms:.0%} chance this image is AI-generated")
        engine = IMAGE_MODEL

    return {
        "fake_score": round(min(max(score, 0.0), 1.0), 4),
        "reasons": reasons,
        "engine": engine,
        "model_score": round(ms, 4) if ms is not None else None,
        "dimensions": f"{w}x{h}",
    }
