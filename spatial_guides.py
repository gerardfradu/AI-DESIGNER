"""Temporary precision guidance; never used as the exported raster."""
import math,re
from qgis.PyQt.QtCore import Qt, QPointF, QRectF
from qgis.PyQt.QtGui import QImage, QPainter, QPainterPath, QPolygonF, QColor, QPen, QFont


def generation_prompt(prompt, visual):
    # The backend always supplies the legend, even at the 2,000 character limit.
    return prompt


def geometry_path(geometry,bounds,width,height):
    from .area_plan import polygon_parts
    path = QPainterPath()
    path.setFillRule(Qt.FillRule.OddEvenFill)
    for part in polygon_parts(geometry):
        for ring in part.asPolygon():
            path.addPolygon(QPolygonF([QPointF((v.x()-bounds.xMinimum())*width/bounds.width(),
                                               (bounds.yMaximum()-v.y())*height/bounds.height()) for v in ring]))
    return path

def draw_area_label(painter,geometry,bounds,width,height,label,color):
    from .area_plan import polygon_parts
    for part in polygon_parts(geometry):
        anchor,distance = part.poleOfInaccessibility(max(bounds.width(),bounds.height())/2000)
        if anchor.isEmpty():
            anchor=part.pointOnSurface()
            distance=0.
        p=anchor.asPoint()
        center=QPointF((p.x()-bounds.xMinimum())*width/bounds.width(),
                       (bounds.yMaximum()-p.y())*height/bounds.height())
        # Keep each label inside its own polygon, including holes.
        radius=distance*min(width/bounds.width(),height/bounds.height())
        font=QFont(painter.font())
        font.setPixelSize(max(7,min(round(width/70),round(radius/max(1,len(label)*.4)))))
        font.setBold(True)
        painter.save()
        painter.setClipPath(geometry_path(part,bounds,width,height), Qt.ClipOperation.IntersectClip)
        painter.setFont(font)
        fm=painter.fontMetrics()
        rect=QRectF(0,0,fm.horizontalAdvance(label)+8,fm.height()+4)
        rect.moveCenter(center)
        painter.setPen(QPen(QColor('white'),1))
        painter.setBrush(color)
        painter.drawRoundedRect(rect,3,3)
        painter.drawText(rect,Qt.AlignmentFlag.AlignCenter,label)
        painter.restore()

def compact_caption(text, maximum=32):
    """Short, literal user label; no category whitelist or invented use."""
    text=' '.join(str(text or '').split())
    text=re.sub(r'(?i)^(?:please\s+)?(?:create|add|build|design|make|install|crea(?:r)?|añade|añadir|construir|diseña(?:r)?|instala(?:r)?)\s+', '',text)
    text=re.sub(r'(?i)^(?:a|an|the|un|una|el|la)\s+', '',text)
    text=re.split(r'[.;,]',text,maxsplit=1)[0].strip()
    if len(text)>maximum:
        short=text[:maximum].rsplit(' ',1)[0]
        text=short if short else text[:maximum]
    return text


def _inside_footprint(painter,path,color,width,opacity):
    """A strong filled surface and a high-contrast boundary, both inside
    the exact footprint. The hue is a classification guide, not pavement.
    """
    painter.save()
    try:
        painter.setClipPath(path,Qt.ClipOperation.IntersectClip)
        shade=QColor(color);shade.setAlpha(opacity)
        painter.fillPath(path,shade)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255,255,255,235),width*2.4))
        painter.drawPath(path)
        painter.setPen(QPen(QColor(color),width*1.35))
        painter.drawPath(path)
    finally:
        painter.restore()


def _precision_area_labels(painter,geometry,bounds,width,height,data):
    """Use a readable ID plus the user's short use label when it fits.
    All label pixels are confined to the same part; tiny parts just show ID.
    """
    from .area_plan import polygon_parts
    label=str(data['marker'])
    caption=compact_caption(data.get('detail') or '')
    for part in polygon_parts(geometry):
        anchor,distance=part.poleOfInaccessibility(max(bounds.width(),bounds.height())/2000)
        if anchor.isEmpty():
            anchor=part.pointOnSurface();distance=0
        if anchor.isEmpty():continue
        point=anchor.asPoint()
        center=QPointF((point.x()-bounds.xMinimum())*width/bounds.width(),
                       (bounds.yMaximum()-point.y())*height/bounds.height())
        radius=distance*min(width/bounds.width(),height/bounds.height())
        painter.save()
        try:
            painter.setClipPath(geometry_path(part,bounds,width,height),Qt.ClipOperation.IntersectClip)
            font=QFont(painter.font());font.setBold(True)
            font.setPixelSize(max(7,min(round(width/65),round(radius*.48))))
            painter.setFont(font);fm=painter.fontMetrics()
            lines=[label]
            if caption and radius>15:
                # The label must fit a circle inside the part, not just its bbox.
                cw=max(fm.horizontalAdvance(label),fm.horizontalAdvance(caption))+12
                ch=2*fm.height()+8
                if math.hypot(cw/2,ch/2)<=radius*.9:
                    lines.append(caption)
            rw=max(fm.horizontalAdvance(line) for line in lines)+10
            rh=fm.height()*len(lines)+6
            box=QRectF(0,0,rw,rh);box.moveCenter(center)
            painter.setPen(QPen(QColor('white'),1.4));painter.setBrush(QColor(20,27,34,235))
            painter.drawRoundedRect(box,3,3)
            for i,line in enumerate(lines):
                painter.drawText(QRectF(box.x(),box.y()+3+i*fm.height(),box.width(),fm.height()),Qt.AlignmentFlag.AlignCenter,line)
        finally:painter.restore()


def _point_mark(painter,center,r,color):
    """Exact center is the dot intersection; radius is just symbol size."""
    painter.setBrush(Qt.BrushStyle.NoBrush)
    for stroke,weight in ((QColor('white'),3.6),(color,1.9)):
        painter.setPen(QPen(stroke,weight))
        painter.drawEllipse(center,r,r)
        painter.drawLine(center-QPointF(r*1.4,0),center+QPointF(r*1.4,0))
        painter.drawLine(center-QPointF(0,r*1.4),center+QPointF(0,r*1.4))
    painter.setPen(QPen(QColor('white'),1));painter.setBrush(color)
    painter.drawEllipse(center,max(1.7,r*.22),max(1.7,r*.22))
    painter.setBrush(Qt.BrushStyle.NoBrush)


def _line_mark(painter,pts,color,width):
    """Centerline, not a physical road-width buffer. Preserve every vertex."""
    if len(pts)<2:return
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QColor('white'),width+2.6,Qt.PenStyle.SolidLine,Qt.PenCapStyle.FlatCap,Qt.PenJoinStyle.MiterJoin))
    painter.drawPolyline(QPolygonF(pts))
    painter.setPen(QPen(color,width,Qt.PenStyle.SolidLine,Qt.PenCapStyle.FlatCap,Qt.PenJoinStyle.MiterJoin))
    painter.drawPolyline(QPolygonF(pts))
    painter.setPen(QPen(QColor('white'),1));painter.setBrush(color)
    r=max(2.2,width*.75)
    for endpoint in (pts[0],pts[-1]):painter.drawEllipse(endpoint,r,r)
    painter.setBrush(Qt.BrushStyle.NoBrush)


def _restore_protected_guide_pixels(result,original,mask):
    """Qt antialiased path clips can differ by one pixel from the binary
    stencil. Restore all non-editable RGB samples in bounded row blocks,
    using views on the existing QImages instead of extra full-size arrays.
    """
    import numpy as np
    if mask.size()!=result.size() or original.size()!=result.size():
        raise ValueError('Guide and mask dimensions do not match.')
    if original.format() not in (QImage.Format.Format_RGB888,QImage.Format.Format_RGBA8888):
        original=original.convertToFormat(QImage.Format.Format_RGB888)
    if mask.format()!=QImage.Format.Format_RGBA8888:
        mask=mask.convertToFormat(QImage.Format.Format_RGBA8888)
    width,height=result.width(),result.height()
    def rows(image,writable=False):
        pointer=image.bits() if writable else image.constBits()
        stride=image.bytesPerLine();pointer.setsize(stride*height)
        channels=image.depth()//8
        data=np.frombuffer(pointer,dtype=np.uint8).reshape(height,stride)
        return data[:,:width*channels].reshape(height,width,channels)
    source=rows(original);target=rows(result,True);stencil_rows=rows(mask)
    for start in range(0,height,64):
        end=min(start+64,height)
        protected=stencil_rows[start:end,:,3]!=0
        target[start:end][protected]=source[start:end,:,:3][protected]


def guided_source(image, bounds, zone, visual, mask=None):
    result = image.convertToFormat(QImage.Format.Format_RGB888)
    if not visual:
        return result
    w,h = result.width(),result.height()
    zone_area=max(zone.area(),1e-12)
    def point(v):
        return QPointF(float(v[0])*w/1000, float(v[1])*h/1000)
    clip = geometry_path(zone,bounds,w,h)
    painter = QPainter(result)
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setClipPath(clip)
        blue = QColor(20,105,245,230)
        font = QFont(); font.setPixelSize(max(14,round(w/100))); font.setBold(True)
        painter.setFont(font)
        labels = []
        for data in sorted(visual, key=lambda d: not d.get('area_id')):
            if data.get('area_id') and data.get('geometry') is not None:
                shape=data['geometry']
                color=QColor(data['color'])
                path=geometry_path(shape,bounds,w,h)
                # The small dedicated uses were previously faint and easy to
                # mistake for a broad location hint. Make their coverage clear.
                fraction=shape.area()/zone_area
                opacity=145 if fraction<=.22 else 94
                if data.get('action')=='Preserve':opacity=48
                _inside_footprint(painter,path,color,max(2.5,w/550),opacity)
                _precision_area_labels(painter,shape,bounds,w,h,data)
                continue
            if 'members' in data:
                from .group_guides import draw_group
                draw_group(painter,data['members'],data['geometry_type'],QRectF(0,0,w,h),data['color'],str(data['marker']),precise=True)
                continue
            pts = [point(v) for v in data['points']]
            if not pts:
                continue
            area = data.get('area_id')
            color = QColor(0,147,133,220) if area else blue
            pen = QPen(color)
            pen.setWidthF(max(2,w/850))
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            if data.get('center'):
                center=point(data['center'])
                r=max(5,w/300)
                _point_mark(painter,center,r,color)
                center+=QPointF(r*3,r*2)
            elif data['kind']=='line':
                _line_mark(painter,pts,color,max(2.5,w/700))
                i=len(pts)//2
                center=(pts[i-1]+pts[i])*.5
                dx,dy=pts[i].x()-pts[i-1].x(),pts[i].y()-pts[i-1].y()
                length=math.hypot(dx,dy)
                if length>0:
                    offset=max(13,w/95)
                    center+=QPointF(-dy/length*offset,dx/length*offset)
            else:
                # A concave polygon's arithmetic center may be outside it.
                # Label the actual clipped footprint, not its bounding box.
                from .group_guides import member_geometry
                shape=member_geometry([data['points']],'polygon',bounds).intersection(zone)
                if shape.isEmpty():continue
                path=geometry_path(shape,bounds,w,h)
                _inside_footprint(painter,path,color,max(2.2,w/750),120)
                _precision_area_labels(painter,shape,bounds,w,h,dict(data,detail=data.get('name','')))
                continue
            labels.append((center,str(data['marker']),color))
        for center,label,color in labels:
            r=max(10,w/140)
            rect=QRectF(-r*len(label)*.7,-r,r*len(label)*1.4,2*r)
            rect.moveCenter(center)
            painter.setPen(QPen(QColor('white')))
            painter.setBrush(color)
            painter.drawRoundedRect(rect,r*.4,r*.4)
            painter.drawText(rect,Qt.AlignmentFlag.AlignCenter,label)
    finally:
        painter.end()
    if mask is None:
        from .image_mode import stencil
        mask=stencil(zone,bounds,(w,h))
    _restore_protected_guide_pixels(result,image,mask)
    return result
