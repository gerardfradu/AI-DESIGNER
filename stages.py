"""Saved-area decorations and sequential, user-validated design changes."""
import re
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor,QPixmap,QIcon
from qgis.PyQt.QtWidgets import QGraphicsTextItem
from qgis.gui import QgsRubberBand
from qgis.PyQt import sip
from .design import G,P,W,ITEMS,PRESETS,GROUND_COLORS,parts,plain,resolve_item,resolve_preset,outside_site,photo_key,trees
from .guided import ALIASES,find_names,surface_patch,YESNO
from . import finishes

def color(i):
    return QColor.fromHsv((145+i*137)%360,210,226)

def count_before(s):
    m=re.search(r'\b(\d+|two|three|four|five|dos|tres|cuatro|cinco)\s*$',s)
    if not m:return 1
    n=m[1]
    return int(n) if n.isdigit() else 2+('two three four five dos tres cuatro cinco'.split().index(n)%4)

def points_in(text):
    names={**ALIASES,'swings':'swing','olive trees':'olive','olivos':'olive','slides':'slide','benches':'banco'}
    result=[]
    for a,b,k in find_names(text,names):
        if ITEMS[k][2]!='point':continue
        size=re.match(r'\s*(?:with|con|de)?\s*(\d+(?:[.,]\d+)?)[ -]*(?:metre|meter|metro|m\b)',text[b:])
        result.append(dict(item=ITEMS[k][0],count=count_before(text[:a]),width=float(size[1].replace(',','.')) if size else ITEMS[k][3]))
    return result

def surface(text):
    if re.search(r'\b(blue|azul)\b',text) and re.search(r'\b(rubber|caucho)\b',text):return 'ground_rubber_blue'
    if re.search(r'\b(meadow|pradera|mediterranean|mediterranea)\b',text):return 'ground_grass_meadow'
    if re.search(r'\b(mown|maintained|cuidado|cortado)\b',text):return 'ground_grass_mown'
    if re.search(r'\b(lawn|grass|cesped|hierba)\b',text):return 'ground_grass_natural'
    for k,(_,aliases) in GROUND_COLORS.items():
        if re.search(r'\b(?:'+k+'|'+aliases+r')\b',text):return 'ground_'+k
    return None

class Stages:
    stages=None
    decorations=()
    def clear_decorations(self):
        for band,label,pt in self.decorations:
            for obj in (band,label):
                if not sip.isdeleted(obj) and obj.scene(): obj.scene().removeItem(obj)
        self.decorations=[]
    def position_labels(self,*args):
        for band,label,pt in self.decorations:
            if not sip.isdeleted(label):
                p=self.canvas.getCoordinateTransform().transform(pt.x(),pt.y())
                label.setPos(p.x()+2,p.y()+2)
    def draw_areas(self,*args):
        import html
        self.clear_decorations()
        for i,(name,g,crs) in enumerate(self.saved_areas):
            if name in self.hidden_areas:continue
            zone=G(g)
            zone.transform(self.transform(crs,self.mapcrs()))
            c=color(i)
            band=QgsRubberBand(self.canvas,W.GeometryType.PolygonGeometry)
            band.setToGeometry(zone,self.mapcrs())
            band.setStrokeColor(c)
            band.setSecondaryStrokeColor(QColor('#223032'))
            band.setFillColor(QColor(0,0,0,0))
            band.setWidth(3)
            band.setZValue(10005)
            label=QGraphicsTextItem()
            label.setHtml('<span style="background-color:'+c.darker(165).name()+';color:white;font-weight:bold;">&nbsp;'+html.escape(name)+'&nbsp;</span>')
            label.setZValue(10008)
            label.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
            self.canvas.scene().addItem(label)
            pt=min(zone.vertices(),key=lambda p:p.x()-p.y())
            self.decorations.append((band,label,P(pt)))
        self.position_labels()
    def toggle_saved(self,item):
        i=item.data(Qt.ItemDataRole.UserRole)
        if i is None or i>=len(self.saved_areas):return
        name=self.saved_areas[i][0]
        if item.checkState()==Qt.CheckState.Checked:self.hidden_areas.discard(name)
        else:self.hidden_areas.add(name)
        self.draw_areas()
    def area_ref(self,ref):
        _,areas=self.named_area_geometries()
        for i,(name,g) in enumerate(areas):
            if str(ref)==str(i+1) or str(ref).casefold()==name.casefold():return name,g
        raise ValueError('Save the requested numbered areas first.')
    def parse_steps(self,text):
        s=plain(text)
        refs=list(re.finditer(r'\b(?:area|selection|seleccion|zona)\s*#?\s*(\d+)\b',s))
        if not refs:return False
        if re.search(r'\b(remove|delete|borra|borrame|quita|elimina)\b',s):
            pair=re.split(r'\b(?:replace (?:it|them) with|replace with|sustituyel[oa]s? por|reemplazal[oa]s? por|cambial[oa]s? por|pon|coloca)\b',s,maxsplit=1)
            old=points_in(pair[0])
            if not old:return False
            new=points_in(pair[1]) if len(pair)>1 else []
            if len(pair)>1 and not new:raise ValueError('Specify a replacement object from the catalog.')
            self.begin_steps([dict(area=int(refs[0][1]),remove=old[0]['item'],objects=new,all_matches=bool(re.search(r'\b(all|both|todos|ambos|swings|columpios)\b',pair[0])))])
            return True
        if len(refs)<2 or re.search(r'\b(connect|conecta|conectar|join)\b',s):return False
        plans=[]
        start=0
        for i,m in enumerate(refs):
            end=len(s)
            if i+1<len(refs):
                between=s[m.end():refs[i+1].start()]
                sep=re.search(r'[.;]|\b(?:and|y|then|despues)\b',between)
                end=m.end()+sep.end() if sep else refs[i+1].start()
            clause=s[start:end]
            start=end
            objects=points_in(clause)
            preset=next((v for a,b,v in find_names(clause,{**{n:i for i,n in enumerate(PRESETS)},'park':31,'parque':31}) if not (v==7 and objects)),None)
            if preset is None and not objects:
                line=next((k for a,b,k in find_names(clause,ALIASES) if ITEMS[k][2]=='line'),None)
                if not line:return False
                if line in ('camino','asphalt'):
                    family='road' if line=='asphalt' else 'path'
                    line=finishes.match(family,clause) or finishes.PALETTES[family][0][0]
                plans.append(dict(area=int(m[1]),action='add',item=ITEMS[line][0],fit='fill'))
                continue
            plans.append(dict(area=int(m[1]),layout=PRESETS[preset] if preset is not None else None,objects=objects,surface=surface(clause)))
        self.begin_steps(plans)
        return True
    def begin_steps(self,tasks,links=None):
        if not tasks or len(tasks)>24:raise ValueError('Use 1–24 area tasks.')
        if self.preview:raise ValueError('Apply or discard the current preview first.')
        self.crs,_=self.named_area_geometries()
        queue=[]
        for t in tasks:
            name,zone=self.area_ref(t['area'])
            if t.get('action')=='add' and ITEMS.get(resolve_item(t.get('item')),('','',''))[2]=='point':
                t=dict(t,objects=[t])
            objects=t.get('objects') or []
            if t.get('layout') and not t.get('action'):
                queue.append((name,zone,'layout',t))
            elif t.get('action') and (not objects or t.get('base_layout') or any(ITEMS.get(resolve_item(o.get('item')),('','',''))[2]!='point' for o in objects)):
                queue.append((name,zone,'native',t))
                continue
            if t.get('remove'):queue.append((name,zone,'remove',t))
            if objects or t.get('remove'):
                queue.append((name,zone,'surface',t))
                for obj in objects:
                    key=resolve_item(obj['item'])
                    if not key:raise ValueError('Unknown object.')
                    n=int(obj.get('count') or 1)
                    size=float(obj.get('width') or ITEMS[key][3])
                    if not 1<=n<=500 or not .01<=size<=10000:raise ValueError('Invalid count or size.')
                    queue.append((name,zone,'object',(key,n,size,obj)))
        if links:queue.append(('Connections',G.unaryUnion([q[1] for q in queue]),'links',links))
        if not queue:raise ValueError('Empty area plan.')
        self.stages=queue
        self.stage_total=len(queue)
        self.plan_prompt=self.input.toPlainText()
        self.run_stage()
    def stop_steps(self):
        self.stages=None
        if hasattr(self,'progress_label'):
            self.progress_label.hide()
            self.apply_btn.setText('Apply')
    def next_step(self):
        if self.stages:
            self.stages.pop(0)
            if self.stages:return self.run_stage()
            self.stop_steps()
            self.info.setText('All steps applied.')
    def run_stage(self):
        name,zone,kind,data=self.stages[0]
        self.bound=G(zone)
        self.free_mode=False
        self.placement_override=True
        self.anchors=[]
        self.remember_area()
        self.show_saved_outline()
        self.show_extent(zone.boundingBox())
        title={'surface':'Ground','remove':'Remove','native':'Design','layout':'Layout','object':'Place','links':'Connect'}[kind]
        if kind=='object':title+=f' {data[1]} × '+ITEMS[data[0]][0]
        if kind=='layout':title+=' · '+data['layout']
        self.progress_label.setText(f'Step {self.stage_total-len(self.stages)+1}/{self.stage_total} · {name} · {title}')
        self.progress_label.show()
        self.apply_btn.setText('Validate' if len(self.stages)>1 else 'Finish')
        rows=self.read(self.current)
        if kind=='layout':return self.compose(resolve_preset(data['layout']))
        if kind=='native' and data.get('action')=='add' and str(resolve_item(data.get('item',''))).startswith(('eco_','ground_eco_')):
            return self.execute_action(data)
        if kind in ('native','links'):
            return self.execute_area_plan({'areas':[data] if kind=='native' else [],'connections':data if kind=='links' else []})
        if kind=='remove':
            key=resolve_item(data['remove'])
            hits=[i for i,(k,g,w,a) in enumerate(rows) if k==key and zone.intersects(g)]
            if not hits:raise ValueError('No matching editable objects inside '+name+'.')
            if not data.get('all_matches') and len(hits)>1:
                selected=self.read(self.current,True)
                hits=[next((i for i in hits if selected[i][1]),hits[0])]
            def confirm(yes):
                if not yes:return self.stop_steps()
                self.showrows([r for i,r in enumerate(rows) if i not in hits],allow_empty=True)
            return self.ask_choice(f'Remove {len(hits)} × {data["remove"]} in {name}?',YESNO,confirm)
        if kind=='surface':
            requested=data.get('surface')
            if requested not in ITEMS: requested=surface(str(requested))
            def place(key):
                if key is None:return self.next_step()
                self.showrows(surface_patch(rows,zone,key))
            opts=[('Keep existing',None,'no|keep|mantener')]
            from .eco import match
            self.soil_zone=zone
            opts.extend(match(self,zone))
            if requested:opts.append(('Continue · '+ITEMS[requested][0],requested,'si|yes|replace|usar'))
            if not requested:opts.append(('Replace surface','choose','yes|si|replace'))
            opts.extend([('Natural grass','ground_grass_natural','grass|cesped|lawn|natural'),('Mediterranean meadow','ground_grass_meadow','meadow|pradera|mediterranean'),('Maintained lawn','ground_grass_mown','mown|maintained|cuidado'),('Choose colour','color','color|suelo|ground|rubber')])
            from . import strata
            if strata.can_clear(rows,zone):
                opts.append(('Remove objects · reveal ground','clear','clear|remove objects|quitar objetos'))
            def pick(v):
                if v=='clear':return strata.edit(self,zone)
                if v=='choose':return self.choose_ground(place,False)
                if v=='color':
                    return self.ask_choice('Choose a surface colour',[(n.title(),'ground_'+n,a) for n,(_,a) in GROUND_COLORS.items()],place)
                place(v)
            return self.ask_choice('Replace the surface in '+name+(' with '+ITEMS[requested][0] if requested else '')+'?',opts,pick)
        key,n,w,obj=data
        safe=zone.buffer(-w*.5,12)
        if safe.isEmpty():raise ValueError('This object is too large for '+name+'.')
        occupied=[(g,size) for k,g,size,a in rows if g.type()==W.GeometryType.PointGeometry and zone.intersects(g)]
        pts=trees(safe,w*1.04,min(500,n+len(occupied)+20),self.seed)
        from .planner import DIRECTIONS
        pos=DIRECTIONS.get(str(obj.get('position','')).lower())
        if pos or 'x' in obj:
            b=zone.boundingBox()
            x,y=pos or (.5,.5)
            pt=P(b.xMinimum()+float(obj.get('x',x))*b.width(),b.yMinimum()+float(obj.get('y',y))*b.height())
            if safe.contains(G.fromPointXY(pt)):pts.insert(0,(key,G.fromPointXY(pt),w,None))
        additions=[]
        for _,pt,_,_ in pts:
            if all(pt.distance(g)>=(w+size)*.5 for g,size in occupied):
                additions.append((key,pt,w,None))
                occupied.append((pt,w))
                if len(additions)==n:break
        if len(additions)!=n:raise ValueError('Not enough space in '+name+' for all objects. Discard this step and adjust the area.')
        self.showrows(rows+additions)
