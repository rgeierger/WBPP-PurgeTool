# WBPP Purge Tool v0.1

The tool finds selected PixInsight/WBPP output folders, estimates their size,
and can delete folders selected in the scan results. By default, it requires
supported image files in a `Lights` folder somewhere under the selected
project. This safety check can be disabled with **Require Lights source images
(safety check)**; that setting is enabled by default and remembered per user.
The adjacent search field accepts one or more case-insensitive folder-name
substrings separated by commas, spaces, or semicolons; it defaults to `Lights`.
The search field is disabled when the safety check is off. When enabled, an
empty search field blocks scanning and purging. Lights are not technically
needed to find WBPP output folders, and their
presence does not prove that the specific files and processing data needed to
regenerate each output are complete. Calibration folders (`Bias`, `Dark`,
`DarkFlat`, and `Flat`) are detected when available but are optional; some
capture workflows, including Seestar sessions, may not provide separate
calibration frames. Supported extensions include FITS, XISF, common TIFF
formats, and common DSLR RAW formats.

Profiles are cumulative:

- **Conservative:** `registered`, `debayered`, `local_normalization`, `weights`, `drizzle`
- **Standard:** conservative outputs plus `calibrated`, `master`
- **Aggressive:** all currently recognized derived outputs, including `calibrated` and `master`

The aggressive profile currently has the same candidate set as Standard.
Additional WBPP-generated categories should only be added when their folder
semantics are known.

**Require wbpp output subfolders** is enabled by default and lets the user
configure the output category names recognized by the scanner. The default list
includes `master`. The selected purge profile still limits which of those
categories can be selected. When the checkbox is disabled, the scanner falls
back to the built-in categories for the selected profile and additionally
considers `Lights`, `Bias`, `Darks`, and `Flats` folders. These can contain
original source images and may be deleted in this mode; the purge confirmation
warns about this. The Reset button restores the default category list.

Candidates are checked by default. Uncheck any folders to keep before purging.
The table displays rounded MiB values right-aligned. The bottom status bar
shows selected space, the total size of all scan candidates, and the selected
percentage; sizes in the status bar use decimal MB.
The permanent-delete checkbox is enabled by default, as requested; uncheck it
to move selected folders to the Recycle Bin. Either operation requires a
confirmation dialog, and source folders are checked again immediately before
deletion.

An optional **Timestamp restriction** (off by default) filters by each file's
last-modified time. Choose **Between** for an inclusive date/time range,
**Older than** for files older than a relative age, or **Not older than** for
files within that age. Relative ages support hours, days, weeks, calendar
months, and calendar years. By default, only matching files are removed and
other files in the candidate folder are kept. Uncheck **Delete matching files
individually** to require every file in a candidate folder to match before
removing the whole folder. A new Dry Run is required after changing timestamp
settings; the purge uses the exact timestamp criteria from that Dry Run.

Conservative covers `registered`, `debayered`, `local_normalization`, `weights`,
and `drizzle`; Standard adds `calibrated`. Aggressive currently covers the same
recognized categories as Standard.

GUI preferences are stored per user through Qt `QSettings` using the operating
system's native mechanism (`NativeFormat`, `UserScope`): Windows Registry on
Windows, the native preferences store on macOS, and the user's configuration
store on Linux. This includes the project path, purge profile, delete mode,
display mode, window geometry, and table layout. New setting widgets are
persisted automatically when given a unique `objectName` and using a supported
input type (`QLineEdit`, date/time editor, checkbox/radio button, combo box,
spin box, or slider).
The Lights safety checkbox is persisted as well.
The View menu offers Light, Dark, and up to 20 Qt styles available on the system.

Dry-run results are shown as a compact, expanded directory tree. Only matched
purge candidate directories are selectable, in the first column. Files are
shown by default; disable **View > Show files in tree** for a folder-only view.
Files use platform-provided icons. Double-clicking a file opens it with its
associated application. On Windows, right-click opens the native Shell context
menu; other platforms show Open and file-manager actions.
Right-clicking a directory offers **Provide "Overview"**, which recursively
groups FITS, FIT, and XISF files inside folders named `Lights` by image type
and filter, with file counts, decimal MB, and summed exposure time from the
headers, displayed in hours and minutes. Header reads are processed
concurrently in the background so the GUI remains responsive. Unreadable image
headers are still counted and reported as Unknown / Unspecified.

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
