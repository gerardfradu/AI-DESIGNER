from .qt_compat import string_field_type
from . import strata
from . import cloud,urban,area_limits,design_history
from .chat_view import ChatFeed,CrispPicture,brand_icon
from qgis.PyQt import sip
import json
import os
import re
import uuid
from qgis.core import (QgsProject,QgsVectorLayer,QgsCoordinateTransform,QgsCoordinateReferenceSystem,
 QgsFeature,QgsVectorFileWriter,QgsUnitTypes,QgsMarkerSymbol,QgsFillSymbol,QgsRectangle)
from qgis.gui import QgsMapTool,QgsMapToolEmitPoint,QgsRubberBand
from qgis.PyQt.QtCore import Qt,QEvent,QSize,QMimeData,QPoint
from qgis.PyQt.QtGui import QIcon,QColor,QDrag,QPixmap,QPainter
# QAction lives in QtGui in Qt6, and QtWidgets in Qt5.
try:
    from qgis.PyQt.QtGui import QAction
except ImportError:
    from qgis.PyQt.QtWidgets import QAction
from qgis.PyQt.QtWidgets import (QDockWidget,QWidget,QVBoxLayout,QHBoxLayout,QLabel,
 QPushButton,QListWidget,QListWidgetItem,QListView,QDoubleSpinBox,QSpinBox,QTabWidget,
 QPlainTextEdit,QFileDialog,QScrollArea,QGridLayout,QComboBox,QAbstractItemView)
from .design import *
ITEMS[strata.CUT]=('Detached object','#ffffff','area',1)
from .online import Online
from . import finishes,guided,eco
from .photos import scene_key,photo_key, frame_for_site, subframe, texture_file, photo_symbol, source_file
from .revision import Revision
from .payload_validation import MAX_REVIEW_SELECTIONS
from qgis.PyQt.QtWidgets import QLineEdit,QInputDialog

MIME='application/x-linkgeo-item'
SPORTS_SURFACES=frozenset(('sports_turf','football_pitch','basketball_court','tennis_court'))

class AreaMapTool(QgsMapTool):
    def __init__(self,canvas,mode,finished):
        super().__init__(canvas)
        self.canvas=canvas
        self.mode=mode
        self.finished=finished
        self.points=[]
        self.start=None
        self.last_pixel=None
        self.current_point=None
        self.rubber=QgsRubberBand(canvas,W.GeometryType.PolygonGeometry)
        self.rubber.setFillColor(QColor(35,120,255,55))
        self.rubber.setStrokeColor(QColor('#2484ff'))
        self.rubber.setSecondaryStrokeColor(QColor('#ffffff'))
        self.rubber.setWidth(2)
        self.rubber.setZValue(10001)
        self.rubber.show()

    def canvasPressEvent(self,event):
        if event.button()==Qt.MouseButton.RightButton:
            if self.mode=='polygon':
                self.finish()
            return
        if event.button()!=Qt.MouseButton.LeftButton:
            return
        point=P(event.mapPoint())
        self.start=point
        self.current_point=point
        if self.mode!='polygon':
            self.points=[point]
        self.last_pixel=event.pixelPoint()
        if self.mode=='polygon':
            self.update_preview()

    def canvasMoveEvent(self,event):
        if self.start is None:
            return
        point=P(event.mapPoint())
        self.current_point=point
        if self.mode=='freehand':
            pixel=event.pixelPoint()
            if self.last_pixel is None or (pixel-self.last_pixel).manhattanLength()>=3:
                self.points.append(point)
                self.last_pixel=pixel
        elif self.mode=='polygon':
            preview=self.points+[point]
            self.update_preview(preview)
            return
        self.update_preview()

    def canvasReleaseEvent(self,event):
        if event.button()!=Qt.MouseButton.LeftButton or self.start is None:
            return
        point=P(event.mapPoint())
        if self.mode=='polygon':
            self.points.append(point)
            self.start=None
            self.update_preview()
            return
        if self.mode=='freehand':
            self.points.append(point)
            geometry=area(self.points) if len(self.points)>=3 else G()
        else:
            geometry=self.geometry(point)
        self.start=None
        if not geometry.isEmpty() and geometry.area()>0:
            self.finished(geometry)

    def geometry(self,end=None,points=None):
        points=self.points if points is None else points
        if self.mode=='polygon' or self.mode=='freehand':
            return area(points) if len(points)>=3 else G()
        if self.start is None:
            return G()
        if end is None:
            end=self.start
        width=abs(end.x()-self.start.x())
        height=abs(end.y()-self.start.y())
        center=P((self.start.x()+end.x())/2,(self.start.y()+end.y())/2)
        if width<=0 or height<=0:
            return G()
        if self.mode=='ellipse':
            return ellipse(center,width,height)
        xmin,xmax=sorted((self.start.x(),end.x()))
        ymin,ymax=sorted((self.start.y(),end.y()))
        return area([P(xmin,ymin),P(xmax,ymin),P(xmax,ymax),P(xmin,ymax)])

    def update_preview(self,points=None):
        geometry=self.geometry(points=points) if points is not None else self.geometry(
            self.current_point if self.mode in ('rectangle','ellipse') else None)
        if not geometry.isEmpty():
            self.rubber.setToGeometry(geometry,self.canvas.mapSettings().destinationCrs())

    def finish(self):
        geometry=self.geometry()
        if geometry.isEmpty() or geometry.area()<=0:
            raise ValueError('Draw an area with at least three points.')
        self.finished(geometry)


class Cards(QListWidget):
    origin = None

    def mousePressEvent(self,event):
        super().mousePressEvent(event)
        self.origin = event.pos() if event.button()==Qt.MouseButton.LeftButton and self.itemAt(event.pos()) else None

    def mouseMoveEvent(self,event):
        from qgis.PyQt.QtWidgets import QApplication
        if self.origin is not None and event.buttons() & Qt.MouseButton.LeftButton:
            if (event.pos()-self.origin).manhattanLength() >= QApplication.startDragDistance():
                self.origin = None
                self.startDrag(Qt.DropAction.CopyAction)
                self.setState(QAbstractItemView.State.NoState)
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self,event):
        self.origin = None
        super().mouseReleaseEvent(event)


    def startDrag(self,actions):
        item=self.currentItem()
        if not item: return
        data=QMimeData()
        data.setData(MIME,item.data(Qt.ItemDataRole.UserRole).encode())
        drag=QDrag(self)
        drag.setMimeData(data)
        drag.setPixmap(item.icon().pixmap(56,42))
        drag.exec(Qt.DropAction.CopyAction)

def icon(k):
    pix=QPixmap(72,48)
    pix.fill(Qt.GlobalColor.transparent)
    paint=QPainter(pix)
    paint.setRenderHint(QPainter.RenderHint.Antialiasing)
    paint.setPen(Qt.PenStyle.NoPen)
    paint.setBrush(QColor(ITEMS[k][1] if k in ITEMS else '#b6d790'))
    if k in TREE_TYPES:
        for x,y in [(15,16),(35,15),(25,4)]:
            paint.drawEllipse(x,y,25,25)
    elif k in ('estanque','circulo','isla','mirador'):
        paint.drawEllipse(9 if k!='circulo' else 19,7,54 if k!='circulo' else 34,34)
    elif k in ITEMS and ITEMS[k][2]=='line':
        paint.translate(36,24)
        paint.rotate(-24)
        paint.drawRoundedRect(-31,-7,62,14,7,7)
    elif k in ITEMS and ITEMS[k][2]=='point':
        paint.drawEllipse(19,7,34,34)
    elif k=='@7':
        paint.setBrush(QColor('#8eaf72'))
        paint.drawRoundedRect(5,5,62,38,7,7)
        paint.setBrush(QColor('#e7a56c'))
        paint.drawEllipse(17,9,38,29)
        paint.setBrush(QColor('#32824f'))
        for x,y in ((10,11),(54,8),(52,32)):
            paint.drawEllipse(x,y,10,10)
        paint.setBrush(QColor('#f4e3ba'))
        paint.drawEllipse(30,18,12,10)
    elif k=='@8':
        paint.setBrush(QColor('#b9c9ad'))
        paint.drawRoundedRect(4,5,64,38,7,7)
        paint.setBrush(QColor('#737b80'))
        paint.drawRoundedRect(22,4,28,40,4,4)
        paint.setBrush(QColor('#f4e9bb'))
        for y in (10,20,30):
            paint.drawRect(34,y,4,6)
        paint.setBrush(QColor('#d86b5b'))
        paint.drawRect(14,7,5,34)
        paint.drawRect(53,7,5,34)
    elif k=='@9':
        paint.setBrush(QColor('#9bb98a'))
        paint.drawRoundedRect(4,5,64,38,7,7)
        paint.setBrush(QColor('#d8e0df'))
        paint.drawRoundedRect(19,8,35,27,4,4)
        paint.setBrush(QColor('#507a92'))
        paint.drawRect(32,9,8,24)
        paint.drawRect(24,17,24,8)
        paint.setBrush(QColor('#7d8586'))
        paint.drawRoundedRect(8,18,8,20,2,2)
    elif k.startswith('@') and int(k[1:])>=10:
        layout=int(k[1:])
        paint.setBrush(QColor('#b6d790'))
        paint.drawRoundedRect(4,5,64,38,7,7)
        if layout==10:
            paint.setBrush(QColor('#dcebea'))
            paint.drawRoundedRect(24,8,28,21,5,5)
            paint.setBrush(QColor('#709b55'))
            for x in (11,20,55):
                paint.drawEllipse(x,29,8,8)
        elif layout==11:
            paint.setBrush(QColor('#bd715c'))
            paint.drawEllipse(10,8,52,32)
            paint.setBrush(QColor('#78a764'))
            paint.drawEllipse(18,12,36,24)
            paint.setBrush(QColor('#6f9cba'))
            paint.drawRoundedRect(28,16,19,12,2,2)
        elif layout==12:
            paint.setBrush(QColor('#8c6847'))
            for x,y in ((12,11),(31,11),(50,11),(12,27),(31,27),(50,27)):
                paint.drawRoundedRect(x,y,10,7,1,1)
        elif layout==13:
            paint.setBrush(QColor('#d6c9b2'))
            paint.drawRoundedRect(11,10,48,29,3,3)
            paint.setBrush(QColor('#60aabe'))
            paint.drawEllipse(29,17,13,13)
        elif layout==14:
            paint.setBrush(QColor('#b78e71'))
            paint.drawRect(14,17,25,20)
            paint.drawPolygon([QPoint(11,18),QPoint(27,7),QPoint(43,18)])
            paint.setBrush(QColor('#e8a56e'))
            paint.drawEllipse(47,22,14,13)
        elif layout==15:
            paint.setBrush(QColor('#5bafd0'))
            for y in (10,19,28):
                paint.drawRoundedRect(10,y,51,5,2,2)
            paint.setBrush(QColor('#9c7048'))
            paint.drawRect(8,36,55,3)
        elif layout==16:
            paint.setBrush(QColor('#6ca9b9'))
            paint.drawEllipse(13,11,12,12)
            paint.drawEllipse(43,20,12,12)
            paint.setBrush(QColor('#63884c'))
            paint.drawRect(28,25,5,13)
            paint.drawEllipse(23,16,14,13)
        elif layout==17:
            paint.setBrush(QColor('#888b8d'))
            paint.drawRoundedRect(11,11,50,27,6,6)
            paint.setBrush(QColor('#d4d5d2'))
            paint.drawEllipse(25,16,22,15)
            paint.setBrush(QColor('#747b80'))
            paint.drawEllipse(31,20,10,8)
        elif layout==18:
            paint.setBrush(QColor('#8baf69'))
            paint.drawRoundedRect(10,8,52,33,5,5)
            paint.setBrush(QColor('#a77c51'))
            paint.drawEllipse(29,16,15,15)
            paint.setBrush(QColor('#f2e7d2'))
            paint.drawEllipse(32,19,3,3)
            paint.drawEllipse(39,19,3,3)
        elif layout==19:
            paint.setBrush(QColor('#397a4e'))
            for x,y in ((12,12),(30,7),(47,14),(20,26),(48,29)):
                paint.drawEllipse(x,y,14,14)
            paint.setBrush(QColor('#e5d3ae'))
            paint.drawRoundedRect(32,18,5,19,2,2)
        elif layout==20:
            paint.setBrush(QColor('#62b5d1'))
            paint.drawRect(8,29,56,10)
            paint.setBrush(QColor('#e5cf9f'))
            paint.drawRect(8,25,56,5)
            paint.setBrush(QColor('#e6a957'))
            paint.drawPie(24,8,26,22,0,180*16)
        elif layout==21:
            paint.setBrush(QColor('#98745a'))
            paint.drawRect(21,27,30,10)
            paint.setBrush(QColor('#e8c981'))
            paint.drawPolygon([QPoint(9,30),QPoint(16,16),QPoint(23,30)])
            paint.drawPolygon([QPoint(49,30),QPoint(56,16),QPoint(63,30)])
            paint.setBrush(QColor('#6c99b1'))
            paint.drawRect(29,13,15,14)
        elif layout==22:
            paint.setBrush(QColor('#a99a7c'))
            paint.drawRoundedRect(23,8,27,12,2,2)
            paint.drawRect(12,26,19,10)
            paint.drawRect(42,25,18,11)
            paint.setBrush(QColor('#6c9e69'))
            paint.drawEllipse(32,27,9,9)
        elif layout==23:
            paint.setBrush(QColor('#ad9276'))
            paint.drawRoundedRect(20,10,32,18,3,3)
            paint.drawRect(10,30,16,8)
            paint.drawRect(48,30,15,8)
            paint.setBrush(QColor('#6a9c66'))
            paint.drawEllipse(32,30,9,9)
        elif layout==24:
            paint.setBrush(QColor('#747d82'))
            paint.drawRect(8,28,56,8)
            paint.setBrush(QColor('#c3926e'))
            for x in (11,29,47):
                paint.drawRect(x,12,13,16)
        elif layout==25:
            paint.setBrush(QColor('#c39b7d'))
            for x,y in ((10,11),(31,8),(48,13)):
                paint.drawRoundedRect(x,y,13,18,2,2)
            paint.setBrush(QColor('#719c65'))
            paint.drawEllipse(26,30,19,9)
        elif layout==26:
            paint.setBrush(QColor('#e5a56d'))
            paint.drawEllipse(14,15,27,19)
            paint.setBrush(QColor('#876342'))
            paint.drawRoundedRect(44,23,17,13,2,2)
            paint.setBrush(QColor('#3f8c58'))
            paint.drawEllipse(8,8,12,12)
        elif layout==27:
            paint.setBrush(QColor('#d6c9b2'))
            paint.drawRoundedRect(13,11,46,26,3,3)
            paint.setBrush(QColor('#579c60'))
            paint.drawEllipse(9,8,13,13)
            paint.setBrush(QColor('#60aabe'))
            paint.drawEllipse(32,18,12,12)
        elif layout==28:
            paint.setBrush(QColor('#4792a7'))
            paint.drawEllipse(23,17,34,21)
            paint.setBrush(QColor('#39774b'))
            for x,y in ((9,12),(18,28),(53,8)):
                paint.drawEllipse(x,y,14,14)
            paint.setBrush(QColor('#9a704b'))
            paint.drawRect(28,34,25,4)
        elif layout==29:
            paint.setBrush(QColor('#d6c9b2'))
            paint.drawRoundedRect(12,9,48,30,3,3)
            paint.setBrush(QColor('#8c8a83'))
            paint.drawRect(32,14,8,18)
            paint.drawRect(27,18,18,5)
        elif layout==30:
            paint.setBrush(QColor('#a0835b'))
            paint.drawRoundedRect(10,11,52,28,5,5)
            paint.setBrush(QColor('#7c5d42'))
            paint.drawLine(18,16,53,33)
            paint.drawLine(53,16,18,33)
            paint.drawEllipse(28,20,14,14)
        else:
            paint.setBrush(QColor('#d6c9b2'))
            paint.drawRoundedRect(10,10,52,28,4,4)
            paint.setBrush(QColor('#a86d4e'))
            paint.drawRect(12,14,14,14)
            paint.setBrush(QColor('#e8a56e'))
            paint.drawEllipse(43,15,14,14)
            paint.setBrush(QColor('#3f8c58'))
            paint.drawEllipse(29,29,15,10)
    else:
        paint.drawRoundedRect(6,5,60,38,7,7)
        if k.startswith('@'):
            paint.setBrush(QColor('#faf4d8'))
            paint.drawRect(7,22,58,5)
            paint.setBrush(QColor('#20865b'))
            for x in (11,29,47): paint.drawEllipse(x,10,9,9)
            paint.setBrush(QColor('#50b0d0'))
            paint.drawEllipse(30,28,24,12)
    paint.end()
    return QIcon(pix)

from .stages import Stages,color
from .conversation import Conversation,Status
class Designer(QWidget,Online,Revision,guided.Guided,Stages,Conversation):
    def __init__(self,iface):
        super().__init__()
        self.iface=iface
        self.canvas=iface.mapCanvas()
        self.project=QgsProject.instance()
        self.dock=None
        self.reply=None
        self.pending_finish=None
        self.hidden_areas=set()
        self.current=self.preview=None
        self.history=[]
        self.ortho_profiles=[]
        self.ortho_before=None
        self.layout_request=None
        self.free_mode=True
        self.placement_override=False
        self.bound=None
        self.anchors=[]
        self.pending=None
        self.seed=1
        self.tool=None
        self.rubber=None
        self.outline=None
        self.unloaded = False
        self.action = None
        self.saved_area=None
        self.saved_areas=[]
        self.pending_arrange=None
        self.pending_layout=None
        self.area_source_id=None
        self.edit_design_id=None
        self.motion_design=None
        self.motion_layer_id=None
        self.read_connection=self.project.readProject.connect(self.restore_area)
        self.project_connection = self.project.cleared.connect(self.reset)

    def initGui(self):
        self.action=QAction(brand_icon(os.path.join(os.path.dirname(__file__),'plugin-icon.png')),'LinkGeo Designer',self.iface.mainWindow())
        self.action.triggered.connect(self.open)
        self.iface.addToolBarIcon(self.action)
        self.iface.addPluginToMenu('LinkGeo',self.action)

    def unload(self):
        if self.unloaded:
            return
        self.unloaded = True
        if not sip.isdeleted(self.canvas):
            self.clear_decorations()
            if hasattr(self,'label_conn'):
                self.canvas.disconnect(self.label_conn)
                self.canvas.disconnect(self.crs_conn)
        # A connection handle can already be invalid after project shutdown.
        if self.project_connection is not None and not sip.isdeleted(self.project):
            self.project.disconnect(self.project_connection)
            self.project.disconnect(self.read_connection)
        self.project_connection = None
        self.cancel_request()
        if self.action is not None and not sip.isdeleted(self.action):
            self.iface.removeToolBarIcon(self.action)
            self.iface.removePluginMenu('LinkGeo', self.action)
            self.action.deleteLater()
        if not sip.isdeleted(self.canvas):
            if hasattr(self,'outline_connection'):
                self.canvas.disconnect(self.outline_connection)
            for widget,accepted in getattr(self,'drop_targets',[]):
                if not sip.isdeleted(widget):
                    widget.removeEventFilter(self)
                    widget.setAcceptDrops(accepted)
            self.stop()
            self.clear_outline()
        if self.dock is not None and not sip.isdeleted(self.dock):
            self.sync_design_groups()
            self.discard()
            self.iface.removeDockWidget(self.dock)
            self.dock.deleteLater()
        self.dock = None
        self.deleteLater()

    def reset(self):
        self.clear_clarification()
        self.stop_steps()
        self.hidden_areas.clear()
        self.cancel_question()
        finishes.close_choice(self)
        self.cancel_request()
        self.free_mode=True
        self.placement_override=False
        self.current=self.preview=self.bound=self.pending=None
        self.history=[]
        self.edit_design_id=None
        self.motion_design=None
        self.motion_layer_id=None
        self.ortho_profiles=[]
        self.ortho_before=None
        self.anchors=[]
        self.saved_areas=[]
        self.pending_arrange=None
        self.pending_layout=None
        if self.dock:
            self.stop()
            self.clear_outline()
            self.saved_area=None
            self.area_source_id=None
            if hasattr(self,'area_manager'):
                self.refresh_area_manager()
            self.free_button.setChecked(True)
            self.area_status.setText('No area saved')
            self.info.setText('Select a polygon or try Demo.')

    def sync_design_groups(self):
        def exists(group):
            return group is not None and not sip.isdeleted(group) and (
                bool(self.layers(group)) or group.customProperty('linkgeo/empty_design',False))
        lost_preview=self.preview is not None and not exists(self.preview)
        if self.current is not None and not exists(self.current):
            self.current=None
        if lost_preview:
            self.preview=None
            if self.current is not None:
                self.current.setItemVisibilityChecked(True)
        self.history=[group for group in self.history if exists(group)]

    def attempt(self,func,*args):
        try:
            self.sync_design_groups()
            return func(*args)
        except Exception as error:
            if self.stages and not self.preview and not self.question: self.stop_steps()
            self.info.setText(str(error))

    def open(self):
        from .photos import update_scene_dimensions
        update_scene_dimensions(self.project)
        if self.dock:
            self.dock.show()
            self.dock.raise_()
            return
        self.dock=QDockWidget('LinkGeo Designer',self.iface.mainWindow())
        self.dock.setObjectName('LinkGeoDesigner')
        sc=QScrollArea()
        sc.setWidgetResizable(True)
        body=QWidget()
        body.setObjectName('designer')
        body.setStyleSheet('''QWidget#designer{background:#f8faf8} #designer QLabel{color:#193d31}
        #designer QPushButton{background:white;color:#174933;border:1px solid #c6d9cd;border-radius:6px;padding:7px}
        #designer QPushButton:hover{background:#def1e5} #designer QPushButton#main{background:#126143;color:white;font-weight:bold}
        #designer QListWidget,#designer QPlainTextEdit{background:white;color:#163a2b;border:1px solid #ceded5;border-radius:6px}
        #designer QListWidget::item:selected{background:#dbefe1;color:#15462d}''')
        sc.setWidget(body)
        self.dock.setWidget(sc)
        layout=QVBoxLayout(body)
        from qgis.PyQt.QtWidgets import QMenu,QButtonGroup,QSizePolicy
        def button(title,fn,primary=False):
            control=QPushButton(title)
            if primary: control.setObjectName('main')
            control.clicked.connect(lambda checked=False:self.attempt(fn))
            return control
        def row(*widgets):
            line=QHBoxLayout()
            for widget in widgets: line.addWidget(widget)
            layout.addLayout(line)
        title=QLabel('<b>LinkGeo Designer</b>')
        title.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Preferred)
        self.style=QComboBox()
        self.style.addItems(['Realistic','Artistic'])
        from qgis.PyQt.QtWidgets import QStackedWidget,QTextBrowser,QDialog
        root=layout
        self.pages=QStackedWidget()
        def page(index):
            if index==1:
                self.selection_window.show()
                self.selection_window.raise_()
            else:self.pages.setCurrentIndex(index)
        gear=button('⚙',lambda:page(3))
        gear.setToolTip('Settings')
        gear.setAccessibleName('Settings')
        from .save_map import save_map
        self.editor_bar=QWidget()
        bar_layout=QVBoxLayout(self.editor_bar)
        bar_layout.setContentsMargins(0,0,0,0)
        bar_layout.setSpacing(3)
        top=QHBoxLayout()
        bar_layout.addLayout(top)
        top.setContentsMargins(0,0,0,0)
        brand=CrispPicture(os.path.join(os.path.dirname(__file__),'plugin-icon.png'),48,48)
        top.addWidget(brand)
        top.addStretch()
        self.save_map_button=button('Save Map',lambda:save_map(self))
        self.selection_button=button('Selections',lambda:page(1))
        from .motion import open_latest
        self.motion_button=button('AI Designer Motion',lambda:open_latest(self))
        for control in (self.save_map_button,self.selection_button,self.motion_button):top.addWidget(control)
        top.addWidget(gear)
        usage_row=QHBoxLayout()
        self.header_balance=QLabel('Check license in Settings')
        self.header_balance.setWordWrap(True)
        self.header_balance.setStyleSheet('font-size:11px;font-weight:600;color:#276044;')
        usage_row.addWidget(self.header_balance,1)
        refresh_usage=button('↻',self.clear_chat)
        refresh_usage.setToolTip('Clear chat · keep map and saved areas')
        refresh_usage.setAccessibleName('Clear chat · keep map and saved areas')
        refresh_usage.setFixedWidth(30)
        usage_row.addWidget(refresh_usage)
        bar_layout.addLayout(usage_row)
        root.addWidget(self.editor_bar)
        self.editor_bar.hide()
        root.addWidget(self.pages,1)
        layouts=[]
        for name in ('Chat','Selections','Catalog','Settings'):
            part=QWidget()
            if name=='Selections':
                self.selection_window=QDialog(self.dock)
                self.selection_window.setWindowTitle('Selections')
                self.selection_window.setModal(False)
                self.selection_window.resize(420,420)
                selection_outer=QVBoxLayout(self.selection_window)
                selection_outer.addWidget(part)
                self.pages.addWidget(QWidget())
            elif name=='Chat':
                self.pages.addWidget(part)
            else:
                pane=QScrollArea()
                pane.setWidgetResizable(True)
                pane.setFrameShape(QScrollArea.Shape.NoFrame)
                pane.setWidget(part)
                self.pages.addWidget(pane)
            layout=QVBoxLayout(part)
            layout.setContentsMargins(2,4,2,4)
            layouts.append(layout)
            if name not in ('Chat','Selections'):row(button('‹  Chat',lambda:page(0)),QLabel('<b>'+name+'</b>'))
        chat,selection,catalog,settings_page=layouts
        layout=catalog
        def clear_active():
            self.pages.setCurrentIndex(0)
            strata.edit(self,self.bound)
        self.catalog_remove_button=button('Remove objects',clear_active)
        row(self.catalog_remove_button)
        self.layout_mode=QComboBox()
        self.layout_mode.addItem('Aerial scene · catalog photo')
        self.layout_mode.addItem('Individual objects · editable layout')
        self.layout_mode.setToolTip('Aerial scenes are simulated photographs clipped to the site. Draw over a detail to lift or cover it. Use individual objects for separate geometry and measured features.')
        self.layout_mode.currentIndexChanged.connect(lambda _:self.refresh_icons())
        layout.addWidget(self.layout_mode)
        self.photo_tools=QWidget()
        tools=QHBoxLayout(self.photo_tools)
        tools.setContentsMargins(0,0,0,0)
        lift=button('Lift detail',lambda:self.photo_edit(True))
        cover=button('Cover with lawn',lambda:self.photo_edit(False))
        lift.setToolTip('Draw a small area around part of the photograph first. Extract it as a new movable polygon and cover its original position with grass.')
        cover.setToolTip('Draw a small area on the photograph first. Add an editable lawn patch there.')
        tools.addWidget(lift)
        tools.addWidget(cover)
        layout=selection
        self.photo_tools.hide()
        layout.addWidget(QLabel('<b>Selection of area</b>'))
        self.draw_mode=QComboBox()
        self.draw_mode.addItem('Freehand','freehand')
        self.draw_mode.addItem('Rectangle','rectangle')
        self.draw_mode.addItem('Ellipse','ellipse')
        self.draw_mode.addItem('Polygon','polygon')
        self.draw_mode.setToolTip('Choose how to draw the area on the map.')
        save_selection=button('Save selection',self.save_selection_named)
        save_selection.setToolTip('Name a selected QGIS polygon or the current drawn area.')
        row(save_selection,button('Draw area',lambda:self.capture('mask')),self.draw_mode)
        row(button('Import area from layer…',self.import_area_layer),button('Clear area',self.forget_area))
        self.finish_button=button('Finish area',self.finish_capture,True)
        layout.addWidget(self.finish_button)
        self.finish_button.hide()
        self.area_status=QLabel('No area saved')
        self.area_status.setWordWrap(True)
        layout.addWidget(self.area_status)
        self.area_limit_label=QLabel(area_limits.label(None))
        self.area_limit_label.setWordWrap(True)
        self.area_limit_label.setStyleSheet('font-size:12px;color:#496256;')
        layout.addWidget(self.area_limit_label)
        layout.addWidget(button('Remove objects in active area',clear_active))
        layout.addWidget(QLabel('<b>Saved areas · Ctrl/Shift-click to choose several</b>'))
        self.area_manager=QListWidget()
        self.area_manager.itemChanged.connect(self.toggle_saved)
        self.label_conn=self.canvas.extentsChanged.connect(self.position_labels)
        self.crs_conn=self.canvas.destinationCrsChanged.connect(self.draw_areas)
        self.area_manager.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.area_manager.setMinimumHeight(155)
        self.area_manager.setToolTip('Save separate drawn or selected polygons, then activate one or several as design targets.')
        self.area_manager.itemDoubleClicked.connect(lambda item:self.attempt(self.use_selected_areas))
        layout.addWidget(self.area_manager)
        row(button('Save current as…',self.save_named_area),
            button('Use selected',self.use_selected_areas))
        row(button('Use all',self.use_all_areas),button('Remove',self.remove_named_areas))
        layout=catalog
        self.mode_group=QButtonGroup(self)
        self.free_button=button('Import freely',self.free_placement)
        self.fit_button=button('Import to selection',self.use_saved)
        for control in (self.free_button,self.fit_button):
            control.setCheckable(True)
            self.mode_group.addButton(control)
        self.free_button.setChecked(True)
        body.setStyleSheet(body.styleSheet()+"""
        #designer QPushButton:checked {background:#155a43;color:white;border:1px solid #155a43}
        #designer QLineEdit,#designer QComboBox{background:white;color:#193d31;padding:5px;border:1px solid #c6d9cd;border-radius:5px}
        #designer QListWidget::item{border-radius:8px} #designer QListWidget::item:hover{background:#edf6ee}""")
        row(self.free_button,self.fit_button)
        self.search=QLineEdit()
        self.search.setPlaceholderText('Search in English or Spanish…')
        self.search.setClearButtonEnabled(True)
        from qgis.core import QgsSettings
        self.favorites=set(QgsSettings().value('LinkGeoDesigner/favorites',[],type=list))
        self.recent=QgsSettings().value('LinkGeoDesigner/recent',[],type=list)
        self.catalog_count=QLabel()
        self.catalog_count.setWordWrap(True)
        layout.addWidget(self.search)
        self.category=QComboBox()
        self.category.addItems(['All categories','Favorites','Recent','New in 0.7','Solar','Parks','Agriculture','Camping','Water','Furniture sets','Matching surfaces','Urban expansion','Urban districts','Parking','Urban roads','Infrastructure','Layouts','Buildings','Trees & nature',
                                'Paths & roads','Furniture & equipment','Surfaces & facilities'])
        self.category.currentIndexChanged.connect(lambda index:self.filter_catalog(self.search.text()))
        layout.addWidget(self.category)
        layout.addWidget(self.catalog_count)
        cards=self.cards=Cards()
        cards.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        cards.customContextMenuRequested.connect(lambda pos:eco.toggle(self,pos))
        cards.setWordWrap(True)
        cards.setTextElideMode(Qt.TextElideMode.ElideRight)
        cards.setStyleSheet('QListWidget{padding:3px;} QListWidget::item{border-radius:8px;padding:4px;} QListWidget::item:hover{background:#e8f4ec;}')
        cards.setViewMode(QListView.ViewMode.IconMode)
        cards.setResizeMode(QListView.ResizeMode.Adjust)
        cards.setMovement(QListView.Movement.Static)
        cards.setGridSize(QSize(145,126))
        cards.setIconSize(QSize(130,79))
        cards.setMinimumHeight(174)
        cards.setDragEnabled(True)
        cards.setDragDropMode(QAbstractItemView.DragDropMode.DragOnly)
        cards.setDefaultDropAction(Qt.DropAction.CopyAction)
        for k in self.layout_keys()+list(ITEMS):
            if k==strata.CUT:continue
            name=ITEMS[k][0] if k in ITEMS else PRESETS[int(k[1:])]
            item=QListWidgetItem(name)
            item.setToolTip(name+' · Click to add to the area or drag to the map')
            item.setData(Qt.ItemDataRole.UserRole,k)
            item.setData(Qt.ItemDataRole.UserRole+1,name)
            cards.addItem(item)
        self.filter_catalog("")
        cards.itemClicked.connect(lambda item:self.attempt(self.import_catalog,item.data(Qt.ItemDataRole.UserRole)))
        self.search.textChanged.connect(self.filter_catalog)
        layout.addWidget(cards,1)
        options=QWidget()
        grid=QGridLayout(options)
        grid.setContentsMargins(0,0,0,0)
        self.size_unit=QComboBox()
        self.size_unit.addItems(['Width (m)','Area (m²)'])
        grid.addWidget(self.size_unit,0,0)
        self.catalog_size_box=options
        layout.insertWidget(layout.indexOf(self.search),options)
        def spin(title,n,default,low,high):
            field=QSpinBox() if n==3 else QDoubleSpinBox()
            field.setRange(low,high)
            field.setValue(default)
            if n in (4,6):
                col=0 if n==6 else 2
                if n==4:grid.addWidget(QLabel(title),1,0)
                grid.addWidget(field,1 if n==4 else 0,1)
            return field
        self.width_m=spin('Width m',0,0,0,10000)
        self.length_m=spin('Length m',1,0,0,10000)
        self.spacing=spin('Spacing m',2,8,.5,500)
        self.count=spin('Count',3,24,1,500)
        self.angle=spin('Rotation °',4,0,-360,360)
        self.angle.setDecimals(1)
        self.object_area=spin('Size m²',6,0,0,1e12)
        self.object_area.setSpecialValueText('Auto')
        self.object_area.setDecimals(3)
        self.object_area.setSingleStep(1)
        self.object_area.setToolTip('Individual objects: use Width for metres or Area for the image footprint. Set 0 for Auto.')
        self.size_unit.currentIndexChanged.connect(lambda _:self.object_area.setValue(0))
        self.angle.setSuffix('°')
        grid.setColumnStretch(1,1)
        reset=button('Auto',lambda:(self.object_area.setValue(0),self.angle.setValue(0)))
        grid.addWidget(reset,0,2,2,1)
        self.density=spin('Density %',5,55,10,85)
        layout=settings_page
        layout.addWidget(QLabel('Polar license · this session only'))
        self.keyfield=QLineEdit()
        self.keyfield.setEchoMode(QLineEdit.EchoMode.Password)
        self.keyfield.setPlaceholderText('Designer license key')
        layout.addWidget(self.keyfield)
        self.balance=QLabel('')
        self.balance.setWordWrap(True)
        self.keyfield.textChanged.connect(lambda _:cloud.display_usage(self))
        layout.addWidget(button('Check license and usage',lambda:cloud.check(self)))
        layout.addWidget(self.balance)
        from . import agents
        agents.add_plan_options(self,layout)
        # Detailed instructions retain usage and processing/privacy explanations.
        layout.addWidget(button('Full instructions',lambda:agents.show_instructions(self)))
        layout.addStretch()
        layout=chat
        self.welcome=QWidget()
        self.welcome.setObjectName("designerWelcome")
        self.welcome.setStyleSheet("QWidget#designerWelcome{background:white;}")
        intro_page=QScrollArea()
        intro_page.setFrameShape(QScrollArea.Shape.NoFrame)
        intro_page.setWidgetResizable(True)
        intro_page.setWidget(self.welcome)
        self.pages.addWidget(intro_page)
        self.pages.setCurrentWidget(intro_page)
        intro=QVBoxLayout(self.welcome)
        intro.setContentsMargins(8,0,8,4)
        intro.setSpacing(8)
        hero=QHBoxLayout()
        hero.addWidget(CrispPicture(os.path.join(os.path.dirname(__file__),'logo.png'),68,68))
        title=QLabel('<b>LinkGeo Designer</b>')
        title.setStyleSheet('font-size:19px;color:#154934')
        hero.addWidget(title,1)
        intro.addLayout(hero)
        guide=QWidget()
        guide.setObjectName('steps')
        guide.setStyleSheet('QWidget#steps{background:#eff6f1;border-radius:14px;}')
        steps=QVBoxLayout(guide)
        steps.setContentsMargins(12,8,12,8)
        steps.setSpacing(6)
        for n,(heading,hint) in enumerate([
            ('Select an area','Open Selections, draw a boundary or import a polygon.'),
            ('Save your selection','Click Save selection and name your area.'),
            ('Describe your design','AI Designer Pro is selected. Write your prompt and press Send.'),
            ('Review and generate','Click Review crop, mark changes and click Generate Design.'),
            ('Explore the result','Compare Before / After, Edit Design or open AI Designer Motion.')],1):
            line=QHBoxLayout()
            number=QLabel(str(n));number.setFixedSize(22,22);number.setAlignment(Qt.AlignmentFlag.AlignCenter)
            number.setStyleSheet('background:#146347;color:white;border-radius:11px;font-weight:bold')
            text=QLabel('<b>'+heading+'</b><br>'+hint);text.setWordWrap(True)
            text.setStyleSheet('color:#214637;font-size:13px;background:transparent')
            line.addWidget(number);line.addSpacing(4);line.addWidget(text,1)
            steps.addLayout(line)
        intro.addWidget(guide)
        def instructions():
            agents.show_instructions(self)
        bubble=QHBoxLayout();bubble.addSpacing(34)
        prompt=QLabel('Turn Area 1 into an urban park with winding paths and trees.')
        prompt.setWordWrap(True)
        prompt.setStyleSheet('color:#153f30;background:#e0f1e8;border-radius:15px;border-bottom-right-radius:3px;padding:8px;font-size:14px')
        bubble.addWidget(prompt,1)
        intro.addLayout(bubble)
        photos=QHBoxLayout();photos.setSpacing(8)
        for filename,caption in [('before.jpg','Before'),('after.jpg','After')]:
            column=QVBoxLayout();column.setSpacing(3)
            pic=CrispPicture(os.path.join(os.path.dirname(__file__),filename),144,116)
            pic.setAccessibleName(caption)
            pic.setMinimumSize(110,108);pic.setMaximumSize(500,156)
            pic.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Preferred)
            column.addWidget(pic)
            cap=QLabel(caption);cap.setAlignment(Qt.AlignmentFlag.AlignCenter)
            cap.setStyleSheet('color:#436758;font-size:12px;font-weight:bold')
            column.addWidget(cap);photos.addLayout(column,1)
        intro.addLayout(photos)
        help_button=button('?',instructions)
        help_button.setFixedWidth(28)
        help_button.setToolTip('Instructions')
        top.insertWidget(1,help_button)
        def start():
            agents.enter_chat(self)
        self.start_button=button('Start editing',start,True)
        intro.addWidget(self.start_button)
        intro.addWidget(button('Full instructions',instructions))
        intro.addStretch()
        self.empty_chat=QLabel('What would you like to design?')
        self.empty_chat.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.empty_chat,1)
        self.feed=ChatFeed()
        self.feed.setMinimumHeight(140)
        self.feed.hide()
        layout.addWidget(self.feed,3)
        self.input=QPlainTextEdit()
        self.input.installEventFilter(self)
        self.input.setTabChangesFocus(True)
        self.input.setPlaceholderText('Describe your design…')
        self.input.setFixedHeight(44)
        self.input.textChanged.connect(lambda:self.input.setFixedHeight(max(44,min(114,20+int(self.input.document().size().height())*20))))
        self.input.setStyleSheet("QPlainTextEdit{border-radius:14px;padding:7px;background:white;color:#1b332a}")
        self.prompt_hint=self.input.placeholderText()
        self.finish_widget=QWidget()
        choices=QVBoxLayout(self.finish_widget)
        choices.setContentsMargins(0,0,0,0)
        self.finish_title=QLabel()
        self.finish_title.setWordWrap(True)
        self.finish_title.hide()
        bar=QHBoxLayout()
        self.finish_box=QComboBox()
        self.finish_box.setMinimumContentsLength(9)
        self.finish_box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        bar.addWidget(self.finish_box,1)
        bar.addWidget(button('Continue',self.choice,True))
        bar.addWidget(button('Cancel',lambda:self.discard() if self.stages else self.cancel_question() if self.question else finishes.close_choice(self)))
        choices.addLayout(bar)
        self.finish_widget.hide()
        layout.addWidget(self.finish_widget)
        self.progress_label=QLabel()
        self.progress_label.setWordWrap(True)
        self.progress_label.hide()
        layout.addWidget(self.progress_label)
        self.apply_btn=button('Apply',self.apply)
        self.cancel_btn=button('Discard',self.discard)
        self.apply_btn.setObjectName('main')
        row(self.apply_btn,self.cancel_btn)
        send=button('↑',self.submit,True)
        send.setToolTip('Send · Enter')
        send.setFixedSize(38,38)
        composer=self.composer=QWidget()
        composer.setStyleSheet('QWidget#composer{background:white;border:1px solid #d5ded9;border-radius:15px}')
        composer.setObjectName('composer')
        compose_box=QVBoxLayout(composer)
        compose_box.setContentsMargins(8,4,8,5)
        compose_box.setSpacing(2)
        self.input.setStyleSheet('QPlainTextEdit{border:0;background:white;color:#202522;font-size:15px;padding:3px}')
        self.engine=QComboBox()
        self.engine.addItems(['AI Designer Pro','AI Designer Catalog'])
        self.image_action=QComboBox()
        self.image_action.addItems(['Auto','Generate','Enhance','Remove'])
        self.image_size=QComboBox()
        self.image_size.addItems(['2K','4K'])
        self.image_size.setToolTip('Each resolution uses one image credit. Portrait sites rotate the output dimensions.')
        modes=QHBoxLayout();modes.addWidget(self.engine,1);modes.addWidget(self.image_action);modes.addWidget(self.image_size)
        compose_box.addLayout(modes)
        compose_box.addWidget(self.input)
        compose_row=QHBoxLayout()
        compose_row.addWidget(self.style)
        self.tone_btn=button('Match ortho',lambda:strata.settings(self))
        compose_row.addWidget(self.tone_btn)
        self.catalog_tools=[button('Separate object',lambda:strata.edit(self,self.bound,True)),button('Remove objects',lambda:strata.edit(self,self.bound))]
        def mode_changed(i):
            for control in self.catalog_tools:control.setVisible(i==1)
            self.style.setVisible(i==1);self.tone_btn.setVisible(i==1);self.image_action.setVisible(i==0);self.image_size.setVisible(i==0)
            self.input.setPlaceholderText('Describe the image edit…' if i==0 else self.prompt_hint)
            if hasattr(self,'design_tools'):
                self.design_tools.setVisible(i==0)
            self.update_area_dots()
        self.engine.currentIndexChanged.connect(mode_changed)
        mode_changed(0)
        compose_row.addStretch()
        compose_row.addWidget(send)
        compose_box.addLayout(compose_row)
        self.area_dots=QLabel()
        self.area_dots.setTextFormat(Qt.TextFormat.RichText)
        self.area_dots.setWordWrap(True)
        self.area_dots.setStyleSheet('font-size:12px;color:#294939;padding:1px 3px;')
        compose_box.addWidget(self.area_dots)
        self.input.textChanged.connect(self.update_area_dots)
        self.design_tools=QWidget()
        design_row=QHBoxLayout(self.design_tools);design_row.setContentsMargins(0,0,0,0)
        self.design_edit_button=button('Edit Design',lambda:design_history.choose_edit(self))
        self.design_history_button=button('History',lambda:design_history.history(self))
        self.exit_design_button=button('New design',lambda:design_history.end(self))
        self.exit_design_button.setToolTip('Stop editing the current design; use normal area selection.')
        for control in (self.design_edit_button,self.design_history_button,self.exit_design_button):design_row.addWidget(control)
        self.design_tools.setVisible(self.engine.currentIndex()==0)
        compose_box.addWidget(self.design_tools)
        self.update_area_dots()
        layout.addWidget(composer)
        self.catalog_open_button=button('Import manually from catalog',lambda:(self.engine.setCurrentIndex(1),page(2)))
        layout.addWidget(self.catalog_open_button)
        row(*self.catalog_tools)
        self.info=Status(self)
        self.info.hide()
        self.refresh_actions()
        self.feed.setVisible(False)
        agents.setup(self,layout)
        sc.setMinimumWidth(350)
        body.setStyleSheet(body.styleSheet()+'#designer{background:white} #designer QPushButton{border-radius:10px;} #designer QPushButton#main{background:#126143;color:white;}')
        self.style.currentIndexChanged.connect(lambda index:self.attempt(self.restyle,index))
        self.outline_connection=self.canvas.destinationCrsChanged.connect(self.show_saved_outline)
        self.restore_area()
        self.drop_targets = [(widget,widget.acceptDrops()) for widget in (self.canvas,self.canvas.viewport())]
        for widget,_ in self.drop_targets:
            widget.setAcceptDrops(True)
            widget.installEventFilter(self)
        self.iface.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea,self.dock)
        self.dock.visibilityChanged.connect(lambda shown:None if shown else self.stop())
        self.attempt(self.restyle,self.style.currentIndex())
        self.dock.resize(420,720)

    def catalog_category(self,key):
        if key in URBAN:return URBAN[key]["group"]
        if photo_key(key): return 'Photo details' if key.startswith('detail_') else 'Aerial scenes'
        if str(key).startswith('@'):
            return 'Layouts'
        if key=='hospitals' or key in ROOFS or key in BUILDING_TYPES or key in REALISTIC_BUILDINGS:
            return 'Buildings'
        if key in TREE_TYPES or key in REALISTIC_NATURE or key in ('woodland','shrubbery','groundcover','meadow',
                                        'wetland','orchard','hedge','marsh','wildflower'):
            return 'Trees & nature'
        if ITEMS[key][2]=='line':
            return 'Paths & roads'
        if ITEMS[key][2]=='point':
            return 'Furniture & equipment'
        return 'Surfaces & facilities'

    def filter_catalog(self,text):
        import difflib
        tokens=re.findall(r'\w+',plain(text))
        visible=0
        category=self.category.currentText()
        for i in range(self.cards.count()):
            item=self.cards.item(i)
            key=item.data(Qt.ItemDataRole.UserRole)
            name=item.data(Qt.ItemDataRole.UserRole+1)
            item.setText(('★ ' if key in self.favorites else '')+name)
            terms=[plain(name),plain(str(key).replace('_',' ')),plain(self.catalog_category(key))]
            if str(key).startswith('@'):
                index=int(str(key)[1:])
                terms.extend(plain(alias) for alias,preset in PRESET_ALIASES.items() if preset==index)
            else:
                terms.extend(plain(alias) for alias,target in ITEM_ALIASES.items() if target==key)
            words=' '.join(terms)
            matches_text=all(t in words or (len(t)>4 and (t.rstrip('s') in words or difflib.get_close_matches(t,words.split(),1,.83))) for t in tokens)
            matches_category=(category=='Urban expansion' and key.startswith('urb_')) or (category=='New in 0.7' and key.startswith(('eco_','ground_eco_'))) or (category=='Favorites' and key in self.favorites) or (category=='Recent' and key in self.recent) or category=='All categories' or category==self.catalog_category(key) or (key=='@32' and category=='Buildings')
            item.setHidden(not (matches_text and matches_category))
            visible+=int(not item.isHidden())
        self.catalog_count.setText(f'{visible} items   ·   Right-click to toggle a favorite')

    def refresh_icons(self):
        from qgis.PyQt.QtGui import QImageReader
        if not hasattr(self,'icon_cache'):
            self.icon_cache={}
        for i in range(self.cards.count()):
            item=self.cards.item(i)
            key=item.data(Qt.ItemDataRole.UserRole)
            path=os.path.join(os.path.dirname(__file__),'materials',REALISTIC_THUMBNAILS.get(key,MATERIALS.get(key,''))+'.png')
            if key in URBAN:
                path=os.path.join(os.path.dirname(__file__),'materials',urban.name(key,self.style.currentIndex()==1))
                if path not in self.icon_cache:self.icon_cache[path]=QIcon(path)
                item.setIcon(self.icon_cache[path])
                continue
            if key in ('arbol','fila','grupo','rejilla'):
                path=os.path.join(os.path.dirname(__file__),'materials','tree.png')
            if self.style.currentIndex()==1 and key in TREE_TYPES:
                item.setIcon(QIcon(os.path.join(os.path.dirname(__file__),'materials','sketch.png')))
                continue
            if key=='hospitals': path=os.path.join(os.path.dirname(__file__),'materials','aerial34.jpg')
            if key in GRASS_FILES:
                path=os.path.join(os.path.dirname(__file__),'materials','preview_'+GRASS_FILES[key])
            elif key.startswith('ground_'):
                from .surfaces import ground_file
                path=ground_file(key)
            if key in FAMILY or key in ('asphalt','camino'):
                thumb={'asphalt':'layout_road','camino':'layout_path'}.get(key,key)
                path=os.path.join(os.path.dirname(__file__),'materials','preview_'+thumb+'.png')
            if key.startswith('@'):
                if self.aerial_mode():
                    path=os.path.join(os.path.dirname(__file__),'materials','aerial'+key[1:]+'.jpg')
                else:
                    path=os.path.join(os.path.dirname(__file__),'materials',f'layout{key[1:]}_{self.style.currentIndex()}.png')
            if (self.style.currentIndex()==0 or key.startswith('@')) and os.path.isfile(path):
                if path not in self.icon_cache:
                    reader=QImageReader(path)
                    reader.setScaledSize(reader.size().scaled(152,92,Qt.AspectRatioMode.KeepAspectRatio))
                    self.icon_cache[path]=QIcon(QPixmap.fromImage(reader.read()))
                item.setIcon(self.icon_cache[path])
            else:
                item.setIcon(icon(key))

    def remember_area(self):
        self.saved_area=(G(self.bound),self.crs)
        self.project.writeEntry('LinkGeoDesigner','/area',self.bound.asWkt(14))
        self.project.writeEntry('LinkGeoDesigner','/crs',self.crs.authid())
        self.project.setDirty(True)
        self.fit_button.setChecked(True)
        self.area_status.setText(f'Saved area · {self.bound.area():,.1f} m² · {self.crs.authid()}')

    def refresh_area_manager(self,selected=None):
        self.area_manager.blockSignals(True)
        self.area_manager.clear()
        for index,(name,geometry,crs) in enumerate(self.saved_areas):
            item=QListWidgetItem(f"{index+1} · {name}")
            item.setData(Qt.ItemDataRole.UserRole,index)
            item.setToolTip(f'{geometry.area():,.1f} m² · {crs.authid()}')
            item.setCheckState(Qt.CheckState.Unchecked if name in self.hidden_areas else Qt.CheckState.Checked)
            pix=QPixmap(13,13)
            pix.fill(color(index))
            item.setIcon(QIcon(pix))
            self.area_manager.addItem(item)
            if selected and index in selected:
                item.setSelected(True)

        self.area_manager.blockSignals(False)
        self.update_area_dots()
        self.draw_areas()

    def persist_named_areas(self):
        records=[{'name':name,'wkt':geometry.asWkt(14),'crs':crs.authid()}
                 for name,geometry,crs in self.saved_areas]
        self.project.writeEntry('LinkGeoDesigner','/areas',json.dumps(records,ensure_ascii=False))
        self.project.setDirty(True)

    def restore_area_manager(self):
        raw=self.project.readEntry('LinkGeoDesigner','/areas','')[0]
        try:
            records=json.loads(raw) if raw else []
        except (ValueError,TypeError) as exc:
            raise ValueError('Saved area manager data is invalid.') from exc
        if not isinstance(records,list):
            raise ValueError('Saved area manager data is invalid.')
        areas=[]
        for record in records:
            if (not isinstance(record,dict) or not isinstance(record.get('name'),str)
                    or not record['name'].strip() or not isinstance(record.get('wkt'),str)):
                raise ValueError('A saved area entry is incomplete.')
            geometry=G.fromWkt(record['wkt'])
            crs=QgsCoordinateReferenceSystem(record.get('crs',''))
            polygons=parts(geometry if geometry.isGeosValid() else geometry.makeValid())
            if not polygons or not crs.isValid():
                raise ValueError(f'Saved area "{record["name"]}" has invalid geometry or CRS.')
            areas.append((record['name'],G.unaryUnion(polygons),crs))
        self.saved_areas=areas
        self.refresh_area_manager()

    def save_named_area(self):
        if self.bound is None or self.bound.isEmpty():
            raise ValueError('Select or draw an area before saving it in the area manager.')
        area_limits.check_save(self,self.bound,self.crs)
        name=self.ask_area_name()
        if name is not None:self.store_named_area(name)

    def ask_area_name(self):
        index=1
        names={name.casefold() for name,_,_ in self.saved_areas}
        while f'area {index}' in names:
            index+=1
        default=f'Area {index}'
        name,ok=QInputDialog.getText(self.dock,'Save area','Area name',QLineEdit.EchoMode.Normal,default)
        if not ok:
            return
        name=name.strip()
        if not name:
            raise ValueError('Enter a name for this area.')
        if any(existing.casefold()==name.casefold() for existing,_,_ in self.saved_areas):
            raise ValueError('An area with that name already exists.')
        return name

    def store_named_area(self,name):
        area_limits.check_save(self,self.bound,self.crs)
        self.saved_areas.append((name,G(self.bound),self.crs))
        self.persist_named_areas()
        self.refresh_area_manager([len(self.saved_areas)-1])
        self.info.setText(f'Saved "{name}" in the area manager.')

    def use_selected_areas(self):
        indexes=sorted({int(item.data(Qt.ItemDataRole.UserRole)) for item in self.area_manager.selectedItems()})
        if not indexes:
            raise ValueError('Select one or more areas in the manager first.')
        chosen=[self.saved_areas[index] for index in indexes]
        target_crs=chosen[0][2]
        polygons=[]
        for _,geometry,source_crs in chosen:
            transformed=G(geometry)
            if source_crs!=target_crs:
                transformed.transform(self.transform(source_crs,target_crs))
            polygons.extend(parts(transformed if transformed.isGeosValid() else transformed.makeValid()))
        self.setmask(G.unaryUnion(polygons),target_crs,False,check_limit=True)
        self.multi_target=(self.bound,tuple(indexes))
        self.area_source_id=None
        self.remember_area()
        self.show_saved_outline()
        self.show_extent(self.bound.boundingBox())
        self.placement_override=True
        names=', '.join(name for name,_,_ in chosen)
        self.info.setText(f'Active target: {names}. Designs and AI requests will apply to all selected areas.')
        self.area_status.setText(f'Active areas · {len(chosen)} selected · {self.bound.area():,.1f} m²')

    def use_all_areas(self):
        if not self.saved_areas:
            raise ValueError('Save at least one named area first.')
        self.area_manager.selectAll()
        self.use_selected_areas()

    def remove_named_areas(self):
        indexes=sorted({int(item.data(Qt.ItemDataRole.UserRole)) for item in self.area_manager.selectedItems()},reverse=True)
        if not indexes:
            raise ValueError('Select one or more saved areas to remove.')
        for index in indexes:
            del self.saved_areas[index]
        self.persist_named_areas()
        self.refresh_area_manager()
        self.info.setText('Removed selected areas from the manager. The current active area is unchanged.')

    def restore_area(self):
        group=self.project.layerTreeRoot().findGroup('LinkGeo · Design')
        if group and self.layers(group) and all(l.customProperty('linkgeo/generated',False) for l in self.layers(group)):
            self.current=group
            self.crs=self.layers(group)[0].crs()
        if not self.dock or sip.isdeleted(self.dock): return
        self.restore_area_manager()
        text=self.project.readEntry('LinkGeoDesigner','/area','')[0]
        crs=QgsCoordinateReferenceSystem(self.project.readEntry('LinkGeoDesigner','/crs','')[0])
        if text and crs.isValid():
            self.saved_area=(G.fromWkt(text),crs)
            self.attempt(self.use_saved)
        else:
            self.area_status.setText(
                f'No active area · {len(self.saved_areas)} named areas available'
            )

    def use_saved(self):
        self.stop()
        if self.saved_area is None:
            self.free_button.setChecked(True)
            return self.selection()
        geom,crs=self.saved_area
        self.setmask(geom,crs,False,check_limit=getattr(self,'agent_plan',None) in area_limits.PLANS)
        self.fit_button.setChecked(True)
        self.show_saved_outline()
        self.show_extent(self.bound.boundingBox())
        self.area_status.setText(f'Saved area · {self.bound.area():,.1f} m² · {self.crs.authid()}')
        self.placement_override=True
        self.info.setText('Click a catalog item to add it to the saved area.')

    def forget_area(self):
        source=self.project.mapLayer(self.area_source_id) if self.area_source_id else None
        active=self.iface.activeLayer()
        for layer in (source,active):
            if isinstance(layer,QgsVectorLayer) and layer.geometryType()==W.GeometryType.PolygonGeometry:
                layer.removeSelection()
        self.area_source_id=None
        self.saved_area=None
        self.project.removeEntry('LinkGeoDesigner','/area')
        self.project.removeEntry('LinkGeoDesigner','/crs')
        self.project.setDirty(True)
        self.free_placement()
        self.placement_override=False
        self.area_status.setText(f'No active area · {len(self.saved_areas)} named areas available')
        self.info.setText('Select a new polygon, draw an area or import one from a layer.')

    def restyle(self,index):
        self.layout_mode.setVisible(index==0)
        self.photo_tools.hide()
        self.refresh_icons()
        for layer in self.layers(self.preview or self.current):
            if layer.customProperty('lg_floor',False):continue
            if layer.fields().indexOf('erase_wkt')>=0:
                for f in layer.getFeatures():
                    k=str(f['kind'])
                    if k not in URBAN:continue
                    src=urban.image_path(k,f.geometry(),float(f['width_m']),None,index==1)
                    mask=G.fromWkt(str(f['erase_wkt'])) if f['erase_wkt'] else None
                    ref,strength=strata.profile(self,f.geometry())
                    base,top=strata.render(src,k,f.geometry(),mask,ref,strength,strata.backing(f,f.geometry(),k,index))
                    layer.dataProvider().changeAttributeValues({f.id():{layer.fields().indexOf('photo'):top}})
                    for other in self.layers(self.preview or self.current):
                        if other.customProperty('lg_floor',False):
                            for of in other.getFeatures():
                                if of['kind']==k and of.geometry().equals(f.geometry()):
                                    other.dataProvider().changeAttributeValues({of.id():{other.fields().indexOf('photo'):base}})
                                    other.triggerRepaint()
                layer.triggerRepaint()
                continue
            feat=next(layer.getFeatures(),None)
            if feat is None: continue
            key=str(feat['kind'])
            if key in URBAN and key not in eco.SOILS:
                if layer.isEditable():raise ValueError('Save your edits before changing urban style.')
                idx=layer.fields().indexOf('photo')
                changes={f.id():{idx:urban.image_path(key,f.geometry(),float(f['width_m']),G.fromWkt(str(f['axis'])) if f['axis'] else None,index==1)} for f in layer.getFeatures()}
                if not layer.dataProvider().changeAttributeValues(changes):raise ValueError('Could not update urban artwork.')
                layer.setRenderer(layer.renderer().clone())
                layer.triggerRepaint()
                continue
            if photo_key(key): continue
            example=self.make_layer(key,[(key,feat.geometry(),float(feat['width_m']),G.fromWkt(str(feat['axis'])) if feat['axis'] else None)])
            layer.setRenderer(example.renderer().clone())
            layer.triggerRepaint()
        self.canvas.refresh()

    def examples(self):
        self.info.setText('Examples: “Turn this area into a playground” · “Haz una carretera de 8 m” · “Transforme la zone en aire de jeux” · “15 Bäume hinzufügen”')

    def eventFilter(self,obj,event):
        if obj is getattr(self,'input',None) and event.type()==QEvent.Type.KeyPress and event.key() in (Qt.Key.Key_Return,Qt.Key.Key_Enter) and not event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            self.submit()
            return True
        if event.type() in (QEvent.Type.DragEnter,QEvent.Type.DragMove,QEvent.Type.Drop) and self.dock and not sip.isdeleted(self.dock) and self.dock.isVisible():
            if event.mimeData().hasFormat(MIME):
                if getattr(self,'agent_plan',None) not in area_limits.PLANS:
                    event.ignore()
                    return True
                event.setDropAction(Qt.DropAction.CopyAction)
                event.accept()
                if event.type()==QEvent.Type.Drop:
                    key=bytes(event.mimeData().data(MIME)).decode()
                    pos=event.pos()
                    if obj is self.canvas:
                        pos=self.canvas.viewport().mapFrom(self.canvas,pos)
                    if key in ITEMS or key in self.layout_keys():
                        self.attempt(self.import_catalog,key,self.canvas.getCoordinateTransform().toMapCoordinates(pos))
                return True
        return False

    def transform(self,src,dest):
        return QgsCoordinateTransform(src,dest,self.project.transformContext())

    def metric(self,p,src):
        if not src.isValid(): raise ValueError('Set an input CRS.')
        if src.mapUnits()==QgsUnitTypes.DistanceUnit.DistanceMeters and src.authid() and src.authid()!='EPSG:3857': return src
        ll=self.transform(src,QgsCoordinateReferenceSystem('EPSG:4326')).transform(p)
        if not -80<ll.y()<84: raise ValueError('Use a local CRS in metres.')
        return QgsCoordinateReferenceSystem('EPSG:'+str((32600 if ll.y()>=0 else 32700)+min(60,max(1,int((ll.x()+180)/6)+1))))

    def mapcrs(self):
        return self.canvas.mapSettings().destinationCrs()

    def clear_outline(self):
        if self.outline is not None and not sip.isdeleted(self.outline):
            self.canvas.scene().removeItem(self.outline)
        self.outline=None

    def show_saved_outline(self):
        self.clear_outline()
        if self.saved_area is None:
            return
        geometry,crs=self.saved_area
        self.outline=QgsRubberBand(self.canvas,W.GeometryType.PolygonGeometry)
        self.outline.setFillColor(QColor(0,0,0,0))
        self.outline.setStrokeColor(QColor('#13b8ce'))
        self.outline.setSecondaryStrokeColor(QColor('#163746'))
        self.outline.setLineStyle(Qt.PenStyle.DashLine if self.free_mode else Qt.PenStyle.SolidLine)
        self.outline.setWidth(2)
        self.outline.setZValue(10000)
        self.outline.setToGeometry(geometry,crs)
        self.outline.show()

    def candidate_mask(self,geometry,source):
        if geometry.isEmpty():
            raise ValueError('Select a polygon with an area.')
        valid=geometry if geometry.isGeosValid() else geometry.makeValid()
        polygons=parts(valid)
        if not polygons or not source.isValid():
            raise ValueError('Select a polygon layer with a valid CRS.')
        boundary=G.unaryUnion(polygons)
        crs=self.crs if self.current else self.metric(boundary.boundingBox().center(),source)
        if boundary.transform(self.transform(source,crs))!=0:
            raise ValueError('The selected area could not be transformed to the design CRS.')
        if boundary.isEmpty() or not boundary.isGeosValid() or boundary.area()<=0:
            raise ValueError('The selected area could not be transformed to the design CRS.')
        return boundary,crs

    def setmask(self,geometry,source,save=True,check_limit=False):
        boundary,crs=self.candidate_mask(geometry,source)
        if save or check_limit:area_limits.check_save(self,boundary,crs)
        self.crs=crs
        self.multi_target=None
        self.bound=boundary
        self.free_mode=False
        self.anchors=[]
        if save:
            self.area_source_id=None
            self.remember_area()
            self.show_saved_outline()
            self.show_extent(boundary.boundingBox())
            self.placement_override=True
            self.info.setText('Area saved. Click a catalog item to add it directly to QGIS.')

    def selection_layer(self):
        active=self.iface.activeLayer()
        def selected_polygons(layer):
            return isinstance(layer,QgsVectorLayer) and layer.geometryType()==W.GeometryType.PolygonGeometry and layer.selectedFeatureCount()>0
        if selected_polygons(active):
            return active
        candidates=[layer for layer in self.project.mapLayers().values()
                    if selected_polygons(layer) and not layer.customProperty('linkgeo/generated',False)]
        if len(candidates)>1:
            raise ValueError('Several layers have selected areas. Activate the one to use.')
        return candidates[0] if candidates else None

    def save_selection_named(self):
        layer=self.selection_layer()
        if layer is None:return self.save_named_area()
        self.save_selected_polygons(layer,ask_name=True)

    def selection(self):
        self.stop()
        layer=self.selection_layer()
        if layer is None:
            raise ValueError('Select a polygon with the QGIS selection tool, then click Save selection. Or use Draw area.')
        self.save_selected_polygons(layer)

    def import_area_layer(self):
        layers=sorted(
            (layer for layer in self.project.mapLayers().values()
             if isinstance(layer,QgsVectorLayer) and layer.isValid() and layer.geometryType()==W.GeometryType.PolygonGeometry),
            key=lambda layer:layer.name().casefold(),
        )
        if not layers:
            raise ValueError('Add a polygon layer to the QGIS project first.')
        active=self.iface.activeLayer()
        labels=[f'{index+1}. {layer.name()}' for index,layer in enumerate(layers)]
        name,ok=QInputDialog.getItem(self.dock,'Import area from layer','Polygon layer',labels,
                                     layers.index(active) if active in layers else 0,False)
        if not ok:
            return
        layer=layers[labels.index(name)]
        scope='All polygons'
        if layer.selectedFeatureCount():
            scope,ok=QInputDialog.getItem(self.dock,'Import area from layer','Features',
                                          ['Selected polygons','All polygons'],0,False)
            if not ok:
                return
        self.save_selected_polygons(layer,selected_only=scope=='Selected polygons',ask_name=True)

    def save_selected_polygons(self,layer,selected_only=True,ask_name=False):
        self.stop()
        polygons=[]
        groups=[]
        features=layer.getSelectedFeatures() if selected_only else layer.getFeatures()
        for feature in features:
            geometry=feature.geometry()
            if not geometry.isEmpty():
                pieces=parts(geometry if geometry.isGeosValid() else geometry.makeValid())
                polygons.extend(pieces)
                if pieces and ask_name and len(groups)<MAX_REVIEW_SELECTIONS+1:
                    groups.append((feature.id(),pieces))
        if not polygons:
            raise ValueError('The layer contains no polygon area to import.')
        union=G.unaryUnion(polygons)
        boundary,metric_crs=self.candidate_mask(union,layer.crs())
        area_limits.check_save(self,boundary,metric_crs)
        if ask_name and 1<len(groups)<=MAX_REVIEW_SELECTIONS and self.engine.currentIndex()==0:
            choice,ok=QInputDialog.getItem(self.dock,'Save selection','Group selected features',
                ['Number separately by feature ID','Merge into one area'],0,False)
            if not ok:return
            if choice.startswith('Number'):
                tx=self.transform(layer.crs(),metric_crs)
                start=len(self.saved_areas)
                entries=[]
                used={name.casefold() for name,_,_ in self.saved_areas}
                for fid,pieces in sorted(groups,key=lambda pair:pair[0]):
                    g=G.unaryUnion(pieces)
                    if g.transform(tx)!=0 or not g.isGeosValid() or g.area()<=0:
                        raise ValueError(f'Cannot transform feature {fid}.')
                    label=f'{layer.name()[:40]} · FID {fid}'
                    while label.casefold() in used:label+='*'
                    used.add(label.casefold())
                    entries.append((label,g,metric_crs))
                self.setmask(union,layer.crs())
                self.saved_areas.extend(entries)
                ids=list(range(start,len(self.saved_areas)))
                self.area_source_id=layer.id()
                self.multi_target=(self.bound,tuple(ids))
                self.persist_named_areas()
                self.refresh_area_manager(ids)
                self.update_area_dots()
                self.info.setText(f'Saved Area {start+1} to Area {len(self.saved_areas)}. Check the numbers in Review.')
                return
        if ask_name:
            name=self.ask_area_name()
            if name is None:return
        self.setmask(union,layer.crs())
        self.area_source_id=layer.id()
        if ask_name:return self.store_named_area(name)
        self.info.setText(f'Area saved from {layer.name()}. Click a catalog item or enter a prompt.')

    def show_extent(self,extent):
        # The layer tree can refresh the canvas after this call, so change the view
        # only when the design is outside it or too small to inspect.
        rect=self.transform(self.crs,self.mapcrs()).transformBoundingBox(extent)
        if rect.isEmpty():
            return
        view=self.canvas.extent()
        if view.isEmpty() or not view.contains(rect) or (
            view.width()>rect.width()*4 and view.height()>rect.height()*4
        ):
            rect.scale(1.25)
            self.canvas.setExtent(rect)
        self.canvas.refresh()

    def demo(self):
        if self.current or self.preview: raise ValueError('Open an empty project for the demo.')
        src=QgsCoordinateReferenceSystem('EPSG:25831')
        self.setmask(box(P(411000,4590000),200,140),src,False)
        self.compose(0)
        self.free_mode=True
        self.free_button.setChecked(True)
        extent=self.transform(src,self.mapcrs()).transformBoundingBox(self.bound.boundingBox())
        extent.scale(1.25)
        self.canvas.setExtent(extent)
        self.canvas.refresh()

    def stop(self):
        if (self.pending_arrange is not None or self.pending_layout is not None) and self.tool and getattr(self,'key',None)=='mask':
            self.pending_arrange=None
            self.pending_layout=None
            self.info.setText('Area drawing cancelled; the pending AI design was not applied.')
        if self.tool and self.canvas.mapTool()==self.tool:
            self.canvas.unsetMapTool(self.tool)
            if self.previous and not sip.isdeleted(self.previous): self.canvas.setMapTool(self.previous)
        if self.rubber and not sip.isdeleted(self.rubber):
            self.canvas.scene().removeItem(self.rubber)
        self.rubber=self.tool=None
        self.layout_request=None
        if hasattr(self,'finish_button') and not sip.isdeleted(self.finish_button):
            self.finish_button.hide()

    def capture(self,key,start=None):
        self.exact_pending=None
        self.stop()
        self.previous=self.canvas.mapTool()
        if key=='mask':
            self.tool=AreaMapTool(
                self.canvas,self.draw_mode.currentData(),
                lambda geometry:self.attempt(self.finish_area,geometry)
            )
            self.rubber=self.tool.rubber
        else:
            self.tool=QgsMapToolEmitPoint(self.canvas)
            self.tool.canvasClicked.connect(lambda p,b:self.attempt(self.click,p,b))
        self.canvas.setMapTool(self.tool)
        self.key=key
        self.points=[]
        if key!='mask':
            self.rubber=QgsRubberBand(self.canvas,W.GeometryType.LineGeometry)
            self.rubber.setColor(QColor('#0d9961'))
            self.rubber.setWidth(3)
        self.info.setText('Click the map to place points. Right-click to finish.')
        if key=='mask':
            self.finish_button.setVisible(self.draw_mode.currentData()=='polygon')
            self.info.setText({
                'freehand':'Drag across the map to sketch an area. The blue overlay shows your selection.',
                'rectangle':'Drag on the map to draw a rectangular area.',
                'ellipse':'Drag on the map to draw a round or oval area.',
                'polygon':'Click to add corners; right-click or Finish area to close the polygon.'
            }[self.draw_mode.currentData()])

        if key.startswith('@'):
            self.info.setText('Click the map to place '+PRESETS[int(key[1:])]+' here. Right-click to cancel.')
        elif key in ITEMS and ITEMS[key][2]!='line':
            self.info.setText('Click the map to place '+ITEMS[key][0]+'.')
        if start is not None: self.click(start,Qt.MouseButton.LeftButton)

    def finish_area(self,geometry):
        if self.question and self.question[-1]:
            self.stop()
            zone=G(geometry)
            zone.transform(self.transform(self.mapcrs(),self.crs))
            if not zone.isGeosValid(): zone=zone.makeValid()
            return self.reply_choice(drawn=zone)
        pending_arrange=self.pending_arrange
        pending_layout=self.pending_layout
        self.pending_arrange=None
        self.pending_layout=None
        self.stop()
        self.setmask(geometry,self.mapcrs())
        if pending_layout is not None:
            self.compose(*pending_layout)
        elif pending_arrange is not None:
            self.arrange(*pending_arrange)

    def finish_capture(self):
        if self.tool and self.key=='mask' and isinstance(self.tool,AreaMapTool):
            self.tool.finish()

    def click(self,p,button):
        if self.key.startswith('@'):
            key=self.key
            request=self.layout_request
            self.stop()
            if button==Qt.MouseButton.LeftButton:
                self.drop_layout(key,p,request)
            else:
                self.info.setText('Placement cancelled.')
            return
        if button==Qt.MouseButton.LeftButton:
            # QgsMapToolEmitPoint supplies a borrowed point valid during this signal.
            self.points.append(P(p))
            self.rubber.addPoint(p)
            if self.key in ('axis','mask') or ITEMS[self.key][2]=='line': return
        if len(self.points)<(3 if self.key=='mask' else 2 if self.key=='axis' or ITEMS[self.key][2]=='line' else 1):
            raise ValueError('More points required.')
        self.stop()
        src=self.mapcrs()
        if self.key=='mask': return self.setmask(area(self.points),src)
        if not self.current and self.bound is None: self.crs=self.metric(self.points[0],src)
        points=[self.transform(src,self.crs).transform(pt) for pt in self.points]
        if self.key=='axis':
            self.anchors=points
            self.info.setText(f'Active axis · {len(points)} points')
            return
        self.add(self.key,points)

    def clear_axis(self):
        self.anchors=[]
        self.info.setText('Axis cleared.')

    def free_placement(self):
        self.stop()
        self.explicit_free=True
        self.placement_override=True
        self.free_button.setChecked(True)
        self.bound=None
        self.free_mode=True
        self.show_saved_outline()
        self.anchors=[]
        self.area_status.setText(f'No active area · {len(self.saved_areas)} named areas available')
        self.info.setText('Click a card, then click the map. Or drag it anywhere.')

    def layout_keys(self):
        return ['@'+str(i) for i in range(len(PRESETS))]

    def drop_layout(self,key,point,request=None):
        src=self.mapcrs()
        crs=self.crs if self.current else self.metric(point,src)
        center=self.transform(src,crs).transform(point)
        width=(self.object_area.value() if self.size_unit.currentIndex()==0 else math.sqrt(self.object_area.value()/.7)) if self.object_area.value() else 200
        height=width*.7
        if width*height<1:
            raise ValueError('Increase layout dimensions to at least 100 m².')
        rectangle=box(center,width,height)
        rectangle.rotate(self.angle.value(),center)
        self.setmask(rectangle,crs,False)
        self.free_mode=True
        self.compose(*(request or (int(key[1:]),None,None,None)))
        rect=self.transform(crs,src).transformBoundingBox(self.bound.boundingBox())
        view=self.canvas.extent()
        if view.isEmpty() or view.width()>rect.width()*6 or not view.contains(rect):
            rect.scale(1.35)
            self.canvas.setExtent(rect)
            self.canvas.refresh()

    def import_catalog(self,key,start=None):
        if getattr(self,'agent_plan',None) not in area_limits.PLANS:
            from qgis.PyQt.QtWidgets import QMessageBox
            QMessageBox.information(self.dock,'Catalog preview','Activate your Polar license in Chat or Settings to import objects.')
            return
        if not self.free_mode and self.bound is not None:area_limits.check_save(self,self.bound,self.crs)
        self.pages.setCurrentIndex(0)
        self.say("Insert "+(PRESETS[int(key[1:])] if key.startswith("@") else ITEMS[key][0]),True)
        if self.question or self.pending_finish: raise ValueError('Answer or cancel the pending question first.')
        if self.preview: raise ValueError('Apply or discard the current preview first.')
        self.clear_clarification()
        self.channel='manual'
        eco.remember(self,key)
        self.width_m.setValue(0)
        self.length_m.setValue(0)
        if self.style.currentIndex()==0:
            key={'asphalt':'layout_road','camino':'layout_path'}.get(key,key)
        if not self.placement_override:
            source=self.selection_layer()
            if source is not None:
                self.save_selected_polygons(source)
                # Subsequent clicks can follow a different native QGIS selection.
                self.placement_override=False
        if not self.free_mode and self.bound is not None and (key==eco.MODULE or key in eco.SOILS or key in eco.KITS):
            return eco.handle(self,key)
        if self.free_mode or self.bound is None:
            return self.place(key,start)
        if self.object_area.value() and not key.startswith('@') and self.can_size(key):
            center=guided.spot(self.bound).asPoint() if start is None else self.transform(self.mapcrs(),self.crs).transform(start)
            return self.sized(key,self.manual_area(key),self.angle.value(),center,self.bound)
        if key in URBAN and URBAN[key]['group']=='Buildings':return urban.place_building(self,key)
        if key in guided.BASE_KEYS:
            return self.decide_amount(key,catalog=True)
        if key=='hospital_footprint':
            self.decide_amount('hospital_building','single')
            return
        self.place(key,start)

    def place(self,key,start=None):
        self.stop()
        if self.bound is not None and not self.free_mode:
            if key.startswith('@'):
                return self.compose(int(key[1:]))
            if start is not None and ITEMS[key][2]=='point' and key!='grupo':
                point=self.transform(self.mapcrs(),self.crs).transform(start)
                if not self.bound.intersects(G.fromPointXY(point)):
                    raise ValueError('Drop the object inside the current area or choose Import freely.')
                return self.add(key,[point])
            return self.place_in_area(key)
        if key.startswith('@') and start is not None:
            return self.drop_layout(key,start)
        self.capture(key,start)

    def add(self,k,points,width=0,mask=None):
        if k in eco.KITS:return eco.kit(self,k,points[0])
        if self.exact_pending and self.exact_pending[0]==k:
            _,area,angle=self.exact_pending
            self.exact_pending=None
            return self.sized(k,area,angle,points[0])
        if self.free_mode and getattr(self,'channel','manual')=='manual' and self.object_area.value() and (self.can_size(k) or (self.size_unit.currentIndex()==1 and ITEMS[k][2]=='area')):
            return self.sized(k,self.manual_area(k),self.angle.value(),points[0])
        scale=1
        w=(width or self.width_m.value() or ITEMS[k][3] or 30)*scale
        length=(self.length_m.value() or 20)*scale
        if k in URBAN and ITEMS[k][2]=='area' and not self.length_m.value():
            sw,sh=cloud.catalog['files'][urban.name(k,False)][1:]
            length=w*min(sw,sh)/max(sw,sh)
        angle=self.angle.value()
        if angle and ITEMS[k][2]=='line':
            route=G.fromPolylineXY(points)
            route.rotate(angle,points[0])
            points=route.asPolyline()
        new=shape(k,points,w,length,self.spacing.value()*scale,self.count.value(),angle,mask,self.seed)
        if angle:
            def direction(g):
                pt=g.asPoint()
                a=G.fromPolylineXY([pt,P(pt.x(),pt.y()+1)])
                a.rotate(angle,pt)
                return a
            new=[(item,g,size,direction(g) if g.type()==W.GeometryType.PointGeometry else a) for item,g,size,a in new]
        if not new: raise ValueError('No objects fit.')
        self.put(new)

    def aerial_mode(self):
        return self.style.currentIndex()==0 and self.layout_mode.currentIndex()==0

    def layout_rows(self,polygon,index,river=None,path=None,road=None,anchors=None,
                    count=None,spacing=None,individual=False):
        if self.aerial_mode() and not individual and not anchors and all(v is None for v in (river,path,road)):
            return [(scene_key(index),G(polygon),0,frame_for_site(index,polygon,False))]
        return park(polygon,index,self.seed,count if count is not None else self.count.value(),
                    spacing if spacing is not None else self.spacing.value(),river,path,anchors,road)

    def photo_edit(self,lift):
        if self.preview:
            raise ValueError('Apply or discard the current preview first.')
        if self.bound is None or self.free_mode:
            raise ValueError('Draw a small area over the scene first.')
        rows=self.read(self.current)
        additions=[]
        for key,geometry,_,frame in rows:
            if not key.startswith('scene_') or not geometry.intersects(self.bound):
                continue
            overlap=geometry.intersection(self.bound)
            if overlap.area()>geometry.area()*.95:
                raise ValueError('Draw a smaller area around the detail you want to edit.')
            for piece in parts(overlap):
                additions.append(('verde',piece,0,None))
                if lift:
                    additions.append((key.replace('scene_','detail_'),piece,0,subframe(geometry,frame,piece)))
        if not additions:
            raise ValueError('Draw an area inside an applied aerial scene first.')
        self.showrows(rows+additions)
        if lift:
            for layer in self.layers(self.preview):
                if layer.name().startswith('Detail ·'):
                    ids=[f.id() for f in layer.getFeatures() if self.bound.intersects(f.geometry())]
                    layer.selectByIds(ids)
            self.info.setText('Apply, then move the selected Detail polygon with QGIS Move Feature. Lawn fills the old position.')
        else:
            self.info.setText('Preview of the new lawn patch. Apply to keep it.')

    def compose(self,i,river=None,path=None,road=None,individual=False):
        if self.bound is None:
            self.capture('@'+str(i))
            self.layout_request=(i,river,path,road,individual)
            return
        rows=[]
        for polygon in parts(self.bound):
            rows.extend(self.layout_rows(polygon,i,river,path,road,self.anchors,individual=individual))
        previous=self.read(self.current)
        def preview(replace):
            base=outside_site(previous,self.bound) if replace else previous
            self.showrows(base+rows,True)
        choices=list(guided.YESNO)
        if strata.can_clear(previous,self.bound):
            choices.append(('Remove objects · reveal ground','clear','clear|remove objects|quitar objetos'))
        mode='Aerial scene' if any(photo_key(r[0]) for r in rows) else 'Individual objects'
        self.ask_choice(mode+' · Replace the existing background in this area?',choices,
            lambda value:strata.edit(self,self.bound,extra=rows) if value=='clear' else preview(value))
        if not self.free_mode:
            extent=self.transform(self.crs,self.mapcrs()).transformBoundingBox(self.bound.boundingBox())
            extent.scale(1.12)
            self.canvas.setExtent(extent)
            self.canvas.refresh()
        self.last=(i,river,path,road,individual)

    def variant(self):
        if not hasattr(self,'last'): raise ValueError('Generate a layout first.')
        self.seed+=1
        self.compose(*self.last)

    def layers(self,group):
        if group is None or sip.isdeleted(group):
            return []
        return [node.layer() for node in group.findLayers() if node.layer()]

    def read(self,group,selected=False):
        rows=[]
        for layer in self.layers(group):
            if layer.customProperty('lg_floor',False):continue
            if layer.isEditable(): raise ValueError('Save or discard manual edits first.')
            for f in layer.getFeatures():
                axis=G.fromWkt(str(f['axis'])) if f['axis'] else None
                row=(str(f['kind']),f.geometry(),float(f['width_m']),axis)
                rows.append((row,f.id() in layer.selectedFeatureIds()) if selected else row)
        return rows

    def chat(self):
        text=self.input.toPlainText().strip()
        if self.question: return self.reply_choice(text)
        if self.pending_finish:
            return finishes.answer(self,text) if text else finishes.answer(self)
        if not text:
            return self.examples()
        if self.preview:
            raise ValueError('Apply or discard the current preview first.')
        self.channel='ai'
        if not self.keyfield.text().strip():raise ValueError('Enter a Polar license in Settings.')
        if not self.placement_override:
            source=self.selection_layer()
            if source is not None:
                self.save_selected_polygons(source)
                self.placement_override=False
        if self.free_mode: self.bound=None
        if self.clarification_history:
            if plain(text) in ('cancel','cancelar','cancelled','annuler','abbrechen'):
                self.clear_clarification()
                self.info.setText('Clarification cancelled. No design tasks consumed.')
                return
            return self.ask(text)
        if re.fullmatch(r'(?:remove objects|clear objects|quitar objetos|quita objetos|eliminar objetos|borra objetos|treu els objectes)[.!]?',plain(text)):
            return strata.edit(self,self.bound)
        building=re.fullmatch(r'(?:put|add|insert|place|create|pon|coloca|anade|inserta|crea)\s+(?:a |one |a single |un |un solo )?(?:building|edificio)\s+(?:in|on|en)\s+(?:the |el |la )?(?:area|zona|selection|seleccion)\s*#?\s*(\d+)[.!]?',plain(text).strip())
        if building:return self.numbered_building(building[1])
        if self.saved_areas and eco.scene_steps(self,text):return
        erase=re.fullmatch(r'(?:remove|erase|clear|quita|elimina|borra) (?:the |el |la |los |las )?(?:objects?|tree|lake|building|pond|objetos?|arbol|lago|edificio|estanque) (?:in |from |de |en )?(?:el |la )?(?:area|zona) ?(\d+)[.!]?',plain(text))
        if erase:
            self.crs,_=self.named_area_geometries()
            _,zone=self.area_ref(int(erase[1]))
            if strata.can_clear(self.read(self.current),zone):
                return strata.edit(self,zone)
        if self.aerial_mode():
            request=plain(text).strip().strip(' .!')
            where=r'\b(?:area|selection|zona|seleccion)\s*#?\s*(\d+)\b'
            refs=re.findall(where,request)
            name=re.sub(where,' ',request)
            name=' '.join(re.sub(r'\b(?:create|insert|place|add|put|design|make|crea|pon|anade|inserta|coloca|un|una|el|la|a|an|the|realistic|realista|in|on|en)\b',' ',name).split()).strip(' ,')
            index=resolve_preset(name)
            if index is not None and index not in (8,9,23,32) and len(refs)<=1:
                if refs:
                    self.crs,_=self.named_area_geometries()
                    _,self.bound=self.area_ref(int(refs[0]))
                    self.free_mode=False
                return self.compose(index)
        if self.sized_prompt(text):return
        if eco.parse(self,text):return
        if urban.quick(self,text):return
        if self.saved_areas and self.parse_steps(text): return
        if guided.interpret(self,text): return
        if self.keyfield.text().strip():
            return self.ask(text)
        self.local(text)

    def local(self,text):
        text=plain(text)
        if re.search(r'\b(area|selection|seleccion)\s*#?\d+\b',text) and self.saved_areas:
            raise ValueError('Enter your Polar license for instructions targeting numbered saved areas.')
        text=re.sub(r'(?<=\d),(?=\d)', '.', text)
        if any(term in text for term in ('measure','mide','medir','mesure','messen','misura','medir','meten','pomiar')):
            return self.measure()
        if any(term in text for term in ('variant','variante','alternative','alternativa','variante','variation','variante')):
            return self.variant()
        count=re.search(
            r'(\d+)\s+(?:trees?|arbol(?:es)?|baum|baume|arbres?|alberi|albero|arvores|bomen|drzew[ao])\b',
            text
        )
        if count: self.count.setValue(int(count[1]))
        match=re.search(
            r'(\d+(?:\.\d+)?)\s*(meters?|metres?|meter|metre|m|feet|foot|ft)\b',
            text
        )
        width=float(match[1]) if match else 0
        if match and match[2] in ('feet','foot','ft'):
            width*=.3048
        finish_plan=finishes.local_plan(text,width)
        if finish_plan:
            return finishes.plan_finishes(self,finish_plan)
        preset=next((i for i,name in enumerate(PRESETS) if re.search(r'(?<!\w)'+re.escape(plain(name))+r'(?!\w)',text)),None)
        if preset is None:
            preset=next((index for alias,index in sorted(PRESET_ALIASES.items(),key=lambda entry:-len(plain(entry[0])))
                         if re.search(r'(?<!\w)'+re.escape(plain(alias))+r'(?!\w)',text)),None)
        if preset is not None:
            if re.search(r'\b(school building|edificio (?:de |del )?(?:colegio|escuela))\b',text):
                return self.place('school_building')
            if preset==8: return self.compose(preset,road=width or None)
            if preset==0: return self.compose(preset,river=width or None)
            return self.compose(preset,path=width or None,individual=bool(count))
        kind=resolve_item(text)
        if kind is None:
            kind=next((k for item,k in sorted(ITEM_ALIASES.items(),key=lambda entry:-len(plain(entry[0])))
                       if re.search(r'(?<!\w)'+re.escape(plain(item))+r'(?!\w)',text)),None)
        if 'rio' in text: kind='rio'
        if any(term in text for term in ('seleccion','selection','selectie','auswahl','selectionner','selezione','selecao','seleção','wybor')):
            kind=None
        if re.search(
            r'\b(remove|delete|erase|change|resize|widen|narrow|replace|set|cambia|cambie|elimina|borra|'
            r'modifica|cambiar|supprime|retire|enleve|supprimer|andere|entferne|losche|lösche|'
            r'cambia|rimuovi|modifica|remova|altere|verander|verander|usu[nń])\b',
            text
        ):
            erase=bool(re.search(r'\b(remove|delete|erase|elimina|borra|supprime|retire|enleve|supprimer|'
                                 r'entferne|losche|lösche|rimuovi|remova|usu[nń])\b',text))
            if erase: return self.confirm_removal(kind)
            return self.edit(kind,width,False)
        if 'parque fluvial' in text: return self.compose(0,width or None)
        if any(term in text for term in ('park','parc','parque','spielplatz','stadtpark','stadspark')):
            return self.compose(0 if any(term in text for term in ('river','rio','riviere','fluss','fiume','rio','rivier')) else 31)
        if kind is None: return self.examples()
        self.width_m.setValue(width)
        if kind=='arbol' and count: kind='grupo'
        self.place(kind)

    def edit(self,kind,width,erase):
            rows=self.read(self.current,True)
            if not kind and not any(s for _,s in rows):
                raise ValueError('Select features in the current design.')
            selected=any(s for _,s in rows)
            if not erase and not width: raise ValueError('Enter the new width in metres.')
            output=[]
            changed=0
            before=[]
            for row,sel in rows:
                k,g,w,axis=row
                before.append(row)
                target=sel if selected else k==kind
                if not target:
                    output.append(row)
                    continue
                changed+=1
                if not erase:
                    if g.type()!=W.GeometryType.PointGeometry:
                        if axis is not None and not photo_key(k):
                            g=axis.buffer(width/2,12)
                        else:
                            size=g.boundingBox().width()
                            if size<=0: raise ValueError('The object has no measurable width.')
                            g=scale_footprint(g,g.centroid().asPoint(),width/size)
                        if self.bound is not None: g=g.intersection(self.bound)
                        if g.isEmpty(): raise ValueError('The resized object does not fit the active area.')
                    output.append((k,g,width,axis))
            if not changed: raise ValueError('Select a design feature or specify its type.')
            other=[r for r in output if r[0]!='verde']
            if any(r[0]=='verde' for r in output) and not any(photo_key(r[0]) for r in output) and any((sel if selected else row[0]==kind) and row[3] for row,sel in rows):
                total=union(before)
                occupied=union(other)
                green=total.difference(occupied) if not occupied.isNull() else total
                output=other+[('verde',green,0,None)]
            return self.showrows(output)
    def fill_building_area(self,key):
        from .sites import building_district
        if self.bound is None or self.free_mode:
            raise ValueError('Save an area before filling it with buildings.')
        rows=outside_site(self.read(self.current),self.bound)
        for polygon in parts(self.bound):
            rows.extend(building_district(polygon,key,self.width_m.value() or None,
                        self.length_m.value() or None,self.spacing.value(),
                        self.density.value(),self.angle.value(),seed=self.seed))
        self.ground_batch(rows,self.bound)

    def place_in_area(self,key,multiple=None,measured=False):
        if self.bound is None: raise ValueError('Save a selection or draw an area first.')
        if ITEMS[key][2]=='line' and key!='fila' and not measured and not self.anchors:
            additions=[(key,G(p),ITEMS[key][3],None) for p in parts(self.bound)]
            return self.put(additions)
        if key in ROOFS or key=='hospitals':
            return self.put([(key,G(p),0,None) for p in parts(self.bound)])
        if key in BUILDING_TYPES and multiple:
            return self.fill_building_area(key)
        if (key=='edificio' and multiple is None and self.aerial_mode()
                and not self.width_m.value() and not self.length_m.value() and not self.free_mode):
            return self.compose(32)
        center=self.bound.pointOnSurface().asPoint()
        if key in TREE_TYPES and key not in ('fila','rejilla'):
            previous=self.read(self.current)
            existing=[g for k,g,_,_ in previous if k in TREE_TYPES and self.bound.intersects(g)]
            count=self.count.value() if key=='grupo' else 1
            spacing=self.spacing.value()
            width=self.width_m.value() or ITEMS[key][3]
            candidates=trees(self.bound,spacing,min(500,count+2*len(existing)+4),self.seed+len(existing))
            new=[]
            for _,geom,_,_ in candidates:
                if all(geom.distance(other)>=min(spacing,width*.55) for other in existing):
                    new.append(('arbol' if key=='grupo' else key,geom,width,None))
                    existing.append(geom)
                    if len(new)==count:
                        break
            if not new:
                raise ValueError('This area has no room at the current spacing. Reduce Spacing or select a larger area.')
            return self.put(new)
        if ITEMS[key][2]=='point':
            current=self.read(self.current)
            width=self.width_m.value() or ITEMS[key][3]
            existing=[g for k,g,_,_ in current if k==key and self.bound.intersects(g)]
            candidate=G.fromPointXY(center)
            separation=max(.15,width*.65)
            if any(candidate.distance(other)<separation for other in existing):
                candidates=trees(self.bound,separation,min(500,len(existing)+10),self.seed+len(existing))
                candidate=next((geom for _,geom,_,_ in candidates
                                if all(geom.distance(other)>=separation for other in existing)),None)
            if candidate is None:
                raise ValueError('No space for another object of this size.')
            return self.put([(key,candidate,width,None)])
        if ITEMS[key][2]=='line' and not self.anchors:
            additions=[]
            width=self.width_m.value() or ITEMS[key][3]
            for polygon in parts(self.bound):
                axis=site_axis(polygon)
                if key=='fila':
                    for distance in range(min(self.count.value(),int(axis.length()/self.spacing.value())+1)):
                        point=axis.interpolate(distance*self.spacing.value())
                        if polygon.intersects(point):
                            additions.append((key,point,width,None))
                    continue
                clipped=parts(axis.buffer(width/2,12).intersection(polygon))
                if clipped: additions.append((key,G.unaryUnion(clipped),width,axis))
            if not additions: raise ValueError('No route fits inside this area.')
            return self.put(additions)
        w=self.width_m.value() or ITEMS[key][3] or 30
        clipped=[]
        for polygon in parts(self.bound):
            center=polygon.pointOnSurface().asPoint()
            points=self.anchors
            if ITEMS[key][2]=='line':
                if not points:
                    bounds=polygon.boundingBox()
                    points=[P(bounds.xMinimum(),center.y()),P(bounds.xMaximum(),center.y())]
            else:
                points=[center]
            has_dimensions=self.width_m.value()>0 or self.length_m.value()>0
            mask=polygon if ITEMS[key][2]=='area' and not has_dimensions else None
            new=shape(key,points,w,self.length_m.value() or (w if self.width_m.value() else 20),self.spacing.value(),
                      self.count.value(),self.angle.value(),mask,self.seed)
            for k,g,size,axis in new:
                if g.type()==W.GeometryType.PointGeometry:
                    if polygon.intersects(g): clipped.append((k,g,size,axis))
                else:
                    pieces=parts(g.intersection(polygon))
                    if pieces: clipped.append((k,G.unaryUnion(pieces),size,axis))
        if not clipped: raise ValueError('The object falls outside the active area.')
        self.put(clipped)

    def make_layer(self,key,rows):
        if photo_key(key):
            label=('Detail · ' if key.startswith('detail_') else 'Scene · ')+PRESETS[int(key.split('_')[1])]
        else:
            label,color,mode,_=ITEMS[key]
        point=rows[0][1].type()==W.GeometryType.PointGeometry
        geometry='Point' if point else 'MultiPolygon'
        layer=QgsVectorLayer(geometry+'?crs='+self.crs.authid()+'&field=kind:string&field=width_m:double&field=axis:string(65535)&field=angle_deg:double',label,'memory')
        mapped=key==strata.CUT or (key in URBAN and key not in eco.SOILS) or key in ROOFS or key in STRIPS or key=='hospitals'
        if photo_key(key) or mapped:
            from qgis.core import QgsField
            from qgis.PyQt.QtCore import QVariant
            layer.dataProvider().addAttributes([QgsField('photo',string_field_type(),len=2048)])
            layer.updateFields()
        feats=[]
        for k,g,w,axis in rows:
            geom=G(g)
            if geom.isEmpty() or not geom.isGeosValid(): raise ValueError('Invalid geometry in '+label)
            if not point: geom.convertToMultiType()
            f=QgsFeature(layer.fields())
            f.setGeometry(geom)
            angle=0
            if point and axis is not None:
                line=axis.asPolyline()
                if len(line)>=2:
                    angle=math.degrees(math.atan2(line[-1].x()-line[0].x(),line[-1].y()-line[0].y()))%360
            attributes=[k,w,axis.asWkt(10) if axis else '',angle]
            if k==strata.CUT:attributes.append(strata.dest(('piece',int(w))))
            elif k in URBAN and k not in eco.SOILS:
                attributes.append(urban.image_path(k,geom,w,axis,self.style.currentIndex()==1))
            elif photo_key(k):
                attributes.append(texture_file(k,axis))
            elif k=='hospitals':
                attributes.append(texture_file('scene_34',frame_for_site(34,g)))
            elif mapped:
                from .surfaces import surface_file
                attributes.append(surface_file(k,g,w,axis))
            f.setAttributes(attributes)
            feats.append(f)
        if not layer.dataProvider().addFeatures(feats)[0]: raise ValueError('Failed to create '+label)
        layer.setCustomProperty('linkgeo/generated',True)
        layer.updateExtents()
        if key in eco.SOILS:
            from qgis.core import QgsRasterFillSymbolLayer
            fpath=cloud.grass_path(self,urban.name(key,self.style.currentIndex()==1))
            fill=QgsRasterFillSymbolLayer(fpath)
            fill.setSizeUnit(QgsUnitTypes.RenderUnit.RenderMetersInMapUnits)
            fill.setWidth(URBAN[key]['width'])
            symbol=QgsFillSymbol.createSimple({'outline_style':'no'})
            symbol.changeSymbolLayer(0,fill)
            layer.renderer().setSymbol(symbol)
            return layer
        if key==strata.CUT or key in URBAN or photo_key(key) or (mapped and self.style.currentIndex()==0):
            from qgis.core import QgsVectorSimplifyMethod
            method=QgsVectorSimplifyMethod()
            method.setSimplifyHints(QgsVectorSimplifyMethod.SimplifyHint.NoSimplification)
            layer.setSimplifyMethod(method)
            layer.renderer().setSymbol(photo_symbol(feats[0]['photo']))
            return layer

        border='#f5f3df' if key in ('football_pitch','basketball_court','tennis_court') else QColor(color).darker(140).name()
        if point:
            marker={
                'banco':'square','swing':'cross','slide':'triangle','climbing_frame':'square',
                'seesaw':'diamond','carousel':'pentagon','bus_stop':'hexagon',
                'traffic_light':'circle','fountain':'star'
            }.get(key,'circle')
            symbol=QgsMarkerSymbol.createSimple({'name':marker,'color':color,'outline_color':border,'outline_width':'0.22'})
            symbol.setSize(rows[0][2])
            symbol.setSizeUnit(QgsUnitTypes.RenderUnit.RenderMetersInMapUnits)
            from qgis.core import QgsProperty,QgsSymbolLayer
            symbol.setDataDefinedSize(QgsProperty.fromField('width_m'))
        else:
            symbol=QgsFillSymbol.createSimple({'color':color,'outline_color':border,'outline_width':'0.24'})
        if self.style.currentIndex()==0:
            from qgis.core import QgsExpression,QgsRasterFillSymbolLayer,QgsRasterMarkerSymbolLayer
            folder=str(cloud.cache)
            if key=='verde' and not os.path.isfile(os.path.join(folder,'lawn_aerial.png')):folder=os.path.join(os.path.dirname(__file__),'materials')
            material='tree' if key in ('arbol','grupo','fila','rejilla') else MATERIALS.get(key)
            if key in GRASS_FILES:
                fill=QgsRasterFillSymbolLayer(cloud.grass_path(self,GRASS_FILES[key]))
                fill.setSizeUnit(QgsUnitTypes.RenderUnit.RenderMetersInMapUnits)
                fill.setWidth(30)
                fill.setOpacity(1.0)
                symbol.changeSymbolLayer(0,fill)
            elif key.startswith('ground_'):
                from .surfaces import ground_file
                fill=QgsRasterFillSymbolLayer(ground_file(key))
                fill.setSizeUnit(QgsUnitTypes.RenderUnit.RenderMetersInMapUnits)
                fill.setWidth(5)
                symbol.changeSymbolLayer(0,fill)
            elif point and material:
                marker=QgsRasterMarkerSymbolLayer(os.path.join(folder,material+'.png'))
                if material=='tree':
                    variants=[os.path.join(folder,f'arbol_caduco_{i:02}.png') for i in range(1,5)]
                    variants=[path for path in variants if os.path.isfile(path)]
                    if len(variants)>1:
                        paths=','.join(QgsExpression.quotedString(path.replace(os.sep,'/')) for path in variants)
                        expression=f'array_get(array({paths}), ($id - 1) % {len(variants)})'
                        marker.setDataDefinedProperty(QgsSymbolLayer.Property.PropertyName,QgsProperty.fromExpression(expression))
                symbol.changeSymbolLayer(0,marker)
                symbol.setSizeUnit(QgsUnitTypes.RenderUnit.RenderMetersInMapUnits)
                symbol.setSize(rows[0][2])
                symbol.setDataDefinedSize(QgsProperty.fromField('width_m'))
            elif material:
                fill=QgsRasterFillSymbolLayer(os.path.join(folder,material+'.png'))
                fill.setSizeUnit(QgsUnitTypes.RenderUnit.RenderMetersInMapUnits)
                widths={'lawn_aerial':55,'epdm':44,'sports_turf':86,'sports_surface_blue':15,'grass':12,'water':18,'gravel':4,'wood':5,'hedge':4,'sand':8,
                        'asphalt':10,'flower':4,'mulch':4,'roof':5,
                        'path_gravel':4,'path_decomposed_granite':5,'path_flagstone':4,
                        'path_cobble':4,'path_red_brick':4,'path_boardwalk':5,
                        'grass_park':12,'grass_meadow':10,'park_flowerbed':5,
                        'water_pond':16,'water_river':20,'roof_gravel':12,
                        'roof_metal':10,'roof_terracotta':5,'asphalt_cycle':10,'asphalt_road':14,
                        'terracotta_tiles':5,'white_limestone':4,'permeable_paving':5,
                        'rubber_play':6,'drought_grass':9,'dark_pond':16,'wet_cobblestones':4,
                        'clay_court':12,'green_roof':7,'brick_red':4,'street_cobble':4,
                        'granite_gray':4,'blue_pool':10,'wood_chips':4,'mown_lawn':16,
                        'lavender_meadow':6,'white_sand':10,'stone_steps':4,'dark_gravel':4,
                        'oak_deck':5,'water_lilies':10,'street_concrete':6}
                fill.setWidth(widths.get(material,14 if material in ('stone','cobble') else 32))
                if material=='epdm':
                    from qgis.core import QgsProperty,QgsSymbolLayer
                    fill.setDataDefinedProperty(QgsSymbolLayer.Property.PropertyWidth,
                        QgsProperty.fromExpression('max(10,bounds_width($geometry),bounds_height($geometry))*1.02'))
                fill.setOpacity(1.0)
                symbol.changeSymbolLayer(0,fill)
                if key in BUILDING_TYPES or key in ('camino','trail','asphalt','driveway','tarmac','cycle','juegos','sandpit','tennis_court','basketball_court','pool','sports_track'):
                    from qgis.core import QgsSimpleFillSymbolLayer
                    edge=QgsSimpleFillSymbolLayer.create({
                        'color':'0,0,0,0', 'style':'no',
                        'outline_color':'58,62,47,105' if key in BUILDING_TYPES else '87,78,59,80',
                        'outline_width':'0.16','outline_width_unit':'MapUnit',
                    })
                    symbol.appendSymbolLayer(edge)
        elif point and key in TREE_TYPES:
            from qgis.core import QgsRasterMarkerSymbolLayer,QgsProperty
            crown=QgsRasterMarkerSymbolLayer(os.path.join(os.path.dirname(__file__),'materials','sketch.png'))
            symbol.changeSymbolLayer(0,crown)
            symbol.setSizeUnit(QgsUnitTypes.RenderUnit.RenderMetersInMapUnits)
            symbol.setSize(rows[0][2])
            symbol.setDataDefinedSize(QgsProperty.fromField('width_m'))
        elif not point and key not in SPORTS_SURFACES:
            from qgis.core import QgsLinePatternFillSymbolLayer
            sketch=QgsLinePatternFillSymbolLayer()
            sketch.setLineAngle(38)
            sketch.setDistance(1.55)
            sketch.setLineWidth(.09)
            ink=QColor(border)
            ink.setAlpha(85)
            sketch.setColor(ink)
            symbol.appendSymbolLayer(sketch)
        if self.style.currentIndex()==0 and key=='edificio' and not point:
            from qgis.core import QgsGeometryGeneratorSymbolLayer,QgsSymbol,QgsLineSymbol
            roof=QgsGeometryGeneratorSymbolLayer.create({})
            roof.setSymbolType(QgsSymbol.SymbolType.Line)
            # The ridge runs along the long axis of each footprint and stays
            # inside it. Rotation is inherited from the real geometry.
            roof.setGeometryExpression("""
                with_variable('r',exterior_ring(oriented_bbox($geometry)),
                  with_variable('a',point_n(@r,1),
                    with_variable('b',point_n(@r,2),
                      with_variable('c',point_n(@r,3),
                        with_variable('d',point_n(@r,4),
                          intersection($geometry,
                            if(distance(@a,@b)>distance(@b,@c),
                              make_line(centroid(make_line(@a,@d)),centroid(make_line(@b,@c))),
                              make_line(centroid(make_line(@a,@b)),centroid(make_line(@c,@d)))
                            )
                          )
                        )
                      )
                    )
                  )
                )
            """)
            roof.setSubSymbol(QgsLineSymbol.createSimple({
                'line_color':'99,57,38,190','line_width':'0.22','line_width_unit':'MapUnit'
            }))
            symbol.appendSymbolLayer(roof)
        if not point and key in ('football_pitch','basketball_court','tennis_court','sports_track','pool'):
            from .courts import markings
            markings(symbol,key,self.style.currentIndex()==0)
        if self.style.currentIndex()==0 and (key in TREE_TYPES or key in BUILDING_TYPES or key in (
                'swing','slide','climbing_frame','play_tower','climbing_dome','park_pergola',
                'bench_stone','picnic_shelter','banco','carousel','goal_frame','shrub','play_castle')):
            from qgis.core import QgsDrawSourceEffect,QgsDropShadowEffect,QgsEffectStack
            drop=QgsDropShadowEffect.create({'enabled':'1','offset_angle':'135','offset_distance':'1.8' if key in TREE_TYPES else '0.85',
                                             'opacity':'0.54','blur_level':'2','color':'36,41,28,255'})
            stack=QgsEffectStack()
            stack.appendEffect(drop)
            stack.appendEffect(QgsDrawSourceEffect())
            stack.setEnabled(True)
            symbol.symbolLayer(0).setPaintEffect(stack)
        if point:
            symbol.setDataDefinedAngle(QgsProperty.fromField('angle_deg'))
        layer.renderer().setSymbol(symbol)
        return layer

    def showrows(self,rows,replace=False,allow_empty=False):
        if not rows and not allow_empty: raise ValueError('The design would be empty.')
        rows=[(k,p,w,a) for k,g,w,a in rows for p in (parts(g) if k in FAMILY and g.isMultipart() else [g])]
        validate_building_overlaps(rows)
        groups={}
        for record in rows:
            key=record[0]
            # Recently added surfaces should show above older fills of other kinds.
            group=groups.pop(key,[])
            group.append(record)
            groups[key]=group
        def stacking(entry):
            key,records=entry
            if records[0][1].type()==W.GeometryType.PointGeometry:
                return 3
            if URBAN.get(key,{}).get('scene'):return -3
            if key in ROOFS:return 2.4
            if key==strata.CUT:return 2.6
            if key==eco.MODULE:return 2.5
            if key in eco.SOILS:return -.5
            if key.startswith('scene_'): return -2
            if key.startswith('detail_'): return 0
            if key=='verde':
                return -1
            if key.startswith('ground_'): return 2
            if key=='puente':
                return 2
            if ITEMS[key][2]=='line':
                return 1
            return 0
        try:
            cloud.prepare(self,rows)
            layers=strata.expand(self,[self.make_layer(key,records) for key,records in sorted(groups.items(),key=stacking)])
        except Exception:
            cloud.finish(self,False)
            raise
        old=metrics(self.read(self.current))[0]
        green,count=metrics(rows)
        root=self.project.layerTreeRoot()
        previous=self.preview
        group=root.insertGroup(0,'LinkGeo · Preview')
        if not rows: group.setCustomProperty('linkgeo/empty_design',True)
        visible_layers=list(reversed(layers))
        category_groups={}
        try:
            for layer in visible_layers:
                self.project.addMapLayer(layer,False)
                feature=next(layer.getFeatures(),None)
                category=self.catalog_category(str(feature['kind'])) if feature else 'Other'
                if feature and feature['kind']=='verde':
                    category='Ground'
                if category not in category_groups:
                    category_groups[category]=group.addGroup(category)
                category_groups[category].addLayer(layer)
            if root.hasCustomLayerOrder():
                order=[layer for layer in root.customLayerOrder() if layer not in visible_layers]
                root.setCustomLayerOrder(visible_layers+order)
            if previous:
                self.remove(previous)
            if self.current:
                self.current.setItemVisibilityChecked(False)
            self.preview=group
        except Exception:
            self.remove(group)
            raise
        self.canvas.refresh()
        if any(r[0] in URBAN for r in rows):
            self.info.setText('Design preview · Review the fit, then apply or discard.')
            return
        if any(photo_key(r[0]) for r in rows):
            self.info.setText('Apply the scene, draw a smaller area, then choose Remove objects or Separate object.')
            return
        self.info.setText(('New layout · ' if replace else 'Preview · ')+
                          f'{green:,.1f} m² of lawn ({green-old:+,.1f}) · {count} trees. Apply or discard.')

    def remove(self,group):
        ids=[layer.id() for layer in self.layers(group)]
        self.project.removeMapLayers(ids)
        if not sip.isdeleted(group) and group.parent():
            group.parent().removeChildNode(group)

    def discard(self):
        if self.ortho_before is not None:
            self.ortho_profiles=self.ortho_before
            self.ortho_before=None
        self.clear_clarification()
        cloud.finish(self,False)
        self.cancel_request()
        self.stop_steps()
        self.cancel_question()
        finishes.close_choice(self)
        if self.preview:
            self.remove(self.preview)
            self.preview=None
            if self.current: self.current.setItemVisibilityChecked(True)
            self.info.setText('Preview discarded.')

    def apply(self):
        if not self.preview: raise ValueError('Generate a preview first.')
        cloud.finish(self,True)
        self.ortho_before=None
        if self.current:
            self.current.setName('LinkGeo · Previous version')
            self.history.append(self.current)
        self.current=self.preview
        self.preview=None
        self.current.setName('LinkGeo · Design')
        self.show_saved_outline()
        if any(l.name().startswith('Scene · ') for l in self.layers(self.current)):
            if any(l.name().startswith('Detail · ') and l.selectedFeatureCount() for l in self.layers(self.current)):
                self.info.setText('Use Move Feature on the selected Detail layer, or ask to move the selection in metres.')
            else:
                self.info.setText('Aerial scene applied. Add objects or describe your next edit.')
        elif self.layers(self.current):
            self.info.setText('Imported into QGIS as editable layers. Export to keep the design.')
        else:
            self.info.setText('Selection removed. Undo restores the previous design.')
        self.canvas.refresh()

        self.next_step()
        self.refresh_actions()

    def undo(self):
        if self.preview: return self.discard()
        if self.current is None:
            raise ValueError('No design to undo.')
        if not self.history:
            self.remove(self.current)
            self.current=None
            self.info.setText('Import undone.')
            self.canvas.refresh()
            return
        self.current.setItemVisibilityChecked(False)
        self.current.setName('LinkGeo · Undone version')
        self.current=self.history.pop()
        self.current.setName('LinkGeo · Design')
        self.current.setItemVisibilityChecked(True)
        self.measure()

    def measure(self):
        rows=self.read(self.preview or self.current)
        if any(photo_key(r[0]) for r in rows):
            self.info.setText(f'Footprint · {union(rows).area():,.1f} m² · Photographic content excluded from object counts and lawn checks.')
            return
        green,n=metrics(rows)
        total=union(rows).area()
        fraction=100*green/total if total else 0
        self.info.setText(f'Footprint · {total:,.1f} m² · Lawn {green:,.1f} m² ({fraction:.1f} %) · {n} trees')

    def export(self):
        if self.preview or not self.layers(self.current): raise ValueError('Apply a non-empty design before export.')
        path,_=QFileDialog.getSaveFileName(self.dock,'Export design','','GeoPackage (*.gpkg)')
        if path: self.save(path if path.lower().endswith('.gpkg') else path+'.gpkg')

    def save(self,path):
        self.read(self.current)
        if os.path.exists(path): raise ValueError('Choose a new GeoPackage filename.')
        temp=path+'.'+uuid.uuid4().hex+'.gpkg'
        try:
            for i,layer in enumerate(self.layers(self.current)):
                opts=QgsVectorFileWriter.SaveVectorOptions()
                opts.driverName='GPKG'
                opts.layerName=layer.name()
                if i: opts.actionOnExistingFile=QgsVectorFileWriter.ActionOnExistingFile.CreateOrOverwriteLayer
                res=QgsVectorFileWriter.writeAsVectorFormatV3(layer,temp,self.project.transformContext(),opts)
                if res[0]!=QgsVectorFileWriter.WriterError.NoError: raise ValueError(str(res[1]))
            for layer in self.layers(self.current):
                target=QgsVectorLayer(temp+'|layername='+layer.name(),layer.name(),'ogr')
                try:
                    if not target.isValid():
                        raise ValueError('Could not open exported layer '+layer.name())
                    target.setRenderer(layer.renderer().clone())
                    error=target.saveStyleToDatabase('LinkGeo Designer','QGIS design style',True,'')
                    if error:
                        raise ValueError(error)
                finally:
                    del target
            os.rename(temp,path)
            self.info.setText('Saved GeoPackage · '+path)
        finally:
            if os.path.exists(temp): os.remove(temp)
