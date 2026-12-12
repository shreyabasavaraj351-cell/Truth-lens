import io
import os
import tempfile
from unittest.mock import MagicMock

import cv2
import numpy as np
import pytest
from PIL import Image, PngImagePlugin

import media_engine


def _make_png_bytes(size=(64, 64), ai_meta=False):
    buf = io.BytesIO()
    info = PngImagePlugin.PngInfo()
    if ai_meta:
        info.add_text("parameters", "Steps: 25, Sampler: Euler a, Midjourney")
    Image.new("RGB", size, (100, 140, 200)).save(buf, format="PNG", pnginfo=info)
    return buf.getvalue()


def _make_jpeg_with_camera_exif(size=(128, 128)):
    buf = io.BytesIO()
    img = Image.new("RGB", size, (50, 120, 80))
    exif = img.getexif()
    exif[271] = "Canon"
    exif[272] = "EOS R6"
    img.save(buf, format="JPEG", exif=exif.tobytes())
    return buf.getvalue()


def _make_short_video_bytes(frames=10, fps=10.0, size=(160, 160)):
    with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as f:
        path = f.name
    try:
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        out = cv2.VideoWriter(path, fourcc, fps, size)
        for i in range(frames):
            frame = np.full((size[1], size[0], 3), (i * 25 % 255, 100, 180), dtype=np.uint8)
            out.write(frame)
        out.release()
        with open(path, "rb") as vf:
            return vf.read()
    finally:
        if os.path.exists(path):
            os.remove(path)


def test_analyze_image_with_mock_model(monkeypatch):
    monkeypatch.setattr(media_engine, "_model_score", lambda img: 0.87)
    res = media_engine.analyze_image(_make_png_bytes((1024, 1024)))
    assert res["fake_score"] > 0.85
    assert res["model_score"] == 0.87
    assert res["dimensions"] == "1024x1024"
    assert "Detector gives 87% chance this image is AI-generated" in res["reasons"][0]


def test_analyze_image_metadata_fallback(monkeypatch):
    monkeypatch.setattr(media_engine, "_model_score", lambda img: None)
    res_ai_meta = media_engine.analyze_image(_make_png_bytes((512, 512), ai_meta=True))
    assert res_ai_meta["engine"] == "metadata-only"
    assert res_ai_meta["fake_score"] >= 0.7

    res_cam = media_engine.analyze_image(_make_jpeg_with_camera_exif((128, 128)))
    assert any("Canon" in r for r in res_cam["reasons"])
    assert any("Small image resolution" in r for r in res_cam["reasons"])


def test_analyze_image_invalid_bytes_raises():
    with pytest.raises(Exception):
        media_engine.analyze_image(b"not-an-image")


def test_analyze_video_normal_with_faces(monkeypatch):
    scores_iter = iter([0.2, 0.8, 0.9, 0.3, 0.75, 0.85, 0.4, 0.95])
    seen_sizes = []

    def fake_model(img):
        seen_sizes.append(img.size)
        return next(scores_iter)

    fake_detector = MagicMock(spec=["setInputSize", "detect"])
    fake_detector.detect.return_value = (1, np.array([[40, 40, 50, 50, 0.99]]))

    monkeypatch.setattr(media_engine, "_model_score", fake_model)
    monkeypatch.setattr(media_engine, "_get_face_cascade", lambda: fake_detector)

    video_bytes = _make_short_video_bytes(frames=10, fps=10.0, size=(160, 160))
    res = media_engine.analyze_video(video_bytes)

    assert res["total_frames"] == 8
    assert res["faces_detected"] == 8
    assert res["fake_frames"] == 5
    assert res["max_score"] == pytest.approx(0.95)
    assert res["avg_score"] == pytest.approx(sum([0.2, 0.8, 0.9, 0.3, 0.75, 0.85, 0.4, 0.95]) / 8, abs=1e-4)
    assert "5 of 8 frames look AI-generated or manipulated" in res["reasons"][0]
    assert "cropped faces in 8 of 8" in res["reasons"][1]
    assert all(w < 160 and h < 160 for w, h in seen_sizes)


def test_analyze_video_no_faces_falls_back_to_full_frame(monkeypatch):
    fake_detector = MagicMock(spec=["setInputSize", "detect"])
    fake_detector.detect.return_value = (1, None)

    seen_sizes = []

    def fake_model(img):
        seen_sizes.append(img.size)
        return 0.72

    monkeypatch.setattr(media_engine, "_model_score", fake_model)
    monkeypatch.setattr(media_engine, "_get_face_cascade", lambda: fake_detector)

    video_bytes = _make_short_video_bytes(frames=8, fps=8.0, size=(160, 160))
    res = media_engine.analyze_video(video_bytes)

    assert res["fake_score"] == pytest.approx(0.72)
    assert res["faces_detected"] == 0
    assert res["fake_frames"] == 8
    assert all(sz == (160, 160) for sz in seen_sizes)
    assert any("no faces detected" in r.lower() for r in res["reasons"])


def test_analyze_video_fallback_when_no_model(monkeypatch):
    monkeypatch.setattr(media_engine, "_model_score", lambda img: None)
    video_bytes = _make_short_video_bytes(frames=6)
    res = media_engine.analyze_video(video_bytes, max_frames=3)
    assert res["fake_score"] == 0.4
    assert res["engine"] == "none"


def test_analyze_video_corrupt_file_raises():
    with pytest.raises(ValueError, match="Could not open|No readable"):
        media_engine.analyze_video(b"corrupt-not-a-video-bytes")


def test_analyze_video_oversize_file_raises(monkeypatch):
    monkeypatch.setattr(media_engine, "MAX_VIDEO_BYTES", 500)
    monkeypatch.setattr(media_engine, "MAX_VIDEO_MB", 1)
    with pytest.raises(ValueError, match="max size"):
        media_engine.analyze_video(b"0" * 600)


def test_analyze_video_over_duration_raises(monkeypatch):
    monkeypatch.setattr(media_engine, "MAX_VIDEO_SECONDS", 1)
    video_bytes = _make_short_video_bytes(frames=15, fps=5.0, size=(96, 96))  # 3.0s > 1s
    with pytest.raises(ValueError, match="duration"):
        media_engine.analyze_video(video_bytes)
