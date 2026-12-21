import re,math
from qgis.core import QgsSettings
from qgis.PyQt.QtCore import Qt
from .design import G,P,box,ITEMS,plain,URBAN,photo_key
MODULE='eco_pv_module'
KITS={k:d['kit'] for k,d in URBAN.items() if 'kit' in d}
SOILS={k for k in URBAN if k.startswith('ground_eco_')}
def match(p,zone):
    zone=p.bound if zone is None else zone
    options=[]
    if zone is None:return []
    for key,g,_,_ in p.read(p.current):
        soil=URBAN.get(key,{}).get('soil')
        if photo_key(key):soil='ground_grass_natural'
        if soil and zone.intersects(g):
            options.append((-zone.intersection(g).area(),g.area(),soil))
    if not options:return []
    k=min(options)[2]
    return [('Match · '+ITEMS[k][0],k,'match|matching|igual|mismo|mismo suelo|a juego')]
def surfaces(p,go):
    return p.ask_choice('Choose a surface from a composition',[(URBAN[k]['parent']+' · '+ITEMS[k][0],k,'|'.join(URBAN[k]['aliases'])) for k in sorted(SOILS,key=lambda k:URBAN[k]['parent'])],go)
def panels(p,mode='',count=None,angle=None):
    if p.free_mode or p.bound is None:
        if mode=='fill' or (count and count>1):raise ValueError('Select a roof or field first.')
        return p.place(MODULE)
    if not mode:return p.ask_choice('How should the panels be placed?',[('One module','one','one|single|una|uno'),('Fill with editable rows','fill','fill|rows|rellena|filas')],lambda m:panels(p,m))
    zone=p.bound
    center=zone.boundingBox().center()
    a,b,c=zone.orientedMinimumBoundingBox()[0].asPolygon()[0][:3]
    if a.distance(b)<b.distance(c):a,b=b,c
    turn=math.degrees(math.atan2(b.y()-a.y(),b.x()-a.x())) if angle is None else -float(angle)
    local=G(zone);local.rotate(turn,center)
    e=local.boundingBox()
    dx,dy=2.16,1.42
    nx=int((e.width()+.060001)/dx);ny=int((e.height()+.320001)/dy)
    if count is not None and not 1<=count<=500:raise ValueError('Choose between 1 and 500 modules.')
    if nx*ny>12000 and not count and mode=='fill':raise ValueError('Choose a smaller roof or use Solar power estate for a large field.')
    if nx*ny>12000:nx=min(100,nx);ny=min(100,ny)
    obstacles=[]
    for k,g,w,_ in p.read(p.current):
        if (k==MODULE or ITEMS.get(k,('','',''))[2]=='point') and zone.intersects(g):
            obstacles.append(g if k==MODULE else g.buffer(w*.5,8))
    occupied=G.unaryUnion(obstacles) if obstacles else None
    positions=sorted(((i-(nx-1)/2,j-(ny-1)/2) for i in range(nx) for j in range(ny)),key=lambda ij:(abs(ij[1]),abs(ij[0]),ij))
    rows=[]
    for i,j in positions:
        cell=box(P(e.center().x()+i*dx,e.center().y()+j*dy),2.1,1.1)
        if not local.contains(cell):continue
        cell.rotate(-turn,center)
        if occupied and occupied.intersects(cell):continue
        rows.append((MODULE,cell,2.1,None))
        if len(rows)==(count or (1 if mode in ('one','single') else 501)):break
    if len(rows)>500:raise ValueError('More than 500 modules fit. Select a smaller area or use Solar power estate.')
    if not rows or (count and len(rows)<count):raise ValueError(f'Only {len(rows)} modules fit here. Try a smaller count or larger area.')
    p.say(f'{len(rows)} editable solar modules · 2.1 × 1.1 m each. Concept layout only.')
    return p.put(rows,zone if mode=='fill' and not count else None)
def kit(p,key,point=None):
    from .guided import spot
    if point is None and (p.free_mode or p.bound is None):return p.capture(key)
    target=p.bound if not p.free_mode else None
    center=point if point is not None else spot(target).asPoint()
    names=KITS[key]
    sizes=[ITEMS[k][3] for k in names]
    spacing=max(sizes)+1
    existing=[(g,w) for k,g,w,a in p.read(p.current) if ITEMS.get(k,('','',''))[2]=='point']
    for direction in (0,90,45,-45):
        rows=[]
        for idx,(k,size) in enumerate(zip(names,sizes)):
            g=G.fromPointXY(P(center.x()+(idx-(len(names)-1)/2)*spacing,center.y()))
            g.rotate(direction+(p.angle.value() if p.free_mode else 0),center)
            if target is not None and not target.contains(g.buffer(size/2,12)):break
            if any(g.distance(other)<(width+size)*.5 for other,width in existing):break
            rows.append((k,g,size,None))
        if len(rows)==len(names):return p.put(rows)
    raise ValueError('This furniture group needs more clear space. Select a larger area.')
def handle(p,key):
    if key in KITS:return kit(p,key)
    if key==MODULE:return panels(p)
    if key in SOILS and p.bound is not None and not p.free_mode:
        from .guided import surface_patch
        return p.showrows(surface_patch(p.read(p.current),p.bound,key))
    return p.place(key)
def parse(p,text):
    s=plain(text)
    if not re.search(r'\b(solar panels?|pv modules?|placas? solares?|paneles solares|panel solar|placa solar|modulos? fotovoltaicos?)\b',s):return False
    if re.search(r'\b(remove|replace|delete|move|resize|quita|elimina|borra|mueve|with|con|and|y|except|without|sin|kw|mw|m2|m²|metros|meters|metres|north|south|east|west|norte|sur|este|oeste|row|fila)\b',s):return False
    refs=re.findall(r'\b(?:area|selection|seleccion|zona)\s*#?\s*(\d+)\b',s)
    if len(refs)>1:return False
    if refs:
        p.crs,_=p.named_area_geometries()
        _,p.bound=p.area_ref(int(refs[0]));p.free_mode=False
    n=re.search(r'(\d+)\s+(?:solar panels?|pv modules?|placas?|paneles|modulos?)\b',s)
    a=re.search(r'(-?\d+(?:\.\d+)?)\s*(?:°|degrees|grados)',s)
    mode='fill' if n or re.search(r'\b(fill|cover|rellena|llena|cubre|rows|filas)\b',s) else 'one' if re.search(r'\b(single|one|una|un|a)\s+(?:solar panel|pv module|placa solar|panel solar)\b',s) else ''
    panels(p,mode,int(n[1]) if n else None,float(a[1]) if a else None)
    return True
def toggle(p,pos):
    item=p.cards.itemAt(pos)
    if not item:return
    key=item.data(Qt.ItemDataRole.UserRole)
    if key in p.favorites:p.favorites.remove(key)
    else:p.favorites.add(key)
    QgsSettings().setValue('LinkGeoDesigner/favorites',sorted(p.favorites))
    p.filter_catalog(p.search.text())
def remember(p,key):
    p.recent=([key]+[i for i in p.recent if i!=key])[:20]
    QgsSettings().setValue('LinkGeoDesigner/recent',p.recent)
    p.filter_catalog(p.search.text())
def scene_steps(p,text):
    chunks=[s.strip(' .') for s in re.split(r'[;\n]+|\.\s+',plain(text)) if s.strip(' .')]
    if len(chunks)<2:return False
    tasks=[]
    for chunk in chunks:
        refs=re.findall(r'\b(?:area|selection|seleccion|zona)\s*#?\s*(\d+)\b',chunk)
        if len(refs)!=1:return False
        rest=re.sub(r'\b(?:area|selection|seleccion|zona)\s*#?\s*\d+\b',' ',chunk)
        rest=re.sub(r'\b(?:create|add|insert|place|put|crea|pon|coloca|anade|in|on|en|a|an|the|un|una|el|la|realistic|realista)\b',' ',rest)
        rest=' '.join(rest.split())
        solar=re.fullmatch(r'(\d+) (?:solar panels|pv modules|placas solares|paneles solares)(?: (?:at |a )?(-?\d+(?:\.\d+)?)\s*(?:°|degrees|grados))?',rest)
        if solar:
            tasks.append(dict(area=int(refs[0]),action='add',item='PV module',count=int(solar[1]),angle=float(solar[2]) if solar[2] else None))
            continue
        entry=next((v for v in URBAN.values() if v.get('scene') and rest in [plain(x) for x in [v['label']]+v['aliases']]),None)
        if not entry:return False
        tasks.append(dict(area=int(refs[0]),action='add',item=entry['label']))
    p.begin_steps(tasks)
    return True
