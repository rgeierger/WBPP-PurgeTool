import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QDateTime, QSettings, Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QDialog, QTableWidget

from wbpp_purge.gui.main_window import MainWindow
from wbpp_purge.models.candidate import Candidate
from wbpp_purge.scanner.classifier import DEFAULT_OUTPUT_CATEGORIES
from wbpp_purge.scanner.directory_overview import (
    DirectoryOverview,
    OverviewGroup,
)


def create_window(tmp_path):
    app = QApplication.instance() or QApplication([])
    settings = QSettings(
        str(tmp_path / "settings.ini"), QSettings.Format.IniFormat
    )
    window = MainWindow(settings)
    window.path.setText(str(tmp_path))
    window._test_app = app
    return window


def test_table_defaults_candidates_checked_and_status_shows_selected_and_total(tmp_path):
    window = create_window(tmp_path)
    registered = tmp_path / "registered"
    weights = tmp_path / "weights"
    registered.mkdir()
    weights.mkdir()
    candidates = [
        Candidate(registered, 1_572_864, "registered"),
        Candidate(weights, 524_288, "weights"),
    ]

    window.populate_candidates(candidates)

    assert window.tree.topLevelItemCount() == 1
    first, second = window._candidate_items
    assert first.checkState(0) == Qt.CheckState.Checked
    assert second.checkState(0) == Qt.CheckState.Checked
    assert first.text(2) == "2"
    assert first.textAlignment(2) & Qt.AlignmentFlag.AlignRight
    assert window._selected_size_label.text() == "Selected Space: 2.10 MB"
    assert window._total_size_label.text() == "Total: 2.10 MB"
    assert window._selection_percent_label.text() == "Selected Space/Total: 100.0%"
    window.close()


def test_selected_total_updates_when_candidate_is_unchecked(tmp_path):
    window = create_window(tmp_path)
    registered = tmp_path / "registered"
    weights = tmp_path / "weights"
    registered.mkdir()
    weights.mkdir()
    window.populate_candidates(
        [
            Candidate(registered, 1_048_576, "registered"),
            Candidate(weights, 2_097_152, "weights"),
        ]
    )
    first = window._candidate_items[0]

    first.setCheckState(0, Qt.CheckState.Unchecked)

    assert window._selected_size_label.text() == "Selected Space: 2.10 MB"
    assert window._total_size_label.text() == "Total: 3.15 MB"
    assert window._selection_percent_label.text() == "Selected Space/Total: 66.7%"
    window.close()


def test_empty_result_still_has_zero_selected_total(tmp_path):
    window = create_window(tmp_path)

    window.populate_candidates([])

    assert window.tree.topLevelItemCount() == 0
    assert window._selected_size_label.text() == "Selected Space: 0.00 MB"
    assert window._total_size_label.text() == "Total: 0.00 MB"
    assert window._selection_percent_label.text() == "Selected Space/Total: 0.0%"
    window.close()


def test_candidate_display_follows_directory_tree_and_shows_file_icons(tmp_path):
    project = tmp_path
    candidate_path = project / "wbpp" / "registered"
    nested = candidate_path / "night_1"
    nested.mkdir(parents=True)
    frame = nested / "frame.xisf"
    frame.write_bytes(b"frame")
    window = create_window(tmp_path)

    window.populate_candidates([Candidate(candidate_path, 5, "registered")])

    root = window.tree.topLevelItem(0)
    wbpp = root.child(0)
    candidate_item = wbpp.child(0)
    nested_item = candidate_item.child(0)
    file_item = nested_item.child(0)
    assert root.text(1) == project.name
    assert wbpp.text(1) == "wbpp"
    assert candidate_item.text(1) == "registered"
    assert candidate_item.checkState(0) == Qt.CheckState.Checked
    assert nested_item.text(1) == "night_1"
    assert file_item.text(1) == "frame.xisf"
    assert not candidate_item.icon(1).isNull()
    assert not file_item.icon(1).isNull()
    assert window.tree.columnCount() == 3
    assert root.isExpanded()
    assert wbpp.isExpanded()
    assert candidate_item.isExpanded()
    assert nested_item.isExpanded()
    window.close()


def test_directory_tree_shows_files_by_default(tmp_path):
    candidate_path = tmp_path / "registered"
    nested = candidate_path / "night_1"
    nested.mkdir(parents=True)
    (nested / "frame.xisf").write_bytes(b"frame")
    window = create_window(tmp_path)

    window.populate_candidates([Candidate(candidate_path, 5, "registered")])

    candidate_item = window._candidate_items[0]
    nested_item = candidate_item.child(0)
    assert nested_item.text(1) == "night_1"
    assert nested_item.childCount() == 1
    assert nested_item.child(0).text(1) == "frame.xisf"
    assert window._show_files_action.isChecked()
    assert window.tree.treePosition() == 1
    window.close()


def test_double_click_opens_file_with_default_application(tmp_path, monkeypatch):
    candidate_path = tmp_path / "registered"
    candidate_path.mkdir()
    frame = candidate_path / "frame.xisf"
    frame.write_bytes(b"frame")
    window = create_window(tmp_path)
    window.populate_candidates([Candidate(candidate_path, 5, "registered")])
    opened = []
    monkeypatch.setattr(
        "wbpp_purge.gui.main_window.open_path",
        lambda path: opened.append(Path(path)),
    )
    file_item = window._candidate_items[0].child(0)

    window.handle_item_double_click(file_item, 1)

    assert opened == [frame]
    window.close()


def test_context_click_delegates_path_and_screen_position(tmp_path, monkeypatch):
    candidate_path = tmp_path / "registered"
    candidate_path.mkdir()
    frame = candidate_path / "frame.xisf"
    frame.write_bytes(b"frame")
    window = create_window(tmp_path)
    window.populate_candidates([Candidate(candidate_path, 5, "registered")])
    file_item = window._candidate_items[0].child(0)
    window.show()
    window._test_app.processEvents()
    position = window.tree.visualItemRect(file_item).center()
    calls = []

    def show_menu(path, hwnd, x, y):
        calls.append((Path(path), hwnd, x, y))
        return True

    monkeypatch.setattr(
        "wbpp_purge.gui.main_window.show_native_context_menu", show_menu
    )
    window.ctx(position)

    assert len(calls) == 1
    assert calls[0][0] == frame
    assert calls[0][1] == int(window.winId())
    window.close()


def test_directory_context_menu_offers_overview_only(tmp_path, monkeypatch):
    candidate_path = tmp_path / "registered"
    candidate_path.mkdir()
    window = create_window(tmp_path)
    overview_paths = []

    monkeypatch.setattr(
        window, "show_directory_overview", lambda path: overview_paths.append(path)
    )

    menu = window._create_directory_context_menu(str(candidate_path))

    assert [action.text() for action in menu.actions()] == [
        'Provide "Overview"'
    ]
    menu.actions()[0].trigger()
    assert overview_paths == [str(candidate_path)]
    window.close()


def test_directory_overview_table_uses_english_headers_and_human_time(
    tmp_path, monkeypatch
):
    window = create_window(tmp_path)
    captured = {}

    def inspect_dialog(dialog):
        table = dialog.findChild(QTableWidget)
        captured["headers"] = [
            table.horizontalHeaderItem(index).text()
            for index in range(table.columnCount())
        ]
        captured["integration"] = table.item(0, 4).text()
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(QDialog, "exec", inspect_dialog)

    window._display_directory_overview(
        str(tmp_path),
        DirectoryOverview(
            (OverviewGroup("Light", "Ha", 2, 1_000_000, 7320),),
            (),
        ),
    )

    assert captured["headers"] == [
        "Image Type",
        "Filter",
        "File Count",
        "Used Space (MB)",
        "Integration Time (hours / minutes)",
    ]
    assert captured["integration"] == "2 h 02 min"
    window.close()


def test_directory_overview_runs_in_background_worker(tmp_path, monkeypatch):
    class FakeSignal:
        def __init__(self):
            self.callbacks = []

        def connect(self, callback):
            self.callbacks.append(callback)

        def emit(self, *args):
            for callback in self.callbacks:
                callback(*args)

    workers = []

    class FakeWorker:
        def __init__(self, directory, parent=None):
            self.directory = directory
            self.parent = parent
            self.overview_ready = FakeSignal()
            self.failed = FakeSignal()
            self.finished = FakeSignal()
            self.started = False

        def isRunning(self):
            return self.started

        def start(self):
            self.started = True
            workers.append(self)

    window = create_window(tmp_path)
    displayed = []
    monkeypatch.setattr(
        "wbpp_purge.gui.main_window.DirectoryOverviewWorker", FakeWorker
    )
    monkeypatch.setattr(
        window,
        "_display_directory_overview",
        lambda path, overview: displayed.append((path, overview)),
    )

    window.show_directory_overview(str(tmp_path))

    assert len(workers) == 1
    assert workers[0].started
    assert displayed == []
    overview = object()
    workers[0].overview_ready.emit(overview)
    assert displayed == [(str(tmp_path), overview)]
    workers[0].finished.emit()
    assert window.overview_worker is None
    window.close()


def test_scan_busy_cursor_is_restored(tmp_path):
    window = create_window(tmp_path)

    window._set_scan_busy(True)
    cursor = QApplication.overrideCursor()
    assert cursor is not None
    assert cursor.shape() == Qt.CursorShape.WaitCursor
    assert not window.scan_button.isEnabled()

    window._set_scan_busy(False)

    assert QApplication.overrideCursor() is None
    assert window.scan_button.isEnabled()
    window.close()


def test_dry_run_button_is_next_to_delete_and_uses_hair_dryer_icon(tmp_path):
    window = create_window(tmp_path)
    window.show()
    window._test_app.processEvents()

    assert window.scan_button.text() == "Dry Run"
    assert window.scan_button.geometry().right() < window.delete_button.geometry().left()
    assert not window.scan_button.icon().isNull()
    assert not window.scan_button.icon().pixmap(32, 32).isNull()

    window.close()


def test_timestamp_restriction_section_can_be_collapsed_and_expanded(tmp_path):
    window = create_window(tmp_path)

    assert not window.timestamp_content.isHidden()
    assert window.timestamp_collapse_button.arrowType() == Qt.ArrowType.DownArrow

    window.timestamp_collapse_button.click()
    assert window.timestamp_content.isHidden()
    assert window.timestamp_collapse_button.arrowType() == Qt.ArrowType.RightArrow

    window.timestamp_collapse_button.click()
    assert not window.timestamp_content.isHidden()
    assert window.timestamp_collapse_button.arrowType() == Qt.ArrowType.DownArrow
    window.close()


def test_timestamp_section_expanded_state_is_persisted(tmp_path):
    settings_path = str(tmp_path / "timestamp-section-settings.ini")
    first = MainWindow(QSettings(settings_path, QSettings.Format.IniFormat))
    first.timestamp_collapse_button.click()
    first.close()

    second = MainWindow(QSettings(settings_path, QSettings.Format.IniFormat))

    assert not second.timestamp_collapse_button.isChecked()
    assert second.timestamp_content.isHidden()
    second.close()


def test_gui_settings_and_display_mode_are_restored_between_windows(tmp_path):
    settings_path = str(tmp_path / "settings.ini")
    app = QApplication.instance() or QApplication([])
    first = MainWindow(QSettings(settings_path, QSettings.Format.IniFormat))
    first.path.setText("D:/Astro/project")
    first.cons.setChecked(True)
    first.permanent_delete.setChecked(False)
    first._show_files_action.setChecked(False)
    first.require_lights.setChecked(False)
    first.lights_search_terms.setText("Lights; RAW, Original")
    first.set_display_mode("dark")
    first.resize(1230, 760)
    first.close()

    second = MainWindow(QSettings(settings_path, QSettings.Format.IniFormat))

    assert second.path.text() == "D:/Astro/project"
    assert second.cons.isChecked()
    assert not second.permanent_delete.isChecked()
    assert not second._show_files_action.isChecked()
    assert not second.require_lights.isChecked()
    assert second.lights_search_terms.text() == "Lights; RAW, Original"
    assert not second.lights_search_terms.isEnabled()
    assert second._display_mode == "dark"
    assert second._display_actions["dark"].isChecked()
    assert second.settings.value("gui/geometry") is not None
    assert sum(
        mode.startswith("style:") for mode in second._display_actions
    ) <= 20
    second.set_display_mode("light")
    second.close()
    app.processEvents()


def test_lights_safety_checkbox_defaults_on_and_has_english_tooltip(tmp_path):
    window = create_window(tmp_path)

    assert window.require_lights.isChecked()
    assert window.require_lights.objectName() == "requireLightsSource"
    assert window.lights_search_terms.text() == "Lights"
    assert window.lights_search_terms.isEnabled()
    assert window.lights_search_terms.objectName() == "lightsSearchTerms"
    assert "when enabled" in window.require_lights.toolTip().lower()
    assert "search terms" in window.require_lights.toolTip().lower()

    window.require_lights.setChecked(False)
    assert not window.lights_search_terms.isEnabled()
    window.require_lights.setChecked(True)
    assert window.lights_search_terms.isEnabled()
    window.close()


def test_output_category_controls_default_reset_and_disable(tmp_path):
    window = create_window(tmp_path)

    assert window.require_output_subfolders.isChecked()
    assert window.require_output_subfolders.text() == (
        "Require wbpp output subfolders"
    )
    assert window.wbpp_output_categories.text() == DEFAULT_OUTPUT_CATEGORIES
    assert window.wbpp_output_categories.isEnabled()
    assert window.reset_output_categories.isEnabled()
    assert "original source images" in (
        window.require_output_subfolders.toolTip()
    )

    window.wbpp_output_categories.setText("master")
    window.reset_output_categories.click()
    assert window.wbpp_output_categories.text() == DEFAULT_OUTPUT_CATEGORIES

    window.require_output_subfolders.setChecked(False)
    assert not window.wbpp_output_categories.isEnabled()
    assert not window.reset_output_categories.isEnabled()
    window.close()


def test_output_category_settings_are_persisted(tmp_path):
    settings_path = str(tmp_path / "output-category-settings.ini")
    first = MainWindow(QSettings(settings_path, QSettings.Format.IniFormat))
    first.require_output_subfolders.setChecked(False)
    first.wbpp_output_categories.setText("master; registered")
    first.close()

    second = MainWindow(QSettings(settings_path, QSettings.Format.IniFormat))

    assert not second.require_output_subfolders.isChecked()
    assert second.wbpp_output_categories.text() == "master; registered"
    assert not second.wbpp_output_categories.isEnabled()
    second.close()


def test_empty_enabled_output_categories_block_scan(tmp_path, monkeypatch):
    window = create_window(tmp_path)
    window.wbpp_output_categories.clear()
    warnings = []
    monkeypatch.setattr(
        "wbpp_purge.gui.main_window.QMessageBox.warning",
        lambda *args: warnings.append(args),
    )

    window.run_scan()

    assert len(warnings) == 1
    assert window.worker is None
    assert window.status.text() == "WBPP output categories are required."
    window.close()


def test_empty_enabled_lights_terms_block_scan_and_delete(tmp_path, monkeypatch):
    window = create_window(tmp_path)
    window.lights_search_terms.clear()
    warnings = []
    monkeypatch.setattr(
        "wbpp_purge.gui.main_window.QMessageBox.warning",
        lambda *args: warnings.append(args),
    )

    window.run_scan()
    window.delete_selected()

    assert len(warnings) == 2
    assert window.worker is None
    assert window.status.text() == "Lights check requires at least one search string."
    window.close()


def test_empty_lights_terms_are_allowed_when_check_is_disabled(tmp_path, monkeypatch):
    window = create_window(tmp_path)
    window.lights_search_terms.clear()
    window.require_lights.setChecked(False)
    created = []

    class FakeWorker:
        def __init__(self, *args, **kwargs):
            created.append((args, kwargs))
            self.result_ready = FakeSignal()
            self.failed = FakeSignal()
            self.finished = FakeSignal()

        def start(self):
            pass

    class FakeSignal:
        def connect(self, _callback):
            pass

    monkeypatch.setattr("wbpp_purge.gui.main_window.ScanWorker", FakeWorker)

    window.run_scan()

    assert len(created) == 1
    assert created[0][1]["require_lights"] is False
    assert created[0][1]["light_search_terms"] == ""
    assert created[0][1]["output_categories"] == DEFAULT_OUTPUT_CATEGORIES
    assert created[0][1]["include_source_categories"] is False
    window.require_output_subfolders.setChecked(False)
    window.run_scan()
    assert created[-1][1]["output_categories"] is None
    assert created[-1][1]["include_source_categories"] is True
    window._set_scan_busy(False)
    window.close()


def test_timestamp_filter_defaults_off_and_file_mode_defaults_on(tmp_path):
    window = create_window(tmp_path)

    assert not window.timestamp_enabled.isChecked()
    assert not window.timestamp_between.isEnabled()
    assert window.matching_files_only.isChecked()
    assert not window.matching_files_only.isEnabled()
    window.timestamp_enabled.setChecked(True)
    assert window.timestamp_between.isEnabled()
    assert window.timestamp_start.isEnabled()
    assert not window.timestamp_age.isEnabled()
    window.timestamp_older.setChecked(True)
    assert not window.timestamp_start.isEnabled()
    assert window.timestamp_age.isEnabled()
    assert window.timestamp_unit.isEnabled()
    window.close()


def test_timestamp_settings_are_persisted(tmp_path):
    settings_path = str(tmp_path / "timestamp-settings.ini")
    first = MainWindow(QSettings(settings_path, QSettings.Format.IniFormat))
    first.timestamp_enabled.setChecked(True)
    first.timestamp_not_older.setChecked(True)
    first.timestamp_age.setValue(3)
    first.timestamp_unit.setCurrentIndex(2)
    first.matching_files_only.setChecked(False)
    expected_date = QDateTime.fromString(
        "2025-01-02T03:04:05", Qt.DateFormat.ISODate
    )
    first.timestamp_start.setDateTime(expected_date)
    first.close()

    second = MainWindow(QSettings(settings_path, QSettings.Format.IniFormat))

    assert second.timestamp_enabled.isChecked()
    assert second.timestamp_not_older.isChecked()
    assert second.timestamp_age.value() == 3
    assert second.timestamp_unit.currentData() == "weeks"
    assert not second.matching_files_only.isChecked()
    assert second.timestamp_start.dateTime() == expected_date
    second.close()


def test_invalid_timestamp_range_blocks_scan(tmp_path, monkeypatch):
    window = create_window(tmp_path)
    window.timestamp_enabled.setChecked(True)
    window.timestamp_start.setDateTime(
        QDateTime.fromString("2026-12-02T00:00:00", Qt.DateFormat.ISODate)
    )
    window.timestamp_end.setDateTime(
        QDateTime.fromString("2026-12-01T00:00:00", Qt.DateFormat.ISODate)
    )
    warnings = []
    monkeypatch.setattr(
        "wbpp_purge.gui.main_window.QMessageBox.warning",
        lambda *args: warnings.append(args),
    )

    window.run_scan()

    assert len(warnings) == 1
    assert window.worker is None
    window.close()


def test_old_hidden_files_preference_does_not_hide_files_after_update(tmp_path):
    settings = QSettings(
        str(tmp_path / "settings.ini"), QSettings.Format.IniFormat
    )
    settings.setValue("gui/showFiles", False)
    window = MainWindow(settings)

    assert window._show_files_action.isChecked()
    window.close()


def test_dark_mode_has_high_contrast_palette_and_stylesheet(tmp_path):
    window = create_window(tmp_path)
    window.set_display_mode("dark")
    palette = window.centralWidget().palette()

    def luminance(color):
        channels = [color.redF(), color.greenF(), color.blueF()]
        linear = [
            channel / 12.92
            if channel <= 0.04045
            else ((channel + 0.055) / 1.055) ** 2.4
            for channel in channels
        ]
        return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]

    def contrast(first, second):
        bright, dark = sorted((luminance(first), luminance(second)), reverse=True)
        return (bright + 0.05) / (dark + 0.05)

    assert contrast(
        palette.color(QPalette.ColorRole.WindowText),
        palette.color(QPalette.ColorRole.Window),
    ) >= 4.5
    assert contrast(
        palette.color(QPalette.ColorRole.Text),
        palette.color(QPalette.ColorRole.Base),
    ) >= 4.5
    assert "#f4f6f9" in window.styleSheet()
    assert "#1b2028" in window.styleSheet()
    assert "color: #b8c2cf" in window.styleSheet()
    assert contrast(QColor("#b8c2cf"), QColor("#222a35")) >= 4.5
    window.set_display_mode("light")
    window.close()
