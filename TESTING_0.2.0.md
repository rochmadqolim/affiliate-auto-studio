# Test report v0.2.0

Environment: Linux, Python 3.12.16, Node 24.24.0, FFmpeg 7.1.6 (libass / libx264),
Pillow 13.0.0, NumPy 2.3.5, Faster Whisper 1.2.1. No GPU required.

| Suite | Result | Evidence |
|---|---|---|
| tests.test_visuals | PASS (6 tests) | AIDA/PAS/BAB hook, manual/fallback, 4 cover presets, ranked frame regeneration, persistent template operations and validation, six real FFmpeg subtitle renders with pixel checks, preview endpoint, two final renders, unchanged approved cues/SRT, identical preview/output cover bytes, prior final hash unchanged |
| tests.test_motion | PASS (5 tests) | Actual yellow active word, pause, framework labels not burned in, legacy contextual overlays |
| tests.test_pipeline | PASS (2 tests) | Real tiny CPU Whisper (3 cues/12 words), real preparation, approval gate, edit/import, music, render and re-render, H264/AAC 1080x1920 30fps |
| tests.test_asr_upgrade | PASS (3 tests) | Real Small-ID INT8 CPU (2 cues/11 word timestamps), catalog, revision guards, backups, failure preservation |
| npx tsc --noEmit | PASS | TypeScript strict check |
| npm run build | PASS | Vite production dist bundled |
| Python compilation | PASS | backend/main.py, engine/*.py |

Total: 16 Python tests passed. Test suites are deliberately run in separate Python
processes because older tests set AAS_DATA_DIR and model paths at import time.
Initially the two legacy tests requiring real Whisper failed because dependency was
missing in the test environment; installed the existing pinned faster-whisper 1.2.1
and reran both successfully, without changing Whisper code.
OpenCV was not installed, so only composition fallback was exercised.
Synthetic audio tests are functional checks, not ASR accuracy benchmarks.
No Windows runtime, physical laptop, or user footage tested.

## Re-run locally

```powershell
.\run-visual-tests.bat
```

or run individually using the existing .venv Python:
```powershell
& ".\.venv\Scripts\python.exe" -m unittest tests.test_visuals -v
& ".\.venv\Scripts\python.exe" -m unittest tests.test_motion -v
& ".\.venv\Scripts\python.exe" -m unittest tests.test_pipeline -v
& ".\.venv\Scripts\python.exe" -m unittest tests.test_asr_upgrade -v
cd frontend
npx tsc --noEmit
npm run build
```

Use `npm ci` first if frontend dependencies are missing. The older ASR tests use local
models if available; see their existing test instructions. Tests are synthetic and use
temporary data folders, not production projects.

## Changed files

- `backend/main.py`: added visual APIs, separate cover/subtitle project state, cover generation in final render, output metadata, API version.
- `engine/creative.py`: optional configurable ASS caption layer (legacy path unchanged), shared video filters.
- `engine/thumbnail.py`: hook extraction, scoring, cover composition.
- `engine/visual_templates.py`: validated independent template catalogs and atomic JSON persistence.
- `engine/subtitle_visual.py`: render-only timed layout/animations/box/background.
- `engine/visual_fonts.py`: system font resolution.
- `frontend/src/main.tsx`: separate Hook input, visual studio, cover download, version.
- `frontend/src/VisualStudio.tsx`, `frontend/src/style.css`: visual parameter controls, template management, actual preview.
- `frontend/package.json`, `frontend/package-lock.json`, `frontend/dist/`: version and compiled build.
- `requirements.txt`: Pillow and explicit NumPy requirement.
- `tests/test_visuals.py`: integration tests.
- `.gitignore`: local visual template JSON.
- `update-v0.2.0.bat`, `run-visual-tests.bat`, patch README, test report and logs.

Verified unchanged byte-for-byte against reconstructed v0.1.3:
engine/video.py, engine/subtitles.py, engine/model_catalog.py, engine/script_guide.py,
backend/launch.py. Existing setup.bat, start.bat and model download script are not in patch.
