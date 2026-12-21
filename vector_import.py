"""Import existing QGIS vector geometry into the Review coordinate contract."""
from qgis.core import (QgsCoordinateTransform, QgsFeatureRequest, QgsGeometry,
                       QgsProject, QgsVectorLayer, QgsWkbTypes)


def layers():
    return sorted((l for l in QgsProject.instance().mapLayers().values()
                   if isinstance(l, QgsVectorLayer) and l.isValid()
                   and l.geometryType() in (0, 1, 2)), key=lambda l: l.name().casefold())


def traces(layer, crs, bounds, area, selected, limit):
    project = QgsProject.instance()
    transform = QgsCoordinateTransform(layer.crs(), crs, project)
    reverse = QgsCoordinateTransform(crs, layer.crs(), project)
    request = QgsFeatureRequest().setNoAttributes()
    request.setFilterRect(reverse.transformBoundingBox(bounds))
    ids = set(layer.selectedFeatureIds()) if selected else None
    if selected and not ids:
        raise ValueError('Select entities in QGIS before opening Review.')
    frame = QgsGeometry.fromRect(bounds)
    output, skipped = [], 0
    def normal(points):
        return [[max(0., min(1000., (p.x()-bounds.xMinimum())/bounds.width()*1000)),
                 max(0., min(1000., (bounds.yMaximum()-p.y())/bounds.height()*1000))] for p in points]
    for feature in layer.getFeatures(request):
        if ids is not None and feature.id() not in ids:
            continue
        geom = QgsGeometry(feature.geometry())
        if geom.isEmpty():
            continue
        if geom.transform(transform) != 0:
            raise ValueError('Could not transform feature coordinates.')
        if not geom.intersects(area):
            continue
        if not geom.isGeosValid():
            geom = geom.makeValid()
        geom = geom.intersection(frame)
        if geom.isEmpty():
            continue
        kind = layer.geometryType()
        for part in (geom.asGeometryCollection() if geom.isMultipart() or QgsWkbTypes.flatType(geom.wkbType()) == QgsWkbTypes.Type.GeometryCollection else [geom]):
            if part.type() != kind or part.isEmpty() or not part.intersects(area):
                continue
            if kind == 0:
                tool, points = 'point', [part.asPoint()]
            elif kind == 1:
                tool, points = 'line', part.asPolyline()
            else:
                rings = part.asPolygon()
                if not rings or len(rings) != 1:
                    skipped += 1
                    continue
                tool, points = 'polygon', rings[0][:-1]
            if len(points) > 128:
                tolerance = max(bounds.width(), bounds.height()) / 10000
                for _ in range(12):
                    simple = part.simplify(tolerance)
                    if not simple.isEmpty() and not simple.isMultipart():
                        if kind == 1:
                            candidate = simple.asPolyline()
                        else:
                            rings = simple.asPolygon()
                            candidate = rings[0][:-1] if len(rings) == 1 else []
                        if (2 if kind == 1 else 3) <= len(candidate) <= 128:
                            points = candidate
                            break
                    tolerance *= 2
            if len(points) > 128 or len(points) < (1 if kind == 0 else 2 if kind == 1 else 3):
                skipped += 1
                continue
            if len(output) >= limit:
                raise ValueError('Too many geometries for the remaining Review slots. Select fewer entities in QGIS.')
            output.append((tool, normal(points)))
    return output, skipped


def grouped_traces(layer, crs, bounds, area, selected, limit, vertex_limit):
    """Read clipped, separate geometry parts, preserving polygon holes.
    Oversized/unsupported geometries fail explicitly rather than disappearing.
    """
    from .area_plan import normal,geometry_regions
    from .payload_validation import validate_group_members
    project=QgsProject.instance()
    forward=QgsCoordinateTransform(layer.crs(),crs,project)
    reverse=QgsCoordinateTransform(crs,layer.crs(),project)
    request=QgsFeatureRequest().setNoAttributes().setFilterRect(reverse.transformBoundingBox(bounds))
    ids=set(layer.selectedFeatureIds()) if selected else None
    if selected and not ids:raise ValueError('Select entities in QGIS before opening Review.')
    kind={0:'point',1:'line',2:'polygon'}[layer.geometryType()]
    members=[];vertices=0
    def parts(geom):
        if geom.isEmpty():return
        if geom.isMultipart() or QgsWkbTypes.flatType(geom.wkbType())==QgsWkbTypes.Type.GeometryCollection:
            for child in geom.asGeometryCollection():yield from parts(child)
        elif geom.type()==layer.geometryType():yield geom
    for feature in layer.getFeatures(request):
        if ids is not None and feature.id() not in ids:continue
        geom=QgsGeometry(feature.geometry())
        if geom.isEmpty():continue
        if geom.transform(forward)!=0:raise ValueError('Cannot transform an imported geometry.')
        if not geom.isGeosValid():geom=geom.makeValid()
        if not geom.intersects(area):continue
        clipped=geom.intersection(area)
        if clipped.isNull():raise ValueError('Cannot clip imported geometry. Correct the vector layer in QGIS.')
        for part in parts(clipped):
            if kind=='point':
                member=[[normal(part.asPoint(),bounds)]]
            elif kind=='line':
                line=part.asPolyline()
                tolerance=max(bounds.width(),bounds.height())/40000
                while len(line)>128 and tolerance<max(bounds.width(),bounds.height())/80:
                    simple=part.simplify(tolerance)
                    if simple.isEmpty() or simple.isMultipart():break
                    line=simple.asPolyline();tolerance*=2
                member=[[normal(p,bounds) for p in line]]
            else:
                groups=geometry_regions(part,bounds)
                if len(groups)!=1:raise ValueError('Could not represent an imported polygon.')
                member=groups[0]
            count=validate_group_members(kind,[member])
            vertices+=count
            if len(members)>=limit or vertices>vertex_limit:
                raise ValueError('Group or composition geometry limit reached. Select fewer parts or simplify the layer in QGIS.')
            members.append(member)
    return kind,members
