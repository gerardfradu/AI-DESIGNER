"""Synchronized Before / After comparison for AI Designer."""

from qgis.PyQt.QtCore import Qt, QRectF, QPointF
from qgis.PyQt.QtGui import QPainter, QImage, QColor, QPen, QPolygonF, QBrush
from qgis.PyQt.QtWidgets import (
    QDialog, QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QSlider,
    QComboBox, QCheckBox, QLabel, QFrame,
)


class Canvas(QWidget):
    def __init__(self, before, after, features):
        super().__init__()
        self.before = before
        self.after = after
        self.features = features or []
        self.split = .5
        self.vertical = False
        self.mode = 0
        self.guides = False
        self.zoom = 1.
        self.pan = QPointF()
        self.last = None
        self.drag_split = False
        self.split_callback = None
        self.setMinimumSize(500, 300)
        self.setMouseTracking(True)

    def image_rect(self):
        scale = min(self.width() / max(1, self.before.width()),
                    self.height() / max(1, self.before.height())) * self.zoom
        width = self.before.width() * scale
        height = self.before.height() * scale
        return QRectF((self.width() - width) / 2 + self.pan.x(),
                      (self.height() - height) / 2 + self.pan.y(), width, height)

    def _pill(self, painter, rect, text, color):
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(20, 25, 30, 205))
        painter.drawRoundedRect(rect, 7, 7)
        painter.setPen(QColor(color))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor('#182128'))
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.image_rect()
        if self.mode == 1:
            painter.drawImage(rect, self.before)
        elif self.mode == 2:
            painter.drawImage(rect, self.after)
        else:
            painter.drawImage(rect, self.before)
            painter.save()
            clip = (QRectF(rect.x(), rect.y(), rect.width(), rect.height() * self.split)
                    if self.vertical else
                    QRectF(rect.x(), rect.y(), rect.width() * self.split, rect.height()))
            painter.setClipRect(clip)
            painter.drawImage(rect, self.after)
            painter.restore()

            # Clean divider and draggable handle.
            if self.vertical:
                x1, y1 = rect.left(), rect.top() + rect.height() * self.split
                x2, y2 = rect.right(), y1
            else:
                x1, y1 = rect.left() + rect.width() * self.split, rect.top()
                x2, y2 = x1, rect.bottom()
            painter.setPen(QPen(QColor(0, 0, 0, 110), 6))
            painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))
            painter.setPen(QPen(QColor('#ffffff'), 2))
            painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))
            handle = QPointF((x1 + x2) / 2, (y1 + y2) / 2)
            painter.setPen(QPen(QColor('#15232b'), 2))
            painter.setBrush(QBrush(QColor('#ffffff')))
            painter.drawEllipse(handle, 15, 15)
            painter.setPen(QPen(QColor('#263b46'), 2))
            if self.vertical:
                painter.drawLine(QPointF(handle.x() - 4, handle.y() - 4), QPointF(handle.x(), handle.y()))
                painter.drawLine(QPointF(handle.x(), handle.y()), QPointF(handle.x() - 4, handle.y() + 4))
                painter.drawLine(QPointF(handle.x() + 4, handle.y() - 4), QPointF(handle.x(), handle.y()))
                painter.drawLine(QPointF(handle.x(), handle.y()), QPointF(handle.x() + 4, handle.y() + 4))
            else:
                painter.drawLine(QPointF(handle.x() - 4, handle.y() - 4), QPointF(handle.x(), handle.y()))
                painter.drawLine(QPointF(handle.x(), handle.y()), QPointF(handle.x() + 4, handle.y() + 4))
                painter.drawLine(QPointF(handle.x() - 4, handle.y() + 4), QPointF(handle.x(), handle.y()))
                painter.drawLine(QPointF(handle.x(), handle.y()), QPointF(handle.x() + 4, handle.y() - 4))

        if self.guides:
            painter.setPen(QPen(QColor('#28b7ff'), 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            for feature in self.features:
                if 'members' in feature:
                    from .group_guides import draw_group
                    color='#7949b8' if feature.get('hard') else feature['color']
                    draw_group(painter,feature['members'],feature['geometry_type'],rect,color,'G'+str(feature['group_id']),fill=False)
                    continue
                if feature.get('regions'):
                    painter.setPen(QPen(QColor(feature.get('color','#28b7ff')),2))
                    for region in feature['regions']:
                        for ring in region:
                            painter.drawPolygon(QPolygonF([QPointF(rect.x()+pt[0]*rect.width()/1000,
                                rect.y()+pt[1]*rect.height()/1000) for pt in ring]))
                    if feature.get('anchor'):
                        x,y=feature['anchor']
                        painter.drawText(QPointF(rect.x()+x*rect.width()/1000,rect.y()+y*rect.height()/1000),
                                         'A'+str(feature['area_id']))
                    painter.setPen(QPen(QColor('#28b7ff'),2))
                    continue
                points = feature.get('points', [])
                if not points:
                    continue
                polygon = QPolygonF([QPointF(rect.x() + point[0] * rect.width() / 1000,
                                             rect.y() + point[1] * rect.height() / 1000)
                                     for point in points])
                if feature.get('kind') == 'line':
                    painter.drawPolyline(polygon)
                elif len(points) >= 3:
                    painter.drawPolygon(polygon)

        if rect.intersects(QRectF(self.rect())):
            if self.mode in (0, 1):
                self._pill(painter, QRectF(rect.x() + 12, rect.y() + 12, 86, 28),
                           'BEFORE', '#ffffff')
            if self.mode in (0, 2):
                self._pill(painter, QRectF(rect.right() - 98, rect.y() + 12, 86, 28),
                           'AFTER', '#ffffff')
        painter.setPen(QPen(QColor('#5b6b75'), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(rect)
        painter.end()

    def set_split(self, fraction):
        self.split = max(0., min(1., float(fraction)))
        if self.split_callback is not None:
            self.split_callback(round(self.split * 100))
        self.update()

    def zoom_by(self, factor):
        self.zoom = max(1., min(12., self.zoom * factor))
        self.update()

    def wheelEvent(self, event):
        self.zoom_by(1.2 if event.angleDelta().y() > 0 else 1 / 1.2)

    def mousePressEvent(self, event):
        rect = self.image_rect()
        if self.mode == 0 and rect.contains(QPointF(event.pos())):
            distance = (abs(event.x() - (rect.x() + rect.width() * self.split))
                        if not self.vertical else
                        abs(event.y() - (rect.y() + rect.height() * self.split)))
            if distance <= 18:
                self.drag_split = True
                return
        self.last = event.pos()

    def mouseMoveEvent(self, event):
        rect = self.image_rect()
        if self.drag_split and rect.width() > 0 and rect.height() > 0:
            fraction = ((event.y() - rect.y()) / rect.height() if self.vertical
                        else (event.x() - rect.x()) / rect.width())
            self.set_split(fraction)
        elif self.last is not None:
            self.pan += QPointF(event.pos() - self.last)
            self.last = event.pos()
            self.update()

    def mouseReleaseEvent(self, event):
        self.last = None
        self.drag_split = False

    def fit(self):
        self.zoom = 1.
        self.pan = QPointF()
        self.update()


def compare(parent, before, after, features):
    dialog = QDialog(parent)
    dialog.setWindowTitle('AI Designer · Before / After')
    dialog.setMinimumSize(860, 620)
    dialog.resize(1160, 780)
    dialog.setStyleSheet('''
        QDialog { background: #f2f5f7; color: #23313a; }
        QLabel#heading { color: #182b36; font-size: 17px; font-weight: 700; }
        QLabel#subheading { color: #60717b; font-size: 11px; }
        QFrame#toolbar { background: #ffffff; border: 1px solid #dce4e8; border-radius: 10px; }
        QComboBox, QPushButton, QCheckBox { min-height: 28px; padding: 3px 9px; }
        QPushButton { background: #ffffff; border: 1px solid #cad5db; border-radius: 6px; }
        QPushButton:hover { background: #edf4f7; border-color: #9eb4bf; }
        QSlider::groove:horizontal { height: 6px; background: #d3dee3; border-radius: 3px; }
        QSlider::sub-page:horizontal { background: #2b809b; border-radius: 3px; }
        QSlider::handle:horizontal { background: #ffffff; border: 2px solid #237d99; width: 18px; margin: -7px 0; border-radius: 10px; }
    ''')
    layout = QVBoxLayout(dialog)
    layout.setContentsMargins(14, 14, 14, 14)
    layout.setSpacing(10)

    header = QHBoxLayout()
    title_col = QVBoxLayout()
    heading = QLabel('Before / After comparison')
    heading.setObjectName('heading')
    subheading = QLabel('Synchronized zoom and pan · Drag the divider to compare aligned pixels')
    subheading.setObjectName('subheading')
    title_col.addWidget(heading)
    title_col.addWidget(subheading)
    header.addLayout(title_col)
    header.addStretch(1)
    layout.addLayout(header)

    canvas = Canvas(before, after, features)
    layout.addWidget(canvas, 1)

    toolbar = QFrame()
    toolbar.setObjectName('toolbar')
    controls = QHBoxLayout(toolbar)
    controls.setContentsMargins(10, 7, 10, 7)
    controls.setSpacing(8)
    mode = QComboBox()
    mode.addItems(['Compare', 'Before only', 'After only'])
    mode.currentIndexChanged.connect(lambda value: (setattr(canvas, 'mode', value), canvas.update()))
    controls.addWidget(QLabel('View'))
    controls.addWidget(mode)
    orientation = QComboBox()
    orientation.addItems(['Left / Right', 'Top / Bottom'])
    orientation.currentIndexChanged.connect(lambda value: (setattr(canvas, 'vertical', value == 1), canvas.update()))
    controls.addWidget(QLabel('Split'))
    controls.addWidget(orientation)
    guides = QCheckBox('Review selections')
    guides.toggled.connect(lambda value: (setattr(canvas, 'guides', value), canvas.update()))
    controls.addWidget(guides)
    controls.addStretch(1)
    zoom_out = QPushButton('−')
    zoom_out.setToolTip('Zoom out')
    zoom_out.clicked.connect(lambda: canvas.zoom_by(1 / 1.2))
    controls.addWidget(zoom_out)
    zoom_in = QPushButton('+')
    zoom_in.setToolTip('Zoom in')
    zoom_in.clicked.connect(lambda: canvas.zoom_by(1.2))
    controls.addWidget(zoom_in)
    fit = QPushButton('Fit')
    fit.clicked.connect(canvas.fit)
    controls.addWidget(fit)
    layout.addWidget(toolbar)

    slider_row = QHBoxLayout()
    slider_row.addWidget(QLabel('Before'))
    slider = QSlider(Qt.Orientation.Horizontal)
    slider.setRange(0, 100)
    slider.setValue(50)
    slider.valueChanged.connect(lambda value: canvas.set_split(value / 100.))
    canvas.split_callback = slider.setValue
    slider_row.addWidget(slider, 1)
    slider_row.addWidget(QLabel('After'))
    layout.addLayout(slider_row)

    footer = QHBoxLayout()
    footer.addWidget(QLabel('Scroll to zoom · Drag the image to pan · Drag the divider handle to change the split'))
    footer.addStretch(1)
    close = QPushButton('Close')
    close.clicked.connect(dialog.accept)
    footer.addWidget(close)
    layout.addLayout(footer)
    dialog.exec()
