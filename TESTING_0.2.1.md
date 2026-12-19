# Verification report v0.2.1

Environment: Linux, Python 3.12.16, FFmpeg 7.1.6, Node 24.24.0, npm 11.21.3. Reconstructed v0.2.0 from v0.1.0 and successive archived patches through v0.2.0; tests executed on that source overlaid with v0.2.1. No real project or original assets modified.

| Test | Outcome |
| --- | --- |
| test_visuals | 6 passed; 9 presets rendered to H.264, 7 cover layouts sampled, cover preview equals final cover, repeat render preserves output, approval unchanged |
| test_v021 | 3 passed; real persisted-revision preview API with stale guard; two screenshots differed; frame mean absolute error vs final downscale below threshold; rotation/retention; distinct layout geometry |
| test_motion | 5 passed; actual word and pause highlighting |
| test_asr_upgrade | 2 passed, 1 skipped (real Small-ID model unavailable) |
| test_pipeline | 2 passed; preprocessing, import/review/approval, repeated render with and without optional music; no Whisper model installed |
| Frontend | TypeScript noEmit + Vite production build passed, 16 JPEG gallery assets |
| Installer | Linux simulation against reconstructed v0.2.0; source backup, install, isolated import smoke, restore successful; sentinel project, model, output, SQLite, template JSON hashes unchanged |
| Browser | Attempted optional Playwright test, blocked by unavailable Chromium executable; actual UI click-through not verified |

Total backend: 18 passed, 1 skipped across separately executed modules. No claims of Windows/Python 3.14 execution, real Indonesian speech ASR accuracy, browser playback, or actual user footage. Windows batch files not executed in Linux. Actual preview uses the same filter/ASS generation, but differs in resolution, encoding and audio mix from final. Source installer validation smoke tests import and assets, not all future hardware-specific behavior.

Gallery inspected as a contact sheet; demo sample is intentionally neutral synthetic portrait silhouette.
