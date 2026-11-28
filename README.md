# TidyFolder

TidyFolder includes a local Windows desktop and command-line tool, plus a browser-based edition in `public/`. The desktop app organizes files into category folders, previews changes, and records successful moves for undo.

## Features

- Top-level sorting by default, with optional recursive scanning
- Preview plan with categories and destinations
- Optional modified-date folders (`Category/YYYY - Month`, such as `Documents/2026 - January`)
- Optional keyword rules from a JSON file
- Duplicate-safe moves and per-file error handling
- Undo for the most recent sort
- Undo selected files from a completed sort
- Sort history review with per-file paths and undo status
- Resizable window with Compact, Medium, and Large layout presets
- Open-file and open-folder actions for selected results
- File type, size, and modified-time details in the results table
- PDF and Excel (.xlsx) reports from the results toolbar
- CLI safety limits for excluded folders/extensions and maximum files per run
- Tkinter GUI and argparse CLI; runtime uses only the Python standard library
- Browser edition that accesses a chosen local folder with explicit browser permission and keeps history in local IndexedDB

## Installation and use

Install Python 3.11 or newer. No runtime packages are required. From this directory, start the GUI with:

```powershell
python main.py
```

### Browser edition and Vercel

The static browser edition is in `public/`, and `vercel.json` configures it as the deployment output. To deploy, import this GitHub repository into Vercel; no build command or server-side API is required. The app needs HTTPS and a browser with the File System Access API, such as current Chrome or Edge. Choose a folder in the browser and grant access before previewing or sorting. File contents stay on the device; history metadata and directory handles are saved in that browser's IndexedDB.

### Build the Windows executable

On Windows, install the development/build requirements once, then run the build script:

```powershell
python -m pip install -r requirements-dev.txt
.\build_exe.bat
```

The standalone GUI executable is created at `dist\TidyFolder.exe` and copied to `TidyFolder.exe` beside the project files for easy opening. It does not require Python on the target PC. Rebuild after changing the application code.

Preview a folder, then sort it from the command line:

```powershell
python main.py "C:\Users\Alice\Dollar" --preview
python main.py "C:\Users\Alice\Dollar" --sort
python main.py "C:\Users\Alice\Dollar" --sort --by-date --recursive --yes
python main.py "C:\Users\Alice\Dollar" --undo
python main.py "C:\Users\Alice\Dollar" --preview --recursive --exclude-dir Cache --exclude-ext .bak --max-files 200
```

Sort asks for confirmation unless `--yes` is given. With no action option, the CLI displays a preview. `--rules path\to\rules.json` can be supplied to either preview or sort.
Repeat `--exclude-dir` and `--exclude-ext` to exclude several folder names/relative paths or extensions. `--max-files` caps the plan and the number of files moved in a run.

Keyword rules map a keyword to a subfolder beneath Documents:

```json
{
  "invoice": "Invoices",
  "receipt": "Receipts"
}
```

When the same file name already exists, TidyFolder chooses `name (1).ext`, then the next available number. It skips hidden/system items, shortcuts, common temporary files, and its log folder. Files in known category folders are excluded during recursive scans.

## Categories

| Category | Extensions |
| --- | --- |
| Images | `.jpg`, `.jpeg`, `.png`, `.gif`, `.bmp`, `.webp`, `.tiff`, `.svg`, `.heic`, `.ico` |
| Documents | `.pdf`, `.doc`, `.docx`, `.txt`, `.rtf`, `.odt`, `.md` |
| Spreadsheets | `.xls`, `.xlsx`, `.csv`, `.ods` |
| Presentations | `.ppt`, `.pptx`, `.odp` |
| Videos | `.mp4`, `.mkv`, `.avi`, `.mov`, `.wmv`, `.flv`, `.webm` |
| Audio | `.mp3`, `.wav`, `.flac`, `.aac`, `.ogg`, `.m4a` |
| Archives | `.zip`, `.rar`, `.7z`, `.tar`, `.gz`, `.bz2` |
| Programs | `.exe`, `.msi`, `.bat`, `.cmd` |
| Code | `.py`, `.js`, `.html`, `.css`, `.java`, `.cpp`, `.c`, `.cs`, `.json`, `.xml`, `.sql`, `.ts` |
| Others | Other extensions and files without extensions |

## Undo and safety

Each sort writes `.tidyfolder_logs/undo_<timestamp>.json`; the same folder contains a rotating `tidyfolder.log`. Undo restores successful moves in reverse order, picks a numbered name if the original is occupied, and marks that log as undone. The GUI can undo selected files, leaving the remaining moves available to undo later. Empty category folders are removed after undo; folders containing files are retained. TidyFolder refuses filesystem roots and critical Windows locations, never overwrites an existing file, and continues when one file cannot be moved.

Preview before sorting, especially when using recursive mode or date sorting. TidyFolder does not delete files.

## Tests

Install development dependencies and run:

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest
```

## Build the Windows executable

Install development dependencies, then run `build_exe.bat` from this directory. PyInstaller writes the one-file windowed executable under `dist\TidyFolder.exe`.

## Roadmap

- User-configurable category definitions in the GUI
- Optional scheduled sorting with explicit opt-in
- More detailed progress reporting for very large folders
