"""Questions are local continuations. Nothing is committed until Apply."""
import math,re
from qgis.PyQt.QtGui import QPixmap,QIcon,QColor
from .design import (G,P,W,ITEMS,ITEM_ALIASES,PRESETS,PRESET_ALIASES,TREE_TYPES,BUILDING_TYPES,
                     ROOFS,EXTRA_ROUTES,GROUND_COLORS,box,plain,parts,trees,outside_site,
                     resolve_item,resolve_preset,photo_key)
from .planner import DIRECTIONS
from . import finishes

SINGLES={'hospital_building':'hospital_footprint','clinic_building':'clinic_footprint',
 'school_building':'school_footprint','sports_hall':'sports_footprint','library_building':'library_roof',
 'community_center':'community_hall_roof','fire_station':'fire_station_roof','transit_station':'transit_roof',
 'greenhouse':'greenhouse_stamp','residential_block':'housing_footprint','edificio':'single_building'}
TREE_KEYS=set(TREE_TYPES)-{'fila','grupo','rejilla'}
BASE_KEYS=TREE_KEYS|set(BUILDING_TYPES)
ALIASES={**ITEM_ALIASES,**{v[0]:k for k,v in ITEMS.items()},
 'arboles':'arbol','trees':'arbol','tree':'arbol','una casa':'edificio','casa':'edificio','casas':'edificio',
 'house':'edificio','houses':'edificio','vivienda':'edificio','edificios':'edificio',
 'edificio':'edificio','hospital':'hospital_building','hospitales':'hospital_building',
 'hospitals':'hospital_building','clinica':'clinic_building','clinicas':'clinic_building',
 'school':'school_building','colegios':'school_building','oficina':'office_building',
 'bancos':'banco','benches':'banco','toboganes':'slide','farola':'streetlight','columpios':'swing',
 'swing':'swing','columpio':'swing','slide':'slide','palmera':'palm','palmeras':'palm',
 'rios':'rio','rivers':'rio','rio':'rio','caminos':'camino','carreteras':'asphalt'}
def has(s,words):
    return re.search(r'(?<!\w)(?:'+words+r')(?!\w)',s)
def find_names(s,table):
    found=[]
    for word,key in sorted(table.items(),key=lambda x:-len(x[0])):
        for m in re.finditer(r'(?<!\w)'+re.escape(plain(word))+r'(?!\w)',s):
            if not any(a<m.end() and b>m.start() for a,b,k in found):
                found.append((m.start(),m.end(),key))
    return sorted(found)

def spot(g):
    try:
        p=g.poleOfInaccessibility(max(.01,math.sqrt(g.area())/150))[0]
        if not p.isEmpty(): return p
    except (ValueError,TypeError):
        pass
    return g.pointOnSurface()

def target_patch(point,width):
    return point.buffer(max(.8,width*.8),24)

class Guided:
    question=None
    def ask_choice(self,title,options,continuation,area=False):
        if self.pending_finish: finishes.close_choice(self)
        self.question=(self.state(),self.input.toPlainText(),options,continuation,area)
        self.finish_box.clear()
        for i,(label,code,aliases) in enumerate(options):
            icon=QIcon()
            if isinstance(code,str) and code.startswith('ground_'):
                if code.startswith('ground_eco_'):
                    from .urban import name
                    from pathlib import Path
                    icon=QIcon(str(Path(__file__).with_name('materials')/name(code,self.style.currentIndex()==1)))
                    self.finish_box.addItem(icon,f'{i+1} · {label}',code)
                    continue
                pic=QPixmap(25,18)
                pic.fill(QColor(ITEMS[code][1]))
                icon=QIcon(pic)
            self.finish_box.addItem(icon,f'{i+1} · {label}',code)
        self.pages.setCurrentIndex(0)
        self.finish_title.setText(title)
        self.finish_widget.show()
        self.input.clear()
        self.input.setPlaceholderText('Choose above or type a reply and press Enter')
        self.info.setText(title+'  '+ ' / '.join(o[0] for o in options) if len(options)<=4 else title)
        self.input.setFocus()

    def cancel_question(self):
        if not self.question: return
        text=self.question[1]
        self.question=None
        self.finish_widget.hide()
        self.input.setPlainText(text)
        self.input.setPlaceholderText(self.prompt_hint)
        self.info.setText('Cancelled. The design has not changed.')

    def reply_choice(self,text='',drawn=None):
        state,original,options,go,area=self.question
        s=plain(text).strip().rstrip('.!')
        if s in ('cancel','cancelar','salir','stop'): return self.cancel_question()
        now=self.state()
        if (state!=now if not area else state[:2]!=now[:2] or state[4]!=now[4] or state[6:]!=now[6:]):
            self.cancel_question()
            raise ValueError('The design changed. Please start again.')
        i=self.finish_box.currentIndex()
        if s:
            if s.isdigit(): i=int(s)-1
            else:
                matches=[(len(term),index) for index,(label,code,aliases) in enumerate(options)
                         for term in (plain(label),*aliases.split('|')) if term and has(s,re.escape(term))]
                i=max(matches)[1] if matches else -1
        if not 0<=i<len(options):
            raise ValueError('Choose a listed option or type its number.')
        value=drawn if drawn is not None else options[i][1]
        if area and value=='draw':
            self.capture('mask')
            self.info.setText('Draw the smaller area on the map. Finish the shape to continue.')
            return
        if area and value=='active':
            if self.free_mode or self.bound is None: raise ValueError('Draw or activate a smaller area first.')
            value=G(self.bound)
        self.cancel_question()
        # A valid answer consumes this question, even if the preview fails.
        return go(value)

    def numbered_building(self,ref):
        self.crs,_=self.named_area_geometries()
        _,zone=self.area_ref(int(ref))
        center=spot(zone).asPoint()
        b=zone.boundingBox()
        width=min(16.,b.width()*.72,b.height()*1.08)
        for _ in range(32):
            footprint=box(center,width,width/1.5)
            if zone.contains(footprint):break
            width*=.85
        else:raise ValueError('Choose a wider area for the building.')
        self.bound=G(zone)
        self.free_mode=False
        self.placement_override=True
        self.anchors=[]
        self.remember_area()
        self.show_saved_outline()
        self.show_extent(zone.boundingBox())
        return self.put([('single_building',footprint,0,None)],zone)

    def choose_ground(self,go,allow_original=True):
        options=[('Natural grass','ground_grass_natural','cesped|hierba|grass|gespa|lawn|natural'),('Mediterranean meadow','ground_grass_meadow','meadow|pradera|mediterranean'),('Maintained lawn','ground_grass_mown','mown|maintained|cuidado|cortado'),('Sand','ground_sand','sand|arena|sorra|beige'),('Coloured ground','color','suelo|color|pavimento|ground|paving')]
        from .eco import match,surfaces
        options=match(self,getattr(self,'soil_zone',None))+options+[('Browse matching surfaces','soils','surfaces|otros suelos|catalog')]
        if allow_original: options.append(('Reveal original surface',None,'original|ninguno|none|sin suelo'))
        def selected(k):
            if k=='soils':return surfaces(self,go)
            if k!='color': return go(k)
            return self.ask_choice('What colour should the ground be?',
                [(name.title(),'ground_'+name,aliases) for name,(_,aliases) in GROUND_COLORS.items()],go)
        self.ask_choice('Which surface would you like?',options,selected)

    def pick_patch(self,base,title,go):
        def selected(zone):
            if zone.area()<=0 or zone.difference(base).area()>1e-5 or zone.area()>=base.area()*.99999:
                raise ValueError('Use a smaller selection entirely inside the layout.')
            return go(zone)
        choices=[('Draw on map','draw','dibujar|dibuja|draw'),('Use active selection','active','seleccion|active|usar seleccion')]
        for name,g,crs in self.saved_areas:
            geom=G(g)
            if crs!=self.crs: geom.transform(self.transform(crs,self.crs))
            if geom.within(base) and geom.area()<base.area()*.99999:
                choices.append((name,geom,plain(name)))
        self.ask_choice(title,choices,selected,True)

    def decide_amount(self,key,mode='',text='',catalog=False):
        tree=key in TREE_KEYS
        if not mode:
            choices=[('Single tree' if tree else 'Single building','single','single|individual|uno|una|solo|unico'),
                     ('Fill selection','fill','fill|rellena|rellenar|varios|varias|muchos|muchas|todos|todo')]
            return self.ask_choice(ITEMS[key][0]+' · Single or fill?',choices,
                lambda chosen:self.decide_amount(key,chosen,text,catalog))
        self.width_m.setValue(0)
        self.length_m.setValue(0)
        if mode=='fill':
            if self.free_mode or self.bound is None:
                raise ValueError('Choose a target area before filling it.')
            if tree:
                rows=self.read(self.current)
                for polygon in parts(self.bound):
                    diameter=ITEMS[key][3] or 6
                    dist=max(diameter*.88,math.sqrt(polygon.area()/420))
                    interior=polygon.buffer(-diameter*.5,8)
                    if interior.isEmpty(): interior=polygon
                    pts=trees(interior,dist,500,self.seed)
                    rows.extend((key,g,diameter,None) for _,g,_,_ in pts)
                return self.put(rows[len(self.read(self.current)):],self.bound)
            if self.aerial_mode() and key=='edificio': return self.compose(32)
            if self.aerial_mode() and key=='hospital_building':
                return self.put([('hospitals',p,0,None) for p in parts(self.bound)])
            return self.fill_building_area(key)
        single=SINGLES.get(key,key)
        if single=='single_building' and not catalog:
            return finishes.plan_finishes(self,{'action':'add','item':'Single Building','color':text})
        if self.free_mode or self.bound is None: return self.place(single)
        if ITEMS[single][2]=='point' and not tree:
            p=spot(self.bound)
            room=p.distance(G(self.bound.constGet().boundary()))
            return self.put([(single,p,max(.01,min(ITEMS[single][3],room*1.5)),None)])
        return self.place_in_area(single,multiple=False)

    def confirm_removal(self,key,replacement=None):
        features=self.read(self.current,True)
        selected=any(sel for _,sel in features)
        if not selected and not key: raise ValueError('Select the object to remove.')
        candidates=[i for i,((k,g,w,a),sel) in enumerate(features)
                    if (not key or k==key) and (sel if selected else
                    self.bound is None or self.free_mode or g.intersects(self.bound))]
        if not candidates and key in SINGLES:
            equivalent=SINGLES[key]
            candidates=[i for i,((k,g,w,a),sel) in enumerate(features)
                        if (k==equivalent or (key=='edificio' and k in ROOFS))
                        and (sel if selected else self.bound is None or self.free_mode or g.intersects(self.bound))]
        if not candidates:
            # Objects baked into a photo can only be masked.
            from . import strata
            scenes=[g for ((k,g,w,a),sel) in features if strata.eligible(k)]
            if not scenes or selected: raise ValueError('No matching feature in this selection.')
            base=G.unaryUnion(scenes)
            def mask(zone):
                def confirmed(yes):
                    def cover(k):
                        updated=surface_patch([r for r,_ in features],zone,k)
                        if replacement: updated.append((replacement,spot(zone),ITEMS[replacement][3],None))
                        self.showrows(updated)
                    if yes=='clear':
                        extra=[(replacement,spot(zone),ITEMS[replacement][3],None)] if replacement else []
                        return strata.edit(self,zone,extra=extra)
                    if yes: self.choose_ground(cover,False)
                self.ask_choice('Edit this part of the scene?', [('Remove objects · reveal ground','clear','clear|remove objects|quitar objetos'),('Choose a surface',True,'yes|si'),('Cancel',False,'no')],confirmed)
            if self.bound is not None and self.bound.within(base) and self.bound.area()<base.area()*.95:
                return mask(G(self.bound))
            return self.pick_patch(base,'Select the photo detail to cover.',mask)
        def confirm(indices):
            rows=[r for i,(r,_) in enumerate(features) if i not in indices]
            patches=[]
            for i in indices:
                k,g,w,a=features[i][0]
                patches.append(target_patch(g,w) if g.type()==W.GeometryType.PointGeometry else g)
            def place_ground(k):
                updated=list(rows)
                if k:
                    patch=G.unaryUnion(patches)
                    if self.bound is not None and not self.free_mode and not selected:
                        patch=patch.intersection(self.bound)
                    updated=surface_patch(updated,patch,k)
                if replacement:
                    updated.extend((replacement,spot(g),ITEMS[replacement][3],None) for g in patches)
                self.showrows(updated,allow_empty=True)
            title=f'Remove {len(indices)} editable object(s)?'
            if replacement: title=f'Replace {len(indices)} object(s) with {ITEMS[replacement][0]}?'
            self.ask_choice(title,YESNO,
                            lambda yes:self.choose_ground(place_ground) if yes else None)
        if len(candidates)>1 and not selected:
            return self.ask_choice('More than one match. Which should be removed?',
                [('All matches',candidates,'todos|todas|all')]+[(f'{ITEMS[features[i][0][0]][0]} · {i+1}',[i],'') for i in candidates],confirm)
        return confirm(candidates)

    def guided_layout(self,plan):
        preset=resolve_preset(plan.get('layout',''))
        objects=plan.get('objects')
        if preset is None or not isinstance(objects,list) or not 1<=len(objects)<=24:
            raise ValueError('Choose a layout and 1–24 objects.')
        if self.saved_areas:
            self.crs,areas=self.named_area_geometries()
        else: areas=[]
        def locate(ref):
            if ref=='active': return self.bound
            if ref=='largest' and areas: return max((g for n,g in areas),key=lambda g:g.area())
            if ref=='smallest' and areas: return min((g for n,g in areas),key=lambda g:g.area())
            for i,(name,g) in enumerate(areas):
                if str(ref).casefold() in (str(i+1),name.casefold(),f'area {i+1}'): return g
            raise ValueError('Choose a valid saved area.')
        base=locate(plan.get('area','active'))
        if base is None or base.isEmpty(): raise ValueError('Select the main layout area first.')
        base=G(base)
        rows=outside_site(self.read(self.current),base)
        for polygon in parts(base): rows.extend(self.layout_rows(polygon,preset))
        def step(i):
            if i>=len(objects):
                self.bound=G(base)
                self.free_mode=False
                self.remember_area()
                self.show_saved_outline()
                return self.showrows(rows,True)
            obj=objects[i]
            key=resolve_item(obj.get('item',''))
            if not key: raise ValueError('Unknown overlay object.')
            width=float(obj.get('width') or ITEMS[key][3] or 4)
            if not .01<=width<=10000: raise ValueError('Invalid object width.')
            name=ITEMS[key][0]
            def use(zone):
                if zone is None or zone.isEmpty() or zone.difference(base).area()>.00001:
                    raise ValueError('The overlay must be inside the layout.')
                def add(ground):
                    if ground:
                        # Keep the photograph intact under the patch. Remove editable
                        # objects only inside the confirmed replacement area.
                        keep=[r for r in rows if photo_key(r[0])]
                        rows[:]=keep+outside_site([r for r in rows if not photo_key(r[0])],zone)
                        rows[:]=surface_patch(rows,zone,ground)
                    if ITEMS[key][2]=='point':
                        n=int(obj.get('count') or 1)
                        if not 1<=n<=500: raise ValueError('Count must be 1–500.')
                        pts=[spot(zone)] if n==1 else [g for _,g,_,_ in trees(zone,width*1.1,n,self.seed)]
                        if len(pts)<n: raise ValueError('Select a larger area for that many objects.')
                        rows.extend((key,p,width,None) for p in pts)
                    else: rows.extend((key,g,width,None) for g in parts(zone))
                    return step(i+1)
                self.ask_choice('Replace what is under '+name+'? No keeps the existing surface.',
                    YESNO,lambda yes:self.choose_ground(add,False) if yes else add(None))
            if obj.get('area') is not None: return use(locate(obj['area']))
            pos=plain(str(obj.get('position',''))).replace(' ','').replace('-','')
            if pos in DIRECTIONS or ('x' in obj and 'y' in obj):
                bx=base.boundingBox()
                x,y=DIRECTIONS.get(pos,(.5,.5))
                p=G.fromPointXY(P(bx.xMinimum()+bx.width()*float(obj.get('x',x)),
                                  bx.yMinimum()+bx.height()*float(obj.get('y',y))))
                if base.contains(p): return use(target_patch(p,width).intersection(base))
            return self.pick_patch(base,'Select where to place '+name+'.',use)
        return step(0)
def surface_patch(rows,zone,key):
    # Existing painted surfaces must not conceal replacement grass.
    regular=[r for r in rows if not r[0].startswith('ground_')]
    patches=outside_site([r for r in rows if r[0].startswith('ground_')],zone)
    return regular+patches+[(key,g,0,None) for g in parts(zone)]

YESNO=[('No',False,'no|keep|mantener'),('Yes',True,'si|yes|vale|ok|confirmar')]

def interpret(panel,text):
    """Small offline grammar; leave unrelated or complex tasks to the normal planner."""
    s=plain(text)
    names=find_names(s,ALIASES)
    if has(s,'borra|borrame|borrar|eliminar|elimina|eliminame|quita|quitame|remove|delete|erase'):
        replacing=len(names)==2 and has(s,'pon|ponme|anade|coloca|add|put|place') and ITEMS[names[1][2]][2]=='point'
        if len(names)>1 and not replacing:
            if panel.keyfield.text().strip(): return False
            raise ValueError('Select the features to remove together or ask for one type at a time.')
        key=names[0][2] if names else None
        panel.confirm_removal(key,names[1][2] if replacing else None)
        return True
    if has(s,'resize|replace|widen|cambia|mueve|move|gira|rotate|measure|mide|compara|edita|modifica'):
        return False
    presets=find_names(s,{**PRESET_ALIASES,**{v:i for i,v in enumerate(PRESETS)}})
    main=next(((a,b,k) for a,b,k in presets if k!=8 and (k not in (9,14,32) or has(s,'campus|layout'))),None)
    if main:
        start,end,idx=main
        points=[(a,b,k) for a,b,k in names if (a>=end or b<=start) and ITEMS[k][2]=='point']
        if not points: return False
        if panel.keyfield.text().strip() and (any(ITEMS[k][2]!='point' for a,b,k in names if a>=end or b<=start)
                                             or has(s,'with|con') and has(s,'metros|meters|colour|color|size|width|ancho')): return False
        refs=re.findall(r'\b(?:area|seleccion|selection|zona)\s*#?\s*(\d+)\b',s)
        base=int(refs[0]) if refs else 'largest' if panel.saved_areas and has(s,'grande|mayor|largest|outer|grande exterior') else 'active'
        objs=[]
        for i,(a,b,k) in enumerate(points):
            obj={'item':ITEMS[k][0]}
            count=re.search(r'(\d+)\s*$',s[:a])
            if count and not has(s[:a].strip().split()[-2] if len(s[:a].split())>1 else '','area|selection|seleccion'): obj['count']=int(count[1])
            if len(refs)>i+1: obj['area']=int(refs[i+1])
            elif has(s,'seleccionado|seleccionada|activa|active selection|selected area') and panel.bound is not None and base!='active': obj['area']='active'
            elif has(s,'interior|pequena|menor|smallest|inner') and panel.saved_areas: obj['area']='smallest'
            else:
                clause=s[b:points[i+1][0] if i+1<len(points) else None]
                for pos,pattern in [('northwest','noroeste|northwest'),('northeast','noreste|northeast'),
                    ('southwest','suroeste|southwest'),('southeast','sureste|southeast'),
                    ('north','norte|north|arriba'),('south','sur|south|abajo'),('east','este|east|derecha'),
                    ('west','oeste|west|izquierda'),('center','centro|center|centre|medio')]:
                    if has(clause,pattern):
                        obj['position']=pos
                        break
            objs.append(obj)
        panel.guided_layout({'layout':PRESETS[idx],'objects':objs,'area':base})
        return True
    if not names or len(names)>1: return False
    a,b,k=names[0]
    if has(s,'area|selection|seleccion') and re.search(r'(?:area|selection|seleccion)\s*#?\d+',s): return False
    if k in BASE_KEYS and not re.search(r'\d+\s*(?:m\b|arboles|trees|casas|buildings)',s):
        if panel.free_mode or panel.bound is None: return False
        mode='fill' if has(s,'fill|llena|rellena|llenar|rellenar|muchos|muchas|varios|varias|cubrir') else 'single' if has(s,'single|individual|uno solo|una sola|un solo|unico|sola|solo uno') else ''
        panel.decide_amount(k,mode,text)
        return True
    if k in ('hospitals','hospital_footprint') and not panel.free_mode:
        panel.decide_amount('hospital_building','fill' if k=='hospitals' else 'single')
        return True
    if k in EXTRA_ROUTES or (ITEMS[k][2]=='line' and k not in ('camino','asphalt','fila') and not k.startswith('layout_')):
        if panel.keyfield.text().strip() and not has(s,'fill|llena|rellena|exactamente|entera|entire'): return False
        m=re.search(r'(\d+(?:[.,]\d+)?)\s*m\b',s)
        width=float(m[1].replace(',','.')) if m and not has(s,'exactamente|entera|entire|fill|rellena') else 0
        panel.width_m.setValue(width)
        if panel.free_mode or panel.bound is None: panel.place(k)
        else: panel.place_in_area(k,measured=bool(width))
        return True
    return False
