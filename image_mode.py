"""Render only chosen sources and write a separate masked GeoTIFF."""
import base64,uuid,logging
from pathlib import Path
import numpy as np
from qgis.core import (QgsMapSettings,QgsMapRendererParallelJob,QgsRasterLayer,QgsRectangle,
 QgsGeometry as G,QgsUnitTypes)
from qgis.PyQt.QtCore import Qt,QSize,QPointF,QBuffer,QIODevice,QEventLoop,QTimer,QStandardPaths
from qgis.PyQt.QtGui import QImage,QPainter,QPainterPath,QPolygonF,QColor
from qgis.PyQt.QtWidgets import QDialog,QFormLayout,QComboBox,QLabel,QDialogButtonBox,QMessageBox
from . import cloud,area_limits,design_history as dh
from .edit_feedback import stage,edge_alpha
from qgis.PyQt.QtWidgets import QListWidget,QListWidgetItem,QCheckBox
from .image_arrays import pixels
from .payload_validation import validate_edit_payload, MAX_REVIEW_SELECTIONS
def dimensions(g,tier):
 size=(2048,1152) if tier=='2K' else (3840,2160)
 return size if g.boundingBox().width()>=g.boundingBox().height() else size[::-1]

def encode(im):
 buf=QBuffer();buf.open(QIODevice.OpenModeFlag.WriteOnly)
 if not im.save(buf,'PNG'):raise ValueError('PNG conversion failed.')
 return base64.b64encode(bytes(buf.data())).decode()

def site_metrics(g,plan):
 return area_limits.validate(g,plan)

def frame(g,crs,size):
 area_limits.validate(g,'Pro',crs)
 b=g.boundingBox()
 w,h=size
 c=b.center();scale=max(b.width()/w,b.height()/h)*.68
 return QgsRectangle(c.x()-w*scale,c.y()-h*scale,c.x()+w*scale,c.y()+h*scale)

def stencil(g,b,size):
 w,h=size
 im=QImage(w,h,QImage.Format.Format_RGBA8888);im.fill(QColor('white'))
 p=QPainter(im);p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
 try:
  for polygon in g.asMultiPolygon() if g.isMultipart() else [g.asPolygon()]:
   path=QPainterPath();path.setFillRule(Qt.FillRule.OddEvenFill)
   for ring in polygon:
    path.addPolygon(QPolygonF([QPointF((v.x()-b.xMinimum())*w/b.width(),(b.yMaximum()-v.y())*h/b.height()) for v in ring]))
   p.fillPath(path,QColor('black'))
 finally:p.end()
 if not np.any(pixels(im)[:,:,3]==0):raise ValueError('The editable area is too small.')
 return im

def capture(p,layers,b,crs,size):
 w,h=size
 ms=QgsMapSettings();ms.setLayers(layers);ms.setDestinationCrs(crs);ms.setTransformContext(p.project.transformContext())
 ms.setBackgroundColor(QColor(0,0,0,0));ms.setExtent(b);ms.setOutputSize(QSize(w,h))
 ms.setFlag(QgsMapSettings.Flag.DrawLabeling,False)
 job=QgsMapRendererParallelJob(ms);loop=QEventLoop();timer=QTimer();timer.setSingleShot(True)
 timer.timeout.connect(job.cancelWithoutBlocking);job.finished.connect(loop.quit);timer.start(45000);job.start()
 if job.isActive():loop.exec(QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)
 if not timer.isActive() or job.errors():raise ValueError('Cannot render that source. Check coverage or try a local raster.')
 timer.stop()
 im=job.renderedImage().convertToFormat(QImage.Format.Format_RGBA8888)
 if im.isNull() or np.mean(pixels(im)[:,:,3]>200)<.9:raise ValueError('Choose imagery covering the selected site and its surroundings.')
 return im

def export(path,im,mask,b,crs,radius=0,alpha=None):
 from osgeo import gdal
 w,h=mask.width(),mask.height()
 if im.size()!=mask.size() or im.isNull():raise ValueError('Unexpected image dimensions.')
 rgba=im.convertToFormat(QImage.Format.Format_RGBA8888)
 data=pixels(rgba);data[:,:,3]=edge_alpha(mask,radius) if alpha is None else alpha
 data[data[:,:,3]==0,:3]=0
 ds=gdal.GetDriverByName('GTiff').Create(str(path),w,h,4,gdal.GDT_Byte,options=['COMPRESS=DEFLATE','PHOTOMETRIC=RGB','ALPHA=YES'])
 if ds is None:raise ValueError('Cannot write GeoTIFF.')
 try:
  ds.SetProjection(crs.toWkt());ds.SetGeoTransform((b.xMinimum(),b.width()/w,0,b.yMaximum(),0,-b.height()/h))
  ds.SetMetadataItem('SOURCE','AI generated · LinkGeo Designer · illustrative only')
  for i in range(4):
   if ds.GetRasterBand(i+1).WriteRaster(0,0,w,h,data[:,:,i].tobytes())!=0:raise ValueError('Cannot save image band.')
  ds.FlushCache()
 finally:ds=None

def submit(p,msg):
 if getattr(p,'agent_plan',None) not in ('Trial','Pro','Pro Plus'):raise ValueError('Check your license in Settings.')
 if p.preview or p.question or p.stages or p.reply:raise ValueError('Finish the current catalog edit first.')
 if not p.keyfield.text().strip():raise ValueError('Check your license in Settings first.')
 if len(msg)>2000:raise ValueError(f'The original prompt contains {len(msg)} characters; the limit is 2,000. Shorten it before generating.')
 if getattr(p,'edit_design_id',None):return edit_existing(p,msg)
 from .area_plan import instructions
 plan=instructions(msg)
 ids=list(plan) or list(dict.fromkeys(getattr(p,'image_area_ids',[])))
 current=p.bound is not None and not p.free_mode and not p.bound.isEmpty()
 # A saved area alone is not an active target. A valid explicit area reference
 # is still supported. Let the user choose the location before making requests.
 if not current and (not p.saved_areas or not ids):
  p.selection_window.show()
  p.selection_window.raise_()
  p.selection_window.activateWindow()
  p.say('Choose or draw an area in Selections, then send your prompt again. Your prompt is kept. No credit used.')
  return
 areas=[]
 if p.saved_areas:crs,areas=p.named_area_geometries()
 else:crs=p.crs
 if any(i<0 or i>=len(areas) for i in ids):raise ValueError('Check your numbered areas.')
 options=([('Active selection',G(p.bound))] if current else [])+[(f'Area {i+1} · {name}',g) for i,(name,g) in enumerate(areas)]
 mode=p.image_action.currentText()
 sources=[l for l in p.canvas.layers() if isinstance(l,QgsRasterLayer) and l.isValid()]
 if not sources:raise ValueError('Load a visible raster or orthophoto first.')
 dialog=QDialog(p.dock);dialog.setWindowTitle('AI Designer · '+mode);form=QFormLayout(dialog)
 def select(title,items):
  widget=QComboBox();widget.addItems(items);form.addRow(title,widget);return widget
 if p.agent_plan=='Trial':form.addRow(QLabel('Free · 1 image/month · 2K · 100 × 100 m max'))
 site=select('Edit',[x[0] for x in options])
 multi=QListWidget();multi.setMaximumHeight(110)
 if len(areas)>1:
  site.addItem('Multiple areas · one image')
  for i,(label,_) in enumerate(areas):
   item=QListWidgetItem(f'Area {i+1} · {label}',multi)
   item.setCheckState(Qt.CheckState.Checked if i in ids else Qt.CheckState.Unchecked)
  form.addRow(multi)
  site.currentIndexChanged.connect(lambda i:multi.setVisible(i==len(options)))
  multi.hide()
  if len(ids)>1:site.setCurrentIndex(len(options))
 if len(ids)==1:site.setCurrentIndex(int(current)+ids[0])
 protect=QListWidget();protect.setMaximumHeight(78)
 for i,a in enumerate(areas):
  item=QListWidgetItem(f'Area {i+1} · {a[0]}',protect);item.setCheckState(Qt.CheckState.Unchecked)
 if areas:form.addRow('Protect exactly',protect)
 blend=QCheckBox('Soften inside edges on aerial imagery');blend.setChecked(True);form.addRow(blend)
 quality=select('Output',['2K · 2048 × 1152','4K · 3840 × 2160'])
 from .agents import resolution_access
 resolution_access(quality,p.agent_plan,p.agent_lock)
 if p.agent_plan=='Pro Plus':quality.setCurrentIndex(p.image_size.currentIndex())
 context=select('Interpret as',['Auto','Aerial photo','Site plan','Satellite imagery'])
 source=select('Source',[l.name() for l in sources])
 designs=[l for l in p.canvas.layers() if p.current and l in p.layers(p.current)]
 include=select('Design layers',['Raster only','Include visible applied design'])
 if mode=='Enhance' and designs:include.setCurrentIndex(1)
 analysis=select('Site review',['AI analysis + manual correction','Manual only'])
 note=QLabel('AI analysis sends a preview and prompt to OpenAI before generation. Analysis has a separate usage limit. Generation sends your prompt, mask and a map crop with surrounding context to LinkGeo and OpenAI. Protected areas remain visible as context. One image credit on generation. A new AI GeoTIFF is added to the map.');note.setWordWrap(True);note.setMinimumWidth(290);form.addRow(note)
 buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel);buttons.button(QDialogButtonBox.StandardButton.Ok).setText('Review crop')
 buttons.accepted.connect(dialog.accept);buttons.rejected.connect(dialog.reject);form.addRow(buttons)
 if not dialog.exec():return
 selected=[]
 if site.currentIndex()==len(options):
  selected=[(i+1,label,geom,plan.get(i,'')) for i,(label,geom) in enumerate(areas) if multi.item(i).checkState()==Qt.CheckState.Checked]
  if not 1<=len(selected)<=MAX_REVIEW_SELECTIONS:raise ValueError(f'Check between 1 and {MAX_REVIEW_SELECTIONS} numbered areas.')
  name=', '.join(f'Area {i}' for i,_,_,_ in selected)
  g=G.unaryUnion([geom for _,_,geom,_ in selected])
 else:name,g=options[site.currentIndex()]
 if quality.currentIndex()==1 and p.agent_plan!='Pro Plus':raise ValueError('Choose 2K or upgrade to Pro Plus for 4K.')
 p.image_size.setCurrentIndex(quality.currentIndex())
 tier=p.image_size.currentText()
 size=dimensions(g,tier);w,h=size
 bounds=site_metrics(g,p.agent_plan)
 b=frame(g,crs,size)
 design_site=G(g)
 for i,(_,keep) in enumerate(areas):
  if protect.item(i).checkState()==Qt.CheckState.Checked:
   if not g.intersects(keep):raise ValueError(f'Protected Area {i+1} is outside the editable area. Check your selection.')
   g=g.difference(keep)
   if g.isNull():raise ValueError('Cannot apply the protection. Check polygon geometry.')
 if g.isEmpty() or g.area()<=0:raise ValueError('Nothing remains to edit.')
 mask=stencil(g,b,size)
 if include.currentIndex() and not designs:raise ValueError('Apply a design and make its layers visible first.')
 source_layer=sources[source.currentIndex()]
 layers=(designs if include.currentIndex() else [])+[source_layer]
 if source_layer.name().startswith('AI generated'):
  under=sources[sources.index(source_layer)+1:]
  layers.extend(under[:next((i+1 for i,l in enumerate(under) if not l.name().startswith('AI generated')),len(under))])
  if len(layers)>1:
   text='Use underlying imagery for transparent pixels?\n'+'\n'.join(l.name() for l in layers)
   if QMessageBox.question(p.dock,'Confirm sources',text,QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.Cancel)!=QMessageBox.StandardButton.Yes:return
 with stage(p,'Preparing the map and mask'):
  im=capture(p,layers,b,crs,size)
 if np.any((pixels(im)[:,:,3]<200)&(pixels(mask)[:,:,3]==0)):raise ValueError('Missing source pixels inside the editable area. Check coverage.')
 from .review_ui import review
 approved=review(p,im,mask,b,g,mode,msg,tier,analysis.currentIndex()==0,bounds,crs=crs,selected=selected)
 if not approved:return
 mode,g,guides,visual,hard_shapes=approved
 hard=np.zeros((h,w),dtype=bool)
 for shape in hard_shapes:
  if not shape.isEmpty() and shape.area()>0:
   hard |= pixels(stencil(shape,b,size))[:,:,3]==0
 if np.any(hard & (pixels(im)[:,:,3]!=255)):
  raise ValueError('Hard Preserve requires opaque original source pixels.')
 mask=stencil(g,b,size)
 from .strict_masks import enforce
 mask=enforce(mask,b,visual)
 mask_alpha=pixels(mask)[:,:,3]
 if not np.any(mask_alpha==0) or not np.any(mask_alpha>0):
  raise ValueError('The edit mask must contain both editable pixels and protected context.')
 from .spatial_guides import guided_source, generation_prompt
 generation_msg=generation_prompt(msg,visual)
 source_png=encode(guided_source(im,b,g,visual,mask=mask))
 mask_png=encode(mask)
 validate_edit_payload(generation_msg,source_png,mask_png,size,guides)
 job=str(uuid.uuid4())
 manifest,record=dh.create_record(p,b,crs,design_site,size,name)
 v=dh.new_version(record,msg,job,guides['features'])
 path=dh.version_path(manifest,v)
 dh.save_base(manifest,im)
 with path.open('xb'):pass
 path.unlink()
 p.say(msg,True);p.say('Editing '+name+'… Keep QGIS open.')
 try:
  with stage(p,'Generating the edit · keep QGIS open'):
   data=cloud.call(p,'images/edit',dict(id=job,site=bounds,mode=mode,size=f'{w}x{h}',side=b.width(),context=context.currentText(),layout=bool(include.currentIndex()),prompt=generation_msg,source=source_png,mask=mask_png,**guides))
 except Exception:
  import shutil
  shutil.rmtree(manifest.parent,ignore_errors=True)
  raise
 with stage(p,'Applying protection and saving GeoTIFF'):
  result=QImage.fromData(base64.b64decode(data['image']),'PNG')
  radius=min(12,round(.32*w/b.width())) if blend.isChecked() and context.currentText()!='Site plan' else 0
  alpha=edge_alpha(mask,radius)
  if hard.any():
   from .hard_preserve import restore
   from .image_arrays import write_pixels
   result=result.convertToFormat(QImage.Format.Format_RGBA8888)
   restored,alpha=restore(pixels(im),pixels(result),hard,alpha)
   write_pixels(result,restored)
  export(path,result,mask,b,crs,radius,alpha)
 dh.commit(manifest,record,v)
 layer=dh.add_initial(p,manifest,record,v)
 p.motion_layer_id=layer.id()
 p.input.clear()
 p.say(f"Created {dh.label(record,v)}. {data['images']} image credits left.\n{path}")
 try:cloud.check(p)
 except Exception:
   logging.getLogger(__name__).warning("Could not refresh license usage after saving the design.")

 if getattr(p,'agent_plan',None) in ('Trial','Pro','Pro Plus'):
  from qgis.PyQt.QtWidgets import QPushButton,QVBoxLayout
  from .compare_view import compare
  from .image_arrays import write_pixels
  # Composite the actual exported edit over the original, using the same edge alpha.
  edited=result.convertToFormat(QImage.Format.Format_RGBA8888)
  rgba=pixels(edited);rgba[:,:,3]=alpha;write_pixels(edited,rgba)
  after=im.copy(); painter=QPainter(after);painter.drawImage(0,0,edited);painter.end()
  dialog=QDialog(p.dock);dialog.setWindowTitle('Design generated');layout=QVBoxLayout(dialog)
  button=QPushButton('Compare Before / After');layout.addWidget(button)
  button.clicked.connect(lambda:compare(dialog,im,after,guides['features']))
  p.motion_design=(after,b,crs,guides['features'],job)
  def edit_again():
   dialog.accept()
   dh.begin(p,layer)
  edit=QPushButton('Edit Design');layout.addWidget(edit);edit.clicked.connect(edit_again)
  history=QPushButton('Version history');layout.addWidget(history)
  history.clicked.connect(lambda:dh.history(p,layer))
  from .motion import open_latest
  motion=QPushButton('AI Designer Motion');layout.addWidget(motion)
  motion.clicked.connect(lambda:open_latest(p))
  close=QPushButton('Close');layout.addWidget(close);close.clicked.connect(dialog.accept)
  dialog.exec()


def edit_existing(p,msg):
 """An iterative edit uses the immutable design grid, original context and
 current version. Never add a second visible raster for the same design."""
 layer,manifest,record,previous=dh.target(p)
 b,crs,site,size=dh.grid(record)
 w,h=size
 tier='4K' if max(size)==3840 else '2K'
 if tier=='4K' and p.agent_plan!='Pro Plus':
  raise ValueError('This design uses a 4K grid. Pro Plus is required to generate another 4K version. You can still view or restore it.')
 # A legacy alpha bounding box is pixel-derived, not guaranteed to match
 # the original exact Free-plan frame. Recover a matching saved site if possible.
 if p.agent_plan=='Trial' and record.get('legacy'):
  def matches(g):
   try:
    expected=frame(g,crs,size)
    return abs(expected.width()-b.width())<.00001 and abs(expected.center().x()-b.center().x())<.00001 and abs(expected.center().y()-b.center().y())<.00001
   except ValueError:return False
  if not matches(site):
   found=None
   for _,geom,src in getattr(p,'saved_areas',[]):
    g=G(geom)
    if src!=crs and g.transform(p.transform(src,crs))!=0:continue
    if matches(g):
     found=g;break
   if found is None:
    raise ValueError('This older Free design lacks its exact original site boundary. Save the original selection or generate a new design when eligible.')
   site=found
 bounds=site_metrics(site,p.agent_plan)
 mode=p.image_action.currentText()
 if mode=='Auto':mode='Enhance'
 dialog=QDialog(p.dock);dialog.setWindowTitle('AI Designer · Edit Design');form=QFormLayout(dialog)
 info=QLabel(dh.label(record,previous)+' · '+record['name']);info.setWordWrap(True);form.addRow(info)
 note=QLabel(f'{tier} · Same geographic grid. Review starts in local edit mode: mark the new paths, objects or areas you want to change. Uncheck Edit marked shapes only to redesign the full site. One image credit on generation.')
 note.setWordWrap(True);form.addRow(note)
 if record.get('legacy'):
  warning=QLabel('Imported legacy design: new edits are limited to its existing nontransparent footprint.');warning.setWordWrap(True);form.addRow(warning)
 blend=QCheckBox('Soften inside edges on aerial imagery');blend.setChecked(True);form.addRow(blend)
 context=QComboBox();context.addItems(['Auto','Aerial photo','Site plan','Satellite imagery']);form.addRow('Interpret as',context)
 analysis=QComboBox();analysis.addItems(['Manual only','AI analysis + manual correction']);form.addRow('Site review',analysis)
 buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel);buttons.button(QDialogButtonBox.StandardButton.Ok).setText('Review design')
 buttons.accepted.connect(dialog.accept);buttons.rejected.connect(dialog.reject);form.addRow(buttons)
 if not dialog.exec():return
 with stage(p,'Loading the current design'):
  parent=dh.rgba_raster(dh.version_path(manifest,previous),record)
  base=dh.original(manifest,record)
  im=dh.composite(base,parent)
  mask=stencil(site,b,size)
 if np.any((pixels(im)[:,:,3]<200)&(pixels(mask)[:,:,3]==0)):
  raise ValueError('Missing source pixels inside this design.')
 from .review_ui import review
 approved=review(p,im,mask,b,site,mode,msg,tier,analysis.currentIndex()==1,bounds,crs=crs,local_only=True)
 if not approved:return
 mode,g,guides,visual,hard_shapes=approved
 hard=np.zeros((h,w),dtype=bool)
 for shape in hard_shapes:
  if not shape.isEmpty() and shape.area()>0:hard|=pixels(stencil(shape,b,size))[:,:,3]==0
 mask=stencil(g,b,size)
 from .strict_masks import enforce
 mask=enforce(mask,b,visual)
 from .image_arrays import write_pixels
 data_mask=pixels(mask)
 data_mask[hard,3]=255
 if record.get('legacy'):data_mask[pixels(parent)[:,:,3]==0,3]=255
 write_pixels(mask,data_mask)
 mask_alpha=data_mask[:,:,3]
 if not np.any(mask_alpha==0) or not np.any(mask_alpha>0):raise ValueError('No valid editable pixels remain in this design.')
 from .spatial_guides import guided_source, generation_prompt
 generation_msg=generation_prompt(msg,visual)
 source_png=encode(guided_source(im,b,g,visual,mask=mask))
 mask_png=encode(mask)
 validate_edit_payload(generation_msg,source_png,mask_png,size,guides)
 job=str(uuid.uuid4())
 # Carry forward nonmodified line routes for Motion (only when they do not
 # intersect the approved edit geometry); the API still receives only the new guides.
 retained=dh.retained_routes(previous.get('features',[]),g,b)
 motion_features=retained+guides['features']
 v=dh.new_version(record,msg,job,motion_features,parent=previous['number'])
 path=dh.version_path(manifest,v)
 with path.open('xb'):pass
 path.unlink()
 p.say(msg,True);p.say('Editing '+dh.label(record,previous)+'…')
 with stage(p,'Generating the design edit'):
  result_data=cloud.call(p,'images/edit',dict(id=job,site=bounds,mode=mode,size=f'{w}x{h}',side=b.width(),context=context.currentText(),layout=False,prompt=generation_msg,source=source_png,mask=mask_png,**guides))
 with stage(p,'Integrating edited pixels and saving version'):
  result=QImage.fromData(base64.b64decode(result_data['image']),'PNG').convertToFormat(QImage.Format.Format_RGBA8888)
  if result.size()!=parent.size():raise ValueError('Unexpected generated image dimensions.')
  radius=min(12,round(.32*w/b.width())) if blend.isChecked() and context.currentText()!='Site plan' else 0
  alpha=edge_alpha(mask,radius)
  merged=dh.merge(parent,result,alpha,hard,record.get('legacy',False))
  # export's transparent-RGB normalization is intentional for the new version;
  # unchanged visible RGB and all alpha values remain exact.
  export(path,merged,mask,b,crs,alpha=pixels(merged)[:,:,3])
  dh.commit(manifest,record,v)
  dh.switch(p,layer,manifest,record,v)
  p.motion_layer_id=layer.id()
  layer.setCustomProperty('linkgeo/image_chip',dh.label(record,v)+' · '+record['name'])
  after=dh.composite(base,merged)
 p.input.clear()
 p.update_area_dots()
 p.say(f"Saved {dh.label(record,v)} in the same design layer. {result_data['images']} image credits left.")
 p.motion_design=(after,b,crs,motion_features,job)
 try:cloud.check(p)
 except Exception:
   logging.getLogger(__name__).warning("Could not refresh license usage after saving the design.")
 from qgis.PyQt.QtWidgets import QPushButton,QVBoxLayout
 from .compare_view import compare
 from .motion import open_latest
 result_dialog=QDialog(p.dock);result_dialog.setWindowTitle('Design generated');layout=QVBoxLayout(result_dialog)
 for title,callback in (
  ('Compare Before / After',lambda:compare(result_dialog,im,after,guides['features'])),
  ('Version history',lambda:dh.history(p,layer)),
  ('AI Designer Motion',lambda:open_latest(p)),
  ('Continue editing',result_dialog.accept)):
  button=QPushButton(title);layout.addWidget(button);button.clicked.connect(callback)
 result_dialog.exec()
