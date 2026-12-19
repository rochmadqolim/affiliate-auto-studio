# v0.2.2 Subtitle Preview Fix
Requires installed v0.2.1. Stop server, extract separately, run update-v0.2.2.bat, select installation directory, restart and Ctrl+F5.
Apply Template saves subtitle style and generates a 3-second clip in the only visible/mounted video player. Return to review to select another timestamp. Existing presets, cover engine, logs and approval are unchanged.
Production JS was edited directly to match TSX because npm dependencies were unavailable. Node syntax check and Python compile passed; no browser or full integration test performed. Existing CSS retained. Rollback uses install_patch.py TARGET --restore BACKUP_PATH.
