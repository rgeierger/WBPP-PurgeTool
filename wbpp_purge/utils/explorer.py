import subprocess
from pathlib import Path

def reveal(path):
    subprocess.Popen(["explorer","/select,",str(Path(path))])
