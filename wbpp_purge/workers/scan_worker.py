from PySide6.QtCore import QThread, Signal

from wbpp_purge.scanner.wbpp_scanner import Scanner


class ScanWorker(QThread):
    result_ready = Signal(list)
    failed = Signal(str)

    def __init__(self, root, profile, parent=None):
        super().__init__(parent)
        self.root = root
        self.profile = profile

    def run(self):
        try:
            self.result_ready.emit(Scanner().scan(self.root, self.profile))
        except (OSError, ValueError) as error:
            self.failed.emit(str(error))
