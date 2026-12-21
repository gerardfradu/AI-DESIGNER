"""Urban catalog. Both styles use the same editable geometry."""
from pathlib import Path
import math,hashlib,json,os,re
from qgis.core import QgsGeometry as G,QgsPointXY as P
from qgis.PyQt.QtGui import QImage,QPainter,QTransform
from qgis.PyQt.QtCore import QRectF
from . import cloud
from .photos import cache_raster
URBAN=json.loads(Path(__file__).with_name('urban.json').read_text(encoding='utf-8'))
def name(key,art):
    return key+('_art.jpg' if art else '_real.jpg')
def image_path(key,g,w,axis,art,base=False):
    paired=None if art else cloud.pair(key,'base' if base else 'view')
    src=paired or cloud.cache/name(key,art)
    if not src.is_file():raise ValueError('Missing urban material. Reinsert the item while connected.')
    road=URBAN[key]['group']=='Urban roads'
    if road:
        from .surfaces import span,ribbon
        if not axis or axis.isEmpty():axis,w=span(g)
        sig=g.asWkt(5)+axis.asWkt(5)+str(w)
    else:
        rect=g.orientedMinimumBoundingBox()[0].asPolygon()[0]
        a,b,c=rect[:3]
        if a.distance(b)<b.distance(c):a,b=b,c
        angle=math.degrees(math.atan2(b.y()-a.y(),b.x()-a.x()))%180
        if angle>90:angle-=180
        center=g.boundingBox().center()
        local=G(g)
        local.rotate(angle,center)
        extent=local.boundingBox()
        ratio=extent.width()/max(.000001,extent.height())
        dx=(extent.center().x()-center.x())/extent.width()
        dy=(extent.center().y()-center.y())/extent.height()
        sig='%.4f:%.5f:%.5f:%.5f:%.5f:%.5f'%(angle,ratio,dx,dy,g.boundingBox().width()/extent.width(),g.boundingBox().height()/extent.height())
    digest=hashlib.sha256(((str(src)+str(src.stat().st_mtime_ns) if paired else cloud.catalog['files'][src.name][0])+sig).encode()).hexdigest()
    folder=cloud.cache.parent/'urban06'
    folder.mkdir(exist_ok=True)
    target=str(folder/(digest+'.png'))
    if all(os.path.isfile(target[:-4]+s+'.png') for s in ('','_160','_320','_640')):return target
    if road:return cache_raster(target,ribbon(key,g,w,axis,str(src)))
    source=QImage(str(src))
    if source.isNull():raise ValueError('Could not load '+src.name)
    if source.height()>source.width():source=source.transformed(QTransform().rotate(90))
    bbox=g.boundingBox()
    scale=min(1800/max(bbox.width(),bbox.height()),max(source.width()/extent.width(),source.height()/extent.height()))
    x=max(2,round(bbox.width()*scale));y=max(2,round(bbox.height()*scale))
    out=QImage(x,y,QImage.Format.Format_RGB32)
    out.fill(source.pixel(0,0))
    paint=QPainter(out)
    try:
        paint.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform,True)
        paint.translate(x/2,y/2)
        paint.scale(x/bbox.width(),y/bbox.height())
        paint.rotate(-angle)
        paint.drawImage(QRectF(extent.xMinimum()-center.x(),center.y()-extent.yMaximum(),extent.width(),extent.height()),source)
    finally:paint.end()
    return cache_raster(target,out)

def building_cells(zone,size):
    from .design import box,parts
    out=[]
    for part in parts(zone):
        origin=part.boundingBox().center()
        a,b,c=part.orientedMinimumBoundingBox()[0].asPolygon()[0][:3]
        if a.distance(b)<b.distance(c):a,b=b,c
        angle=math.degrees(math.atan2(b.y()-a.y(),b.x()-a.x()))
        local=G(part);local.rotate(angle,origin)
        e=local.boundingBox()
        nx=min(32,max(2,round(e.width()/size)))
        ny=min(24,max(1,round(e.height()/(size*.75))))
        while nx*ny>160:
            if nx>=ny:nx-=1
            else:ny-=1
        dx=e.width()/nx;dy=e.height()/ny
        for i in range(nx):
            for j in range(ny):
                cell=box(P(e.xMinimum()+(i+.5)*dx,e.yMinimum()+(j+.5)*dy),dx,dy)
                cell.rotate(-angle,origin)
                for poly in parts(cell.intersection(part)):
                    if poly.area()>1e-8:out.append(poly)
    return out

def place_building(panel,key,mode=''):
    from .design import parts
    if panel.free_mode or panel.bound is None:return panel.place(key)
    if mode not in ('single','fill'):
        return panel.ask_choice(URBAN[key]['label']+' · Single or fill?',
            [('Single building','single','single|individual|uno|una|solo'),('Fill selection','fill','fill|rellena|rellenar|varios|varias|todos|todo')],
            lambda v:place_building(panel,key,v))
    geoms=parts(panel.bound) if mode=='single' else building_cells(panel.bound,URBAN[key]['width'])
    return panel.put([(key,g,0,None) for g in geoms])

def quick(panel,text):
    from .design import plain
    s=plain(text).strip()
    if re.search(r'\b(remove|replace|delete|rotate|resize|move|quita|elimina|borra|cambia|gira|mueve|with|con|and|y|except|without|sin|north|south|east|west|norte|sur|este|oeste|meters?|metres?|metros?|m2|m)\b',s):return False
    matches=[]
    for k,item in URBAN.items():
        for term in (item['label'],*item['aliases']):
            m=re.search(r'\b'+re.escape(plain(term))+r'\b',s)
            if m:matches.append((len(term),k,m.start(),m.end()))
    if not matches:return False
    _,key,a,b=max(matches)
    if any(i<a or j>b for _,k,i,j in matches):return False
    refs=re.findall(r'\b(?:area|selection|seleccion|zona)\s*#?\s*(\d+)\b',s)
    if len(refs)>1:return False
    rest=re.sub(r'\b(?:area|selection|seleccion|zona)\s*#?\s*\d+\b',' ',s[:a]+' '+s[b:])
    if re.search(r'\d',rest):return False
    if refs:
        panel.crs,_=panel.named_area_geometries()
        _,panel.bound=panel.area_ref(int(refs[0]))
        panel.free_mode=False
    panel.width_m.setValue(0);panel.length_m.setValue(0)
    if URBAN[key]['group']=='Buildings':
        mode='fill' if re.search(r'\b(fill|rellena|rellenar|llena|multiple|varios|varias)\b',s) else 'single' if re.search(r'\b(single|individual|solo|one)\b',s) else ''
        place_building(panel,key,mode)
    else:
        from .eco import handle
        handle(panel,key)
    return True
