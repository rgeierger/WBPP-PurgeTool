import os
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices


def open_path(path):
    target = Path(path).resolve(strict=True)
    if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(target))):
        raise OSError(f"Could not open with the default application: {target}")


def reveal(path):
    target = Path(path).resolve(strict=True)
    if os.name == "nt":
        subprocess.Popen(["explorer.exe", f"/select,{target}"])
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-R", str(target)])
    else:
        folder = target if target.is_dir() else target.parent
        subprocess.Popen(["xdg-open", str(folder)])


def show_native_context_menu(path, hwnd, x, y):
    if os.name != "nt":
        return False

    from .windows_shell import show_context_menu

    show_context_menu(path, hwnd, x, y)
    return True
