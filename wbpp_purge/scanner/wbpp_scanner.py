from pathlib import Path
from .classifier import TARGETS,STANDARD
from .size_calculator import SizeCalculator
from wbpp_purge.models.candidate import Candidate
class Scanner:
    def scan(self,root,profile='standard'):
        targets=STANDARD if profile=='standard' else TARGETS
        out=[]
        for p in Path(root).rglob('*'):
            if p.is_dir() and p.name.lower() in targets:
                out.append(Candidate(p,SizeCalculator.directory_size(p),p.name))
        return out
