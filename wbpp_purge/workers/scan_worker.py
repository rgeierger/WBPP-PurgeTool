from PySide6.QtCore import QThread, Signal

from wbpp_purge.scanner.wbpp_scanner import Scanner


class ScanWorker(QThread):
    result_ready = Signal(list)
    failed = Signal(str)

    def __init__(
        self,
        root,
        profile,
        parent=None,
        require_lights=True,
        light_search_terms="Lights",
        timestamp_filter=None,
        output_categories=None,
        include_source_categories=False,
    ):
        super().__init__(parent)
        self.root = root
        self.profile = profile
        self.require_lights = require_lights
        self.light_search_terms = light_search_terms
        self.timestamp_filter = timestamp_filter
        self.output_categories = output_categories
        self.include_source_categories = include_source_categories

    def run(self):
        try:
            self.result_ready.emit(
                Scanner().scan(
                    self.root,
                    self.profile,
                    require_lights=self.require_lights,
                    light_search_terms=self.light_search_terms,
                    timestamp_filter=self.timestamp_filter,
                    output_categories=self.output_categories,
                    include_source_categories=self.include_source_categories,
                )
            )
        except (OSError, ValueError) as error:
            self.failed.emit(str(error))
