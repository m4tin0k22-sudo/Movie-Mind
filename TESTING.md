# Test report

## Run on Linux, Python 3.13
`python -m pytest -q`: 48 passed, 1 skipped in 0.18s

Covered with a simulated TMDB and real temporary files: subtitle moving, cover saving, filename cleaning (English and Persian), recursive MP4/MKV scanning, nested roots, link skipping, primary-genre folder names, preview changes nothing, moving, rerun safety, conflicts (before and after preview, and duplicates in one batch), changed files, cross-drive and permission errors (simulated), ignore and manual match, low confidence, Persian folders with English fallback, CSV, retries, rate limit, bad responses, cache expiry.

The interface code was also reviewed by reading it; problems found were fixed.

## NOT verified
- The interface has never been run: PySide6 was not available. `tests/test_ui.py` was skipped.
- No EXE was built or started.
- Nothing was tested on Windows (DPAPI encryption, NTFS moves, long paths).
- The real TMDB service was not contacted.

## Procedure on Windows
1. Run `build.bat`. It must finish with SUCCESS (this runs all tests, including the interface test, and starts the EXE once).
2. Copy 3 or 4 small or dummy video files with real movie names into a test folder. Do not start with your real library.
3. In Settings, save and test your key.
4. Scan the test folder. Check titles, genres, posters.
5. Preview Changes: confirm the files have not moved.
6. Organize Now, press Cancel: nothing moves. Again, press "Move files": files are in genre folders.
7. Scan again: every file shows "Already organized".
8. Put a same-named file at a destination: it shows "Conflict" and is not overwritten.
9. Turn off the network and scan a new file: it shows "Error", and Retry works once reconnected.
10. Restart the app: the key and folders are still there.
11. Repeat with a folder on a second drive.
