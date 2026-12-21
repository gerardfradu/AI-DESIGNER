"""Facility footprints, circulation and grouped equipment for individual-object mode."""
import math

from .design import G, P, area, oriented_box, parts, axis_frame, union, ellipse


def activity_outline(center, width, height, angle=0):
    outline=[(-.51,.05),(-.39,.24),(-.4,.46),(-.1,.52),(.1,.3),
             (.33,.41),(.49,.23),(.39,.01),(.55,-.26),(.31,-.45),
             (.03,-.33),(-.13,-.54),(-.25,-.43),(-.23,-.26),(-.52,-.2)]
    pad=area([P(center.x()+x*width,center.y()+y*height) for x,y in outline]).smooth(3,.23)
    pad.rotate(angle,center)
    return pad


def equip_playground(rows):
    for key,pad,_,_ in list(rows):
        if key!='juegos' or pad.area()<7:
            continue
        pole,clearance=pad.poleOfInaccessibility(.08)
        if clearance<1:
            continue
        width=min(14,clearance*1.35)
        rows.append(('play_castle' if clearance>3.5 else 'play_tower',pole,width,None))
        available=pad.difference(pole.buffer(width*.69,10))
        for kind,maximum in [('swing',5.5),('climbing_dome',4.5),('carousel',3.3),
                              ('slide',3.8),('seesaw',3.2),('climbing_frame',4)]:
            if available.isEmpty() or available.area()<6:
                break
            center,radius=available.poleOfInaccessibility(.08)
            if radius<1.15:
                break
            size=min(maximum,radius*1.66)
            rows.append((kind,center,size,None))
            available=available.difference(center.buffer(size*.85,10))


def playground(site,center,radius,axis,width,add,point_item):
    _,ux,uy,vx,vy=axis_frame(axis,axis.length()*.5)
    heading=-math.degrees(math.atan2(uy,ux))
    def at(x,y):
        return P(center.x()+radius*(x*ux+y*vx),center.y()+radius*(x*uy+y*vy))
    pad=activity_outline(at(-.20,.12),radius*1.12,radius*.98,heading)
    other=activity_outline(at(.57,-.16),radius*.55,radius*.61,heading+28)
    add('juegos',pad)
    add('sandpit',other)
    ring=pad.buffer(width*.66,18)
    loop=G.fromPolylineXY(ring.asPolygon()[0])
    add('camino',loop.buffer(width/2,10),width,loop)
    for endpoint in (axis.asPolyline()[0],axis.asPolyline()[-1]):
        link=loop.shortestLine(G.fromPointXY(endpoint))
        if link.length()>.1:
            surface=link.buffer(width/2,10).difference(other).difference(pad)
            add('camino',surface,width,link)
    between=loop.shortestLine(other)
    if between.length()>.1:
        add('camino',between.buffer(width/2,10),width,between)
    for key,x,y,size in [('climbing_frame',.52,-.10,5),('play_sandpit',.65,-.24,4),
                         ('seesaw',.5,-.29,3),('park_pergola',-.53,-.51,7),
                         ('picnic_round',-.31,-.51,3.8),('picnic_round',-.15,-.52,3.6),
                         ('bike_parking',.40,.53,4)]:
        point_item(key,at(x,y),min(size,radius*.13))
    # Curved terraces next to the sand area.
    if radius>16:
        for dy in (0,.05,.10):
            seat=G.fromPolylineXY([at(.22,-.54-dy),at(.57,-.52-dy),at(.78,-.31-dy)]).smooth(3,.24)
            add('pavers',seat.buffer(.38,6))


def sports(site,center,radius,axis,path_width,add,point_item):
    # Fit a complete local drawing frame, preserving sports-field proportions.
    corners=site.orientedMinimumBoundingBox()[0].asPolygon()[0]
    a,b,c=corners[:3]
    if b.distance(c)>a.distance(b):
        a,b=b,c
    angle=math.atan2(b.y()-a.y(),b.x()-a.x())
    ux,uy=math.cos(angle),math.sin(angle)
    vx,vy=-uy,ux
    scale=0
    bounds=site.boundingBox()
    for origin in (bounds.center(),center,site.pointOnSurface().asPoint()):
        low,high=0,min(radius/90,1.3)
        for _ in range(13):
            candidate=(low+high)*.5
            if site.contains(oriented_box(origin,ux,uy,vx,vy,280*candidate,180*candidate)):
                low=candidate
            else:
                high=candidate
        if low>scale:
            scale,anchor=low,origin
    if scale<.05:
        raise ValueError('Choose a larger area for the sports complex.')
    def at(x,y):
        return P(anchor.x()+scale*((x-140)*ux+(y-90)*vx),
                 anchor.y()+scale*((x-140)*uy+(y-90)*vy))
    def court(key,x,y,w,h):
        add(key,oriented_box(at(x,y),ux,uy,vx,vy,w*scale,h*scale))
    def walk(points):
        line=G.fromPolylineXY([at(x,y) for x,y in points])
        add('camino',line.buffer(path_width/2,8),path_width,line)
    core=G.fromPolylineXY([at(56,54),at(56,126)])
    add('sports_track',core.buffer(44*scale,48).difference(core.buffer(36.7*scale,48)))
    court('football_pitch',56,90,62,104)
    court('football_pitch',146,111,68,106)
    for i in range(4):
        court('tennis_court',199+i*19,146,17.8,35.8)
    for i in range(2):
        for j in range(2):
            court('basketball_court',207+i*36,73.5+j*25,32,19)
    court('sports_hall',133,28,40,36)
    court('pool',200,29,51,24)
    court('pool',163,24,10,12)
    court('skate',249,29,29,37)
    for y in (18,29,40):
        point_item('skate_ramp',at(249,y),8*scale)
    for y in (13,24,35,46):
        point_item('bench_stone',at(109,y),3.7*scale)
    walk([(105,0),(105,180)])
    walk([(105,52),(280,52)])
    walk([(185,52),(185,170),(269,170),(269,52)])
    walk([(185,118),(269,118)])
    walk([(185,86),(269,86)])
    walk([(231,52),(231,6)])
    loop=G.fromPolylineXY(core.buffer(48*scale,48).asPolygon()[0])
    add('camino',loop.buffer(path_width/2,10),path_width,loop)
    for x in (123,145,167,210,233,251):
        point_item('streetlight',at(x,56),min(2,scale*2.7))
    for x in (129,138,147):
        point_item('bike_rack',at(x,48),min(3,scale*3.2))


def protect_surfaces(rows):
    """Keep routes clear of courts, roofs and play surfaces, retaining clipped axes."""
    from .design import BUILDING_TYPES
    protected=BUILDING_TYPES | {'juegos','sandpit','tennis_court','basketball_court',
                                 'football_pitch','pool','sports_track','skate','skate_bowl'}
    mask=union(row for row in rows if row[0] in protected)
    if mask.isEmpty():
        return rows
    result=[]
    for key,geometry,width,axis in rows:
        if key in ('camino','trail','driveway','asphalt','tarmac') and geometry.intersects(mask):
            remaining=parts(geometry.difference(mask))
            if not remaining:
                continue
            geometry=G.unaryUnion(remaining)
            if axis is not None:
                axis=axis.difference(mask)
                if axis.isEmpty():
                    axis=None
        result.append((key,geometry,width,axis))
    return result
