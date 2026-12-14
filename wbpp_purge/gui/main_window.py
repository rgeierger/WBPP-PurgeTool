import sys
from pathlib import Path

from PySide6.QtCore import QDate, QDateTime, QFileInfo, QSettings, QTime, Qt
from PySide6.QtGui import (
    QAction,
    QActionGroup,
    QColor,
    QCursor,
    QIcon,
    QPainter,
    QPainterPath,
    QPalette,
    QPixmap,
)
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QDialog,
    QDialogButtonBox,
    QDateTimeEdit,
    QFileDialog,
    QFileIconProvider,
    QFrame,
    QGroupBox,
    QHeaderView,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QMenu,
    QPushButton,
    QRadioButton,
    QStyle,
    QStyleFactory,
    QSlider,
    QSpinBox,
    QStatusBar,
    QTreeWidget,
    QTreeWidgetItem,
    QTableWidget,
    QTableWidgetItem,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from wbpp_purge.models.candidate import Candidate
from wbpp_purge.purger import purge_candidates
from wbpp_purge.scanner.classifier import DEFAULT_OUTPUT_CATEGORIES
from wbpp_purge.scanner.directory_overview import format_integration_time
from wbpp_purge.scanner.timestamp_filter import TimestampFilter, age_cutoff
from wbpp_purge.utils.explorer import (
    open_path,
    reveal,
    show_native_context_menu,
)
from wbpp_purge.scanner.wbpp_scanner import (
    parse_light_search_terms,
    parse_output_categories,
)
from wbpp_purge.workers.scan_worker import ScanWorker
from wbpp_purge.workers.overview_worker import DirectoryOverviewWorker


class MainWindow(QMainWindow):
    SETTINGS_PREFIX = "gui"

    def __init__(self, settings=None):
        super().__init__()
        self.setWindowTitle("WBPP Purge Tool v0.1")
        self.resize(1180, 820)
        self.worker = None
        self.overview_worker = None
        self.current_profile = None
        self.current_timestamp_filter = None
        self.current_output_categories = None
        self._last_candidates = []
        self._candidate_files_to_purge = {}
        self._scan_cursor_active = False
        self.settings = (
            settings
            if settings is not None
            else QSettings(
                QSettings.Format.NativeFormat,
                QSettings.Scope.UserScope,
                "WBPP Purge Tool",
                "WBPP Purge Tool",
            )
        )
        self._restoring_settings = True
        self._display_mode = "light"
        self._display_actions = {}
        self._candidate_items = []
        self._selected_size_label = QLabel("Selected Space: 0 MB")
        self._total_size_label = QLabel("Total: 0 MB")
        self._selection_percent_label = QLabel("Selected Space/Total: 0%")
        self._file_icons = {}
        self._icon_provider = QFileIconProvider()
        self._folder_icon = self._icon_provider.icon(
            QFileIconProvider.IconType.Folder
        )

        central = QWidget()
        central.setObjectName("mainSurface")
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(14)

        heading = QHBoxLayout()
        title_block = QVBoxLayout()
        title = QLabel("WBPP Purge Tool")
        title.setObjectName("pageTitle")
        subtitle = QLabel("Review regenerable outputs before cleaning a project.")
        subtitle.setProperty("muted", True)
        title_block.addWidget(title)
        title_block.addWidget(subtitle)
        heading.addLayout(title_block)
        heading.addStretch(1)
        self.scan_button = QPushButton("Dry Run")
        self.scan_button.setObjectName("scanButton")
        self.scan_button.setIcon(self._hair_dryer_icon())
        self.scan_button.clicked.connect(self.run_scan)
        layout.addLayout(heading)

        project_group = QGroupBox("Project folder")
        project_layout = QHBoxLayout(project_group)
        self.path = QLineEdit()
        self.path.setObjectName("projectPath")
        self.path.setPlaceholderText("Choose a PixInsight project folder...")
        browse_button = QPushButton("Browse")
        browse_button.setIcon(
            QApplication.style().standardIcon(QStyle.StandardPixmap.SP_DialogOpenButton)
        )
        browse_button.clicked.connect(self.browse)
        project_layout.addWidget(self.path, 1)
        project_layout.addWidget(browse_button)
        layout.addWidget(project_group)

        self.require_lights = QCheckBox(
            "Require Lights source images (safety check)"
        )
        self.require_lights.setObjectName("requireLightsSource")
        self.require_lights.setChecked(True)
        self.require_lights.setToolTip(
            "When enabled, scanning and purging require at least one supported "
            "image file in a folder whose name contains one of the search terms. "
            "Separate multiple terms with commas, spaces, or semicolons. This is a safety "
            "check only and does not guarantee that all data needed to "
            "regenerate outputs is available."
        )
        self.lights_search_terms = QLineEdit("Lights")
        self.lights_search_terms.setObjectName("lightsSearchTerms")
        self.lights_search_terms.setPlaceholderText(
            "Lights, Light, or other folder-name terms"
        )
        self.lights_search_terms.setToolTip(self.require_lights.toolTip())
        self.require_lights.toggled.connect(self.lights_search_terms.setEnabled)
        lights_check_layout = QHBoxLayout()
        lights_check_layout.addWidget(self.require_lights)
        lights_check_layout.addWidget(self.lights_search_terms, 1)
        layout.addLayout(lights_check_layout)

        self.require_output_subfolders = QCheckBox(
            "Require wbpp output subfolders"
        )
        self.require_output_subfolders.setObjectName("requireWbppOutputSubfolders")
        self.require_output_subfolders.setChecked(True)
        self.require_output_subfolders.setToolTip(
            "When enabled, only the configured WBPP output folder names are "
            "considered, subject to the selected purge profile. When disabled, "
            "Lights, Bias, Darks, and Flats folders are also included; these "
            "may contain original source images."
        )
        self.wbpp_output_categories = QLineEdit(DEFAULT_OUTPUT_CATEGORIES)
        self.wbpp_output_categories.setObjectName("wbppOutputCategories")
        self.wbpp_output_categories.setPlaceholderText(
            "registered, debayered, local_normalization, weights, drizzle, "
            "calibrated, master"
        )
        self.wbpp_output_categories.setToolTip(
            "Category names are separated by commas, spaces, or semicolons. "
            "The selected purge profile still limits which categories can be "
            "purged."
        )
        self.reset_output_categories = QPushButton("Reset")
        self.reset_output_categories.setObjectName("resetWbppOutputCategories")
        self.reset_output_categories.clicked.connect(
            lambda: self.wbpp_output_categories.setText(
                DEFAULT_OUTPUT_CATEGORIES
            )
        )
        output_categories_layout = QHBoxLayout()
        output_categories_layout.addWidget(self.require_output_subfolders)
        output_categories_layout.addWidget(self.wbpp_output_categories, 1)
        output_categories_layout.addWidget(self.reset_output_categories)
        layout.addLayout(output_categories_layout)
        self.require_output_subfolders.toggled.connect(
            self._update_output_category_controls
        )
        self.require_output_subfolders.toggled.connect(
            self._handle_output_category_settings_changed
        )
        self.wbpp_output_categories.textChanged.connect(
            self._handle_output_category_settings_changed
        )
        self._update_output_category_controls()

        timestamp_group = QGroupBox()
        timestamp_layout = QVBoxLayout(timestamp_group)
        self.timestamp_collapse_button = QToolButton()
        self.timestamp_collapse_button.setObjectName("timestampCollapseButton")
        self.timestamp_collapse_button.setText("Timestamp restriction")
        self.timestamp_collapse_button.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonTextBesideIcon
        )
        self.timestamp_collapse_button.setArrowType(Qt.ArrowType.DownArrow)
        self.timestamp_collapse_button.setCheckable(True)
        self.timestamp_collapse_button.setChecked(True)
        self.timestamp_collapse_button.setAutoRaise(True)
        timestamp_layout.addWidget(self.timestamp_collapse_button)
        self.timestamp_content = QWidget()
        timestamp_content_layout = QVBoxLayout(self.timestamp_content)
        timestamp_content_layout.setContentsMargins(0, 0, 0, 0)
        timestamp_header = QHBoxLayout()
        self.timestamp_enabled = QCheckBox("Filter by modification time")
        self.timestamp_enabled.setObjectName("timestampFilterEnabled")
        self.timestamp_enabled.setToolTip(
            "Restrict the files affected by the purge according to their "
            "last-modified timestamp."
        )
        timestamp_header.addWidget(self.timestamp_enabled)
        timestamp_header.addStretch(1)
        timestamp_header.addWidget(QLabel("Timestamp field: Modified"))
        timestamp_content_layout.addLayout(timestamp_header)

        self.timestamp_mode_group = QButtonGroup(self)
        self.timestamp_between = QRadioButton("Between")
        self.timestamp_between.setObjectName("timestampModeBetween")
        self.timestamp_older = QRadioButton("Older than")
        self.timestamp_older.setObjectName("timestampModeOlder")
        self.timestamp_not_older = QRadioButton("Not older than")
        self.timestamp_not_older.setObjectName("timestampModeNotOlder")
        self.timestamp_between.setChecked(True)
        for button in (
            self.timestamp_between,
            self.timestamp_older,
            self.timestamp_not_older,
        ):
            self.timestamp_mode_group.addButton(button)

        self.timestamp_start = QDateTimeEdit()
        self.timestamp_start.setObjectName("timestampStart")
        self.timestamp_start.setCalendarPopup(True)
        self.timestamp_start.setDisplayFormat("yyyy-MM-dd HH:mm:ss")
        self.timestamp_start.setDateTime(
            QDateTime(QDate(1970, 1, 1), QTime(0, 0, 0))
        )
        self.timestamp_end = QDateTimeEdit()
        self.timestamp_end.setObjectName("timestampEnd")
        self.timestamp_end.setCalendarPopup(True)
        self.timestamp_end.setDisplayFormat("yyyy-MM-dd HH:mm:ss")
        self.timestamp_end.setDateTime(QDateTime.currentDateTime())

        between_layout = QHBoxLayout()
        between_layout.addWidget(self.timestamp_between)
        between_layout.addSpacing(12)
        between_layout.addWidget(QLabel("From"))
        between_layout.addWidget(self.timestamp_start)
        between_layout.addWidget(QLabel("to"))
        between_layout.addWidget(self.timestamp_end)
        between_layout.addStretch(1)
        timestamp_content_layout.addLayout(between_layout)

        self.timestamp_age = QSpinBox()
        self.timestamp_age.setObjectName("timestampAge")
        self.timestamp_age.setRange(1, 10000)
        self.timestamp_age.setValue(1)
        self.timestamp_unit = QComboBox()
        self.timestamp_unit.setObjectName("timestampUnit")
        for label, unit in (
            ("Hour(s)", "hours"),
            ("Day(s)", "days"),
            ("Week(s)", "weeks"),
            ("Month(s)", "months"),
            ("Year(s)", "years"),
        ):
            self.timestamp_unit.addItem(label, unit)
        self.timestamp_unit.setCurrentIndex(1)

        older_layout = QHBoxLayout()
        older_layout.addWidget(self.timestamp_older)
        older_layout.addStretch(1)
        timestamp_content_layout.addLayout(older_layout)

        not_older_layout = QHBoxLayout()
        not_older_layout.addWidget(self.timestamp_not_older)
        not_older_layout.addStretch(1)
        timestamp_content_layout.addLayout(not_older_layout)

        age_layout = QHBoxLayout()
        age_layout.addWidget(QLabel("Relative age"))
        age_layout.addWidget(self.timestamp_age)
        age_layout.addWidget(self.timestamp_unit)
        age_layout.addStretch(1)
        timestamp_content_layout.addLayout(age_layout)

        self.matching_files_only = QCheckBox(
            "Delete matching files individually; keep files that do not match"
        )
        self.matching_files_only.setObjectName("timestampMatchingFilesOnly")
        self.matching_files_only.setChecked(True)
        self.matching_files_only.setToolTip(
            "When enabled, delete only files that match the timestamp condition. "
            "When disabled, delete a whole selected candidate folder only if "
            "every file in it matches."
        )
        timestamp_content_layout.addWidget(self.matching_files_only)
        timestamp_layout.addWidget(self.timestamp_content)
        layout.addWidget(timestamp_group)
        self.timestamp_collapse_button.toggled.connect(
            self._set_timestamp_section_expanded
        )
        self.timestamp_collapse_button.toggled.connect(self.save_settings)

        self._timestamp_mode_controls = [
            self.timestamp_between,
            self.timestamp_older,
            self.timestamp_not_older,
            self.timestamp_start,
            self.timestamp_end,
            self.timestamp_age,
            self.timestamp_unit,
            self.matching_files_only,
        ]
        self.timestamp_enabled.toggled.connect(self._update_timestamp_controls)
        self.timestamp_enabled.toggled.connect(
            self._handle_timestamp_settings_changed
        )
        for button in (
            self.timestamp_between,
            self.timestamp_older,
            self.timestamp_not_older,
        ):
            button.toggled.connect(self._update_timestamp_controls)
            button.toggled.connect(self._handle_timestamp_settings_changed)
        self.timestamp_start.dateTimeChanged.connect(
            self._handle_timestamp_settings_changed
        )
        self.timestamp_end.dateTimeChanged.connect(
            self._handle_timestamp_settings_changed
        )
        self.timestamp_age.valueChanged.connect(
            self._handle_timestamp_settings_changed
        )
        self.timestamp_unit.currentIndexChanged.connect(
            self._handle_timestamp_settings_changed
        )
        self.matching_files_only.toggled.connect(
            self._handle_timestamp_settings_changed
        )
        self._update_timestamp_controls()

        profile_group = QGroupBox("Purge profile")
        profile_layout = QHBoxLayout(profile_group)
        profile_layout.setSpacing(10)
        self.profile_options = QButtonGroup(self)
        self.profile_options.setExclusive(True)
        self.cons = QRadioButton("Conservative")
        self.cons.setObjectName("profileConservative")
        self.cons.setToolTip(
            "Includes registered, debayered, local_normalization, weights, and drizzle."
        )
        self.std = QRadioButton("Standard")
        self.std.setObjectName("profileStandard")
        self.std.setChecked(True)
        self.std.setToolTip(
            "Includes all Conservative outputs plus calibrated frames."
        )
        self.agg = QRadioButton("Aggressive")
        self.agg.setObjectName("profileAggressive")
        self.agg.setToolTip(
            "Includes all Standard outputs plus master frames."
        )
        descriptions = (
            "registered, debayered, local_normalization, weights, drizzle",
            "Conservative files plus calibrated",
            "Standard files plus master",
        )
        for button, description in zip(
            (self.cons, self.std, self.agg), descriptions
        ):
            self.profile_options.addButton(button)
            card = QFrame()
            card.setObjectName("profileCard")
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(12, 10, 12, 10)
            card_layout.addWidget(button)
            description_label = QLabel(description)
            description_label.setProperty("muted", True)
            description_label.setWordWrap(True)
            card_layout.addWidget(description_label)
            profile_layout.addWidget(card, 1)
        layout.addWidget(profile_group)

        self.status = QLabel("Choose a project folder and run a dry scan.")
        self.status.setProperty("muted", True)
        results_group = QGroupBox("Scan results")
        results_layout = QVBoxLayout(results_group)
        results_layout.addWidget(self.status)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Purge", "Name", "Size (MiB)"])
        self.tree.setAlternatingRowColors(True)
        self.tree.setUniformRowHeights(True)
        self.tree.setIndentation(20)
        self.tree.setTreePosition(1)
        self.tree.setExpandsOnDoubleClick(False)
        self.tree.setMinimumHeight(260)
        header = self.tree.header()
        self.tree.headerItem().setTextAlignment(
            2, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.tree.itemChanged.connect(self.update_selected_total)
        self.tree.itemDoubleClicked.connect(self.handle_item_double_click)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.ctx)
        results_layout.addWidget(self.tree, 1)
        layout.addWidget(results_group, 1)

        self.permanent_delete = QCheckBox(
            "Permanently delete selected folders (cannot be undone)"
        )
        self.permanent_delete.setObjectName("permanentDelete")
        self.permanent_delete.setChecked(True)
        delete_layout = QHBoxLayout()
        delete_layout.addWidget(self.permanent_delete)
        delete_layout.addStretch(1)
        self.delete_button = QPushButton("Delete selected")
        self.delete_button.setObjectName("deleteButton")
        self.delete_button.setIcon(
            QApplication.style().standardIcon(QStyle.StandardPixmap.SP_TrashIcon)
        )
        self.delete_button.setEnabled(False)
        self.delete_button.clicked.connect(self.delete_selected)
        self.scan_button.setMinimumWidth(140)
        self.delete_button.setMinimumWidth(140)
        delete_layout.addWidget(self.delete_button)
        delete_layout.insertWidget(
            delete_layout.indexOf(self.delete_button), self.scan_button
        )
        layout.addLayout(delete_layout)

        status_bar = QStatusBar()
        self.setStatusBar(status_bar)
        status_bar.addWidget(self._selected_size_label)
        status_bar.addPermanentWidget(self._total_size_label)
        status_bar.addPermanentWidget(self._selection_percent_label)

        self._create_view_menu()
        self._restore_settings()
        self._restoring_settings = False
        self._connect_setting_widgets()

    def _hair_dryer_icon(self):
        pixmap = QPixmap(32, 32)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = self.palette().color(QPalette.ColorRole.ButtonText)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)

        body = QPainterPath()
        body.moveTo(6, 9)
        body.lineTo(19, 9)
        body.quadTo(23, 9, 25, 12)
        body.lineTo(21, 17)
        body.lineTo(6, 17)
        body.closeSubpath()
        painter.drawPath(body)

        nozzle = QPainterPath()
        nozzle.moveTo(2, 11)
        nozzle.lineTo(6, 11)
        nozzle.lineTo(6, 15)
        nozzle.lineTo(2, 15)
        nozzle.closeSubpath()
        painter.drawPath(nozzle)

        handle = QPainterPath()
        handle.moveTo(13, 16)
        handle.lineTo(19, 16)
        handle.lineTo(22, 26)
        handle.quadTo(22.5, 28, 20.5, 28)
        handle.lineTo(15, 28)
        handle.closeSubpath()
        painter.drawPath(handle)

        painter.setPen(color)
        painter.drawLine(26, 12, 29, 11)
        painter.drawLine(26, 14, 30, 14)
        painter.drawLine(26, 16, 29, 17)
        painter.end()
        return QIcon(pixmap)

    def _set_timestamp_section_expanded(self, expanded):
        self.timestamp_content.setVisible(expanded)
        self.timestamp_collapse_button.setArrowType(
            Qt.ArrowType.DownArrow if expanded else Qt.ArrowType.RightArrow
        )

    def _create_view_menu(self):
        view_menu = self.menuBar().addMenu("&View")
        display_menu = view_menu.addMenu("Display mode")
        self._show_files_action = QAction("Show files in tree", self)
        self._show_files_action.setCheckable(True)
        self._show_files_action.toggled.connect(self._handle_files_toggle)
        view_menu.addAction(self._show_files_action)
        view_menu.addSeparator()
        self._display_action_group = QActionGroup(self)
        self._display_action_group.setExclusive(True)

        for mode, label in (("light", "Light"), ("dark", "Dark")):
            self._add_display_action(display_menu, mode, label)

        styles = sorted(QStyleFactory.keys(), key=str.casefold)[:20]
        if styles:
            display_menu.addSeparator()
            for style in styles:
                self._add_display_action(
                    display_menu, f"style:{style}", f"Qt style: {style}"
                )

    def _add_display_action(self, menu, mode, label):
        action = QAction(label, self)
        action.setCheckable(True)
        action.setData(mode)
        action.triggered.connect(
            lambda checked=False, selected=mode: self.set_display_mode(selected)
        )
        self._display_action_group.addAction(action)
        menu.addAction(action)
        self._display_actions[mode] = action

    def set_display_mode(self, mode):
        available_styles = {
            style.casefold(): style for style in QStyleFactory.keys()
        }
        if mode not in ("light", "dark") and not (
            mode.startswith("style:")
            and mode.partition(":")[2].casefold() in available_styles
        ):
            mode = "light"

        application = QApplication.instance()
        if mode.startswith("style:"):
            style_name = available_styles[mode.partition(":")[2].casefold()]
            application.setStyle(style_name)
            application.setPalette(application.style().standardPalette())
        else:
            fusion_style = available_styles.get("fusion")
            if fusion_style:
                application.setStyle(fusion_style)
            palette = application.style().standardPalette()
            if mode == "dark":
                palette = self._dark_palette()
            application.setPalette(palette)

        self._display_mode = mode
        self.setPalette(application.palette())
        self.centralWidget().setPalette(application.palette())
        self.menuBar().setPalette(application.palette())
        self.scan_button.setIcon(self._hair_dryer_icon())
        if mode in self._display_actions:
            self._display_actions[mode].setChecked(True)
        self._apply_visual_polish()
        self.save_settings()

    def _apply_visual_polish(self):
        if self._display_mode == "dark":
            window = "#1b2028"
            surface = "#222a35"
            base = "#171c23"
            text = "#f4f6f9"
            muted = "#b8c2cf"
            border = "#46515f"
            header = "#2c3542"
            accent = "#367fd1"
            accent_text = "#ffffff"
            button = "#303a47"
        else:
            window = "#f3f5f8"
            surface = "#ffffff"
            base = "#ffffff"
            text = "#1b2735"
            muted = "#536273"
            border = "#c8d1dc"
            header = "#e8edf3"
            accent = "#1769d2"
            accent_text = "#ffffff"
            button = "#e8edf3"

        self.setStyleSheet(
            f"""
            QWidget#mainSurface {{
                background: {window};
                color: {text};
            }}
            QWidget#mainSurface QWidget {{
                color: {text};
            }}
            QMenuBar, QMenu {{
                background: {surface};
                color: {text};
            }}
            QMenuBar::item {{
                padding: 6px 10px;
                background: transparent;
            }}
            QMenuBar::item:selected, QMenu::item:selected {{
                background: {header};
                color: {text};
            }}
            QMenu::item {{
                padding: 6px 24px 6px 10px;
            }}
            QLabel#pageTitle {{
                font-size: 21px;
                font-weight: 700;
            }}
            QLabel[muted="true"] {{
                color: {muted};
            }}
            QGroupBox {{
                background: {surface};
                color: {text};
                border: 1px solid {border};
                border-radius: 8px;
                margin-top: 12px;
                padding: 12px 10px 8px;
                font-weight: 600;
            }}
            QGroupBox::title {{
                subcontrol-origin: margin;
                left: 12px;
                padding: 0 5px;
            }}
            QFrame#profileCard {{
                background: {base};
                border: 1px solid {border};
                border-radius: 7px;
            }}
            QLineEdit, QDateTimeEdit, QSpinBox, QComboBox, QTreeWidget {{
                background: {base};
                color: {text};
                border: 1px solid {border};
                border-radius: 6px;
                padding: 6px;
            }}
            QHeaderView::section {{
                background: {header};
                color: {text};
                border: none;
                border-bottom: 1px solid {border};
                padding: 8px 7px;
                font-weight: 600;
            }}
            QTreeWidget::item {{
                padding: 3px 4px;
            }}
            QTreeWidget::item:selected {{
                background: {accent};
                color: {accent_text};
            }}
            QRadioButton::indicator {{
                width: 15px;
                height: 15px;
                border: 1px solid {border};
                border-radius: 8px;
                background: {base};
            }}
            QRadioButton::indicator:checked {{
                background: {accent};
                border-color: {accent};
            }}
            QCheckBox::indicator {{
                width: 15px;
                height: 15px;
                border: 1px solid {border};
                border-radius: 3px;
                background: {base};
            }}
            QCheckBox::indicator:checked {{
                background: {accent};
                border-color: {accent};
            }}
            QPushButton {{
                background: {button};
                color: {text};
                border: 1px solid {border};
                border-radius: 6px;
                padding: 8px 13px;
            }}
            QPushButton:hover {{
                border-color: {accent};
            }}
            QPushButton#scanButton {{
                background: {accent};
                color: {accent_text};
                border: none;
                font-weight: 600;
                padding: 9px 16px;
            }}
            QPushButton#deleteButton {{
                background: #b42318;
                color: #ffffff;
                border: none;
                font-weight: 600;
            }}
            QPushButton:disabled {{
                color: {muted};
            }}
            """
        )

    @staticmethod
    def _dark_palette():
        palette = QPalette()
        shared_colors = {
            QPalette.ColorRole.Window: "#1b2028",
            QPalette.ColorRole.Base: "#171c23",
            QPalette.ColorRole.AlternateBase: "#222a35",
            QPalette.ColorRole.ToolTipBase: "#222a35",
            QPalette.ColorRole.ToolTipText: "#f4f6f9",
            QPalette.ColorRole.BrightText: "#ff7777",
            QPalette.ColorRole.Link: "#7bb5ff",
            QPalette.ColorRole.Highlight: "#367fd1",
            QPalette.ColorRole.HighlightedText: "#ffffff",
        }
        for group in (QPalette.ColorGroup.Active, QPalette.ColorGroup.Inactive):
            for role, color in shared_colors.items():
                palette.setColor(group, role, QColor(color))
            for role in (
                QPalette.ColorRole.WindowText,
                QPalette.ColorRole.Text,
                QPalette.ColorRole.ButtonText,
            ):
                palette.setColor(group, role, QColor("#f4f6f9"))
            palette.setColor(
                group, QPalette.ColorRole.Button, QColor("#303a47")
            )

        for role, color in shared_colors.items():
            palette.setColor(QPalette.ColorGroup.Disabled, role, QColor(color))
        for role in (
            QPalette.ColorRole.WindowText,
            QPalette.ColorRole.Text,
            QPalette.ColorRole.ButtonText,
        ):
            palette.setColor(
                QPalette.ColorGroup.Disabled, role, QColor("#8994a2")
            )
        palette.setColor(
            QPalette.ColorGroup.Disabled,
            QPalette.ColorRole.Button,
            QColor("#2c3542"),
        )
        return palette

    def _setting_widgets(self):
        supported_types = (
            QLineEdit,
            QDateTimeEdit,
            QCheckBox,
            QRadioButton,
            QComboBox,
            QSpinBox,
            QDoubleSpinBox,
            QSlider,
        )
        return [
            widget
            for widget in self.findChildren(QWidget)
            if widget.objectName() and isinstance(widget, supported_types)
        ]

    def _connect_setting_widgets(self):
        for widget in self._setting_widgets():
            if isinstance(widget, QLineEdit):
                widget.editingFinished.connect(self.save_settings)
            elif isinstance(widget, QDateTimeEdit):
                widget.dateTimeChanged.connect(self.save_settings)
            elif isinstance(widget, (QCheckBox, QRadioButton)):
                widget.toggled.connect(self.save_settings)
            elif isinstance(widget, QComboBox):
                widget.currentIndexChanged.connect(self.save_settings)
            else:
                widget.valueChanged.connect(self.save_settings)

    def _restore_settings(self):
        show_files = self.settings.value(f"{self.SETTINGS_PREFIX}/showFilesV2", True)
        self._show_files_action.setChecked(show_files in (True, 1, "true", "1"))
        timestamp_expanded = self.settings.value(
            f"{self.SETTINGS_PREFIX}/timestampExpanded", True
        )
        self.timestamp_collapse_button.setChecked(
            timestamp_expanded in (True, 1, "true", "1")
        )

        for widget in self._setting_widgets():
            value = self.settings.value(
                f"{self.SETTINGS_PREFIX}/widgets/{widget.objectName()}"
            )
            if value is None:
                continue
            if isinstance(widget, QLineEdit):
                widget.setText(str(value))
            elif isinstance(widget, QDateTimeEdit):
                date_time = QDateTime.fromString(
                    str(value), Qt.DateFormat.ISODate
                )
                if date_time.isValid():
                    widget.setDateTime(date_time)
            elif isinstance(widget, (QCheckBox, QRadioButton)):
                widget.setChecked(value in (True, 1, "true", "1"))
            elif isinstance(widget, QComboBox):
                widget.setCurrentIndex(int(value))
            else:
                widget.setValue(value)

        geometry = self.settings.value(f"{self.SETTINGS_PREFIX}/geometry")
        if geometry is not None:
            self.restoreGeometry(geometry)
        header_state = self.settings.value(
            f"{self.SETTINGS_PREFIX}/tableHeader"
        )
        if header_state is not None:
            self.tree.header().restoreState(header_state)

        self.set_display_mode(
            str(self.settings.value(f"{self.SETTINGS_PREFIX}/displayMode", "light"))
        )

    def save_settings(self, *_):
        if self._restoring_settings:
            return

        for widget in self._setting_widgets():
            if isinstance(widget, QLineEdit):
                value = widget.text()
            elif isinstance(widget, QDateTimeEdit):
                value = widget.dateTime().toString(Qt.DateFormat.ISODate)
            elif isinstance(widget, (QCheckBox, QRadioButton)):
                value = widget.isChecked()
            elif isinstance(widget, QComboBox):
                value = widget.currentIndex()
            else:
                value = widget.value()
            self.settings.setValue(
                f"{self.SETTINGS_PREFIX}/widgets/{widget.objectName()}", value
            )

        self.settings.setValue(f"{self.SETTINGS_PREFIX}/displayMode", self._display_mode)
        self.settings.setValue(
            f"{self.SETTINGS_PREFIX}/showFilesV2",
            self._show_files_action.isChecked(),
        )
        self.settings.setValue(
            f"{self.SETTINGS_PREFIX}/timestampExpanded",
            self.timestamp_collapse_button.isChecked(),
        )
        self.settings.setValue(
            f"{self.SETTINGS_PREFIX}/tableHeader", self.tree.header().saveState()
        )
        self.settings.sync()

    def closeEvent(self, event):
        self.settings.setValue(f"{self.SETTINGS_PREFIX}/geometry", self.saveGeometry())
        self.save_settings()
        super().closeEvent(event)

    def browse(self):
        directory = QFileDialog.getExistingDirectory(self, "Project")
        if directory:
            self.path.setText(directory)

    def selected_profile(self):
        if self.cons.isChecked():
            return "conservative"
        if self.agg.isChecked():
            return "aggressive"
        return "standard"

    def _update_timestamp_controls(self, *_):
        enabled = self.timestamp_enabled.isChecked()
        between_selected = self.timestamp_between.isChecked()
        for control in self._timestamp_mode_controls[:3]:
            control.setEnabled(enabled)
        self.timestamp_start.setEnabled(enabled and between_selected)
        self.timestamp_end.setEnabled(enabled and between_selected)
        self.timestamp_age.setEnabled(enabled and not between_selected)
        self.timestamp_unit.setEnabled(enabled and not between_selected)
        self.matching_files_only.setEnabled(enabled)

    def _handle_timestamp_settings_changed(self, *_):
        if self._restoring_settings:
            return
        self.save_settings()
        if self._last_candidates:
            self.delete_button.setEnabled(False)
            self.status.setText(
                "Timestamp settings changed. Run Dry Run again before purging."
            )

    def _update_output_category_controls(self, *_):
        enabled = self.require_output_subfolders.isChecked()
        self.wbpp_output_categories.setEnabled(enabled)
        self.reset_output_categories.setEnabled(enabled)

    def _handle_output_category_settings_changed(self, *_):
        if self._restoring_settings:
            return
        self.save_settings()
        if self._last_candidates:
            self.delete_button.setEnabled(False)
            self.status.setText(
                "WBPP output category settings changed. Run Dry Run again "
                "before purging."
            )

    def _validate_output_categories(self):
        if not self.require_output_subfolders.isChecked():
            return True
        if parse_output_categories(self.wbpp_output_categories.text()):
            return True

        message = (
            "Enter at least one WBPP output category, separated by commas, "
            "spaces, or semicolons."
        )
        self.status.setText("WBPP output categories are required.")
        QMessageBox.warning(self, "Output categories required", message)
        self.wbpp_output_categories.setFocus()
        return False

    def _selected_output_categories(self):
        if not self.require_output_subfolders.isChecked():
            return None
        return self.wbpp_output_categories.text()

    def _create_timestamp_filter(self):
        enabled = self.timestamp_enabled.isChecked()
        if self.timestamp_between.isChecked():
            mode = "between"
        elif self.timestamp_older.isChecked():
            mode = "older"
        else:
            mode = "not_older"

        if mode == "between":
            start = self.timestamp_start.dateTime().toSecsSinceEpoch()
            end = self.timestamp_end.dateTime().toSecsSinceEpoch() + 0.999999
            if enabled and start > end:
                raise ValueError(
                    "The timestamp range start must not be later than its end."
                )
            cutoff = 0
        else:
            start = 0
            end = 0
            cutoff = age_cutoff(
                self.timestamp_age.value(),
                self.timestamp_unit.currentData(),
            )

        return TimestampFilter(
            enabled=enabled,
            mode=mode,
            start_timestamp=start,
            end_timestamp=end,
            cutoff_timestamp=cutoff,
            matching_files_only=self.matching_files_only.isChecked(),
        )

    def run_scan(self):
        if not self._validate_lights_search_terms():
            return
        if not self._validate_output_categories():
            return
        try:
            timestamp_filter = self._create_timestamp_filter()
        except ValueError as error:
            QMessageBox.warning(self, "Invalid timestamp filter", str(error))
            return

        self.tree.clear()
        self._candidate_items.clear()
        self._last_candidates = []
        self.update_selected_total()
        self.delete_button.setEnabled(False)
        self._set_scan_busy(True)
        self.status.setText("Scanning project...")

        self.current_profile = self.selected_profile()
        self.current_timestamp_filter = timestamp_filter
        self.current_output_categories = self._selected_output_categories()
        self.worker = ScanWorker(
            self.path.text(),
            self.current_profile,
            parent=self,
            require_lights=self.require_lights.isChecked(),
            light_search_terms=self.lights_search_terms.text(),
            timestamp_filter=timestamp_filter,
            output_categories=self.current_output_categories,
            include_source_categories=(
                not self.require_output_subfolders.isChecked()
            ),
        )
        self.worker.result_ready.connect(self.populate_candidates)
        self.worker.failed.connect(self.scan_failed)
        self.worker.finished.connect(self.scan_finished)
        self.worker.start()

    def populate_candidates(self, candidates):
        self._last_candidates = list(candidates)
        self._candidate_files_to_purge = {
            Path(candidate.path).resolve(): candidate.files_to_purge
            for candidate in candidates
        }
        self.tree.blockSignals(True)
        self.tree.clear()
        self._candidate_items = []
        if candidates:
            project = Path(self.path.text()).expanduser().resolve()
            root_item = QTreeWidgetItem(["", project.name, ""])
            root_item.setIcon(1, self._folder_icon)
            root_item.setData(0, Qt.ItemDataRole.UserRole, str(project))
            root_item.setToolTip(1, str(project))
            self.tree.addTopLevelItem(root_item)
            directory_items = {project: root_item}

            try:
                for candidate in candidates:
                    candidate_path = Path(candidate.path).resolve()
                    relative_path = candidate_path.relative_to(project)
                    parent_item = root_item
                    current_path = project
                    for part in relative_path.parts:
                        current_path = current_path / part
                        item = directory_items.get(current_path)
                        if item is None:
                            item = self._add_directory_item(
                                parent_item, current_path
                            )
                            directory_items[current_path] = item
                        parent_item = item

                    parent_item.setText(
                        2, f"{candidate.size_bytes / 1024 / 1024:.0f}"
                    )
                    parent_item.setData(
                        0, Qt.ItemDataRole.UserRole, str(candidate_path)
                    )
                    parent_item.setData(
                        0, Qt.ItemDataRole.UserRole + 1, True
                    )
                    parent_item.setFlags(
                        parent_item.flags() | Qt.ItemFlag.ItemIsUserCheckable
                    )
                    parent_item.setCheckState(0, Qt.CheckState.Checked)
                    parent_item.setData(2, Qt.ItemDataRole.UserRole, candidate.size_bytes)
                    self._candidate_items.append(parent_item)
                    parent_item.setToolTip(1, str(candidate_path))
                    self._add_directory_contents(parent_item, candidate_path)
            except (OSError, ValueError) as error:
                self.tree.clear()
                self._candidate_items.clear()
                self.delete_button.setEnabled(False)
                self.status.setText("Could not display scan results.")
                QMessageBox.critical(self, "Could not display candidates", str(error))
                self.tree.blockSignals(False)
                return

            root_item.setExpanded(True)

        self.tree.blockSignals(False)
        self.update_selected_total()
        self.tree.expandAll()

        if candidates:
            self.status.setText(
                f"Found {len(candidates)} candidates. Uncheck any folders to keep."
            )
            self.delete_button.setEnabled(True)
        else:
            self.status.setText("No matching WBPP output folders were found.")

    def _add_directory_item(self, parent, path):
        item = QTreeWidgetItem(["", path.name, ""])
        item.setIcon(1, self._folder_icon)
        item.setData(0, Qt.ItemDataRole.UserRole, str(path))
        item.setData(0, Qt.ItemDataRole.UserRole + 2, False)
        item.setToolTip(1, str(path))
        item.setTextAlignment(
            2, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        parent.addChild(item)
        return item

    def _add_directory_contents(self, parent, directory):
        children = sorted(
            directory.iterdir(),
            key=lambda path: (not path.is_dir(), path.name.casefold()),
        )
        for path in children:
            if path.is_symlink():
                continue
            if path.is_dir():
                item = self._add_directory_item(parent, path)
                self._add_directory_contents(item, path)
                continue
            if not self._show_files_action.isChecked() or not path.is_file():
                continue

            item = QTreeWidgetItem(
                [
                    "",
                    path.name,
                    f"{path.stat().st_size / 1024 / 1024:.0f}",
                ]
            )
            item.setData(0, Qt.ItemDataRole.UserRole, str(path))
            item.setData(0, Qt.ItemDataRole.UserRole + 2, True)
            item.setToolTip(1, str(path))
            if (
                self.current_timestamp_filter is not None
                and self.current_timestamp_filter.enabled
                and not self.current_timestamp_filter.matches(path.stat().st_mtime)
            ):
                item.setToolTip(
                    1,
                    f"{path}\nWill be kept: outside the active timestamp filter.",
                )
                item.setForeground(1, self.palette().color(QPalette.ColorRole.Mid))
            item.setTextAlignment(
                2, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
            extension = path.suffix.casefold()
            if extension not in self._file_icons:
                self._file_icons[extension] = self._icon_provider.icon(
                    QFileInfo(str(path))
                )
            item.setIcon(1, self._file_icons[extension])
            parent.addChild(item)

    def update_selected_total(self, *_):
        total_bytes = 0
        selected_bytes = 0
        for item in self._candidate_items:
            size_bytes = item.data(2, Qt.ItemDataRole.UserRole) or 0
            total_bytes += size_bytes
            if item.checkState(0) == Qt.CheckState.Checked:
                selected_bytes += size_bytes

        selected_mb = selected_bytes / 1_000_000
        total_mb = total_bytes / 1_000_000
        percentage = selected_bytes / total_bytes * 100 if total_bytes else 0
        self._selected_size_label.setText(
            f"Selected Space: {selected_mb:,.2f} MB"
        )
        self._total_size_label.setText(f"Total: {total_mb:,.2f} MB")
        self._selection_percent_label.setText(
            f"Selected Space/Total: {percentage:.1f}%"
        )

    def scan_failed(self, message):
        self._set_scan_busy(False)
        self.status.setText("Scan failed.")
        QMessageBox.critical(self, "Scan failed", message)

    def scan_finished(self):
        self._set_scan_busy(False)

    def _set_scan_busy(self, busy):
        if busy and not self._scan_cursor_active:
            QApplication.setOverrideCursor(QCursor(Qt.CursorShape.WaitCursor))
        elif not busy and self._scan_cursor_active:
            QApplication.restoreOverrideCursor()
        self._scan_cursor_active = busy
        self.scan_button.setEnabled(not busy)

    def _handle_files_toggle(self, checked):
        if self._restoring_settings:
            return
        self.save_settings()
        if self._last_candidates:
            self.populate_candidates(self._last_candidates)

    def _validate_lights_search_terms(self):
        if not self.require_lights.isChecked():
            return True
        if parse_light_search_terms(self.lights_search_terms.text()):
            return True

        message = (
            "Enter at least one Lights search string. Separate multiple strings "
            "with commas, spaces, or semicolons."
        )
        self.status.setText("Lights check requires at least one search string.")
        QMessageBox.warning(self, "Lights search string required", message)
        self.lights_search_terms.setFocus()
        return False

    def delete_selected(self):
        if not self._validate_lights_search_terms():
            return
        if not self._validate_output_categories():
            return
        if self.current_timestamp_filter is None:
            QMessageBox.information(
                self, "Dry Run required", "Run Dry Run before purging."
            )
            return
        if self._selected_output_categories() != self.current_output_categories:
            QMessageBox.information(
                self,
                "Dry Run required",
                "WBPP output category settings changed. Run Dry Run before purging.",
            )
            return

        candidates = []
        for item in self._candidate_items:
            if item.checkState(0) != Qt.CheckState.Checked:
                continue
            candidates.append(
                Candidate(
                    Path(item.data(0, Qt.ItemDataRole.UserRole)),
                    item.data(2, Qt.ItemDataRole.UserRole),
                    item.text(1),
                    self._candidate_files_to_purge.get(
                        Path(item.data(0, Qt.ItemDataRole.UserRole)).resolve()
                    ),
                )
            )

        if not candidates:
            QMessageBox.information(
                self, "Nothing selected", "Check at least one candidate folder."
            )
            return

        mode = (
            "permanently delete"
            if self.permanent_delete.isChecked()
            else "move to the Recycle Bin"
        )
        if (
            self.current_timestamp_filter.enabled
            and self.current_timestamp_filter.matching_files_only
        ):
            selection_description = (
                f"matching files within {len(candidates)} selected folder(s)"
            )
        elif self.current_timestamp_filter.enabled:
            selection_description = (
                f"{len(candidates)} selected folder(s), only if every file "
                "matches the timestamp condition"
            )
        else:
            selection_description = f"{len(candidates)} selected folder(s)"
        paths = "\n".join(str(candidate.path) for candidate in candidates)
        if self.current_output_categories is None:
            confirmation_note = (
                "Lights, Bias, Darks, and Flats folders may contain original "
                "source images and can be deleted in this mode. Continue only "
                "if this is intended."
            )
        else:
            confirmation_note = (
                "The tool will recheck that source images are still present."
            )
        confirmation = QMessageBox.warning(
            self,
            "Confirm purge",
            f"This will {mode} {selection_description}:\n\n{paths}\n\n"
            f"{confirmation_note} Continue?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if confirmation != QMessageBox.StandardButton.Yes:
            return

        try:
            removed = purge_candidates(
                self.path.text(),
                candidates,
                self.current_profile or self.selected_profile(),
                permanently=self.permanent_delete.isChecked(),
                require_lights=self.require_lights.isChecked(),
                light_search_terms=self.lights_search_terms.text(),
                timestamp_filter=self.current_timestamp_filter,
                output_categories=self.current_output_categories,
                include_source_categories=(
                    self.current_output_categories is None
                ),
            )
        except (OSError, ValueError) as error:
            QMessageBox.critical(self, "Purge failed", str(error))
            self.run_scan()
            return

        if (
            self.current_timestamp_filter.enabled
            and self.current_timestamp_filter.matching_files_only
        ):
            completion_message = (
                f"Removed matching files from {len(removed)} selected folder(s)."
            )
        else:
            completion_message = f"Removed {len(removed)} selected folder(s)."
        QMessageBox.information(self, "Purge complete", completion_message)
        self.run_scan()

    def ctx(self, position):
        item = self.tree.itemAt(position)
        if item is None or item.data(0, Qt.ItemDataRole.UserRole) is None:
            return

        path = item.data(0, Qt.ItemDataRole.UserRole)
        global_position = self.tree.mapToGlobal(position)
        if Path(path).is_dir():
            self._create_directory_context_menu(path).exec(global_position)
            return

        try:
            if show_native_context_menu(
                path,
                int(self.winId()),
                global_position.x(),
                global_position.y(),
            ):
                return
        except OSError as error:
            QMessageBox.critical(self, "File options unavailable", str(error))
            return

        menu = QMenu(self)
        open_action = menu.addAction("Open with default application")
        reveal_action = menu.addAction("Show in file manager")
        action = menu.exec(global_position)
        try:
            if action == open_action:
                open_path(path)
            elif action == reveal_action:
                reveal(path)
        except OSError as error:
            QMessageBox.critical(self, "Could not open path", str(error))

    def _create_directory_context_menu(self, directory):
        menu = QMenu(self)
        overview_action = menu.addAction('Provide "Overview"')
        overview_action.setEnabled(
            self.overview_worker is None or not self.overview_worker.isRunning()
        )
        overview_action.triggered.connect(
            lambda: self.show_directory_overview(directory)
        )
        return menu

    def show_directory_overview(self, directory):
        if self.overview_worker is not None and self.overview_worker.isRunning():
            return
        self.statusBar().showMessage("Creating directory overview from Lights folders...")
        self.overview_worker = DirectoryOverviewWorker(directory, parent=self)
        self.overview_worker.overview_ready.connect(
            lambda overview, path=directory: self._display_directory_overview(
                path, overview
            )
        )
        self.overview_worker.failed.connect(self._directory_overview_failed)
        self.overview_worker.finished.connect(self._directory_overview_finished)
        self.overview_worker.start()

    def _directory_overview_failed(self, message):
        QMessageBox.critical(self, "Could not create overview", message)

    def _directory_overview_finished(self):
        self.overview_worker = None
        self.statusBar().clearMessage()

    def _display_directory_overview(self, directory, overview):
        dialog = QDialog(self)
        dialog.setWindowTitle(f'Directory Overview - "{Path(directory).name}"')
        dialog.resize(780, 440)
        layout = QVBoxLayout(dialog)
        file_count = sum(group.file_count for group in overview.groups)
        layout.addWidget(QLabel(f"Files included: {file_count}"))

        if overview.unreadable_files:
            warning = QLabel(
                f"Could not read metadata for {len(overview.unreadable_files)} "
                "file(s). They are included as Unknown / Unspecified with "
                "0 seconds integration time."
            )
            warning.setWordWrap(True)
            warning.setStyleSheet("color: #b54708;")
            warning.setToolTip(
                "\n".join(str(path) for path in overview.unreadable_files)
            )
            layout.addWidget(warning)
        elif not overview.groups:
            layout.addWidget(QLabel("No FITS, FIT, or XISF files found."))

        table = QTableWidget(len(overview.groups), 5, dialog)
        table.setHorizontalHeaderLabels(
            [
                "Image Type",
                "Filter",
                "File Count",
                "Used Space (MB)",
                "Integration Time (hours / minutes)",
            ]
        )
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        table.setAlternatingRowColors(True)
        table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.ResizeToContents
        )
        table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.Stretch
        )
        for column in (2, 3, 4):
            table.horizontalHeader().setSectionResizeMode(
                column, QHeaderView.ResizeMode.ResizeToContents
            )
        for row, group in enumerate(overview.groups):
            values = (
                group.image_type,
                group.filter_name,
                str(group.file_count),
                f"{group.size_bytes / 1_000_000:,.2f}",
                format_integration_time(group.integration_seconds),
            )
            for column, value in enumerate(values):
                cell = QTableWidgetItem(value)
                if column >= 2:
                    cell.setTextAlignment(
                        Qt.AlignmentFlag.AlignRight
                        | Qt.AlignmentFlag.AlignVCenter
                    )
                table.setItem(row, column, cell)
        layout.addWidget(table, 1)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok, parent=dialog)
        buttons.accepted.connect(dialog.accept)
        layout.addWidget(buttons)
        dialog.exec()

    def handle_item_double_click(self, item, _column):
        path = item.data(0, Qt.ItemDataRole.UserRole)
        if path is None:
            return
        if item.data(0, Qt.ItemDataRole.UserRole + 2):
            try:
                open_path(path)
            except OSError as error:
                QMessageBox.critical(self, "Could not open file", str(error))
        elif item.childCount():
            item.setExpanded(not item.isExpanded())


def run():
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
