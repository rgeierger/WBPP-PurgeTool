import sys
from PySide6.QtWidgets import *
from wbpp_purge.scanner.wbpp_scanner import Scanner
from wbpp_purge.utils.explorer import reveal
class MainWindow(QMainWindow):
    def __init__(self):
      super().__init__(); self.setWindowTitle('WBPP Purge Tool v0.1'); self.resize(1000,700)
      w=QWidget(); self.setCentralWidget(w); l=QVBoxLayout(w)
      self.path=QLineEdit(); b=QPushButton('Browse'); b.clicked.connect(self.browse)
      h=QHBoxLayout(); h.addWidget(self.path); h.addWidget(b); l.addLayout(h)
      self.cons=QRadioButton('Conservative'); self.cons.setToolTip('Deletes only obviously reproducible WBPP products.')
      self.std=QRadioButton('Standard'); self.std.setChecked(True); self.std.setToolTip('Includes calibrated frames if source data exists.')
      self.agg=QRadioButton('Aggressive'); self.agg.setToolTip('Keep only source data, masters and logs.')
      [l.addWidget(x) for x in (self.cons,self.std,self.agg)]
      r=QPushButton('Dry Run'); r.clicked.connect(self.run_scan); l.addWidget(r)
      self.tree=QTreeWidget(); self.tree.setHeaderLabels(['Name','Size MB']); l.addWidget(self.tree)
      self.tree.setContextMenuPolicy(3); self.tree.customContextMenuRequested.connect(self.ctx)
    def browse(self):
      d=QFileDialog.getExistingDirectory(self,'Project');
      self.path.setText(d) if d else None
    def run_scan(self):
      self.tree.clear();
      profile='standard'
      if self.cons.isChecked(): profile='conservative'
      if self.agg.isChecked(): profile='aggressive'
      for c in Scanner().scan(self.path.text(),profile):
        item=QTreeWidgetItem([c.path.name,f'{c.size_bytes/1024/1024:.1f}'])
        item.setData(0,32,str(c.path)); self.tree.addTopLevelItem(item)
    def ctx(self,pos):
      i=self.tree.itemAt(pos)
      if not i:return
      m=QMenu(); a=m.addAction('Open in Explorer')
      if m.exec(self.tree.mapToGlobal(pos))==a: reveal(i.data(0,32))

def run():
 app=QApplication(sys.argv); w=MainWindow(); w.show(); sys.exit(app.exec())
