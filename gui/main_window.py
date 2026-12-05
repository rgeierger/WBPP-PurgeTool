
from PySide6.QtWidgets import *
from PySide6.QtCore import Qt
from pathlib import Path
import os, subprocess

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('WBPP Purge Tool')
        cw=QWidget(); self.setCentralWidget(cw)
        l=QVBoxLayout(cw)
        self.path=QLineEdit()
        btn=QPushButton('Browse')
        btn.clicked.connect(self.browse)
        hb=QHBoxLayout(); hb.addWidget(self.path); hb.addWidget(btn)
        l.addLayout(hb)
        self.cons=QRadioButton('Conservative'); self.cons.setToolTip('Deletes registered, debayered, drizzle, weights and local normalization outputs only.')
        self.std=QRadioButton('Standard'); self.std.setToolTip('Additionally deletes calibrated data if masters and source data exist.')
        self.agg=QRadioButton('Aggressive'); self.agg.setToolTip('Keeps only source data, masters and logs. Review carefully.')
        self.std.setChecked(True)
        for w in (self.cons,self.std,self.agg): l.addWidget(w)
        run=QPushButton('Dry Run'); run.clicked.connect(self.dry_run); l.addWidget(run)
        self.tree=QTreeWidget(); self.tree.setHeaderLabels(['Name','Size MB'])
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.menu)
        l.addWidget(self.tree)
    def browse(self):
        d=QFileDialog.getExistingDirectory(self,'Select')
        if d: self.path.setText(d)
    def dry_run(self):
        self.tree.clear(); root=self.path.text()
        if not root:return
        targets={'registered','debayered','local_normalization','weights','drizzle'}
        for dp,dirs,files in os.walk(root):
            p=Path(dp)
            if p.name.lower() in targets:
                size=sum((Path(dp)/f).stat().st_size for f in files)/1024/1024
                item=QTreeWidgetItem([p.name,f'{size:.1f}'])
                item.setData(0,Qt.UserRole,str(p))
                self.tree.addTopLevelItem(item)
                for f in files:
                    fp=Path(dp)/f
                    c=QTreeWidgetItem([f'{f}',f'{fp.stat().st_size/1024/1024:.1f}'])
                    c.setData(0,Qt.UserRole,str(fp))
                    item.addChild(c)
    def menu(self,pos):
        item=self.tree.itemAt(pos)
        if not item:return
        path=item.data(0,Qt.UserRole)
        m=QMenu(self)
        a=m.addAction('Open in Explorer')
        if m.exec(self.tree.mapToGlobal(pos))==a:
            subprocess.Popen(['explorer','/select,',path])
