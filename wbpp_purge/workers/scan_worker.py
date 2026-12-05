from PySide6.QtCore import QThread,Signal
class ScanWorker(QThread):
 result_ready=Signal(list)
