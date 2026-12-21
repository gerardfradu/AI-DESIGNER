"""Show actual editing stages and soften the inside edge of a raster mask."""
from contextlib import contextmanager
from time import monotonic
import numpy as np
from qgis.PyQt.QtCore import QTimer,Qt
from qgis.PyQt.QtWidgets import QDialog,QLabel,QProgressBar,QVBoxLayout
from .image_arrays import pixels

@contextmanager
def stage(panel,title):
 window=QDialog(panel.dock)
 window.setWindowTitle('AI Designer')
 window.setWindowFlags(Qt.WindowType.Dialog|Qt.WindowType.CustomizeWindowHint|Qt.WindowType.WindowTitleHint)
 layout=QVBoxLayout(window)
 label=QLabel();layout.addWidget(label)
 bar=QProgressBar();bar.setRange(0,0);layout.addWidget(bar)
 window.setMinimumWidth(335)
 started=monotonic()
 def tick():
  elapsed=int(monotonic()-started)
  label.setText(f'{title}   ·   {elapsed//60:02}:{elapsed%60:02}')
 timer=QTimer(window);timer.timeout.connect(tick);timer.start(500)
 tick();window.show();window.repaint()
 try:yield
 finally:
  timer.stop();window.hide();window.deleteLater()

def edge_alpha(mask,radius):
 # Only fade inward. Keep at least one full-strength pixel on thin features.
 inside=pixels(mask)[:,:,3]==0
 alpha=inside.astype(np.uint8)*255
 if not radius:return alpha
 remaining=inside.copy()
 for step in range(radius):
  core=remaining.copy()
  core[1:] &= remaining[:-1]
  core[:-1] &= remaining[1:]
  core[1:,1:] &= remaining[:-1,:-1]
  core[:-1,:-1] &= remaining[1:,1:]
  core[1:,:-1] &= remaining[:-1,1:]
  core[:-1,1:] &= remaining[1:,:-1]
  core[:,1:] &= remaining[:,:-1]
  core[:,:-1] &= remaining[:,1:]
  if not core.any():break
  t=(step+1)/(radius+1)
  alpha[remaining & ~core]=round(255*t*t*(3-2*t))
  remaining=core
 return alpha
