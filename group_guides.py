"""One Review selection can contain many independent vector parts."""
from qgis.core import QgsGeometry as G, QgsPointXY
from qgis.PyQt.QtCore import Qt, QPointF, QRectF
from qgis.PyQt.QtGui import QPainterPath, QPolygonF, QColor, QPen
from .payload_validation import point_ring


def map_point(v,b):
    return QgsPointXY(b.xMinimum()+v[0]*b.width()/1000,b.yMaximum()-v[1]*b.height()/1000)


def member_geometry(member,kind,b):
    paths=[[map_point(v,b) for v in path] for path in member]
    if kind=='point':
        return G.fromPointXY(paths[0][0])
    if kind=='line':
        return G.fromPolylineXY(paths[0])
    return G.fromPolygonXY([path+[path[0]] for path in paths])


def group_shape(members,kind,b,width):
    """Union for masks only; the original members remain separate in the guides."""
    shapes=[]
    for member in members:
        geom=member_geometry(member,kind,b)
        if geom.isEmpty() or not geom.isGeosValid():
            raise ValueError('A grouped geometry is invalid. Correct it in QGIS or edit the member.')
        if kind=='point':
            geom=member_geometry([point_ring(member[0][0],width,b.width(),b.height())],'polygon',b)
        elif kind=='line':
            if geom.length()<=0:raise ValueError('A grouped route has zero length.')
            geom=geom.buffer(width/2,12)
        if geom.isEmpty() or not geom.isGeosValid() or geom.area()<=0:
            raise ValueError('A grouped geometry has no valid footprint.')
        shapes.append(geom)
    result=G.unaryUnion(shapes)
    if result.isEmpty() or not result.isGeosValid() or result.area()<=0:
        raise ValueError('Cannot combine the selected footprints.')
    return result


def group_data(members,kind,b,values):
    from .review_semantics import contract_operation
    width=values['width']
    data=dict(name=values['name'],action=values['action'],operation=contract_operation(values['action']),
              detail=values['detail'],kind='line' if kind=='line' else 'polygon',
              geometry_type=kind,members=members,points=members[0][0],width=width if kind=='line' else None)
    if kind=='point':data['radius']=width
    return data,group_shape(members,kind,b,width)


def check_editable(members,kind,b,zone,name):
    for i,member in enumerate(members,1):
        geom=member_geometry(member,kind,b)
        if kind=='point':
            ok=zone.contains(geom)
        else:
            hit=geom.intersection(zone)
            ok=not hit.isEmpty() and (hit.length()>0 if kind=='line' else hit.area()>0)
        if not ok:
            raise ValueError(f'{name}: member {i} is outside the editable area or protected. Remove it from the group or adjust protection.')


def draw_group(painter,members,kind,rect,color,label='',selected=False,fill=True,precise=False):
    """Draw all locations, without joining unrelated lines or polygon parts."""
    color=QColor(color)
    def xy(v):return QPointF(rect.x()+v[0]*rect.width()/1000,rect.y()+v[1]*rect.height()/1000)
    painter.save()
    try:
        painter.setPen(QPen(color,3 if selected else max(1.2,min(3,rect.width()/800))))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if precise:
            from .spatial_guides import _inside_footprint,_point_mark,_line_mark
        anchors=[]
        for member in members:
            pts=[xy(v) for v in member[0]]
            if kind=='point':
                center=pts[0];r=max(2.5,min(6,rect.width()/500))
                if precise:_point_mark(painter,center,r,color)
                else:
                    painter.drawEllipse(center,r,r)
                    painter.drawLine(center-QPointF(r*1.35,0),center+QPointF(r*1.35,0))
                    painter.drawLine(center-QPointF(0,r*1.35),center+QPointF(0,r*1.35))
            elif kind=='line':
                if precise:_line_mark(painter,pts,color,max(1.8,min(3.2,rect.width()/800)))
                else:painter.drawPolyline(QPolygonF(pts))
            else:
                path=QPainterPath();path.setFillRule(Qt.FillRule.OddEvenFill)
                for ring in member:path.addPolygon(QPolygonF([xy(v) for v in ring]))
                if precise:
                    _inside_footprint(painter,path,color,max(1.4,min(2.5,rect.width()/900)),115)
                else:
                    if fill:
                        shade=QColor(color);shade.setAlpha(48);painter.fillPath(path,shade)
                    painter.drawPath(path)
            anchors.append(pts[0])
        if label and anchors:
            # At most three labels per group; avoid covering every small footprint.
            font=painter.font();font.setPixelSize(max(10,min(22,round(rect.width()/110))));font.setBold(True);painter.setFont(font)
            fm=painter.fontMetrics();seen=[]
            for i in sorted({0,len(anchors)//3,2*len(anchors)//3} if len(anchors)>=12 else {0}):
                anchor=anchors[i]
                if not rect.contains(anchor) or any((anchor-a).manhattanLength()<fm.horizontalAdvance(label)*4 for a in seen):continue
                seen.append(anchor)
                box=QRectF(anchor.x()+4,anchor.y()-fm.height()-4,fm.horizontalAdvance(label)+8,fm.height()+3)
                box.translate(max(0,rect.left()-box.left())-max(0,box.right()-rect.right()),
                              max(0,rect.top()-box.top())-max(0,box.bottom()-rect.bottom()))
                painter.setPen(QPen(QColor('white'),1));painter.setBrush(color);painter.drawRoundedRect(box,3,3)
                painter.drawText(box,Qt.AlignmentFlag.AlignCenter,label)
    finally:painter.restore()
