"""Numbered saved sites share one crop. Parsing is local and editable."""
import re
from qgis.core import QgsGeometry as G
from .payload_validation import MAX_AREA_PARTS

REF = re.compile(r'(?i)\b(?:[áàa]rea|zona|selecci[oó]n|selection)\s*#?\s*(\d+)\b')
PREP = r'(?i)\b(?:in|on|within|en|a|para|for)\s+(?:(?:the|el|la)\s+)?$'

def instructions(text):
    matches = list(REF.finditer(text))
    result = {}
    if not matches:
        return result
    # "park in Area 1, bench in Area 2" or "Area 1: park. Area 2: bench".
    prefix = text[:matches[0].start()]
    trailing = bool(re.sub(PREP, '', prefix).strip(' ,.;:\n') and re.search(PREP, prefix))
    if len(matches)>1 and re.match(r'\s*[:,]',text[matches[0].end():]) and not re.search(PREP,prefix):
        trailing = False
    for j,m in enumerate(matches):
        if trailing:
            chunk = text[matches[j-1].end() if j else 0:m.start()]
            chunk = re.sub(PREP, '', chunk)
        else:
            chunk = text[m.end():matches[j+1].start() if j+1<len(matches) else len(text)]
            chunk = re.sub(PREP, '', chunk)
        chunk = re.sub(r'(?i)^(?:and|y|i)\s+|\s+(?:and|y|i)$', '', chunk.strip(' ,.:;–-\n')).strip(' ,.:;–-\n')
        key = int(m[1])-1
        result[key] = '. '.join(filter(None,[result.get(key),chunk]))
    return result

# Distinct RGB colors with a text ID as a second cue.
AREA_COLORS = ("#159a65", "#e7a518", "#9b58ce", "#dc5353", "#0c9eb9",
               "#c57738", "#7a9e25", "#d34b91", "#7180d8", "#149e98",
               "#ad793d", "#8d66a9", "#34855d", "#c16372", "#a68b21",
               "#438dc9", "#c64d23", "#557e38", "#ca73bd", "#6194a0",
               "#a66157", "#b39b48", "#575cbd", "#879064",
               "#236a85", "#bd255c", "#e27c16", "#5462b3", "#308742",
               "#9d486d", "#ac862e", "#6a43b7", "#287a78", "#db8074",
               "#596b38", "#be55a0", "#357caa", "#a5482a", "#8a9c5b",
               "#9564bb")

def area_color(number):
    return AREA_COLORS[(number-1) % len(AREA_COLORS)]

def polygon_parts(geometry):
    from qgis.core import QgsWkbTypes
    if geometry.isEmpty():
        return []
    if geometry.type() == QgsWkbTypes.GeometryType.PolygonGeometry:
        return geometry.asGeometryCollection() if geometry.isMultipart() else [geometry]
    if QgsWkbTypes.flatType(geometry.wkbType()) == QgsWkbTypes.Type.GeometryCollection:
        return [part for child in geometry.asGeometryCollection() for part in polygon_parts(child)]
    return []

def polygonal(geometry):
    parts = polygon_parts(geometry)
    return G.unaryUnion(parts) if parts else G()

def normal(point, bounds):
    return [round(max(0., min(1000., 1000*(point.x()-bounds.xMinimum())/bounds.width())), 3),
            round(max(0., min(1000., 1000*(bounds.yMaximum()-point.y())/bounds.height())), 3)]

def geometry_regions(shape, bounds, simplify=True):
    """Regions use [outer, hole, ...] per polygon, in full-frame coordinates.
    Exact shapes are kept for the actual mask and visual guide; only guide
    coordinates may be simplified to keep the request bounded.
    """
    parts = polygon_parts(shape)
    result = []
    for part in parts:
        outline = part
        tolerance = max(bounds.width(), bounds.height())/40000
        if simplify:
            while any(len(ring)>129 for ring in outline.asPolygon()) and tolerance<max(bounds.width(), bounds.height())/80:
                candidate = part.simplify(tolerance)
                if (candidate.isEmpty() or candidate.isMultipart() or not candidate.isGeosValid()
                        or len(candidate.asPolygon())!=len(part.asPolygon())):
                    break
                outline = candidate
                tolerance *= 2
        rings = []
        for ring in outline.asPolygon():
            vertices = [normal(pt, bounds) for pt in ring[:-1]]
            vertices = [pt for i,pt in enumerate(vertices) if not i or pt!=vertices[i-1]]
            if len(vertices)>1 and vertices[0]==vertices[-1]:
                vertices.pop()
            if len(set(map(tuple,vertices)))<3 or (simplify and len(vertices)>128):
                raise ValueError('A numbered area is too complex for image guidance. Simplify the geometry in QGIS.')
            rings.append(vertices)
        if rings:
            result.append(rings)
    if simplify and (len(result)>MAX_AREA_PARTS or sum(len(p) for p in result)>48):
        raise ValueError('Too many polygon parts or holes in one numbered area. Simplify the selection.')
    return result

def seed_areas(selected, bounds, area):
    for slot,(number,name,geom,detail) in enumerate(selected):
        clipped = polygonal(geom.intersection(area))
        if clipped.isEmpty() or clipped.area()<=0:
            raise ValueError(f'Area {number} is completely protected.')
        regions = geometry_regions(clipped, bounds)
        # One editable brief per saved area, even for multipart geometries.
        yield clipped,dict(name=f'Area {number} · {name}'[:100],area_id=number,
            action='Transform',operation='Transform',kind='polygon',width=None,color=AREA_COLORS[slot%len(AREA_COLORS)],
            points=regions[0][0],anchor=normal(clipped.pointOnSurface().asPoint(), bounds),
            detail=detail if len(detail)<=400 else '',
            long_detail=len(detail)>400, geometry_type='polygon')

def partition(features, area, zone=None):
    """Give smaller numbered polygons first claim on overlap, then higher ID
    for equal areas. Allocate using original shapes, then subtract protection
    and local restrictions. Touching edges are allowed.
    """
    rows = [(i,f,polygonal(f['shape'].intersection(area))) for i,f in enumerate(features)
            if f['data'].get('area_id')]
    rows.sort(key=lambda row: (row[2].area(), -row[1]['data']['area_id'], row[0]))
    taken = G()
    effective = {}
    overlaps = []
    blocked = []
    for i,f,shape in rows:
        number = f['data']['area_id']
        available = polygonal(shape.difference(taken)) if not taken.isEmpty() else shape
        if not shape.isEmpty():
            removed = shape.area()-available.area()
            if removed>max(1e-8,shape.area()*1e-10):
                winners = [str(features[j]['data']['area_id']) for j,g in effective.items()
                           if not g.isEmpty() and shape.intersection(g).area()>1e-8]
                overlaps.append(f'A{number}: {removed:,.1f} m² assigned to A'+', A'.join(winners))
            taken = G.unaryUnion([taken,shape]) if not taken.isEmpty() else G(shape)
        if available.isEmpty() and f['data']['action']!='Hard Preserve':
            blocked.append(number)
        effective[i]=available
    if zone is not None:
        effective = {i:polygonal(g.intersection(zone)) if not g.isEmpty() else G()
                     for i,g in effective.items()}
    return effective, overlaps, blocked

def area_guides(features, effective, bounds):
    """Build matching model-side metadata and exact, temporary drawing shapes."""
    result = {}
    total_vertices=0
    for i,shape in effective.items():
        if shape.isEmpty():
            continue
        data=features[i]['data']
        regions=geometry_regions(shape, bounds)
        total_vertices+=sum(len(ring) for polygon in regions for ring in polygon)
        if total_vertices>2048:
            raise ValueError('Numbered area guides exceed 2,048 vertices in total. Simplify the QGIS selections.')
        result[i]=dict(data, points=regions[0][0], regions=regions,
                       anchor=normal(shape.pointOnSurface().asPoint(), bounds),
                       color=data.get('color',area_color(data['area_id'])),marker='A'+str(data['area_id']),
                       geometry=shape)
    return result

def scope(area,features,numbered,local):
    zones=[f['shape'] for f in features if f['data'].get('area_id')]
    if numbered:
        if not zones: raise ValueError('Keep at least one numbered area.')
        area=area.intersection(G.unaryUnion(zones))
    if local:
        edits=[f['shape'] for f in features if f['source']=='Manual'
               and not f['data'].get('area_id') and f['data']['action'] in ('Add','Transform','Remove')]
        if not edits: raise ValueError('Draw or import an editable selection first.')
        area=area.intersection(G.unaryUnion(edits))
    if area.isEmpty() or area.area()<=0 or not area.isGeosValid():
        raise ValueError('No valid editable surface remains.')
    return area
