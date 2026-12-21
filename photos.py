"""One photographic design per polygon. Texture coordinates travel with the feature."""
import hashlib
import math
import os

from qgis.core import (QgsGeometry as G, QgsPointXY as P, QgsProperty, QgsSymbolLayer,
                       QgsRasterFillSymbolLayer, QgsFillSymbol, QgsUnitTypes)
from qgis.PyQt.QtCore import QStandardPaths, QRectF, Qt
from qgis.PyQt.QtGui import QImage, QImageReader, QPainter, QTransform

from .cloud import cache,catalog
from .image_arrays import pixels,write_pixels
MATERIALS_DIR=str(cache)


def photo_key(key):
    return key.startswith(('scene_', 'detail_'))


def scene_key(index):
    key=f'scene_{index}_v83'
    if key in catalog['items']:return key
    key=f'scene_{index}_v82'
    return key if key in catalog['items'] else f'scene_{index}'

def source_file(index):
    return os.path.join(MATERIALS_DIR, f'aerial{index}.jpg')


def frame_for_site(index, site, turn=False):
    """Align the long side of the photograph with the site and crop around its centre."""
    from qgis.PyQt.QtCore import QSize
    filename=catalog['items'].get(scene_key(index),[f'aerial{index}.jpg'])[0]
    size=QSize(*catalog['files'][filename][1:])
    if not size.isValid():
        raise ValueError('This layout needs a photo from the complete Designer installation.')
    corners = site.orientedMinimumBoundingBox()[0].asPolygon()[0]
    a, b, c = corners[:3]
    if b.distance(c) > a.distance(b):
        a,b = b,c
    angle = math.atan2(b.y()-a.y(), b.x()-a.x())
    angle = (angle+math.pi/2) % math.pi - math.pi/2
    if turn:
        angle += math.pi
    ux,uy = math.cos(angle),math.sin(angle)
    local = G(site)
    origin = site.boundingBox().center()
    local.rotate(math.degrees(angle),origin)
    extent = local.boundingBox()
    center = extent.center()
    ratio = size.width()/size.height()
    # Limit distortion. On very narrow sites show a central slice of the scene.
    w = max(extent.width(),extent.height()*ratio/1.18)*1.003
    h = max(extent.height(),extent.width()/ratio/1.18)*1.003
    def uv(x,y):
        dx,dy = x-center.x(),y-center.y()
        return P(.5+dx/w,.5-dy/h)
    def map_uv(x,y):
        dx,dy = x-origin.x(),y-origin.y()
        return uv(origin.x()+dx*ux+dy*uy,origin.y()-dx*uy+dy*ux)
    return texture_frame(site,map_uv)


def texture_frame(geometry,convert):
    box = geometry.boundingBox()
    return G.fromPolylineXY([convert(box.xMinimum(),box.yMaximum()),
                             convert(box.xMaximum(),box.yMaximum()),
                             convert(box.xMinimum(),box.yMinimum())])


def subframe(old,frame,new,rotation=0):
    """Keep the original pixels registered when part of a design is cut out."""
    a,b,c = frame.asPolyline()
    bounds = old.boundingBox()
    def uv(x,y):
        if rotation:
            point = G.fromPointXY(P(x,y))
            point.rotate(-rotation,old.centroid().asPoint())
            x,y = point.asPoint().x(),point.asPoint().y()
        dx = (x-bounds.xMinimum())/bounds.width()
        dy = (bounds.yMaximum()-y)/bounds.height()
        return P(a.x()+(b.x()-a.x())*dx+(c.x()-a.x())*dy,
                 a.y()+(b.y()-a.y())*dx+(c.y()-a.y())*dy)
    return texture_frame(new,uv)


def texture_file(key,frame,base=False):
    """Prepare a local raster brush for QGIS, using a stable key across redraws."""
    index = int(key.split('_')[1])
    path = os.path.join(MATERIALS_DIR,catalog['items'][key][0]) if key.endswith(('_v82','_v83')) else source_file(index)
    from .cloud import pair
    paired=pair('hospitals' if key=='scene_34' else key,'base' if base else 'view')
    if paired:path=str(paired)
    if frame is None:
        return path
    stamp = 'mirror3|'+path+'|'+key+'|'+str(os.stat(path).st_mtime_ns)+'|'+frame.asWkt(9)
    digest = hashlib.sha256(stamp.encode()).hexdigest()
    directory = os.path.join(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation),
                             'linkgeo_designer','photo_fills')
    os.makedirs(directory,exist_ok=True)
    target = os.path.join(directory,digest+'.png')
    levels = (160,320,640)
    if os.path.isfile(target) and all(os.path.isfile(target[:-4]+f'_{n}.png') for n in levels):
        return target
    source = QImage(path)
    if source.isNull():
        raise ValueError('The aerial artwork could not be loaded.')
    a,b,c = [(p.x()*source.width(),p.y()*source.height()) for p in frame.asPolyline()]
    width = max(8,min(3000,round(math.hypot(b[0]-a[0],b[1]-a[1]))))
    height = max(8,min(3000,round(math.hypot(c[0]-a[0],c[1]-a[1]))))
    mapping = QTransform((b[0]-a[0])/width,(b[1]-a[1])/width,
                         (c[0]-a[0])/height,(c[1]-a[1])/height,a[0],a[1])
    inverse,ok = mapping.inverted()
    if not ok:
        raise ValueError('Cannot fit a photograph to a zero-width area.')
    image = QImage(width,height,QImage.Format.Format_RGB32)
    image.fill(Qt.GlobalColor.white)
    painter = QPainter(image)
    try:
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform,True)
        painter.setTransform(inverse)
        # Reflect the image outside its footprint. Samples close to a rotated
        # edge then contain nearby image colours even at very small scales.
        visible = mapping.mapRect(QRectF(0,0,width,height)).adjusted(-1,-1,1,1)
        sw,sh = source.width(),source.height()
        for x in range(math.floor(visible.left()/sw),math.ceil(visible.right()/sw)):
            for y in range(math.floor(visible.top()/sh),math.ceil(visible.bottom()/sh)):
                painter.save()
                painter.translate((x+x%2)*sw,(y+y%2)*sh)
                painter.scale(1-2*(x%2),1-2*(y%2))
                painter.drawImage(0,0,source)
                painter.restore()
    finally:
        painter.end()
    return cache_raster(target,image)

def cache_raster(target,image):
    width,height=image.width(),image.height()
    levels=(160,320,640)
    from qgis.PyQt.QtCore import QSaveFile,QIODevice
    def write(filename, raster):
        output = QSaveFile(filename)
        if not output.open(QIODevice.OpenModeFlag.WriteOnly) or not raster.save(output,'PNG') or not output.commit():
            raise ValueError('Cannot cache this photographic design in the QGIS profile.')
    for n in levels:
        small = image.scaled(min(width,n),min(height,n),Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation)
        if small.isNull():
            small = image
        elif max(width,height)>n:
            small = sharpen_overview(small)
        write(target[:-4]+f'_{n}.png',small)
    write(target,image)
    return target


def sharpen_overview(image):
    try:
        import numpy as np
    except ImportError:
        return image
    image=image.convertToFormat(QImage.Format.Format_RGB32)
    data=pixels(image)
    rgb=data[:,:,:3].astype(np.int16)
    padded=np.pad(rgb,((1,1),(1,1),(0,0)),mode='edge')
    mean=sum(padded[i:i+image.height(),j:j+image.width()] for i in range(3) for j in range(3))//9
    data[:,:,:3]=np.clip(rgb+np.clip((rgb-mean)*3//4,-24,24),0,255)
    write_pixels(image,data)
    return image


def photo_symbol(path):
    symbol = QgsFillSymbol.createSimple({'outline_style':'no'})
    symbol.setClipFeaturesToExtent(False)
    fill = QgsRasterFillSymbolLayer(path)
    fill.setCoordinateMode(QgsRasterFillSymbolLayer.FillCoordinateMode.Feature)
    set_scene_dimensions(fill)
    # Overview selection never sets the size of the brush.
    file_expr = """with_variable('px', max(bounds_width($geometry),bounds_height($geometry))
        * coalesce(@map_dpi,96) / (0.0254 * max(1,@map_scale)),
        CASE WHEN @px > 600 OR right("photo",4) <> '.png' THEN "photo"
        ELSE left("photo",length("photo")-4) ||
            CASE WHEN @px <= 145 THEN '_160.png' WHEN @px <= 300 THEN '_320.png'
                 ELSE '_640.png' END END)"""
    fill.setDataDefinedProperty(QgsSymbolLayer.Property.PropertyFile,QgsProperty.fromExpression(file_expr))
    symbol.changeSymbolLayer(0,fill)
    return symbol


def set_scene_dimensions(fill):
    fill.setSizeUnit(QgsUnitTypes.RenderUnit.RenderMapUnits)
    # The brush is drawn in destination map units. Feature coordinates are
    # usually metric even when the canvas uses degrees or Web Mercator.
    projected = ("CASE WHEN @map_crs IS NULL OR @map_crs = @layer_crs "
                 "THEN $geometry ELSE transform($geometry,@layer_crs,@map_crs) END")
    for prop,dim in ((QgsSymbolLayer.Property.PropertyWidth,'width'),
                     (QgsSymbolLayer.Property.PropertyHeight,'height')):
        expr = f'bounds_{dim}({projected})'
        fill.setDataDefinedProperty(prop,QgsProperty.fromExpression(expr))


def update_scene_dimensions(project):
    """Upgrade only stock Designer brushes, preserving image files and edits."""
    from qgis.core import QgsVectorLayer, QgsSingleSymbolRenderer
    for layer in project.mapLayers().values():
        if not isinstance(layer,QgsVectorLayer) or not layer.customProperty('linkgeo/generated',False):
            continue
        if layer.fields().indexOf('photo') < 0:
            continue
        renderer=layer.renderer()
        if not isinstance(renderer,QgsSingleSymbolRenderer):
            continue
        symbol=renderer.symbol()
        if not symbol or symbol.symbolLayerCount()!=1:
            continue
        fill=symbol.symbolLayer(0)
        if not isinstance(fill,QgsRasterFillSymbolLayer):
            continue
        props=fill.dataDefinedProperties()
        if (props.property(QgsSymbolLayer.Property.PropertyWidth).expressionString()=='bounds_width($geometry)'
                and props.property(QgsSymbolLayer.Property.PropertyHeight).expressionString()=='bounds_height($geometry)'):
            set_scene_dimensions(fill)
            layer.triggerRepaint()
