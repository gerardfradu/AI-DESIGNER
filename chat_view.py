"""Selectable, responsive chat messages rendered using native Qt widgets."""
from html import escape
from qgis.PyQt.QtCore import Qt,QTimer,QPointF
from qgis.PyQt.QtGui import QPixmap,QPainter,QImage
from qgis.PyQt.QtWidgets import QScrollArea,QWidget,QLabel,QHBoxLayout,QVBoxLayout,QSizePolicy
from .image_arrays import pixels,write_pixels

class ChatFeed(QScrollArea):
    def __init__(self,parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QScrollArea.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setStyleSheet('QScrollArea#designerChat, QWidget#designerChatBody {background:#f5f7f5;border:0;}')
        self.setObjectName('designerChat')
        body=QWidget()
        body.setObjectName('designerChatBody')
        self.messages=QVBoxLayout(body)
        self.messages.setContentsMargins(2,8,2,8)
        self.messages.setSpacing(12)
        self.messages.addStretch(1)
        self.setWidget(body)
        self.bubbles=[]
        self.verticalScrollBar().rangeChanged.connect(self._range_changed)
        self._delivery_pending=False
        self.verticalScrollBar().sliderPressed.connect(self.stop_following)

    def clear(self):
        self._delivery_pending=False
        self.bubbles.clear()
        while self.messages.count()>1:
            row=self.messages.takeAt(0).widget()
            if row:
                row.hide()
                row.deleteLater()
        self.verticalScrollBar().setValue(0)

    def stop_following(self):
        self._delivery_pending=False

    def wheelEvent(self,event):
        self.stop_following()
        super().wheelEvent(event)

    def keyPressEvent(self,event):
        self.stop_following()
        super().keyPressEvent(event)

    def append_message(self,message,user=False,heading=None,follow=True):
        row=QWidget()
        layout=QHBoxLayout(row)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(0)
        bubble=QLabel(message,row)
        bubble.setTextFormat(Qt.TextFormat.PlainText)
        if heading:
            bubble.setTextFormat(Qt.TextFormat.RichText)
            body=escape(message).replace('\n','<br/>')
            bubble.setText(f'<b style="color:#175b45">{escape(heading)}</b><br/>{body}')
            bubble.setProperty('plainMessage',heading+'\n'+message)
        bubble.setWordWrap(True)
        bubble.setAlignment(Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
        bubble.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse|Qt.TextInteractionFlag.TextSelectableByKeyboard)
        bubble.setSizePolicy(QSizePolicy.Policy.Fixed,QSizePolicy.Policy.Preferred)
        bubble.setStyleSheet('QLabel {color:#202722;background:%s;border:1px solid %s;'
                             'border-radius:15px;padding:10px 13px;font-size:15px;}' %
                             (('#e4efe9','#d5e5dc') if user else ('#ffffff','#d6e0d9')))
        if user:layout.addStretch(1)
        layout.addWidget(bubble,0,Qt.AlignmentFlag.AlignTop)
        if not user:layout.addStretch(1)
        self.messages.insertWidget(self.messages.count()-1,row)
        self.bubbles.append((bubble,bool(user)))
        self._fit()
        if follow:
            self._delivery_pending=True
            QTimer.singleShot(0,self._follow_if_pending)

    def _fit(self):
        available=max(40,self.viewport().width()-self.messages.contentsMargins().left()-self.messages.contentsMargins().right()-2)
        for bubble,user in self.bubbles:
            if user:
                natural=max([bubble.fontMetrics().horizontalAdvance(line) for line in bubble.text().splitlines()] or [0])+30
                width=min(max(54,natural),max(40,int(available*.76)))
            else:
                width=available
            if bubble.width()!=width:
                bubble.setFixedWidth(width)
                bubble.updateGeometry()
            height=max(bubble.sizeHint().height() if not bubble.wordWrap() else 0,bubble.heightForWidth(width),36)
            bubble.setMinimumHeight(height)
            bubble.parentWidget().setMinimumHeight(height)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'messages'):self._fit()

    def _range_changed(self,*args):
        if self._delivery_pending:self.scroll_to_bottom()

    def _follow_if_pending(self):
        if self._delivery_pending:self.scroll_to_bottom()

    def scroll_to_bottom(self):
        self.verticalScrollBar().setValue(self.verticalScrollBar().maximum())

    def toPlainText(self):
        return '\n'.join(bubble.property('plainMessage') or bubble.text() for bubble,_ in self.bubbles)

def logo_source(path):
    img=QImage(path)
    edge=round(img.width()*.118)
    return img.copy(edge,edge,img.width()-2*edge,img.height()-2*edge)

def sharp_logo(source,n):
    import numpy as np
    img=source.scaled(n,n,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation).convertToFormat(QImage.Format.Format_RGB32)
    if img.isNull():return img
    data=pixels(img)
    a=data[:,:,:3].astype(np.int16)
    pad=np.pad(a,((1,1),(1,1),(0,0)),mode='edge')
    avg=(pad[1:-1,:-2]+pad[1:-1,2:]+pad[:-2,1:-1]+pad[2:,1:-1])//4
    data[:,:,:3]=np.clip(a+(a-avg)//2,0,255)
    write_pixels(img,data)
    return img

def brand_icon(path):
    from qgis.PyQt.QtGui import QIcon
    icon=QIcon()
    source=logo_source(path) if path.endswith("/logo.png") or path.endswith("\\logo.png") else QImage(path)
    for n in (16,20,24,28,32,36,40,48,64,96,128,256):
        icon.addPixmap(QPixmap.fromImage(sharp_logo(source,n)))
    return icon

class CrispPicture(QWidget):
    """Render the full-resolution original directly at the display's pixel density."""
    def __init__(self,path,width,height,parent=None):
        super().__init__(parent)
        self.logo=path.endswith("logo.png")
        self.source=logo_source(path) if self.logo else QImage(path)
        self.rendered=None
        self.render_key=None
        self.setFixedSize(width,height)
        self.setAccessibleName('LinkGeo Designer logo')

    def paintEvent(self,event):
        if self.source.isNull():return
        dpr=self.devicePixelRatioF()
        key=(self.width(),self.height(),dpr)
        if key!=self.render_key:
            image=self.source.scaled(max(1,round(self.width()*dpr)),
                                     max(1,round(self.height()*dpr)),Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation)
            if self.logo:image=sharp_logo(self.source,max(1,round(min(self.width(),self.height())*dpr)))
            self.rendered=QPixmap.fromImage(image)
            self.rendered.setDevicePixelRatio(dpr)
            self.render_key=key
        painter=QPainter(self)
        w=self.rendered.width()/dpr
        h=self.rendered.height()/dpr
        painter.drawPixmap(QPointF((self.width()-w)/2,(self.height()-h)/2),self.rendered)
        painter.end()
