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
    ):
        super().__init__(parent)
        self.root = root
        self.profile = profile
        self.require_lights = require_lights
        self.light_search_terms = light_search_terms

    def run(self):
        try:
            self.result_ready.emit(
                Scanner().scan(
                    self.root,
                    self.profile,
                    require_lights=self.require_lights,
                    light_search_terms=self.light_search_terms,
                )
            )
        except (OSError, ValueError) as error:
            self.failed.emit(str(error))
