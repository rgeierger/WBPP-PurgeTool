# WBPP Purge Tool v0.1

The tool finds selected PixInsight/WBPP output folders, estimates their size,
and can delete folders selected in the scan results. It requires the project
tree to contain supported image files in a `Lights` folder. Calibration
folders (`Bias`, `Dark`, `DarkFlat`, and `Flat`) are detected when available
but are optional; some capture workflows, including Seestar sessions, may not
provide separate calibration frames. Supported extensions include
FITS, XISF, common TIFF formats, and common DSLR RAW formats.

Profiles are cumulative:

- **Conservative:** `registered`, `debayered`, `local_normalization`, `weights`, `drizzle`
- **Standard:** conservative outputs plus `calibrated`
- **Aggressive:** all currently recognized derived outputs, including `calibrated`

The aggressive profile currently has the same candidate set as Standard because
the scanner only recognizes the output categories listed above. Additional
WBPP-generated categories should only be added when their folder semantics are
known.

Candidates are checked by default. Uncheck any folders to keep before purging.
The table displays rounded MiB values right-aligned and includes a final row
with the total size of all currently checked candidates.
The permanent-delete checkbox is enabled by default, as requested; uncheck it
to move selected folders to the Recycle Bin. Either operation requires a
confirmation dialog, and source folders are checked again immediately before
deletion.

Conservative covers `registered`, `debayered`, `local_normalization`, `weights`,
and `drizzle`; Standard adds `calibrated`. Aggressive currently covers the same
recognized categories as Standard.

GUI preferences are stored per user through Qt `QSettings` using the operating
system's native mechanism (`NativeFormat`, `UserScope`): Windows Registry on
Windows, the native preferences store on macOS, and the user's configuration
store on Linux. This includes the project path, purge profile, delete mode,
display mode, window geometry, and table layout. New setting widgets are
persisted automatically when given a unique `objectName` and using a supported
input type (`QLineEdit`, checkbox/radio button, combo box, spin box, or slider).
The View menu offers Light, Dark, and up to 20 Qt styles available on the system.

Dry-run results are shown as a compact, expanded directory tree. Only matched
purge candidate directories are selectable, in the first column. Files are
hidden by default; enable **View > Show files in tree** to display them with
platform-provided icons. Double-clicking a displayed file opens it with its
associated application. On Windows, right-click opens the native Shell context
menu; other platforms show Open and file-manager actions.

The source check is a safety heuristic: it verifies folder names and the
presence of supported image files, but it does not prove that the exact input
frames, calibration masters, process settings, or WBPP run state needed to
reconstruct each output are available. Review every displayed full path before
purging and keep a separate backup of irreplaceable data.

## Run

Install dependencies with `pip install -r requirements.txt`, then run
`python main.py`.

## Tests

Install the test dependency with `pip install -e ".[test]"`, then run
`python -m pytest`.
