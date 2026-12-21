"""Local measurements of the actual Review geometry, in a local metric CRS."""
from qgis.core import QgsGeometry as G, QgsPointXY, QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsProject
from collections import defaultdict

def measure(features,bounds,area,crs):
    project=QgsProject.instance()
    center=QgsCoordinateTransform(crs,QgsCoordinateReferenceSystem('EPSG:4326'),project).transform(bounds.center())
    local=QgsCoordinateReferenceSystem.fromProj(f'+proj=aeqd +lat_0={center.y()} +lon_0={center.x()} +datum=WGS84 +units=m +no_defs')
    tx=QgsCoordinateTransform(crs,local,project)
    def metric(g):
        g=G(g)
        if g.transform(tx)!=0: raise ValueError('Measurement transform failed')
        return g
    def point(v): return QgsPointXY(bounds.xMinimum()+v[0]*bounds.width()/1000,bounds.yMaximum()-v[1]*bounds.height()/1000)
    site=metric(area); total=site.area(); groups=defaultdict(list); counts=defaultdict(int); rows=[]
    for f in features:
        d=f['data']; kind=d.get('geometry_type',d['kind']); keys=[('Action',d['action']),('Type',d['name'])]
        if kind=='point':
            count=len(d['members']) if 'members' in d else 1
            rows.append(f'{count} point'+('s' if count!=1 else ''))
            for k in keys: counts[k]+=count
            continue
        if d['kind']=='line':
            if 'members' in d:
                from .group_guides import member_geometry
                length=sum(metric(member_geometry(m,'line',bounds)).length() for m in d['members'])
                width=float(d.get('width') or 0); text=f'{length:,.1f} m · {len(d["members"])} paths'
                footprint=metric(f['shape']) if width>0 else None
            else:
                line=metric(G.fromPolylineXY([point(v) for v in d['points']]))
                width=float(d.get('width') or 0); text=f'{line.length():,.1f} m'
                footprint=line.buffer(width/2,12) if width>0 else None
            # Line width is an internal selection buffer only; Paths no longer
            # expose a user-facing width setting or imply a requested object width.
        else:
            footprint=metric(f['shape']); a=footprint.area()
            text=f'{a:,.1f} m² · {a/10000:.4f} ha · {100*a/total if total else 0:.1f}% · perimeter {footprint.length():,.1f} m'
        rows.append(text)
        if footprint is not None:
            for k in keys: groups[k].append(footprint)
    summary=[f'Design area: {total:,.1f} m²']
    for k in sorted(set(groups)|set(counts)):
        a=G.unaryUnion(groups[k]).area() if groups[k] else 0
        summary.append(f'{k[0]} · {k[1]}: {a:,.1f} m²'+(f' · {counts[k]} points' if counts[k] else ''))
    return rows,'\n'.join(summary)
