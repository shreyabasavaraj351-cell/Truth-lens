# TruthLens Chrome Extension (Manifest V3)

Check selected text claims or images on any webpage using the right-click menu.

## Load Unpacked in Chrome / Edge

1. Start the TruthLens backend (`uvicorn main:app --reload --port 8000`).
2. Open `chrome://extensions` (or `edge://extensions`) in your browser.
3. Enable **Developer mode** (toggle in the top-right corner).
4. Click **Load unpacked**.
5. Select the `truthlens/extension` folder.
6. (Optional) Pin **TruthLens Checker** to the toolbar.

## How to Use

- **Right-click check**: Highlight text or right-click an image on any page and select **Check with TruthLens**.
- **Popup**: Click the TruthLens toolbar icon to view the verdict, confidence, and top reasons, run a quick text check, or expand **Backend settings** to change the backend URL (default: `http://localhost:8000`).
