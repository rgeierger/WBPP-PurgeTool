from pathlib import Path
class SizeCalculator:
    @staticmethod
    def directory_size(path):
        return sum(p.stat().st_size for p in Path(path).rglob('*') if p.is_file())
