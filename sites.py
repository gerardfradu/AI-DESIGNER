"""Generate editable building districts and connect separate named sites."""
import math
import random

from .design import (G, P, W, ITEMS, BUILDING_TYPES, box, building_footprint,
                     parts, site_axis, union, trees)

DEFAULT_DIMENSIONS = {
    'edificio': (14, 12), 'residential_block': (24, 18),
    'school_building': (38, 24), 'hospital_building': (45, 28),
    'office_building': (25, 18), 'sports_hall': (32, 22)
}
ROUTES = {'camino', 'trail', 'asphalt', 'driveway', 'tarmac', 'cycle', 'puente'}

from .finishes import STRIPS,ROOFS
ROUTES.update(STRIPS)
from .design import EXTRA_ROUTES
ROUTES.update(EXTRA_ROUTES)
def number(value, default, minimum, maximum):
    result = float(default if value is None else value)
    if not math.isfinite(result) or not minimum <= result <= maximum:
        raise ValueError(f'Use a value between {minimum} and {maximum}.')
    return result

def building_district(site, kind, width=None, length=None, spacing=8, density=55,
                      angle=0, count=500, seed=0, access=True):
    if kind not in BUILDING_TYPES:
        raise ValueError('Choose a building from the catalog.')
    defaults = DEFAULT_DIMENSIONS.get(kind, (22, 16))
    width = number(width, defaults[0], 2, 10000)
    length = number(length, defaults[1], 2, 10000)
    spacing = number(spacing, 8, .5, 500)
    density = number(density, 55, 10, 85)
    angle = number(angle, 0, -360, 360)
    count = int(number(count, 500, 1, 500))
    origin = site.centroid().asPoint()
    local = G(site)
    local.rotate(-angle, origin)
    bounds = local.boundingBox()
    # Reserve front gardens and access between rows. Density controls grid pitch.
    factor = math.sqrt(100 / density)
    dx = max(width + spacing, width * factor)
    road_width = min(6, spacing * .7)
    dy = max(length + spacing, length * factor)
    columns = 2*math.ceil(bounds.width()/(2*dx))+1
    lines = 2*math.ceil(bounds.height()/(2*dy))+1
    if columns * lines > 30000:
        raise ValueError('Increase building dimensions or spacing for this large area.')
    rng = random.Random(seed)  # nosec B311 - deterministic visual layout, not cryptography
    rows = []
    used_lines = {}
    center = bounds.center()
    for j in range(lines):
        for i in range(columns):
            cx = center.x() + (i-(columns-1)/2)*dx
            cy = center.y() + (j-(lines-1)/2)*dy
            # Keep rows aligned with their access street, but vary footprint
            # shape, setbacks and building size as in a real neighbourhood.
            cx += rng.uniform(-.10,.10)*min(spacing,width*.2)
            cy += rng.uniform(-.10,.10)*min(spacing,length*.2)
            w=width*rng.uniform(.82,1)
            h=length*rng.uniform(.82,1)
            if kind=='edificio' and (i+2*j)%4==0:
                footprint=box(P(cx,cy),w*.9,h*.88)
            elif kind=='edificio' and (i+2*j)%4==1:
                main=box(P(cx,cy),w*.65,h*.88)
                wing=box(P(cx+w*.25,cy-h*.18),w*.46,h*.48)
                footprint=G.unaryUnion([main,wing])
            else:
                footprint=building_footprint(kind,P(cx,cy),w,h)
            footprint.rotate(angle, origin)
            clipped = [p for p in parts(footprint.intersection(site)) if p.area()>1e-6]
            if not clipped:
                continue
            footprint=G.unaryUnion(clipped)
            rows.append((kind, footprint, width, None))
            used_lines.setdefault(j, []).append(cx)
            if len(rows) == count:
                break
        if len(rows) == count:
            break
    if not rows:
        raise ValueError('Buildings of these dimensions do not fit. Reduce width or length.')
    built=union(rows)
    if access:
        for j, xs in used_lines.items():
            if len(xs) < 2:
                continue
            y = center.y() + (j-(lines-1)/2)*dy - (length+dy)/4
            axis = G.fromPolylineXY([P(min(xs)-width*.5, y), P(max(xs)+width*.5, y)])
            axis.rotate(angle, origin)
            axis = axis.intersection(site)
            if axis.isEmpty():
                continue
            surface = axis.buffer(road_width/2, 8).intersection(site)
            surface = surface.difference(built)
            if not surface.isEmpty():
                rows.append(('driveway', surface, road_width, axis))
        # Streets link the building rows along the outer edges of the grid.
        if len(used_lines) > 1:
            low, high = min(used_lines), max(used_lines)
            x = min(min(xs) for xs in used_lines.values()) - width/2 - spacing*.32
            axis = G.fromPolylineXY([P(x,center.y()+(j-(lines-1)/2)*dy-(length+dy)/4)
                                     for j in (low, high)])
            axis.rotate(angle, origin)
            axis = axis.intersection(site)
            if not axis.isEmpty():
                surface = axis.buffer(road_width/2, 8).intersection(site).difference(built)
                if not surface.isEmpty():
                    rows.append(('driveway', surface, road_width, axis))
    ground = site.difference(union(rows))
    if not ground.isEmpty():
        rows.insert(0, ('verde', ground, 0, None))
        safe = ground.buffer(-2, 6)
        if not safe.isEmpty():
            rows.extend(trees(safe, max(6, spacing), min(80, max(2, len(used_lines)*4)), seed))
    return rows

def route_axes(rows, site):
    axes=[]
    for kind, geometry, width, axis in rows:
        if kind in ROUTES and axis is not None and geometry.intersects(site):
            clipped=axis.intersection(site)
            if not clipped.isEmpty() and clipped.length() > .1:
                axes.append(clipped)
    return axes

def connect_sites(rows, source, target, key, width, allow_gap=False):
    if key not in ROUTES:
        raise ValueError('Choose a road or path for an area connection.')
    width=number(width, ITEMS[key][3], .5, 50)
    source_axes=route_axes(rows, source)
    target_axes=route_axes(rows, target)
    permitted=G.unaryUnion([source,target])
    obstacles=[g for k,g,_,_ in rows if k in BUILDING_TYPES or k in ROOFS or k in ('rio','estanque','canal')]
    blocked=G.unaryUnion(obstacles) if obstacles else G()
    new_routes=[]
    for site,axes in ((source,source_axes),(target,target_axes)):
        if not axes:
            axis=site_axis(max(parts(site),key=lambda p:p.area()))
            surface=axis.buffer(width/2,12).intersection(site)
            if not blocked.isEmpty() and surface.intersection(blocked).area()>.05:
                raise ValueError('Add an unobstructed route in each area before connecting them.')
            axes.append(axis)
            new_routes.append((key,surface,width,axis))
    candidates=sorted((a.shortestLine(b) for a in source_axes for b in target_axes),
                      key=lambda line:line.length())
    for line in candidates:
        if line.length()<.05:
            return new_routes
        if not allow_gap and line.difference(permitted).length()>.1:
            continue
        surface=line.buffer(width/2,12)
        if not allow_gap:
            surface=surface.intersection(permitted)
        if not blocked.isEmpty() and surface.intersection(blocked).area()>.05:
            continue
        return new_routes+[(key,surface,width,line)]
    raise ValueError('No unobstructed connection inside the two areas. Draw adjoining areas or explicitly allow a connection across the gap.')
