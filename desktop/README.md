# Recommendica Desktop

A local-first desktop app for writing and converting academic papers. It is
built with PyQt6 and runs the website's Write editor unchanged inside the
window. The editor's visual mode, LaTeX mode, live preview and
LaTeX ↔ visual conversion all come from that editor. The desktop shell adds
the rest:

- papers saved as files on disk instead of in browser storage;
- LaTeX projects opened and edited in place, so they still work with Git
  and other TeX tools;
- Word (`.docx`) and Markdown export through a canonical document model;
- conversion reports and round-trip fidelity checks;
- local compiling with TeX Live, MacTeX or MiKTeX;
- version history;
- noticing when a project changes outside the app;
- native menus, drag and drop, and a conversion queue.

```
┌──────────────────────────────────────────────────────────────┐
│ Recommendica   File  Edit  View  Convert  Tools  Help        │
├────────────┬─────────────────────────────────────────────────┤
│ Documents  │            Write editor (web page)              │
│ + New      │                                                 │
│ Recent …   │                                   PDF preview ▸ │
├────────────┴─────────────────────────────────────────────────┤
│ Visual │ LaTeX │ Split │ Conversion │ Preview │ Compile      │
└──────────────────────────────────────────────────────────────┘
```

## Running it from source

You need Python 3.10 or newer, Node 22.6 or newer, and the frontend's dependencies
(`npm install` in `frontend/`).

```sh
# 1. Build the editor page the window shows (frontend/dist-desktop/).
cd frontend && npm run build:desktop && cd ..

# 2. Create a virtual environment and install the app.
cd desktop
python3 -m venv .venv
.venv/bin/pip install -e '.[test]'

# 3. Start it.
.venv/bin/python -m recommendica_desktop
```

You can also start it with a file or folder:

- `python -m recommendica_desktop path/to/project` or `…/main.tex` opens a
  LaTeX project in place.
- `python -m recommendica_desktop paper.docx` imports a document. This also
  works for `.md` and `.zip` files.

Settings live in environment variables:

| Variable | Default | Purpose |
|---|---|---|
| `RECOMMENDICA_HOME` | `~/Recommendica` | Where papers are kept |
| `RECOMMENDICA_WEB_ROOT` | `frontend/dist-desktop` | The built editor page |
| `RECOMMENDICA_PORT` | `47319` | Local port of the page server. The next free port is used if this one is taken. |

## Where papers are kept

```
~/Recommendica/
    Documents/   visual papers: <id>.rec/paper.json (editor) + document.json (canonical model)
    Projects/    LaTeX papers created in the app, as plain project folders
    Assets/      figures, stored once by content hash
    Backups/     <id>/versions/*.json snapshots, removed papers, files a project dropped
    Library/     index.sqlite (the papers list) and the editor's web storage
```

A LaTeX folder you open from disk stays where it is. Edits go to its files,
and removing it from the app leaves the folder alone. Nothing is deleted
outright: removed papers and dropped files go to `Backups/`.

Snapshots are taken:

- before a save when the last one is more than 10 minutes old;
- whenever a paper switches between the visual and LaTeX editors;
- on demand, from File ▸ Version History.

## Using it

| Where | What |
|---|---|
| File ▸ Open LaTeX Project Folder | Edit a project in place. Changes made outside the app show a banner with **Reload** and **Keep mine**. |
| File ▸ Import, or drag and drop | `.docx`, `.md`, `.txt` and `.zip` files become new papers. A dropped folder or `.tex` file opens in place. A dropped picture goes into the paper. A `.bib` or PDF on its own is not imported, and the app says why. To add a file to an open project, use the upload button in the LaTeX editor's Files panel. |
| File ▸ Export | PDF, Word, Markdown, LaTeX project (folder or `.zip`), `.tex`, `.html` and `.bib`. |
| Convert ▸ Convert Document | Convert a file on disk (or the open paper) to another format, as a background job. |
| Convert ▸ Conversion Report | Counts of sections, equations, citations, figures and tables, plus everything that could not be carried over. |
| Convert ▸ Check Round-Trip Fidelity | LaTeX → visual → LaTeX, compared category by category. |
| Tools ▸ Compile with Local TeX (Ctrl+B) | Compiles a private copy of the project. Shows errors with file and line, and the PDF. |
| File ▸ Version History | Browse snapshots, compare a snapshot with the current version as a source diff, restore one, or export one. |

### Word export

Word export (`engine/docx_writer.py`) writes:

- real Word styles (Title, Heading 1–3 with outline numbering, Caption, Quote);
- equations as Office Math;
- figure, table and equation numbers as `SEQ` fields;
- cross-references as `REF` fields to bookmarks;
- citations as Word citations, with a bibliography built from the `.bib`;
- real footnotes and tables.

LaTeX that Word cannot show is kept as text in a **LaTeX Source** paragraph
style. This covers TikZ, custom environments, and math outside the supported
subset. When the Word file is imported back, the editor turns those
paragraphs into LaTeX blocks, so they survive the round trip.

The paper's own preamble travels in a custom XML part that Word keeps when it
saves. This covers packages such as `tikz` and macros such as `\newcommand`.
The importer restores it, so those blocks still compile after a round trip
through Word.

### Compiling and security

Imported projects are treated as untrusted (PRD §40):

- In a folder opened from disk, symbolic links that point outside the folder
  are ignored, so their targets never get into the paper or its exports.
- Compiling runs on a temporary copy of the project, never the project itself.
- Shell escape is off: `-no-shell-escape`, or `--disable-write18` on MiKTeX,
  plus `shell_escape=f`.
- `openout_any=p` stops a document from writing files outside the build folder.
- `latexmk` runs with `-norc`, so a `latexmkrc` file (Perl code) is never
  run. This also skips your own `~/.latexmkrc`.
- Every run has a time limit. Each run is its own process group, so the
  limit also stops the engines that latexmk started.

`latexmk` is used when it is available. Otherwise the app runs
engine → BibTeX/Biber → engine → engine. You can choose the engine, the
bibliography tool, latexmk and the time limit in Tools ▸ Settings.

The page is served on `127.0.0.1` only. The server refuses requests with
another `Host` header, which blocks DNS rebinding, and uploads whose `Origin`
is another site. It never serves files outside the built page.

## Tests

```sh
cd desktop
.venv/bin/python -m pytest              # engine, library, server, compile, shell helpers
.venv/bin/python -m pyflakes recommendica_desktop tests scripts
.venv/bin/python scripts/smoke.py OUT   # drives the real app end to end; screenshots in OUT/
```

The Word round-trip test writes a `.docx` and reads it back with the editor's
own importer (`tests/docx_roundtrip.mjs`). It needs Node and
`frontend/node_modules`, and is skipped without them. The compile tests use
stand-in TeX tools, so they run without a TeX installation.

`scripts/smoke.py` uses a temporary workspace and port 47391, and walks
through this PRD §54 workflow:

1. Open a LaTeX project in place.
2. Switch to visual and edit.
3. Switch back. Check that `main.tex` on disk has the edit, the TikZ block,
   `\usepackage{tikz}` and the `\newcommand`.
4. Change `main.tex` outside the app. Check for the banner, click
   **Reload**, and check that the editor shows the change.
5. Export Word and Markdown.
6. Open the conversion report and fidelity check.
7. Preview the PDF.
8. Drop the exported `.docx` back onto the window. Check that the imported
   paper's `main.tex` again has the TikZ block and its preamble.

## Packaging and releases

`packaging/recommendica.spec` builds a self-contained app with PyInstaller.
On macOS that is `dist/Recommendica.app`; on Windows and Linux it is
`dist/Recommendica/`. Run these from `desktop/`:

```sh
(cd ../frontend && npm run build:desktop)
python -c "import shutil; shutil.copytree('../frontend/dist-desktop', 'recommendica_desktop/web', dirs_exist_ok=True)"
.venv/bin/pip install pyinstaller
.venv/bin/pyinstaller --noconfirm packaging/recommendica.spec
dist/Recommendica.app/Contents/MacOS/Recommendica --self-test   # prints "passed" when the build works
```

Releases come from version tags. The workflow is
`.github/workflows/desktop-release.yml`.

1. Set `__version__` in `recommendica_desktop/__init__.py`. This is the only
   place the version is defined.
2. Commit it, then push a tag that matches:
   `git tag v0.1.0 && git push origin v0.1.0`.

The workflow:

1. Runs the frontend and desktop tests.
2. Checks that the tag matches `__version__`.
3. Builds macOS (Apple silicon), Windows and Linux apps.
4. Runs each build's `--self-test`.
5. Publishes the builds as a GitHub release, with notes from
   `packaging/release-notes.md`.

Running the workflow by hand (Actions ▸ Desktop release ▸ Run workflow) only
builds the apps, as downloadable artifacts. The builds are not signed or
notarized yet, and installers and OS file associations are not set up.

## PRD coverage

The PRD asks for Tauri. This implementation uses PyQt6 as requested and
keeps the PRD's split: a native shell around the existing React editor.

| PRD § | Area | Status | Notes |
|---|---|---|---|
| 5 | Platform | Done (PyQt6) | Tested on macOS. Windows and Linux paths exist for TeX detection, but the app has not been run on them. |
| 6 | Window layout | Done | Documents sidebar, native menus and a mode bar. There is no Insert menu: inserting is in the editor's toolbar. |
| 7–9 | Workspace, visual and LaTeX editors | Done | The Write editor, reused unchanged. |
| 10, 12 | LaTeX ↔ visual | Done | The editor's own converter, so there is one LaTeX parser. |
| 11, 44 | Unsupported LaTeX preservation | Done | Raw blocks in the editor and in `document.json`. In Word, a "LaTeX Source" paragraph style keeps them, and a custom XML part keeps the preamble they need. |
| 13 | DOCX → visual | Done | The editor's importer, which now also restores "LaTeX Source" paragraphs. |
| 14 | Visual → DOCX | Done | See [Word export](#word-export). |
| 15 | LaTeX ↔ DOCX | Done | Converts through the canonical model; there is no separate direct path. |
| 16 | Conversion report | Done | |
| 17 | Bidirectional fidelity | Done | LaTeX → visual → LaTeX comparison. |
| 18 | DOCX fidelity | Partial | Word output is checked by re-import in tests, but has no fidelity view in the app. |
| 19 | Templates | Partial | The editor's templates: article, review, arXiv, ML conference, REVTeX, AMS, IEEE, APA. No thesis, dissertation or ACM template. |
| 20 | LaTeX project import | Done | A folder opened in place, or a `.zip` or `.tex` import. |
| 21 | Local compilation | Done, untested with real TeX | Tested with stand-in tools; this machine has no TeX installed. |
| 22 | Compilation profiles | Partial | One global profile (engine, bibliography tool, latexmk, time limit), not one per project. |
| 23 | Bibliography | Done | `.bib` files in projects. Word gets native citation sources. |
| 24 | Citation style conversion | Partial | IEEE and APA reference formatting in Word. No CSL. |
| 25 | PDF import | Not done | Dropping a PDF explains why it cannot be edited. |
| 26 | Markdown | Done | Pandoc-flavoured export; the editor imports Markdown. |
| 27 | Conversion queue | Done | Cancel, retry and open output. Errors are shown in the queue. |
| 28 | Local-first storage | Done | |
| 29 | File watching | Done | A banner offers Reload or Keep mine. Compare is in Version History. |
| 30 | Git integration | Not done | Projects are plain folders, so Git works on them outside the app. |
| 31–33 | AI assistant, local AI, AI debugger | Not done | The assistant button reports that it is not available. |
| 34 | Document comparison | Partial | Source diff in Version History. No visual or semantic diff. |
| 35 | Version history | Done | |
| 36 | Export | Done | `.tex`, `.bib`, `.docx`, `.pdf`, `.html`, `.md`, `.zip` and project folders. |
| 37 | Submission package | Not done | |
| 38 | Research workflow integration | Not done | |
| 39 | Offline mode | Done | Only links to the website need a network. |
| 40 | Security | Done | See [Compiling and security](#compiling-and-security). |
| 41 | Performance | Done | The page is ready about 0.4–0.6 s after the window opens. The LaTeX render worker is kept. |
| 42, 43, 45 | Conversion architecture, canonical model, diagnostics | Done | `engine/model.py`. Diagnostics carry severity, message, file and line. |
| 46 | File associations | Partial | Files open from the command line. OS registration needs an installer. |
| 47 | Drag and drop | Done | |
| 48 | Error recovery | Done | Exports are written atomically, conversions never modify the source, and editor switches are snapshotted. |
| 49 | Testing strategy | Partial | Unit, round-trip and end-to-end smoke tests. No golden-file corpus yet. |
| 54 | Definition of done | Partial | `scripts/smoke.py` runs steps 1–3, 5–7, 10, 11 and 13; the PDF comes from the editor's print. Step 4 edits only a paragraph there; the frontend's round-trip tests cover equations, figures and tables. Step 12 (compiling) needs TeX. Steps 8–9 need Microsoft Word, so the `.docx` is checked by re-import, not opened in Word. |

## Research platform synchronization

The desktop client can authenticate against the web platform and synchronize
research records without moving local files:

```sh
# store a token in ~/Recommendica/.platform/token (mode 0600)
python -m recommendica_desktop.platform_sync login \
  --server https://recommendica.nevatal.id \
  --email you@example.com --password '…'

python -m recommendica_desktop.platform_sync projects
python -m recommendica_desktop.platform_sync pull --project <uuid>
```

`recommendica_desktop/platform_sync.py` implements:

- token login/logout and the `/auth/me/` identity check;
- project listing;
- idempotent push of notes/annotations/manuscript checkpoints/reading progress
  through `/sync/push/` (client change ids are required);
- pull through `/sync/pull/` into `~/Recommendica/.platform/sync-cache.json`;
- conflicts are retained in the cache and surfaced — a pull never deletes a
  local file, and an operation is never applied over a newer server version.

Environment variables: `RECOMMENDICA_PLATFORM_URL`,
`RECOMMENDICA_PLATFORM_TOKEN`, `RECOMMENDICA_STATE_DIR`,
`RECOMMENDICA_DEVICE_ID`.

The PyQt windows are not yet wired to this client; existing local document
storage, Word/Markdown export and local LaTeX compilation are unchanged.
