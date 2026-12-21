import math
from qgis.PyQt.QtCore import Qt,QPointF
from qgis.PyQt.QtGui import QPixmap,QPainter,QColor,QPen,QPolygonF
from qgis.PyQt.QtWidgets import (QDialog,QLabel,QPushButton,QComboBox,QVBoxLayout,QHBoxLayout,QDoubleSpinBox,QDialogButtonBox,QApplication,QMessageBox,QLineEdit,QCheckBox)
from qgis.core import QgsGeometry as G,QgsPointXY
from .image_arrays import pixels,write_pixels
from . import cloud
from .edit_feedback import stage
from .review_semantics import contract_operation,feature_instruction,infer_action,requests_site_design,suggested_names
from .payload_validation import MAX_REVIEW_SELECTIONS, inspection_prompt as _inspection_prompt


class ReviewCanvas(QLabel):
 def __init__(self,parent=None):
  super().__init__(parent)
  self.zoom=1.0;self.pan=QPointF();self._drag=None;self.pan_enabled=False
  self.on_click=None;self.on_move=None;self.on_release=None
  self.setMouseTracking(True)
 def _origin(self):
  pix=self.pixmap()
  if pix is None:return QPointF()
  return QPointF((self.width()-pix.width()*self.zoom)/2+self.pan.x(),
                 (self.height()-pix.height()*self.zoom)/2+self.pan.y())
 def source_position(self,point):
  pix=self.pixmap()
  if pix is None or pix.width()<=0 or pix.height()<=0:return None
  origin=self._origin()
  x=(point.x()-origin.x())/self.zoom
  y=(point.y()-origin.y())/self.zoom
  if x<0 or y<0 or x>pix.width() or y>pix.height():return None
  return [x*1000/pix.width(),y*1000/pix.height()]
 def set_zoom(self,value,anchor=None):
  pix=self.pixmap()
  if pix is None:return
  old=self.zoom;new=max(.25,min(5.0,float(value)))
  if anchor is not None:
   origin=self._origin()
   sx=(anchor.x()-origin.x())/old;sy=(anchor.y()-origin.y())/old
   centered=QPointF((self.width()-pix.width()*new)/2,
                    (self.height()-pix.height()*new)/2)
   self.pan=QPointF(anchor.x()-sx*new-centered.x(),
                    anchor.y()-sy*new-centered.y())
  self.zoom=new;self.update()
 def fit(self):
  self.zoom=1.0;self.pan=QPointF();self.update()
 def zoom_in(self):self.set_zoom(self.zoom*1.25)
 def zoom_out(self):self.set_zoom(self.zoom/1.25)
 def wheelEvent(self,event):
  self.set_zoom(self.zoom*(1.2 if event.angleDelta().y()>0 else 1/1.2),event.pos())
  event.accept()
 def paintEvent(self,event):
  pix=self.pixmap()
  if pix is None:return
  painter=QPainter(self);painter.fillRect(self.rect(),QColor('#20252b'))
  origin=self._origin()
  painter.translate(origin);painter.scale(self.zoom,self.zoom)
  painter.drawPixmap(0,0,pix);painter.end()
 def mousePressEvent(self,event):
  if event.button() in (Qt.MouseButton.RightButton,Qt.MouseButton.MiddleButton) or (event.button()==Qt.MouseButton.LeftButton and self.pan_enabled):
   self._drag=event.pos();self.setCursor(Qt.CursorShape.ClosedHandCursor);event.accept();return
  if event.button()==Qt.MouseButton.LeftButton and self.on_click:
   self.on_click(event);event.accept();return
  super().mousePressEvent(event)
 def mouseMoveEvent(self,event):
  if self._drag is not None:
   delta=event.pos()-self._drag;self.pan+=QPointF(delta);self._drag=event.pos();self.update()
  elif event.buttons()&Qt.MouseButton.LeftButton and self.on_move:
   self.on_move(event)
  else:super().mouseMoveEvent(event)
 def mouseReleaseEvent(self,event):
  if self._drag is not None:
   self._drag=None;self.setCursor(Qt.CursorShape.OpenHandCursor if self.pan_enabled else Qt.CursorShape.CrossCursor);event.accept();return
  if event.button()==Qt.MouseButton.LeftButton and self.on_release:self.on_release(event)
  super().mouseReleaseEvent(event)


def _trace(value,minimum=2,maximum=128):
 if isinstance(value,dict):value=value.get('points',[])
 if not isinstance(value,(list,tuple)) or not minimum<=len(value)<=maximum:return []
 points=[]
 for point in value:
  if not isinstance(point,(list,tuple)) or len(point)<2:return []
  try:x,y=float(point[0]),float(point[1])
  except (TypeError,ValueError):return []
  if not 0<=x<=1000 or not 0<=y<=1000:return []
  points.append([x,y])
 return points


def protected_shape(b,pts,width=None):
 vertices=[QgsPointXY(b.xMinimum()+x*b.width()/1000,b.yMaximum()-y*b.height()/1000) for x,y in pts]
 if width is not None:
  if len(vertices)<2:raise ValueError('Trace the road first.')
  shape=G.fromPolylineXY(vertices).buffer(width/2,16)
 else:
  if len(vertices)<3:raise ValueError('Click at least three corners.')
  shape=G.fromPolygonXY([vertices+[vertices[0]]])
 if shape.isEmpty() or not shape.isGeosValid() or shape.area()<=0:raise ValueError('Invalid outline. Undo a point and try again.')
 return shape

def editable(g,locks):
 zone=G(g)
 for shape in locks:
  zone=zone.difference(shape)
  if zone.isNull() or zone.isEmpty() or zone.area()<=0 or not zone.isGeosValid():
   raise ValueError('Protection leaves no valid editable area. Undo the last lock.')
 return zone


def restrict(g,b,target,route,how,width,extra=()):
 def point(pair):return QgsPointXY(b.xMinimum()+pair[0]*b.width()/1000,b.yMaximum()-pair[1]*b.height()/1000)
 if target and not g.intersects(G.fromPointXY(point(target[0]))):raise ValueError('Place the target inside the bright area or clear it.')
 if how==1:
  if not target:raise ValueError('Mark the object first.')
  g=g.intersection(G.fromPointXY(point(target[0])).buffer(width/2,24))
 if how==2:
  paths=[r for r in [route,*extra] if r]
  if not paths or any(len(r)<2 for r in paths):raise ValueError('Mark two points on each route or clear the unfinished route.')
  strips=[protected_shape(b,r,width) for r in paths]
  if any(g.intersection(s).area()<=0 for s in strips):raise ValueError('One route misses the editable area. Check or clear it.')
  g=g.intersection(G.unaryUnion(strips))
 if g.isEmpty() or g.area()<=0:raise ValueError('The guide misses the editable area.')
 return g

def analysis_preview(im,mask):
 # Lift dark details only for inspection, preserving untouched RGB for the final edit.
 import numpy as np
 preview=im.copy()
 pix=pixels(preview)
 small=pix[::8,::8]
 valid=small[:,:,3]>200
 if valid.any():
  sample=small[:,:,:3][valid].astype(np.float32)
  low,median=np.percentile(sample @ np.array([.2126,.7152,.0722]),[15,50])
  if low<62 and median<175:
   lut=np.arange(256,dtype=np.float32)/255
   power=.80 if median<95 else .91
   lut=np.rint(255*lut**power).astype(np.uint8)
   for ch in range(3):pix[:,:,ch]=lut[pix[:,:,ch]]
 pix[pixels(mask)[:,:,3]>0,:3]//=2
 write_pixels(preview,pix)
 return preview.scaled(1536,1536,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation)

def review(p,im,mask,b,g,mode,msg,tier,analyse,bounds=None):
 from .image_mode import encode,stencil
 info={}
 if analyse:
  small=analysis_preview(im,mask)
  p.say('Reading the site and checking visible features…')
  try:
   with stage(p,'Checking objects, roads and entrances'):
    info=cloud.call(p,'images/edit',dict(phase='inspect',site=bounds,action=mode,dimensions=[small.width(),small.height()],preview=encode(small),side=b.width(),prompt=_inspection_prompt(msg)))
  except ValueError as ex:info={'summary':str(ex)+' You can mark the site manually.'}
 if not isinstance(info,dict):info={}
 target=[point for point in (_trace(info.get('target',[]),1,24))] if info.get('target') else []
 route=_trace(info.get('route',[]))
 branches=info.get('branches',[])
 if not isinstance(branches,(list,tuple)):branches=[]
 network=[route]+[_trace(branch) for branch in branches[:5]]
 network=[line for line in network if line]
 if not network:network=[[]]
 if not route and network[0]:route=network[0]
 route_sources=['AI' if line else 'Manual' for line in network]
 target_source='AI' if target else 'Manual'
 def guides():return [r for r in network if r]
 def primary():return route if route else next(iter(guides()),[])
 def other():return [line for line in guides() if line is not primary()]
 try:restrict(g,b,target,route,0,1)
 except ValueError:target.clear()
 if mode=='Auto':
  detected_action=info.get('action')
  mode=detected_action if detected_action in ('Generate','Enhance','Remove') else 'Generate'
 dialog=QDialog(p.dock);dialog.setWindowTitle('Review site · '+tier)
 from qgis.PyQt.QtWidgets import QScrollArea,QWidget,QLayout
 outer=QVBoxLayout(dialog);outer.setContentsMargins(0,0,0,0)
 scroll=QScrollArea();scroll.setWidgetResizable(True);outer.addWidget(scroll)
 content=QWidget();scroll.setWidget(content);form=QVBoxLayout(content);form.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
 def line(text):
  x=QLabel(text);x.setTextFormat(Qt.TextFormat.PlainText);x.setWordWrap(True);form.addWidget(x);return x
 summary=info.get('summary')
 if not isinstance(summary,str):summary=''
 line(summary or 'Manual review · Mark a target or trace the existing road if needed.')
 line('Legend · purple = AI outlines/features · blue/cyan = AI/manual routes · orange = AI target · green = preserve · amber = transform · light blue = add · red = remove. Right/middle drag pans.')
 line('Review the AI suggestions, then add or correct named selections. Drawn geometries stay tied to the image when you zoom or pan. Only the bright area can change.')
 locks=[];draft=[];named=[];manual_locks=[];automatic_locks=[];draft_finished=False;editing_named=None
 protects=info.get('protect',[])
 if not isinstance(protects,(list,tuple)):protects=[]
 for i,outline in enumerate(protects[:6]):
  try:
   outline=_trace(outline,3,128)
   shape=protected_shape(b,outline)
   if g.intersects(shape):
    locks.append(shape);automatic_locks.append(shape)
    named.append((shape,dict(name='Existing feature '+str(i+1),operation='Preserve',action='Preserve',instruction='',kind='polygon',points=outline,width=None,source='detected')))
  except (TypeError,ValueError):pass
 if automatic_locks:line('AI-detected outlines are editable suggestions. Confirm their identity and action before generating.')
 detected=info.get('features',[])
 if isinstance(detected,(list,tuple)):
  for item in detected[:18]:
   if not isinstance(item,dict):continue
   label=str(item.get('name','Detected feature')).strip()[:100] or 'Detected feature'
   kind='line' if item.get('kind')=='line' else 'polygon'
   points=_trace(item.get('points',[]),2 if kind=='line' else 3,128)
   if not points:continue
   try:
    line_width=float(item.get('width') or 6) if kind=='line' else None
    if line_width is not None and (not math.isfinite(line_width) or line_width<=0):continue
    shape=protected_shape(b,points,line_width)
    if not g.intersects(shape):continue
    feature_action=str(item.get('operation','')).title()
    if feature_action not in ('Preserve','Transform','Remove','Add'):
     feature_action=infer_action(label,msg,kind) or ('Add' if kind=='line' else 'Transform')
    named.append((shape,dict(name=label,operation=contract_operation(feature_action),action=feature_action,
     instruction=str(item.get('instruction',''))[:180],detail=str(item.get('instruction',''))[:180],
     kind=kind,points=points,width=line_width,source='detected')))
   except (TypeError,ValueError):continue
 avail=QApplication.primaryScreen().availableGeometry()
 thumb=im.scaled(min(820,int(avail.width()*.72)),max(180,min(560,avail.height()-445)),Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation)
 w,h=thumb.width(),thumb.height()
 canvas=ReviewCanvas();canvas.setFixedSize(w,h);canvas.setCursor(Qt.CursorShape.CrossCursor);form.addWidget(canvas,0,Qt.AlignmentFlag.AlignCenter)
 navigation=QHBoxLayout();form.addLayout(navigation)
 for label,callback in (('Zoom In',canvas.zoom_in),('Zoom Out',canvas.zoom_out),('Fit to Area',canvas.fit)):
  button=QPushButton(label);button.clicked.connect(callback);navigation.addWidget(button)
 pan_button=QPushButton('Pan');pan_button.setCheckable(True);pan_button.setToolTip('Drag with the left mouse button to move the view without changing geometry.');navigation.addWidget(pan_button)
 def set_pan(checked):
  canvas.pan_enabled=checked;canvas.setCursor(Qt.CursorShape.OpenHandCursor if checked else Qt.CursorShape.CrossCursor)
 pan_button.toggled.connect(set_pan)
 navigation.addStretch(1)
 tools=QHBoxLayout();form.addLayout(tools)
 def combo(row,items):
  q=QComboBox();q.addItems(items);row.addWidget(q);return q
 pen=combo(tools,['Mark object','Trace road','Protect polygon','Polygon','Path / Road','Point','Freehand'])
 pen.setToolTip('Polygon: click corners, then Close Polygon. Path / Road: click vertices, then Finish Path. Point: click once and set its radius. Freehand: drag to draw.')
 def btn(name,fn):
  q=QPushButton(name);q.clicked.connect(lambda _: (fn(),paint()));tools.addWidget(q)
 def undo_point():
  nonlocal draft_finished
  if draft:draft.pop();draft_finished=False
  elif route:route.pop()
 btn('Clear target',target.clear);btn('Undo Last Point',undo_point);btn('Clear route',route.clear)
 tools=QHBoxLayout();form.addLayout(tools)
 selector=combo(tools,[route_sources[i]+' route '+str(i+1) for i in range(len(network))])
 def switch(index):
  nonlocal route
  route=network[index];pen.setCurrentIndex(1);paint()
 def add():
  if len(network)>=6:return
  network.append([]);route_sources.append('Manual');selector.addItem('Manual route '+str(len(network)));selector.setCurrentIndex(len(network)-1)
 btn('Add route',add)
 btn('Clear all routes',lambda:[r.clear() for r in network])
 tools=QHBoxLayout();form.addLayout(tools)
 def undo_lock():
  if manual_locks:
   shape=manual_locks.pop()
   locks[:]=[item for item in locks if item is not shape]
 def lock(road=False):
  try:
   shape=protected_shape(b,route if road else draft,width.value() if road else None)
   if shape.intersection(editable(g,locks)).area()<=0:raise ValueError('Mark a feature within the bright area.')
   editable(g,locks+[shape])
   locks.append(shape);manual_locks.append(shape)
   if road:
    route.clear()
    if scope.currentIndex()==2 and not guides():scope.setCurrentIndex(0)
   else:draft.clear()
  except ValueError as err:QMessageBox.information(dialog,'Protection',str(err))
 def finish_polygon():
  nonlocal draft_finished
  if pen.currentIndex()==2:lock()
  elif pen.currentIndex()==3 and len(draft)>=3:draft_finished=True
  else:QMessageBox.information(dialog,'Polygon','Choose Polygon and mark at least three corners.')
 def finish_path():
  nonlocal draft_finished
  if len(draft)>=2:draft_finished=True
  else:QMessageBox.information(dialog,'Path / Road','Mark at least two points first.')
 def cancel_selection():
  nonlocal draft_finished,editing_named
  draft.clear();draft_finished=False;editing_named=None;name.setCurrentIndex(-1);name.setEditText('');instruction.clear()
 btn('Close Polygon',finish_polygon);btn('Finish Path',finish_path);btn('Lock road at width',lambda:lock(True));btn('Undo lock',lambda:undo_lock());btn('Cancel Selection',cancel_selection)
 settings=QHBoxLayout();form.addLayout(settings)
 image_action=combo(settings,['Generate','Enhance','Remove']);image_action.setCurrentText(mode)
 scope=combo(settings,['Full selection','Object only','Route only']);scope.setToolTip('Route only edits all traced routes at the chosen width. Lock road protects only the active route.')
 width=QDoubleSpinBox();width.setRange(.5,500);width.setValue(6);width.setSuffix(' m');width.setToolTip('Path/road total width, point radius, or target radius in map units');settings.addWidget(width)
 if info.get('local') and target:scope.setCurrentIndex(1)
 elif info.get('route_only') and len(primary())>=2:scope.setCurrentIndex(2)
 namedrow=QHBoxLayout();form.addLayout(namedrow)
 name=QComboBox();name.setEditable(True);name.setInsertPolicy(QComboBox.InsertPolicy.NoInsert);name.addItems(suggested_names(msg) or ['Tree','Building','Road','Path','Playground','Bench','Fountain','Park']);name.setCurrentIndex(-1);name.lineEdit().setMaxLength(100);name.setToolTip('Choose a suggestion or type any custom name.');namedrow.addWidget(name)
 operation=combo(namedrow,['Preserve','Transform','Remove','Add'])
 instruction=QLineEdit();instruction.setPlaceholderText('Optional extra instruction');instruction.setMaxLength(180);form.addWidget(instruction)
 namedlist=combo(namedrow,[])
 def refresh_named_list(selected=0):
  namedlist.clear()
  for shape,data in named:
   source=' · AI detected' if data.get('source')=='detected' else ' · Manual'
   namedlist.addItem(data['name']+' · '+data['action']+source)
  if not named:namedlist.addItem('No named selections')
  else:namedlist.setCurrentIndex(max(0,min(selected,len(named)-1)))
 refresh_named_list()
 action_touched=False
 def name_changed(value):
  nonlocal action_touched
  action_touched=False
  inferred=infer_action(value,msg,'point' if pen.currentIndex()==5 else 'line' if pen.currentIndex() in (4,6) else 'polygon')
  if inferred:
   operation.setCurrentText(inferred)
   action_touched=False
   action_hint.setText('Suggested action: '+inferred+' · review or change it')
  else:
   operation.setCurrentText('Transform');action_touched=False
   action_hint.setText('No clear action found in the prompt · confirm or change the default')
 action_hint=QLabel('Action is inferred from the original prompt when possible.');form.addWidget(action_hint)
 name.currentTextChanged.connect(name_changed)
 def setattr_action_touched():
  nonlocal action_touched
  action_touched=True
 operation.currentIndexChanged.connect(lambda *_: setattr_action_touched())
 def add_named():
  nonlocal draft_finished,editing_named
  try:
   tool=pen.currentIndex();label=name.currentText().strip()
   if tool not in (3,4,5,6):raise ValueError('Choose Polygon, Path / Road, Point or Freehand first.')
   if not label:raise ValueError('Enter a feature name.')
   if editing_named is None and len(named)>=MAX_REVIEW_SELECTIONS:raise ValueError(f'Maximum {MAX_REVIEW_SELECTIONS} named features.')
   isline=tool==4 or (tool==6 and any(term in label.casefold() for term in ('path','road','trail','camino','sendero','carretera')))
   points=list(draft)
   if tool==5:
    if len(points)!=1:raise ValueError('Mark one point before saving.')
    center=points[0];radius=width.value()
    points=[[max(0,min(1000,center[0]+radius*1000/b.width()*math.cos(i*2*math.pi/32))),
             max(0,min(1000,center[1]+radius*1000/b.height()*math.sin(i*2*math.pi/32)))]
            for i in range(32)]
    isline=False
   elif tool==3 and (not draft_finished or len(points)<3):raise ValueError('Close the polygon after marking at least three corners.')
   elif isline and (not draft_finished or len(points)<2):raise ValueError('Finish the path after marking at least two points.')
   elif not isline and tool==6 and (not draft_finished or len(points)<3):raise ValueError('Finish the freehand outline after marking at least three points.')
   shape=protected_shape(b,points,width.value() if isline else None)
   if shape.intersection(g).area()<=0:raise ValueError('Feature is outside the selection.')
   inferred=infer_action(label,msg,'point' if tool==5 else 'line' if isline else 'polygon')
   selected_action=operation.currentText()
   if inferred and not action_touched:selected_action=inferred
   contract_action=contract_operation(selected_action)
   data=dict(name=label,operation=contract_action,action=selected_action,
    instruction=feature_instruction(label,selected_action,instruction.text(),integrate=integrate.isChecked()),
    detail=instruction.text().strip(),kind='line' if isline else 'polygon',points=points,
    width=width.value() if isline else None,source=named[editing_named][1].get('source','manual') if editing_named is not None else 'manual')
   if editing_named is None:named.append((shape,data));index=len(named)-1
   else:
    old_shape,old_data=named[editing_named]
    if old_data.get('source')=='detected':
     locks[:]=[shape if item is old_shape else item for item in locks]
     automatic_locks[:]=[shape if item is old_shape else item for item in automatic_locks]
    named[editing_named]=(shape,data);index=editing_named
   refresh_named_list(index);draft.clear();draft_finished=False;editing_named=None;name.setCurrentIndex(-1);name.setEditText('');instruction.clear()
  except ValueError as err:QMessageBox.information(dialog,'Named feature',str(err))
 def delete_named():
  nonlocal editing_named
  i=namedlist.currentIndex()
  if 0<=i<len(named):
   shape,data=named.pop(i)
   if data.get('source')=='detected':
    locks[:]=[item for item in locks if item is not shape]
    automatic_locks[:]=[item for item in automatic_locks if item is not shape]
   editing_named=None
  refresh_named_list(min(i,max(0,len(named)-1)))
 def edit_named():
  nonlocal draft_finished,editing_named
  i=namedlist.currentIndex()
  if not 0<=i<len(named):return
  shape,data=named[i];editing_named=i;draft[:]=[list(pt) for pt in data['points']]
  draft_finished=True;name.setEditText(data['name']);operation.setCurrentText(data['action'])
  instruction.setText(data.get('detail',''));pen.setCurrentIndex(4 if data['kind']=='line' else 3)
  paint()
 tools=QHBoxLayout();form.addLayout(tools)
 btn('Save Selection As',add_named);btn('Edit selected',edit_named);btn('Delete selection',delete_named)
 namedonly=combo(tools,['Only named edits (if any)','Full selected design + named edits'])
 suggested=suggested_names(msg)
 if requests_site_design(msg) or (any(data['action']=='Preserve' for _,data in named) and any(
  infer_action(category,msg,'polygon') not in (None,'Preserve') for category in suggested)):
  namedonly.setCurrentIndex(1)
 integrate=QCheckBox('Integrate preserved features visually (allow AI to blend)');integrate.setChecked(True);integrate.setToolTip('Keeps preserved features inside the generated region so the AI can harmonize them. Uncheck for strict original-pixel protection.');form.addWidget(integrate)
 def final_zone():
  edits=[shape for shape,d in named if d['action']!='Preserve' or integrate.isChecked()]
  keeps=[shape for shape,d in named if d['action']=='Preserve' and not integrate.isChecked()]
  strict_locks=[shape for shape in locks if not integrate.isChecked() or any(shape is item for item in manual_locks)]
  if edits:
   zone=g.intersection(G.unaryUnion(edits)) if namedonly.currentIndex()==0 else G(g)
   # Explicit manual edit overrides overlapping automatic protection, never explicit manual preservation.
   auto=[shape if any(shape is item for item in manual_locks) else shape.difference(G.unaryUnion(edits)) for shape in strict_locks]
   return editable(zone,[x for x in auto+keeps if not x.isEmpty()])
  return editable(restrict(g,b,target,primary(),scope.currentIndex(),width.value(),other()),strict_locks+keeps)
 status=line('')
 buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel);form.addWidget(buttons)
 ok=buttons.button(QDialogButtonBox.StandardButton.Ok);ok.setText('Generate · 1 image credit')
 buttons.accepted.connect(dialog.accept);buttons.rejected.connect(dialog.reject)
 def paint(*args):
  width.setEnabled(scope.currentIndex()!=0 or bool(route) or pen.currentIndex() in (4,5,6))
  ok.setEnabled(False);image=thumb.copy()
  try:
   zone=final_zone()
   if any(len(r)==1 for r in network):raise ValueError('Finish or clear the one-point route.')
   if draft:raise ValueError('Save Selection As or cancel the current selection.')
   if info.get('needs_target') and not target and not named:raise ValueError('Click the object location before continuing.')
   state=f'{len(named)} selections · {len(network)} route guides · {tier} · {im.width()} × {im.height()} · {100*b.width()/im.width():.1f} cm/px'
   ok.setEnabled(True)
  except ValueError as err:zone=g;state=str(err)
  status.setText(state)
  try:
   clip=stencil(zone,b,(w,h));data=pixels(image);data[pixels(clip)[:,:,3]>0,:3]//=2;write_pixels(image,data)
  except ValueError:ok.setEnabled(False);status.setText('Zoom in by choosing a smaller site.')
  pm=QPixmap.fromImage(image);qp=QPainter(pm);qp.setRenderHint(QPainter.RenderHint.Antialiasing)
  def pos(pt):return QPointF(pt[0]*w/1000,pt[1]*h/1000)
  qp.setPen(QPen(QColor('#00ed99'),2))
  for shape in locks:
   qp.setPen(QPen(QColor('#ba8cff' if any(shape is item for item in automatic_locks) else '#00ed99'),2))
   for ring in shape.asPolygon():
    qp.drawPolygon(QPolygonF([QPointF((v.x()-b.xMinimum())*w/b.width(),(b.yMaximum()-v.y())*h/b.height()) for v in ring]))
  for index,(shape,d) in enumerate(named):
   colors={'Preserve':'#00ed99','Add':'#45b8ff','Transform':'#ffb52e','Remove':'#ff5b67'}
   color='#ba8cff' if d.get('source')=='detected' else colors.get(d['action'],'#ffb52e')
   qp.setPen(QPen(QColor(color),3 if namedlist.currentIndex()==index else 2))
   for ring in shape.asPolygon():qp.drawPolygon(QPolygonF([QPointF((v.x()-b.xMinimum())*w/b.width(),(b.yMaximum()-v.y())*h/b.height()) for v in ring]))
   c=shape.centroid().asPoint();qp.drawText(QPointF((c.x()-b.xMinimum())*w/b.width(),(b.yMaximum()-c.y())*h/b.height()),d['name'])
  if len(draft)>1:qp.drawPolyline(QPolygonF([pos(pt) for pt in draft]))
  for pt in draft:qp.drawEllipse(pos(pt),3.,3.)
  for index,r in enumerate(network):
   if r is not route and len(r)>1:
    qp.setPen(QPen(QColor('#537dff' if route_sources[index]=='AI' else '#45b8ff'),3))
    qp.drawPolyline(QPolygonF([pos(pt) for pt in r]))
  active_source=route_sources[selector.currentIndex()] if 0<=selector.currentIndex()<len(route_sources) else 'AI'
  qp.setPen(QPen(QColor('#00e6ff' if active_source=='AI' else '#45b8ff'),3))
  if len(route)>1:qp.drawPolyline(QPolygonF([pos(pt) for pt in route]))
  for pt in route:qp.drawEllipse(pos(pt),4.,4.)
  qp.setPen(QPen(QColor('#ff7817' if target_source=='AI' else '#45b8ff'),4))
  for pt in target:qp.drawEllipse(pos(pt),9.,9.)
  qp.end();canvas.setPixmap(pm)
 def add_point(event):
  nonlocal draft_finished,target_source
  pt=canvas.source_position(event.pos())
  if pt is None:return
  if pen.currentIndex()==0:target[:]=[pt];target_source='Manual'
  elif pen.currentIndex()==1:
   if len(route)<128:route.append(pt)
   else:status.setText('Maximum 128 route points. Undo one first.');return
   route_index=selector.currentIndex()
   if 0<=route_index<len(route_sources) and route_sources[route_index]!='Manual':
    route_sources[route_index]='Manual';selector.setItemText(route_index,'Manual route '+str(route_index+1))
  elif pen.currentIndex()==5:
   draft[:]=[pt];draft_finished=True
  elif pen.currentIndex() in (3,4,6):
   if editing_named is not None:
    shape,data=named[editing_named]
    distances=[math.hypot((pt[0]-v[0])*w/1000,(pt[1]-v[1])*h/1000) for v in draft]
    if distances and min(distances)<=16:
     nonlocal_drag[0]=distances.index(min(distances))
     return
   if len(draft)<128:draft.append(pt)
   else:status.setText('Maximum 128 points. Undo one first.');return
  else:
   if len(draft)<128:draft.append(pt)
   else:status.setText('Maximum 128 points. Undo one first.');return
  paint()
 nonlocal_drag=[None]
 def move_point(event):
  pt=canvas.source_position(event.pos())
  if pt is None:return
  if nonlocal_drag[0] is not None and editing_named is not None:
   draft[nonlocal_drag[0]]=pt;paint();return
  if pen.currentIndex()==6 and draft and not draft_finished:
   if math.hypot((pt[0]-draft[-1][0])*w/1000,(pt[1]-draft[-1][1])*h/1000)>=3:
    draft.append(pt);paint()
 def release_point(event):
  nonlocal draft_finished
  if nonlocal_drag[0] is not None:
   nonlocal_drag[0]=None;return
  if pen.currentIndex()==6 and draft and len(draft)>=3:draft_finished=True;paint()
 canvas.on_click=add_point;canvas.on_move=move_point;canvas.on_release=release_point
 selector.currentIndexChanged.connect(switch);pen.currentIndexChanged.connect(paint);scope.currentIndexChanged.connect(paint);width.valueChanged.connect(paint);namedonly.currentIndexChanged.connect(paint);namedlist.currentIndexChanged.connect(paint);integrate.stateChanged.connect(paint)
 paint()
 dw=min(avail.width()-20,max(w+52,620));dialog.resize(dw,min(avail.height()-55,h+380))
 if not dialog.exec() or not ok.isEnabled():return None
 zone=final_zone()
 features=[]
 for _,data in named:
  selected_action=data.get('action',data.get('operation','Transform'))
  features.append(dict(name=data['name'],operation=contract_operation(selected_action),
   instruction=feature_instruction(data['name'],selected_action,data.get('detail',''),integrate.isChecked()),
   kind=data['kind'],points=[list(point) for point in data['points']],width=data.get('width')))
 return image_action.currentText(),zone,dict(features=features,target=target,route=primary(),branches=other(),summary=str(info.get('summary',''))[:360] if analyse and 'action' in info else '',corridor=width.value() if scope.currentIndex()==2 else None)
