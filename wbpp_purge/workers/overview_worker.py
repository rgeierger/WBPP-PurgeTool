from PySide6.QtCore import QThread, Signal

from wbpp_purge.scanner.directory_overview import build_directory_overview


class DirectoryOverviewWorker(QThread):
    overview_ready = Signal(object)
    failed = Signal(str)

    def __init__(self, directory, parent=None):
        super().__init__(parent)
        self.directory = directory

    def run(self):
        try:
            self.overview_ready.emit(build_directory_overview(self.directory))
        except (OSError, ValueError) as error:
            self.failed.emit(str(error))
