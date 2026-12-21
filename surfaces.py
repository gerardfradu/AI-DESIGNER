"""Sample a layout along a metric axis, retaining the editable polygon and line."""
import hashlib,math,os
from qgis.PyQt.QtCore import QStandardPaths
from qgis.PyQt.QtGui import QImage
from .photos import frame_for_site,source_file,texture_file,cache_raster
from .finishes import ROOFS,FAMILY
from .image_arrays import pixels,write_pixels

def surface_file(key,geom,width,axis):
    from .design import site_axis,parts
    import numpy as np
    if key in ROOFS:
        path=texture_file('scene_33',frame_for_site(33,geom))
        if key=='single_building': return path
        signature=path
    else:
        if not axis or axis.isEmpty():
            axis,width=span(geom)
        signature=geom.asWkt(6)+axis.asWkt(6)+str(width)
    directory=os.path.join(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation),'linkgeo_designer','photo_fills')
    os.makedirs(directory,exist_ok=True)
    target=os.path.join(directory,hashlib.sha256(('strip7'+key+signature).encode()).hexdigest()+'.png')
    if all(os.path.isfile(target[:-4]+suffix+'.png') for suffix in ('','_160','_320','_640')):
        return target
    if key in ROOFS:
        img=QImage(path).convertToFormat(QImage.Format.Format_RGB32)
    else:
        img=ribbon(key,geom,width,axis)
    if key not in ('layout_road','layout_path','path_red','path_pale'):
        data=pixels(img)
        rgb=data[:,:,2::-1]
        # Shade the selected finish with the original highlights and relief.
        base,gain,tint={
          'single_slate':(82,.68,(.94,1,1.08)), 'single_white':(205,.61,(1.02,1,.96)),
          'single_brown':(102,.73,(1.19,.88,.67)), 'road_light':(161,.82,(1.01,1,.97)),
          'road_red':(112,.93,(1.40,.77,.66)), 'path_dark':(84,.86,(.97,1,1.02))
        }[key]
        for start in range(0,img.height(),128):
            band=rgb[start:start+128]
            lum=band.mean(axis=2,dtype=np.float32)
            val=(lum-(122 if key in ROOFS else 109 if FAMILY[key]=='road' else 185))*gain+base
            color=val[:,:,None]*np.array(tint,dtype=np.float32)
            if FAMILY[key]=='road':
                keep=np.clip((lum-155)/50,0,1)[:,:,None]
                color=color*(1-keep)+band*keep
            band[:]=np.clip(color,0,255)
        write_pixels(img,data)
    return cache_raster(target,img)

def ribbon(key,geom,width,axis,urban_source=None):
    import numpy as np
    # Pixel windows in the shipped artwork, expressed on a 660 px wide preview.
    # Samples include the actual paving, kerbs, markings and shadows.
    if urban_source:window=(0,0,0,660,660)
    elif FAMILY[key]=='road': window=(8,0,221,660,316)
    elif key=='layout_path': window=(31,376,350.5,397,353.8)
    elif key=='path_red': window=(8,122,177,181,193)
    else: window=(8,35,157,150,168)
    idx,left,top,right,bottom=window
    source=QImage(urban_source or source_file(idx)).convertToFormat(QImage.Format.Format_RGB32)
    if source.isNull(): raise ValueError('Missing source layout.')
    scale=source.width()/660
    x0,y0,x1,y1=[round(n*scale) for n in (left,top,right,bottom)]
    strip=pixels(source) if urban_source else pixels(source)[y0:y1,x0:x1]
    h,w=strip.shape[:2]
    # At close range keep the fine texture of the original path material.
    grain=None
    if key=='layout_path':
        from .photos import MATERIALS_DIR
        detail=QImage(os.path.join(MATERIALS_DIR,'path_decomposed_granite.png')).convertToFormat(QImage.Format.Format_RGB32)
        if not detail.isNull():
            grain=pixels(detail)[:,:,:3].mean(axis=2,dtype=np.float32)
            grain=np.clip((grain-grain.mean())*.55,-34,34)
            enlarged=source.copy(x0,y0,w,h).scaled(w*12,h*12,1,1)
            strip=pixels(enlarged)
            h,w=strip.shape[:2]
    box=geom.boundingBox()
    width=max(.05,width)
    res=max(width/min(h,160),max(box.width(),box.height())/2048)
    nx=max(2,math.ceil(box.width()/res))
    ny=max(2,math.ceil(box.height()/res))
    sx,sy=box.width()/nx,box.height()/ny
    image=QImage(nx,ny,QImage.Format.Format_RGB32)
    image.fill(source.pixel(x0,y0))
    data=pixels(image)
    best=np.full((ny,nx),np.inf,np.float32)
    for line in axis.asGeometryCollection() if axis.isMultipart() else [axis]:
        line=line.simplify(max(res*.25,width*.005))
        pts=line.asPolyline()
        length=line.length()
        start=-length/2
        for a,b in zip(pts,pts[1:]):
            d=a.distance(b)
            if d<1e-8: continue
            ux,uy=(b.x()-a.x())/d,(b.y()-a.y())/d
            pad=width*.6+3*res
            i=max(0,int((min(a.x(),b.x())-pad-box.xMinimum())/sx))
            j=min(nx,1+int((max(a.x(),b.x())+pad-box.xMinimum())/sx))
            lo=max(0,int((box.yMaximum()-max(a.y(),b.y())-pad)/sy))
            hi=min(ny,1+int((box.yMaximum()-min(a.y(),b.y())+pad)/sy))
            if i>=j or lo>=hi:
                start+=d
                continue
            x=(np.arange(i,j,dtype=np.float32)+.5)*sx+(box.xMinimum()-a.x())
            for l in range(lo,hi,96):
                end=min(hi,l+96)
                y=(box.yMaximum()-a.y())-(np.arange(l,end,dtype=np.float32)[:,None]+.5)*sy
                t=x*ux+y*uy
                side=x*uy-y*ux
                dist=side**2+(t-np.clip(t,0,d))**2
                old=best[l:end,i:j]
                mask=dist<old
                old[mask]=dist[mask]
                u=np.floor((start+t[mask])*h/width+w/2).astype(np.int32)%(2*w)
                v=np.clip((.5+side[mask]/width)*h,0,h-1).astype(np.int32)
                samples=strip[v,np.minimum(u,2*w-1-u)]
                if grain is not None:
                    noise=grain[v%grain.shape[0],np.floor((start+t[mask])*h/width).astype(np.int32)%grain.shape[1]]
                    samples[:,:3]=np.clip(samples[:,:3]+noise[:,None],0,255)
                data[l:end,i:j][mask]=samples
            start+=d
    write_pixels(image,data)
    return image

def span(geom):
    """Cover every point of the rotated envelope with one full-width strip."""
    from .design import G,P
    ring=geom.orientedMinimumBoundingBox()[0].asPolygon()[0]
    a,b,c,d=ring[:4]
    if a.distance(b)<b.distance(c): a,b,c,d=b,c,d,a
    def mid(x,y): return P((x.x()+y.x())*.5,(x.y()+y.y())*.5)
    return G.fromPolylineXY([mid(a,d),mid(b,c)]),b.distance(c)*1.002

def ground_file(key):
    MATERIALS_DIR=os.path.join(os.path.dirname(__file__),'materials')
    from .design import GROUND_COLORS
    from qgis.PyQt.QtGui import QColor
    from qgis.PyQt.QtCore import QSaveFile,QIODevice
    import numpy as np
    directory=os.path.join(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation),'linkgeo_designer','ground')
    os.makedirs(directory,exist_ok=True)
    file=os.path.join(directory,key+'.png')
    if not os.path.isfile(file):
        img=QImage(os.path.join(MATERIALS_DIR,'rubber_play.png' if key=='ground_rubber_blue' else 'asphalt.png')).scaledToWidth(512).convertToFormat(QImage.Format.Format_RGB32)
        data=pixels(img)
        rgb=data[:,:,2::-1]
        gray=rgb.mean(axis=2)
        rgb[:]=np.clip(np.array(QColor(GROUND_COLORS['blue' if key=='ground_rubber_blue' else key[7:]][0]).getRgb()[:3])+
                       np.clip(gray-gray.mean(),-36,36)[:,:,None]*.72,0,255)
        write_pixels(img,data)
        out=QSaveFile(file)
        if not out.open(QIODevice.OpenModeFlag.WriteOnly) or not img.save(out,'PNG') or not out.commit():
            raise ValueError('Cannot cache ground texture.')
    return file
