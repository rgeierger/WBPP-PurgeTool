from pathlib import Path
class SizeCalculator:
    @staticmethod
    def directory_size(path):
        total = 0
        for item in Path(path).rglob("*"):
            if item.is_symlink():
                continue
            if item.is_file():
                total += item.stat().st_size
        return total
