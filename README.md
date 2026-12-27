# MovieMind 1.0.0

Sorts your MP4 and MKV movies into folders named after their complete TMDB genre combination, for example `Action + Crime + Thriller`.

## Build the EXE

**Option A, on your PC**
1. Install Python 3.11 or newer from python.org (keep the "py launcher" option enabled).
2. Unzip the project and double-click `build.bat`.
3. The program is `dist\MovieMind.exe`.

**Option B, on GitHub (nothing to install)**
1. Create a repository and upload this folder's contents, including `.github`.
2. Open Actions, choose "Build Windows EXE", then Run workflow.
3. Download the `MovieMind-windows` artifact.

The manual commands (in a terminal inside the project folder):

    py -3 -m venv .venv
    .venv\Scripts\activate
    pip install -r requirements-dev.txt
    python -m pytest -q
    pyinstaller --noconfirm --clean --onefile --windowed --name MovieMind --add-data "assets;assets" run.py

To run without building: `pip install -r requirements.txt`, then `python run.py`.

The EXE is unsigned, so Windows SmartScreen may warn on first run.

## Get a TMDB API key
1. Register at https://www.themoviedb.org/signup and verify your email.
2. Open https://www.themoviedb.org/settings/api and request a developer key (non-commercial use).
3. In MovieMind, open Settings, paste either the "API Key" or the "API Read Access Token", and press "Save and test connection".

If TMDB is unreachable from your network, turn on your VPN or system proxy. MovieMind uses the Windows system proxy settings. A SOCKS-only proxy is not supported; use a system-wide (TUN) mode instead.

Commercial use of TMDB data needs a separate agreement with TMDB. For attribution, save TMDB's official logo as `assets\tmdb_logo.png` before building.

## Use
1. **Home**: Browse to add one or more folders, then Scan.
2. **Movie Library**: review every row. Select a row to see its overview.
   - *Correct match / search* (or double-click) picks a different movie.
   - *Confirm match* accepts a "Needs review" row.
   - *Ignore / restore* excludes a file. This is remembered.
   - *Retry unidentified* checks Unknown and Error rows again.
3. **Preview Changes** lists the moves. **Organize Now** lists them again and moves only after you press "Move files".
4. **Export CSV** saves the report. Export after moving to keep a record of old and new paths.

## Rules
- Genres are ordered by their English names, also when folder names are Persian.
- Folders are created inside the selected root. With nested selections, the nearest root wins.
- `Name.srt` and `Name.fa.srt` / `Name.en.srt` (and similar) move with `Name.mkv`.
- The TMDB cover is saved as `Name.jpg` beside each moved movie; an existing image is never overwritten.
- Files are renamed, never copied. Cross-drive moves fail instead of copying.
- Existing files are never overwritten.
- Symlinks and junctions are skipped.
- TV episodes (S01E02) are left as Unknown.

## Limitations
- Only `.srt` subtitles are moved. Existing images are not moved.
- There is no undo button.
- Browse adds one folder at a time.
- No automatic update check.

## Data
Stored in `%LOCALAPPDATA%\MovieMind`: settings and cache database, posters, log, and the API key encrypted with Windows DPAPI. Cached TMDB data expires after 180 days.

## Layout
    moviemind/          core: cleaner, scanner, tmdb, matcher, organizer, database, credentials, report
    moviemind/ui/       PySide6 interface and background workers
    tests/              automated tests (fake TMDB, no key needed)
    build.bat, run.py, .github/workflows/build.yml
