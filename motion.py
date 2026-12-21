"""Local Motion animation and MP4 rendering; no OpenAI calls or credits."""
from .qt_compat import string_field_type
import math, json, shutil, os, sys, tempfile, glob
from qgis.PyQt.QtWidgets import QMenu
from qgis.PyQt.QtCore import Qt, QPointF, QRectF, QTimer, QProcess, QByteArray, QSettings
from qgis.PyQt.QtGui import QPainter, QColor, QPen, QImage, QPolygonF
from qgis.PyQt.QtWidgets import (QDialog,QWidget,QVBoxLayout,QHBoxLayout,QFormLayout,QPushButton,QComboBox,QSpinBox,QDoubleSpinBox,QLineEdit,QCheckBox,QSlider,QLabel,QFileDialog,QMessageBox,QInputDialog,QListWidget,QDialogButtonBox,QSplitter)
from qgis.core import QgsGeometry, QgsPointXY, QgsCoordinateTransform,QgsCoordinateReferenceSystem,QgsProject,QgsVectorLayer,QgsFeature
from .vector_import import layers,traces
TYPES={'Person':(0.55,0.7,5),'Car':(1.8,4.4,30),'Bicycle':(.65,1.8,15),'Bus':(2.5,12,25),'Truck':(2.5,8,25)}
# Photorealistic top-down sprite footprints (metres), matched to source proportions.
REALISTIC_DIMS={'Person':(.70,1.40),'Car':(1.90,4.10),'Bicycle':(.65,2.35),'Bus':(2.80,8.00),'Truck':(2.90,6.80)}

class RouteList(QListWidget):
    currentIndexChanged = property(lambda self: self.currentRowChanged)
    def currentIndex(self): return self.currentRow()
    def setCurrentIndex(self,i): self.setCurrentRow(i)
    def setItemText(self,i,text): self.item(i).setText(text)

class Motion(QDialog):
    def __init__(self,parent,image,bounds,crs,features,panel,composition_id=None):
        super().__init__(parent); self.setWindowTitle('AI Designer Motion'); self.panel=panel; self.composition_id=composition_id or ''; self.assets={}; self.approved=None; self.image=image; self.bounds=bounds; self.crs=crs; self.routes=[]; self.draft=[]; self.t=0.; self.zoom=1.; self.pan=QPointF(); self.proc=None; self.validator=None; self.export_timer=None; self.export_temp=None; self.export_cancelled=False; self.export_log=[]; self.export_routes_snapshot=None; self.export_assets_snapshot=None; self.frame=0; self.loading=False
        center=QgsCoordinateTransform(crs,QgsCoordinateReferenceSystem('EPSG:4326'),QgsProject.instance()).transform(bounds.center()); local=QgsCoordinateReferenceSystem.fromProj(f'+proj=aeqd +lat_0={center.y()} +lon_0={center.x()} +datum=WGS84 +units=m +no_defs'); self.tx=QgsCoordinateTransform(crs,local,QgsProject.instance()); self.back=QgsCoordinateTransform(local,crs,QgsProject.instance())
        layout=QVBoxLayout(self); split=QSplitter(Qt.Orientation.Horizontal); layout.addWidget(split,1)
        sidebar=QWidget(); side=QVBoxLayout(sidebar); split.addWidget(sidebar)
        side.addWidget(QLabel('Routes')); self.pick=RouteList(); side.addWidget(self.pick,1); self.pick.currentIndexChanged.connect(self.load)
        self.pick.itemDoubleClicked.connect(lambda *_: self.edit_route())
        self.add_btn=self.button(side,'+ Add Route',self.draw)
        self.add_btn.setStyleSheet('background:#13796c;color:white;border-radius:5px;padding:8px;font-weight:bold')
        self.next_btn=self.button(side,'Configure route →',self.finish)
        self.cancel_btn=self.button(side,'Cancel drawing',self.cancel_drawing)
        self.next_btn.hide(); self.cancel_btn.hide()
        self.import_btn=self.button(side,'Import from layer',self.import_lines)
        row=QHBoxLayout(); side.addLayout(row)
        self.button(row,'Edit',self.edit_route)
        self.button(row,'Delete',self.delete)
        more=QPushButton('More'); row.addWidget(more); menu=QMenu(more); more.setMenu(menu)
        for label,fn in [('Set start point',lambda:self.mark('start')),('Set end point',lambda:self.mark('end')),('Duplicate',self.duplicate),('Reverse',self.reverse),('Fit map',self.fit),('Save session',self.save_session),('Open session',self.open_session),('Export routes',self.export_routes),('Configure FFmpeg',self.configure_ffmpeg)]:
            menu.addAction(label).triggered.connect(fn)
        self.canvas=Canvas(self); split.addWidget(self.canvas); split.setSizes([280,820])
        self.editor=QDialog(self); self.editor.setWindowTitle('Route settings'); el=QVBoxLayout(self.editor); form=QFormLayout(); el.addLayout(form); self.fields={}
        for key,label,values in [('name','Name',None),('kind','Object',list(TYPES)),('count','Count',(1,100)),('speed','km/h',(.1,150.)),('spacing','Spacing (m)',(0.,1000.)),('start','Start (s)',(0.,3600.)),('end','End (s)',(0.,3600.)),('size','Size multiplier',(.1,5.)),('behavior','At destination',['Stop','Disappear','Repeat','Return']),('active','Enabled',True),('style','Object style',['Artistic','Realistic'])]:
            if values is None: w=QLineEdit(); signal=w.textChanged
            elif isinstance(values,list): w=QComboBox(); w.addItems(values); signal=w.currentTextChanged
            elif isinstance(values,bool): w=QCheckBox(); signal=w.toggled
            else: w=QSpinBox() if isinstance(values[0],int) else QDoubleSpinBox(); w.setRange(*values); signal=w.valueChanged
            self.fields[key]=w; form.addRow(label,w)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText('Save Route')
        buttons.rejected.connect(self.editor.reject)
        buttons.accepted.connect(self.editor.accept); el.addWidget(buttons)
        self.legend=QLabel(); self.legend.setWordWrap(True); side.addWidget(self.legend)
        self.add_btn.setToolTip('Draw start, bends and destination, then Configure route and Save Route.')
        self.import_btn.setToolTip('Import line features from a QGIS vector layer; double-click a route to configure it.')
        bar=QHBoxLayout(); layout.addLayout(bar); self.duration=QSpinBox(); self.duration.setRange(1,3600); self.duration.setValue(20); bar.addWidget(QLabel('Duration (s)')); bar.addWidget(self.duration); self.duration.valueChanged.connect(self.duration_changed)
        self.timer=QTimer(self); self.timer.setInterval(33); self.timer.timeout.connect(self.tick)
        for label,fn in [('Play',self.play),('Pause',self.timer.stop),('Stop',self.stop),('Restart',self.restart),('Export to MP4',self.export_video)]: self.button(bar,label,fn)
        self.show_routes=QCheckBox('Show routes'); self.show_routes.setChecked(True); self.show_routes.toggled.connect(self.canvas.update); layout.addWidget(self.show_routes); self.timeline=QSlider(Qt.Orientation.Horizontal); self.timeline.setRange(0,20000); self.timeline.valueChanged.connect(self.seek); layout.addWidget(self.timeline); self.status=QLabel('0 / 20 s'); layout.addWidget(self.status)
        candidates=[]
        for f in features:
            if f.get('kind')!='line' or f.get('operation')=='Remove' or f.get('action')=='Remove':continue
            if 'members' in f:
                candidates.extend((m[0],f"{f['name']} {i+1}") for i,m in enumerate(f['members']))
            else:candidates.append((f['points'],f.get('name')))
        if len(candidates)>100:
            self.status.setText(f'{len(candidates)} saved paths; Motion supports 100 routes. Import a selected subset from a QGIS layer or draw new routes.')
        else:
            for points,name in candidates:self.add(points,name)
        self.update_legend()
        self.resize(1100,760)
    def button(self,layout,label,fn):
        b=QPushButton(label); layout.addWidget(b); b.clicked.connect(fn); return b
    def point(self,v): return QgsPointXY(self.bounds.xMinimum()+v[0]*self.bounds.width()/1000,self.bounds.yMaximum()-v[1]*self.bounds.height()/1000)
    def normal(self,p): return ((p.x()-self.bounds.xMinimum())/self.bounds.width()*1000,(self.bounds.yMaximum()-p.y())/self.bounds.height()*1000)
    def add(self,points,name=None):
        if len(points)<2:return
        self.routes.append(dict(points=points,name=name or f'Path {len(self.routes)+1}',kind='Person',count=1,speed=5.,spacing=3.,start=0.,end=0.,size=1.,behavior='Repeat',active=True,style='Artistic')); self.refresh(len(self.routes)-1)
    def refresh(self,i=0):
        self.pick.blockSignals(True); self.pick.clear(); self.pick.addItems([self.route_label(r) for r in self.routes]); self.pick.setCurrentIndex(min(i,len(self.routes)-1)); self.pick.blockSignals(False); self.load(self.pick.currentIndex()); self.update_legend(); self.canvas.update()
    def load(self,i):
        self.loading=True
        for k,w in self.fields.items():
            w.setEnabled(i>=0)
            if i<0:continue
            v=self.routes[i].get(k,'Artistic')
            if isinstance(w,QLineEdit):w.setText(v)
            elif isinstance(w,QComboBox):w.setCurrentText(v)
            elif isinstance(w,QCheckBox):w.setChecked(v)
            else:w.setValue(v)
        self.loading=False
    def save_fields(self,*args):
        i=self.pick.currentIndex()
        if self.loading or i<0:return
        for k,w in self.fields.items(): self.routes[i][k]=w.text() if isinstance(w,QLineEdit) else w.currentText() if isinstance(w,QComboBox) else w.isChecked() if isinstance(w,QCheckBox) else w.value()
        self.pick.setItemText(i,self.route_label(self.routes[i])); self.update_legend(); self.canvas.update()
    def route_label(self,r): return f"{r['name']} · {r['kind']} × {r['count']} · {r.get('style','Artistic')}"
    def edit_route(self):
        i=self.pick.currentIndex()
        if i<0:return False
        self.timer.stop()
        self.load(i)
        if self.editor.exec():
            self.save_fields()
            return True
        self.load(i)
        return False
    def mark(self,which):
        if self.pick.currentIndex()>=0:
            self.canvas.marking=which; self.status.setText('Click on the selected route to set '+which+' point')
    def set_endpoint(self,v,which):
        i=self.pick.currentIndex()
        if i<0:return
        pts=self.routes[i]['points']; best=None
        for j,(a,b) in enumerate(zip(pts,pts[1:])):
            dx=b[0]-a[0]; dy=b[1]-a[1]; den=dx*dx+dy*dy
            if not den:continue
            t=max(0,min(1,((v[0]-a[0])*dx+(v[1]-a[1])*dy)/den)); q=[a[0]+t*dx,a[1]+t*dy]; d=math.hypot(v[0]-q[0],v[1]-q[1])
            if best is None or d<best[0]:best=(d,j,q)
        if best:
            _,j,q=best; new=[q]+pts[j+1:] if which=='start' else pts[:j+1]+[q]
            if len(new)>=2 and new[0]!=new[-1]:self.routes[i]['points']=new; self.canvas.update()
    def draw(self):
        self.stop(); self.draft=[]; self.canvas.marking=None; self.canvas.drawing=True
        self.show_routes.setChecked(True)
        self.add_btn.hide(); self.import_btn.hide(); self.next_btn.show(); self.cancel_btn.show()
        self.status.setText('Click the start, bends and destination. Then choose Configure route.')
        self.canvas.update()
    def cancel_drawing(self):
        self.canvas.drawing=False; self.draft=[]
        self.next_btn.hide(); self.cancel_btn.hide(); self.add_btn.show(); self.import_btn.show()
        self.seek(self.timeline.value())
    def finish(self):
        if len(set(map(tuple,self.draft)))<2:
            self.status.setText('Mark at least two distinct points.')
            return
        self.add(self.draft)
        self.cancel_drawing()
        if not self.edit_route():self.delete()
    def duplicate(self):
        i=self.pick.currentIndex()
        if i>=0: self.routes.append(dict(self.routes[i],name=self.routes[i]['name']+' copy',points=list(self.routes[i]['points']))); self.refresh(len(self.routes)-1)
    def delete(self):
        i=self.pick.currentIndex()
        if i>=0:self.routes.pop(i); self.refresh()
    def reverse(self):
        i=self.pick.currentIndex()
        if i>=0:self.routes[i]['points']=self.routes[i]['points'][::-1]; self.canvas.update()
    def fit(self):self.zoom=1.; self.pan=QPointF(); self.canvas.update()
    def import_lines(self):
        ls=[l for l in layers() if l.geometryType()==1]
        if not ls:return QMessageBox.information(self,'Motion','Load a line layer first.')
        name,ok=QInputDialog.getItem(self,'Import','Layer',[l.name() for l in ls],0,False)
        if not ok:return
        l=ls[[x.name() for x in ls].index(name)]
        try:
            items,skipped=traces(l,self.crs,self.bounds,QgsGeometry.fromRect(self.bounds),bool(l.selectedFeatureCount()),100)
            for _,pts in items:self.add(pts)
            if len(items)==1 and not self.edit_route(): self.delete()
            if skipped:QMessageBox.information(self,'Import',f'{skipped} geometries skipped.')
        except Exception as e:QMessageBox.warning(self,'Import',str(e))
    def update_legend(self):
        if hasattr(self,'legend'):
            self.legend.setText('A · Start    B · End\nDouble-click a route to edit. Play to preview; Export MP4 to save.' if self.routes else '1. Add Route or import a line.\n2. Mark start, bends and end.\n3. Configure and Save Route.\n4. Play or export your animation.')
        for i in range(len(self.routes)):
            self.pick.item(i).setForeground(QColor(['#147994','#9c7412','#b94d4d','#7152ad','#228566'][i%5]))
    def signature(self):
        return json.dumps([self.routes,self.duration.value()],sort_keys=True)
    def create_motion(self):
        if self.proc or self.validator:return
        from . import cloud
        import base64
        self.stop(); self.approved=None; self.assets={}
        try:
            if not self.routes: raise ValueError('Draw or import at least one route.')
            if not self.composition_id: raise ValueError('Create Motion from a composition generated by AI Designer in this QGIS session.')
            if not any(r.get('active',True) for r in self.routes): raise ValueError('Enable at least one route.')
            request=dict(routes=self.routes,duration=self.duration.value(),composition_id=self.composition_id)
            d=cloud.call(self.panel,'motion/prepare',request)
            for asset_key,variants in d['assets'].items():
                if ':' not in asset_key: raise ValueError('The Motion server returned an unsupported asset key.')
                style,kind=asset_key.split(':',1)
                if style not in ('Artistic','Realistic') or kind not in TYPES: raise ValueError('Unknown motion asset.')
                images=[QImage.fromData(base64.b64decode(v),'PNG') for v in variants]
                if not images or any(im.isNull() for im in images): raise ValueError('Invalid motion asset.')
                self.assets[asset_key]=images
            for route in self.routes:
                if route.get('active',True) and f"{route.get('style','Artistic')}:{route['kind']}" not in self.assets:
                    raise ValueError('Missing Motion assets for '+route.get('style','Artistic')+' '+route['kind']+'.')
            self.approved=self.signature(); self.timer.start(); self.canvas.update()
        except Exception as e: QMessageBox.warning(self,'Motion',str(e))
    def play(self):
        if self.canvas.drawing:
            self.status.setText('Save or cancel the new route before playing.')
            return
        if self.timeline.value()>=self.timeline.maximum(): self.stop()
        if self.approved!=self.signature(): return self.create_motion()
        self.timer.start()
    def duration_changed(self,v):self.timeline.setMaximum(v*1000)
    def seek(self,v):self.t=v/1000; self.status.setText(f'{self.t:.2f} / {self.duration.value()} s'); self.canvas.update()
    def tick(self):
        v=self.timeline.value()+33
        if v>=self.timeline.maximum():self.timer.stop()
        self.timeline.setValue(v)
    def stop(self):self.timer.stop(); self.timeline.setValue(0)
    def restart(self):self.stop(); self.play()
    def render(self,p,r,t,guides=False,routes=None,assets=None):
        routes = self.routes if routes is None else routes
        assets = self.assets if assets is None else assets
        p.setRenderHint(QPainter.RenderHint.Antialiasing); p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform); p.drawImage(r,self.image)
        def screen(v):return QPointF(r.x()+v[0]*r.width()/1000,r.y()+v[1]*r.height()/1000)
        for ri,route in enumerate(routes):
            pts=route['points']; poly=QPolygonF([screen(v) for v in pts]);
            if guides:
                color=QColor(['#35c9ff','#f4ce42','#f08080','#b28cff','#60d394'][ri%5]); p.setPen(QPen(color,2)); p.drawPolyline(poly)
                for v,label,c in [(pts[0],'A','#16834a'),(pts[-1],'B','#c33b35')]:
                    q=screen(v); p.setBrush(QColor(c)); p.setPen(QPen(QColor('white'),1)); p.drawEllipse(q,9,9); p.drawText(QRectF(q.x()-9,q.y()-9,18,18),Qt.AlignmentFlag.AlignCenter,label)
                p.setBrush(Qt.BrushStyle.NoBrush)
            asset_key=f"{route.get('style','Artistic')}:{route['kind']}"
            if asset_key not in assets or not route.get('active',True) or t<route['start'] or (route['end']>0 and t>route['end']):continue
            xy=[self.tx.transform(self.point(v)) for v in pts]; g=QgsGeometry.fromPolylineXY(xy); length=g.length()
            if length<=0:continue
            for i in range(route['count']):
                d=(t-route['start'])*route['speed']/3.6-i*route['spacing']; reverse=False
                if d<0:continue
                if d>length:
                    mode=route['behavior']
                    if mode=='Disappear':continue
                    if mode=='Repeat':d%=length
                    elif mode=='Return':d%=2*length; reverse=d>length; d=2*length-d if reverse else d
                    else:d=length
                a=g.interpolate(d).asPoint(); q=screen(self.normal(self.back.transform(QgsPointXY(a)))); angle=g.interpolateAngle(d)*180/math.pi+(180 if reverse else 0)
                # Derive pixel scale from a one-metre local offset. Keep each style's
                # footprint aspect ratio independent of the other routes' styles.
                q2=screen(self.normal(self.back.transform(QgsPointXY(a.x()+1,a.y())))); scale=math.hypot(q2.x()-q.x(),q2.y()-q.y())*route['size']
                if route.get('style','Artistic')=='Realistic': w,h=REALISTIC_DIMS[route['kind']]
                else: w,h,_=TYPES[route['kind']]
                scale=max(scale,3.0/max(w,.1)) if guides else scale
                p.save(); p.translate(q); p.rotate(angle); p.scale(scale,scale); variants=assets[asset_key]
                if route.get('style','Artistic')=='Realistic':
                    p.drawImage(QRectF(-w*.5,-h*.5,w,h),variants[i%len(variants)])
                else:
                    p.drawImage(QRectF(-w*.65,-h*.65,w*1.3,h*1.3),variants[i%len(variants)])
                p.restore()
        if guides and self.draft:p.setPen(QPen(QColor('yellow'),2)); p.drawPolyline(QPolygonF([screen(v) for v in self.draft]))
    def save_session(self):
        path,_=QFileDialog.getSaveFileName(self,'Save session','','JSON (*.json)')
        if path:
            with open(path,'w',encoding='utf8') as f:json.dump(dict(routes=self.routes,duration=self.duration.value(),crs=self.crs.toWkt(),bounds=self.bounds.toString()),f)
    def open_session(self):
        path,_=QFileDialog.getOpenFileName(self,'Open session','','JSON (*.json)')
        if not path:return
        try:
            with open(path,encoding='utf8') as f:d=json.load(f)
            if d['crs']!=self.crs.toWkt() or d['bounds']!=self.bounds.toString():raise ValueError('Session belongs to a different design extent.')
            for r in d['routes']:
                if (r['kind'] not in TYPES or r.get('style','Artistic') not in ('Artistic','Realistic') or
                    not 1<=r['count']<=100 or len(r['points'])<2 or
                    any(not 0<=v<=1000 for pt in r['points'] for v in pt)):
                    raise ValueError('Invalid route')
            self.routes=d['routes']; [r.setdefault('style','Artistic') for r in self.routes]; self.duration.setValue(d['duration']); self.refresh()
        except Exception as e:QMessageBox.warning(self,'Session',str(e))
    def export_routes(self):
        from qgis.core import QgsField,QgsVectorFileWriter
        from qgis.PyQt.QtCore import QVariant
        path,_=QFileDialog.getSaveFileName(self,'Export routes','','GeoPackage (*.gpkg)')
        if not path:return
        layer=QgsVectorLayer('LineString','Motion routes','memory'); layer.setCrs(self.crs); dp=layer.dataProvider(); dp.addAttributes([QgsField('name',string_field_type()),QgsField('object',string_field_type())]); layer.updateFields()
        for r in self.routes:
            f=QgsFeature(layer.fields()); f.setAttributes([r['name'],r['kind']]); f.setGeometry(QgsGeometry.fromPolylineXY([self.point(v) for v in r['points']])); dp.addFeatures([f])
        opts=QgsVectorFileWriter.SaveVectorOptions(); opts.driverName='GPKG'; result=QgsVectorFileWriter.writeAsVectorFormatV3(layer,path,QgsProject.instance().transformContext(),opts); QMessageBox.information(self,'Export',str(result[1]) if result[0] else 'Routes saved.')
    def _find_ffmpeg(self):
        settings=QSettings('LinkGeo','AIDesigner')
        saved=settings.value('ffmpeg_path','',type=str)
        candidates=[saved,os.environ.get('FFMPEG_PATH',''),shutil.which('ffmpeg')]
        if os.name=='nt':
            local=os.environ.get('LOCALAPPDATA','')
            if local:
                candidates.append(os.path.join(local,'Microsoft','WinGet','Links','ffmpeg.exe'))
                candidates.extend(glob.glob(os.path.join(glob.escape(local),'Microsoft','WinGet','Packages','Gyan.FFmpeg*','*','bin','ffmpeg.exe')))
            candidates.append(os.path.expanduser('~/scoop/shims/ffmpeg.exe'))
            roots=[os.environ.get('ProgramFiles','C:\\Program Files'),
                   os.environ.get('ProgramFiles(x86)','C:\\Program Files (x86)'),
                   os.environ.get('LOCALAPPDATA',''),os.environ.get('QGIS_PREFIX_PATH',''),
                   sys.prefix,'C:\\ffmpeg']
            for root in roots:
                if root:
                    candidates.extend([os.path.join(root,'ffmpeg','bin','ffmpeg.exe'),
                                       os.path.join(root,'bin','ffmpeg.exe'),
                                       os.path.join(root,'apps','ffmpeg','bin','ffmpeg.exe')])
            candidates.extend([r'C:\ffmpeg\bin\ffmpeg.exe',
                               r'C:\ProgramData\chocolatey\bin\ffmpeg.exe',
                               r'C:\ProgramData\chocolatey\lib\ffmpeg\tools\ffmpeg\bin\ffmpeg.exe'])
        else:
            candidates.extend(['/usr/bin/ffmpeg','/usr/local/bin/ffmpeg','/opt/homebrew/bin/ffmpeg'])
        for candidate in candidates:
            if candidate and os.path.isfile(candidate) and (os.name == 'nt' or os.access(candidate, os.X_OK)):
                return os.path.abspath(candidate)
        return ''

    def configure_ffmpeg(self):
        exe,_=QFileDialog.getOpenFileName(self,'Configure FFmpeg · select program','','FFmpeg (ffmpeg.exe ffmpeg)')
        if not exe:return
        if os.path.basename(exe).lower() not in ('ffmpeg','ffmpeg.exe') or not os.access(exe,os.X_OK):
            return QMessageBox.warning(self,'FFmpeg','Select the FFmpeg executable.')
        QSettings('LinkGeo','AIDesigner').setValue('ffmpeg_path',os.path.abspath(exe))

    def _encoder_setup(self):
        """No bundled or automatically installed executable. Explicit help
        for the user's own operating system and a local executable picker."""
        from qgis.PyQt.QtCore import QUrl
        from qgis.PyQt.QtGui import QDesktopServices
        dialog=QDialog(self);dialog.setWindowTitle('Install FFmpeg')
        layout=QVBoxLayout(dialog)
        title=QLabel('<b>MP4 export needs FFmpeg</b>');layout.addWidget(title)
        cmd=('winget install --id Gyan.FFmpeg -e' if os.name=='nt' else
             'brew install ffmpeg' if sys.platform=='darwin' else
             'Install FFmpeg using your distribution package manager (e.g. sudo apt install ffmpeg on Ubuntu).')
        note=QLabel('Install FFmpeg with H.264 (libx264) support once, then return to Motion. The encoder is a separate open-source program and is not included in AI Designer. No video is sent to a server.')
        note.setWordWrap(True);layout.addWidget(note)
        command=QLineEdit(cmd);command.setReadOnly(True);layout.addWidget(command)
        copy=QPushButton('Copy installation instructions')
        from qgis.PyQt.QtWidgets import QApplication
        copy.clicked.connect(lambda:QApplication.clipboard().setText(cmd));layout.addWidget(copy)
        link=QPushButton('Open official FFmpeg download page')
        link.clicked.connect(lambda:QDesktopServices.openUrl(QUrl('https://ffmpeg.org/download.html')));layout.addWidget(link)
        locate=QPushButton('Already installed? Locate FFmpeg')
        locate.clicked.connect(self.configure_ffmpeg);layout.addWidget(locate)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText('Check again')
        buttons.accepted.connect(dialog.accept);buttons.rejected.connect(dialog.reject);layout.addWidget(buttons)
        dialog.exec()
        return self._find_ffmpeg() if dialog.result()==QDialog.DialogCode.Accepted else ''

    def _supports_h264(self,exe):
        from qgis.PyQt.QtCore import QEventLoop
        probe=QProcess(self);probe.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        loop=QEventLoop();timeout=QTimer();timeout.setSingleShot(True)
        probe.finished.connect(loop.quit);probe.errorOccurred.connect(loop.quit)
        timeout.timeout.connect(loop.quit);timeout.start(6000)
        probe.start(exe,['-hide_banner','-encoders'])
        if probe.state()!=QProcess.ProcessState.NotRunning:loop.exec(QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)
        timeout.stop()
        if probe.state()!=QProcess.ProcessState.NotRunning:
            probe.kill();probe.waitForFinished(1000)
            probe.deleteLater();return False
        out=bytes(probe.readAllStandardOutput()).decode('utf-8','replace')
        ok=probe.exitCode()==0 and any('libx264' in line.split() for line in out.splitlines())
        probe.deleteLater()
        return ok

    def export_video(self):
        if self.proc or self.validator:return
        if self.canvas.drawing or self.approved!=self.signature():
            return QMessageBox.information(self,'Motion','Save your route and press Play once to verify the current composition before exporting.')
        self.timer.stop()
        exe=self._find_ffmpeg()
        if not exe:exe=self._encoder_setup()
        if not exe:return
        if not self._supports_h264(exe):
            QMessageBox.warning(self,'FFmpeg unavailable','The selected FFmpeg does not support libx264 or could not start. Install a compatible version or choose another executable in More → Configure FFmpeg.')
            return
        path,_=QFileDialog.getSaveFileName(self,'Save MP4 as',os.path.expanduser('~/AI-Designer-Motion.mp4'),'MP4 video (*.mp4)')
        if not path:return
        if not path.lower().endswith('.mp4'):path+='.mp4'
        dialog=QDialog(self); dialog.setWindowTitle('MP4 settings')
        form=QFormLayout(dialog); boxes=[]
        for title,items,index in [('Resolution',['720p','1080p','4K'],1),('FPS',['24','30','60'],1),('Quality',['High','Medium','Low'],0)]:
            box=QComboBox(); box.addItems(items); box.setCurrentIndex(index)
            form.addRow(title,box); boxes.append(box)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText('Export')
        buttons.accepted.connect(dialog.accept); buttons.rejected.connect(dialog.reject); form.addRow(buttons)
        if not dialog.exec():return
        res,fps,quality=[box.currentText() for box in boxes]
        if os.path.exists(path) and QMessageBox.question(self,'Replace MP4',
            'The selected file already exists. Replace it after the new export passes validation?',
            QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        folder=os.path.dirname(os.path.abspath(path)) or os.getcwd()
        if not os.path.isdir(folder) or not os.access(folder,os.W_OK):return QMessageBox.warning(self,'MP4','The destination folder does not exist or is not writable.')
        try:
            fd,temp=tempfile.mkstemp(suffix='.mp4',prefix='.motion-',dir=folder)
            os.close(fd)
        except OSError as exc:
            return QMessageBox.warning(self,'MP4',str(exc))
        self.stop(); self.ffmpeg=exe; self.fps=int(fps); self.total=self.duration.value()*self.fps
        self.frame=0; self.wh={'720p':(1280,720),'1080p':(1920,1080),'4K':(3840,2160)}[res]
        if self.image.height()>self.image.width():self.wh=self.wh[::-1]
        self.out=path; self.export_temp=temp; self.export_cancelled=False; self.export_log=[]
        self.export_routes_snapshot=json.loads(json.dumps(self.routes)); self.export_assets_snapshot={k:list(v) for k,v in self.assets.items()}
        from qgis.PyQt.QtWidgets import QProgressDialog
        self.progress=QProgressDialog('Rendering frames locally…','Cancel',0,self.total,self)
        self.progress.setWindowModality(Qt.WindowModality.NonModal); self.progress.setMinimumDuration(0)
        self.progress.setAutoClose(False); self.progress.setAutoReset(False)
        self.progress.canceled.connect(self.cancel_export); self.progress.show()
        self.proc=QProcess(self); self.proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.proc.readyReadStandardOutput.connect(self._collect_export_output)
        self.proc.finished.connect(self.export_done); self.proc.errorOccurred.connect(self.export_error)
        w,h=self.wh
        args=['-hide_banner','-loglevel','warning','-y','-f','rawvideo','-pixel_format','rgba',
              '-video_size',f'{w}x{h}','-framerate',str(self.fps),'-i','pipe:0','-an',
              '-c:v','libx264','-preset','medium','-crf',{'High':'18','Medium':'23','Low':'28'}[quality],
              '-pix_fmt','yuv420p','-movflags','+faststart','-r',str(self.fps),temp]
        self.proc.start(exe,args)
        self.export_timer=QTimer(self); self.export_timer.timeout.connect(self.export_step); self.export_timer.start(10)

    def _collect_export_output(self):
        process=self.proc or self.validator
        if not process:return
        try:
            data=bytes(process.readAllStandardOutput()).decode('utf-8','replace')
            if data:self.export_log.append(data[-3000:])
        except Exception:
            self.export_log.append("Could not read encoder diagnostic output.")
        self.export_log=self.export_log[-8:]

    def export_step(self):
        try:
            self.write_frame()
        except Exception as exc:
            self.export_log.append(str(exc))
            self.cancel_export()
            QMessageBox.warning(self,'MP4',str(exc))

    def write_frame(self):
        if not self.proc or self.proc.state()!=QProcess.ProcessState.Running or self.proc.bytesToWrite()>0:return
        if self.frame>=self.total:
            self.export_timer.stop(); self.progress.setLabelText('Finishing MP4…')
            self.proc.closeWriteChannel(); return
        w,h=self.wh
        im=QImage(w,h,QImage.Format.Format_RGBA8888); im.fill(QColor('black'))
        painter=QPainter(im)
        scale=min(w/self.image.width(),h/self.image.height()); iw=self.image.width()*scale; ih=self.image.height()*scale
        # guides=False: no route lines, endpoint markers or editing handles are exported.
        try:
            self.render(painter,QRectF((w-iw)/2,(h-ih)/2,iw,ih),self.frame/self.fps,False,
                        routes=self.export_routes_snapshot,assets=self.export_assets_snapshot)
        finally:
            painter.end()
        ptr=im.bits(); ptr.setsize(im.sizeInBytes())
        written=self.proc.write(QByteArray(bytes(ptr)))
        if written!=im.sizeInBytes():raise IOError('Incomplete video frame.')
        self.frame+=1; self.progress.setValue(self.frame)

    def cancel_export(self):
        if self.export_cancelled:return
        self.export_cancelled=True
        if self.export_timer:self.export_timer.stop()
        running=False
        for process in (self.proc,self.validator):
            if process and process.state()!=QProcess.ProcessState.NotRunning:
                process.kill(); running=True
        if not running:self._finish_export(False,'Export cancelled.',notify=False)

    def export_error(self,*args):
        process=self.proc or self.validator
        if self.export_cancelled:return
        if process and process.state()==QProcess.ProcessState.NotRunning:
            self._finish_export(False,'FFmpeg could not start or stopped unexpectedly.\n'+''.join(self.export_log)[-1200:])

    def export_done(self,code,status):
        if not self.proc:return
        if self.export_cancelled:
            self._finish_export(False,'Export cancelled.',notify=False); return
        if code!=0 or self.frame!=self.total:
            self._finish_export(False,'FFmpeg failed while encoding the MP4.\n'+''.join(self.export_log)[-1200:]); return
        self.proc.deleteLater(); self.proc=None
        self.progress.setLabelText('Verifying MP4 playback…')
        self.progress.setMaximum(self.total+1); self.progress.setValue(self.total)
        self.validator=QProcess(self); self.validator.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.validator.readyReadStandardOutput.connect(self._collect_export_output)
        self.validator.finished.connect(self._validation_done); self.validator.errorOccurred.connect(self.export_error)
        # Decode the entire output as a validation pass; this checks the container,
        # video stream and frame readability rather than merely trusting exit code
        # from the encoder.
        self.validator.start(self.ffmpeg,['-hide_banner','-v','error','-xerror','-i',self.export_temp,'-f','null','-'])

    def _validation_done(self,code,status):
        if not self.validator:return
        if self.export_cancelled:
            self._finish_export(False,'Export cancelled.',notify=False); return
        if code!=0 or not os.path.isfile(self.export_temp) or os.path.getsize(self.export_temp)<1024:
            self._finish_export(False,'The MP4 did not pass the playback validation step.\n'+''.join(self.export_log)[-1200:]); return
        try:
            os.replace(self.export_temp,self.out)
        except OSError as exc:
            self._finish_export(False,'Validated MP4 could not be moved to the selected destination: '+str(exc)); return
        self.progress.setValue(self.total+1)
        self._finish_export(True,'MP4 exported and playback-checked:\n'+self.out)

    def _finish_export(self,success,message,notify=True):
        if self.export_timer:self.export_timer.stop(); self.export_timer.deleteLater(); self.export_timer=None
        for name in ('proc','validator'):
            process=getattr(self,name,None)
            if process:
                if process.state()!=QProcess.ProcessState.NotRunning:process.kill()
                process.deleteLater(); setattr(self,name,None)
        if hasattr(self,'progress') and self.progress:
            self.progress.blockSignals(True); self.progress.hide(); self.progress.deleteLater(); self.progress=None
        temp=self.export_temp; self.export_temp=None
        if temp and os.path.exists(temp):
            try:os.remove(temp)
            except OSError:pass
        self.export_cancelled=False; self.export_routes_snapshot=None; self.export_assets_snapshot=None
        if notify:QMessageBox.information(self,'MP4',message) if success else QMessageBox.warning(self,'MP4',message)

    def reject(self):
        self.timer.stop()
        if self.proc or self.validator:self.cancel_export(); return
        super().reject()

class Canvas(QWidget):
    def __init__(self,m):super().__init__(); self.m=m; self.drawing=False; self.marking=None; self.last=None; self.setMinimumSize(500,250)
    def rect_image(self):
        m=self.m; s=min(self.width()/m.image.width(),self.height()/m.image.height())*m.zoom; w=m.image.width()*s; h=m.image.height()*s; return QRectF((self.width()-w)/2+m.pan.x(),(self.height()-h)/2+m.pan.y(),w,h)
    def paintEvent(self,e):
        p=QPainter(self); p.fillRect(self.rect(),QColor('#22282d')); self.m.render(p,self.rect_image(),self.m.t,self.m.show_routes.isChecked()); p.end()
    def mousePressEvent(self,e):
        r=self.rect_image()
        if self.marking and e.button()==Qt.MouseButton.LeftButton and r.contains(QPointF(e.pos())):
            self.m.set_endpoint([(e.x()-r.x())/r.width()*1000,(e.y()-r.y())/r.height()*1000],self.marking); self.marking=None; self.update(); return
        if self.drawing and e.button()==Qt.MouseButton.LeftButton and r.contains(QPointF(e.pos())):self.m.draft.append([(e.x()-r.x())/r.width()*1000,(e.y()-r.y())/r.height()*1000]); self.update()
        else:self.last=e.pos()
    def mouseMoveEvent(self,e):
        if self.last is not None:self.m.pan+=QPointF(e.pos()-self.last); self.last=e.pos(); self.update()
    def mouseReleaseEvent(self,e):self.last=None
    def wheelEvent(self,e):self.m.zoom=max(1,min(15,self.m.zoom*(1.2 if e.angleDelta().y()>0 else 1/1.2))); self.update()

def open_motion(parent,p,image,bounds,crs,features,composition_id=None):
    if not composition_id:
        return QMessageBox.information(parent,'AI Designer Motion','Generate a new AI Designer composition in this session to authorize Motion on the server.')
    from . import cloud
    try: cloud.check(p)
    except Exception as e: return QMessageBox.warning(parent,'AI Designer Motion',str(e))
    if getattr(p,'agent_plan',None) not in ('Trial','Pro','Pro Plus'):return QMessageBox.information(parent,'AI Designer Motion','Check your Designer license.')
    Motion(parent,image,bounds,crs,features,p,composition_id).exec()

def open_latest(p):
    data=getattr(p,'motion_design',None)
    try:
        # Stored local versions remain authorized only through their actual
        # server job ID. Restoring a version never bypasses the backend.
        from . import design_history as dh
        ident=getattr(p,'edit_design_id',None) or getattr(p,'motion_layer_id',None)
        layer=p.project.mapLayer(ident) if ident and hasattr(p,'project') else None
        if layer is not None and layer.customProperty(dh.KEY,''):
            path,record,v=dh.context(p,layer)
            b,crs,_,_=dh.grid(record)
            data=(dh.view(path,record,v),b,crs,v.get('features',[]),v['job'])
        elif not data and hasattr(p,'project'):
            choices=[l for l in dh.layers(p) if l.customProperty(dh.KEY,'')]
            if choices:
                if len(choices)==1:layer=choices[0]
                else:
                    names=[f'{i+1}. {l.name()}' for i,l in enumerate(choices)]
                    label,ok=QInputDialog.getItem(p.dock,'AI Designer Motion','Composition',names,0,False)
                    if not ok:return
                    layer=choices[names.index(label)]
                path,record,v=dh.context(p,layer);b,crs,_,_=dh.grid(record)
                data=(dh.view(path,record,v),b,crs,v.get('features',[]),v['job'])
    except (ValueError,OSError,RuntimeError,KeyError,TypeError) as exc:
        return QMessageBox.warning(p.dock,'AI Designer Motion',str(exc))
    if not data:return QMessageBox.information(p.dock,'AI Designer Motion','Generate or restore an AI Designer composition first.')
    if len(data)==4:data=tuple(data)+(None,)
    open_motion(p.dock,p,*data)
