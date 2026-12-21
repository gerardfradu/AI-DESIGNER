"""Non-destructive scene editing. All caches are local to the QGIS profile."""
from .qt_compat import string_field_type
import hashlib,uuid
from pathlib import Path
import numpy as np
from qgis.core import (QgsMapSettings,QgsMapRendererParallelJob,QgsRasterLayer,QgsGeometry as G,
 QgsField,QgsRectangle,QgsPointXY)
from qgis.PyQt.QtCore import Qt,QSize,QVariant,QPointF,QRectF,QEventLoop,QTimer
from qgis.PyQt.QtGui import QImage,QPainter,QColor,QPolygonF,QPainterPath
from .image_arrays import pixels,write_pixels
from qgis.PyQt.QtWidgets import QInputDialog
from . import cloud,urban
from .photos import cache_raster,photo_symbol
CUT='ground_detached080'
def eligible(k):
 if k.startswith('eco_') and k in urban.URBAN and k!='eco_pv_module' and 'kit' not in urban.URBAN[k]:return True
 return k.startswith('scene_') or k=='hospitals' or urban.URBAN.get(k,{}).get('scene') or urban.URBAN.get(k,{}).get('group') in ('Urban districts','Infrastructure','Parking','Buildings')
def dest(tag):
 folder=cloud.cache.parent/'strata081'
 folder.mkdir(exist_ok=True,parents=True)
 return str(folder/(hashlib.sha256(str(tag).encode()).hexdigest()+'.png'))
def stats(im):
 sample=im.scaled(128,128).convertToFormat(QImage.Format.Format_RGBA8888)
 a=pixels(sample)
 x=a[a[:,:,3]>200,:3].astype(float)
 if len(x)<100:raise ValueError('The selected raster has no usable imagery here.')
 return np.r_[x.mean(0),x.mean(1).std()].round(2)
def sample(p,g,layer):
 if not layer or not layer.isValid():raise ValueError('Choose an available orthophoto layer.')
 ms=QgsMapSettings();ms.setLayers([layer]);ms.setDestinationCrs(p.crs)
 ms.setTransformContext(p.project.transformContext())
 b=g.boundingBox();ms.setExtent(b);ms.setBackgroundColor(QColor(0,0,0,0))
 r=b.width()/max(.0001,b.height())
 ms.setOutputSize(QSize(max(8,int(min(1,r)*512)),max(8,int(min(1,1/r)*512))))
 job=QgsMapRendererParallelJob(ms)
 wait=QEventLoop();job.finished.connect(wait.quit)
 timer=QTimer();timer.setSingleShot(True);timer.timeout.connect(job.cancelWithoutBlocking)
 timer.start(12000);job.start()
 if job.isActive():wait.exec(QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)
 if not timer.isActive() or job.errors():raise ValueError('Could not render this raster. Check coverage or choose another layer.')
 timer.stop()
 image=job.renderedImage().convertToFormat(QImage.Format.Format_RGBA8888)
 if image.isNull():raise ValueError('The raster returned no image.')
 mask=QImage(image.size(),QImage.Format.Format_ARGB32)
 mask.fill(Qt.GlobalColor.transparent)
 transform=ms.mapToPixel()
 path=QPainterPath()
 path.setFillRule(Qt.FillRule.OddEvenFill)
 for polygon in g.asMultiPolygon() if g.isMultipart() else [g.asPolygon()]:
  for ring in polygon:
   pts=QPolygonF()
   for v in ring:
    q=transform.transform(v)
    pts.append(QPointF(q.x(),q.y()))
   path.addPolygon(pts)
 paint=QPainter(mask);paint.fillPath(path,QColor('white'));paint.end()
 a=pixels(image)
 x=a[(pixels(mask)[:,:,3]>0)&(a[:,:,3]>200),:3].astype(float)
 if len(x)<8:raise ValueError('Too few visible pixels inside the selection. Check coverage or choose a larger area.')
 return np.r_[x.mean(0),x.mean(1).std()].round(2)
def tone(im,ref,amount):
 if not amount:return
 a=stats(im);gain=np.clip(ref[3]/max(1,a[3]),.78,1.22)
 delta=ref[:3]-a[:3];delta=np.clip(.55*delta.mean()+.45*delta,-48,48)
 x=np.arange(256)[:,None]
 lut=np.clip(np.rint(x+amount*((x-a[:3])*(gain-1)+delta)),0,255).astype('uint8')
 data=pixels(im)
 for i in range(3):data[:,:,i]=lut[:,i][data[:,:,i]]
 write_pixels(im,data)
def floor(im,k):
 # Reconstruct a permanent substrate from the original, independent of edits.
 key=k.removesuffix('_v82').removesuffix('_v83')
 grass=key in {'scene_'+str(i) for i in (0,1,3,4,10,11,12,16,18,19,21,26,27,28,29,30,31)} or urban.URBAN.get(key,{}).get('group')=='Parks'
 sand=key=='scene_20'
 a=pixels(im);h,w=a.shape[:2]
 n=max(1,min(12,min(h,w)//100))
 rows,cols=h//n,w//n
 blocks=a[:rows*n,:cols*n,:3].reshape(rows,n,cols,n,3).transpose(0,2,1,3,4)
 mean=blocks.mean((2,3),dtype=np.float32)
 r,g,b=mean.transpose(2,0,1)
 dev=blocks[:,:,:,:,1].std((2,3),dtype=np.float32)
 if grass:
  cost=dev+abs(g-133)*.21+abs(g-r-17)*.48+abs(g-b-62)*.23
  valid=(g>90)&(g<182)&(g-r>2)&(g-r<36)&(g-b>32)&(r-b>26)&(g-b>45)&(dev<15)
  fallback=[115,134,70]
 elif sand:
  cost=dev+abs(g-182)*.25+abs(r-g-17)*.5+abs(g-b-35)*.38
  valid=(r>g)&(g>145)&(g-b>14)&(dev<13)
  fallback=[204,185,151]
 else:
  cost=dev+abs(g-146)*.24+abs(g-r)*.6+abs(g-b-6)*.6
  valid=(abs(g-r)<16)&(abs(g-b)<22)&(dev<12)&(g>100)&(g<192)
  fallback=[149,148,142]
 rng=np.random.default_rng(int(hashlib.sha256(k.encode()).hexdigest()[:8],16))
 if valid.any():
  valid &= cost<=np.percentile(cost[valid],85)
  target=np.median(mean[valid],axis=0)
 else:target=np.array(fallback)
 # Propagate nearby surface colours into occluded regions at several scales.
 field=np.zeros((rows,cols,3),np.float32)
 for scale,amp in ((11,10),(4,6),(1,3)):
  noise=rng.normal(128,amp,(rows//scale+2,cols//scale+2)).clip(0,255).astype('uint8')
  grid=QImage(noise.data,noise.shape[1],noise.shape[0],noise.shape[1],QImage.Format.Format_Grayscale8)
  grid=grid.scaled(cols,rows,Qt.AspectRatioMode.IgnoreAspectRatio,Qt.TransformationMode.SmoothTransformation).convertToFormat(QImage.Format.Format_RGBA8888)
  field+=pixels(grid)[:,:,:1].astype('float32')-128
 field*=1.35 if grass else .55
 field+=target
 weights=valid.astype('float32')[:,:,None]
 for step in (12,5,2,1):
  z=np.concatenate((mean*weights,weights),axis=2)
  for axis in (0,1):
   pad=[(0,0)]*3;pad[axis]=(step+1,step)
   z=np.pad(z,pad).cumsum(axis=axis)
   z=(np.take(z,range(2*step+1,z.shape[axis]),axis)-np.take(z,range(z.shape[axis]-2*step-1),axis))/(2*step+1)
  field=(field*.19+z[:,:,:3])/(.19+z[:,:,3:])
 field[valid]=mean[valid]
 img=np.ascontiguousarray(field.clip(0,255),dtype=np.uint8)
 base=QImage(img.data,cols,rows,cols*3,QImage.Format.Format_RGB888).scaled(cols*n,rows*n,Qt.AspectRatioMode.IgnoreAspectRatio,Qt.TransformationMode.SmoothTransformation).convertToFormat(QImage.Format.Format_RGBA8888)
 out=im.copy();data=pixels(out)
 base_data=pixels(base)
 # Borrow only fine grain, never transplant an entire path or crown.
 samples=blocks[valid].astype('float32')
 if len(samples):samples-=samples.mean((1,2),keepdims=True)
 for j in range(rows):
  strip=base_data[j*n:j*n+n,:,:3].astype('float32')
  if len(samples):
   grain=samples[rng.integers(len(samples),size=cols)].transpose(1,0,2,3).reshape(strip.shape)
   strip+=np.clip(grain,-17,17)
  else:strip+=rng.normal(0,5,strip.shape[:2]+(1,))
  data[j*n:j*n+n,:cols*n,:3]=np.clip(strip,0,255)
 # Keep source ground exactly where the texture and colour agree.
 dst=data[:rows*n,:cols*n,:3].reshape(rows,n,cols,n,3).transpose(0,2,1,3,4)
 dst[valid]=blocks[valid]
 if cols*n<w:data[:,cols*n:]=data[:,cols*n-1:cols*n]
 if rows*n<h:data[rows*n:]=data[rows*n-1:rows*n]
 write_pixels(out,data)
 return out
def backing(f,g,k,art):
 if not cloud.pair(k) or (art and k in urban.URBAN):return None
 axis=G.fromWkt(str(f['axis'])) if f['axis'] else None
 if k in urban.URBAN:return urban.image_path(k,g,float(f['width_m']),axis,False,True)
 from .photos import texture_file,frame_for_site
 if k=='hospitals':return texture_file('scene_34',frame_for_site(34,g),True)
 return texture_file(k,axis,True)

def render(src,k,shape,mask,ref,amount,substrate=None):
 stamp=("pair90",substrate,src,k,str(ref),amount)
 base=dest(('soil',stamp));top=dest(('objects',stamp,mask.asWkt(9) if mask else '',shape.asWkt(9) if mask else ''))
 if Path(base).exists() and Path(top).exists():return base,top
 im=QImage(src).convertToFormat(QImage.Format.Format_RGBA8888)
 if im.isNull():raise ValueError('Missing source photograph.')
 if not Path(base).exists():
  soil=QImage(substrate).convertToFormat(QImage.Format.Format_RGBA8888) if substrate else floor(im,k)
  if soil.isNull() or soil.size()!=im.size():raise ValueError('Scene and ground are misaligned.')
  tone(soil,ref,amount)
  cache_raster(base,soil)
 tone(im,ref,amount)
 if mask:
  b=shape.boundingBox();path=QPainterPath()
  for poly in mask.asMultiPolygon() if mask.isMultipart() else [mask.asPolygon()]:
   for ring in poly:
    path.addPolygon(QPolygonF([QPointF((v.x()-b.xMinimum())*im.width()/b.width(),(b.yMaximum()-v.y())*im.height()/b.height()) for v in ring]))
  # Soften the inner edge only. Outside the selection stays intact.
  cut=QImage(im.size(),QImage.Format.Format_RGBA8888);cut.fill(Qt.GlobalColor.transparent)
  paint=QPainter(cut);paint.fillPath(path,QColor('white'));paint.end()
  image_data=pixels(im);alpha=image_data[:,:,3]
  inside=pixels(cut)[:,:,3]>0
  fade=inside.copy()
  radius=max(2,min(9,min(im.width(),im.height())//175))
  for d in range(radius):
   alpha[fade]=np.minimum(alpha[fade],round(175*(1-d/(radius-1))))
   pad=np.pad(fade,1,mode='edge')
   fade=pad[1:-1,:-2]&pad[1:-1,2:]&pad[:-2,1:-1]&pad[2:,1:-1]&fade
  write_pixels(im,image_data)
 # Keep original overviews for untouched scenes and avoid black halos on transparency.
 for suffix in ('_160','_320','_640',''):
  orig=src[:-4]+suffix+'.png'
  if not mask and not amount and Path(orig).exists():part=QImage(orig).convertToFormat(QImage.Format.Format_RGBA8888)
  elif suffix:part=im.scaled(int(suffix[1:]),int(suffix[1:]),Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation).convertToFormat(QImage.Format.Format_RGBA8888)
  else:part=im
  soil=QImage(base[:-4]+suffix+'.png').convertToFormat(QImage.Format.Format_RGBA8888)
  if part.size()==soil.size():
   t=pixels(part);t[:,:,3][np.all(t==pixels(soil),axis=2)]=0;write_pixels(part,t)
  if not part.save(top[:-4]+suffix+'.png'):raise ValueError('Cannot write the object layer.')
 return base,top
def identity(k,g):return (k,g.asWkt(7))
def expand(p,layers):
 old={}
 for layer in p.layers(p.current):
  if layer.fields().indexOf('erase_wkt')>=0 and not layer.customProperty('lg_floor',False):
   for f in layer.getFeatures():
    old[identity(str(f['kind']),f.geometry())]=str(f['erase_wkt'] or '')
 result=[]
 for layer in layers:
  first=next(layer.getFeatures(),None)
  if first is None or not eligible(str(first['kind'])):result.append(layer);continue
  key=str(first['kind']);title=layer.name()
  lower=layer.clone()
  lower.setCustomProperty('lg_floor',True);lower.setCustomProperty('linkgeo/generated',True)
  lower.setName(title+' · Ground');layer.setName(title+' · Objects')
  layer.dataProvider().addAttributes([QgsField('erase_wkt',string_field_type())])
  layer.updateFields();idx=layer.fields().indexOf('photo');ed=layer.fields().indexOf('erase_wkt')
  updates={};floors={}
  for f,other in zip(layer.getFeatures(),lower.getFeatures()):
   g=f.geometry();token=identity(key,g)
   wkt=old.get(token,'');mask=G.fromWkt(wkt) if wkt and wkt!='NULL' else None
   edit=getattr(p,'scene_edit',None)
   if edit and token==edit[0]:
    mask=edit[1] if not mask else mask.combine(edit[1])
   ref,strength=profile(p,g)
   bottom,upper=render(f['photo'],key,g,mask,ref,strength,backing(f,g,key,p.style.currentIndex()))
   updates[f.id()]={idx:upper,ed:mask.asWkt(9) if mask else ''}
   floors[other.id()]={idx:bottom}
  for l,changes in ((lower,floors),(layer,updates)):
   if not l.dataProvider().changeAttributeValues(changes):raise ValueError('Could not prepare scene layers.')
   l.renderer().setSymbol(photo_symbol(next(l.getFeatures())['photo']))
  result.extend((lower,layer))
 return result
def can_clear(rows,zone):
 return any(g.intersects(zone) and (True if eligible(k) else k!='verde' and not k.startswith('ground_') or k==CUT) for k,g,_,_ in rows)
def edit(p,zone,lift=False,extra=None):
 if p.preview:raise ValueError('Apply or discard your preview first.')
 if p.question:raise ValueError('Answer the current question first.')
 if zone is None or zone.isEmpty():raise ValueError('Draw a small area around one object, including its shadow.')
 rows=p.read(p.current)
 if not lift:
  rows=[r for r in rows if not (r[0]==CUT and zone.intersection(r[1]).area()>.5*r[1].area())]
 found=[]
 for layer in p.layers(p.current):
  if layer.customProperty('lg_floor',False):continue
  for f in layer.getFeatures():
   k=str(f['kind']);g=f.geometry()
   if eligible(k) and g.intersects(zone) and g.intersection(zone).area()>0:found.append((f,k,g))
 if not lift:
  from .design import outside_site,W
  kept=[]
  for row in rows:
   key,geom,width,axis=row
   if eligible(key) or key==CUT or key=='verde' or key.startswith('ground_') or not geom.intersects(zone):
    kept.append(row)
   elif geom.type()==W.GeometryType.PointGeometry:continue
   elif geom.type()==W.GeometryType.PolygonGeometry:
    if key in urban.URBAN:
     if not zone.contains(geom.pointOnSurface()):kept.append(row)
    else:kept.extend(outside_site([row],zone))
   else:kept.append(row)
  rows=kept
  if not found:

   if [(k,g.asWkt(9)) for k,g,w,a in rows]==[(k,g.asWkt(9)) for k,g,w,a in p.read(p.current)]:raise ValueError('No editable objects in this area.')
   return p.showrows(rows+(extra or []),allow_empty=True)
 if not found:raise ValueError('Select part of an applied aerial layout.')
 f,k,g=found[0]
 if len(found)>1:
  from .design import PRESETS
  labels=[str(i+1)+' · '+(PRESETS[int(v[1].split('_')[1])] if v[1].startswith('scene_') else urban.URBAN.get(v[1],{}).get('label',v[1])) for i,v in enumerate(found)]
  label,ok=QInputDialog.getItem(p.dock,'Overlapping layouts','Edit which scene?',labels,0,False)
  if not ok:return
  f,k,g=found[labels.index(label)]
 patch=g.intersection(zone)
 if lift and patch.area()>=g.area()*.98:raise ValueError('Draw a smaller area around the tree, lake or building.')
 if lift:
  for piece in patch.asGeometryCollection() if patch.isMultipart() else [patch]:
   if piece.area()>0:extract(rows,piece,g,f)
 if extra:rows.extend(extra)
 p.scene_edit=(identity(k,g),patch)
 try:p.showrows(rows)
 finally:p.scene_edit=None
 p.info.setText('Preview · Check the outline. Apply or discard. Check the exposed ground before applying.')
def extract(rows,patch,g,f):
  im=QImage(f['photo']);b=g.boundingBox();e=patch.boundingBox()
  sx=im.width()/b.width();sy=im.height()/b.height()
  region=QRectF((e.xMinimum()-b.xMinimum())*sx,(b.yMaximum()-e.yMaximum())*sy,e.width()*sx,e.height()*sy)
  obj=QImage(max(1,round(region.width())),max(1,round(region.height())),QImage.Format.Format_ARGB32)
  obj.fill(Qt.GlobalColor.transparent)
  painter=QPainter(obj);painter.drawImage(QRectF(obj.rect()),im,region);painter.end()
  num=uuid.uuid4().int%10**12
  cache_raster(dest(('piece',num)),obj)
  rows.append((CUT,patch,num,None))
def profile(p,g):
 if p.style.currentIndex():return None,0
 for zone,crs,ref,strength in reversed(p.ortho_profiles):
  test=G(zone)
  if crs!=p.crs:test.transform(p.transform(crs,p.crs))
  if g.intersects(test) and g.intersection(test).area()>0:return ref,strength
 return None,0

def settings(p):
 if p.preview or p.question or p.stages:raise ValueError('Finish the current edit first.')
 if p.style.currentIndex():raise ValueError('Choose Realistic to match an orthophoto.')
 if p.free_mode or p.bound is None:
  source=p.selection_layer()
  if source is not None:p.save_selected_polygons(source)
 if p.free_mode or p.bound is None or p.bound.isEmpty():raise ValueError('Draw an area or activate a saved selection first.')
 zone=G(p.bound)
 layers=[l for l in p.project.mapLayers().values() if isinstance(l,QgsRasterLayer) and l.isValid()]
 choices=['Original colours']+[str(i+1)+' · '+l.name() for i,l in enumerate(layers)]
 if not layers and not p.ortho_profiles:raise ValueError('Load a raster orthophoto first.')
 title,ok=QInputDialog.getItem(p.dock,'Match orthophoto',f'Active area · {zone.area():,.1f} m² · Reference raster',choices,1 if layers else 0,False)
 if not ok:return
 idx=choices.index(title);amount=0;ref=None
 if idx:
  amount,ok=QInputDialog.getInt(p.dock,'Colour adaptation','Strength (%)',55,0,100,5)
  if not ok:return
  if amount:ref=sample(p,zone,layers[idx-1])
 rows=p.read(p.current)
 old=p.ortho_profiles
 p.ortho_profiles=[r for r in old if r[1]!=p.crs or not zone.equals(r[0])]+[(zone,p.crs,ref,amount/100.)]
 try:
  if any(eligible(k) and g.intersects(zone) and g.intersection(zone).area()>0 for k,g,w,a in rows):
   p.showrows(rows)
   p.ortho_before=old
  else:p.info.setText('Colours set for scenes in this area.')
 except Exception:
  p.ortho_profiles=old
  raise
