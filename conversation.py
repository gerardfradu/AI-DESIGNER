import math,os,re,html
from qgis.PyQt.QtWidgets import QLabel
from qgis.PyQt.QtGui import QImageReader
from qgis.PyQt.QtCore import QTimer
from .design import G,P,W,ITEMS,MATERIALS,TREE_TYPES,BUILDING_TYPES,box,shape,plain,scale_footprint
from .guided import ALIASES,find_names,spot,surface_patch,YESNO,target_patch

class Status(QLabel):
    def __init__(self,panel):
        super().__init__('Ready')
        self.panel=panel
    def setText(self,message):
        super().setText(message)
        if message and message!='Cancelled. The design has not changed.':
            self.panel.say(message)

class Conversation:
    exact_pending=None
    def say(self,message,user=False):
        if not hasattr(self,'feed'):return
        self.empty_chat.hide()
        self.feed.show()
        self.feed.append_message(message,user)
        self.refresh_actions()
    def refresh_actions(self):
        self.apply_btn.setVisible(bool(self.preview))
        self.update_area_dots()
        self.cancel_btn.setVisible(bool(self.preview or self.stages or self.reply or self.clarification_history))
    def clear_chat(self):
        self.cancel_request()
        self.stop_steps()
        self.question=None
        self.pending_finish=None
        self.pending_arrange=None
        self.pending_layout=None
        self.exact_pending=None
        self.stop()
        self.finish_widget.hide()
        self.finish_box.clear()
        self.clear_clarification()
        self.input.clear()
        self.engine.setCurrentIndex(0)
        self.input.setPlaceholderText('Describe the image edit…')
        self.info.clear()
        self.feed.clear()
        from .agents import show_modules
        show_modules(self)
        self.refresh_actions()
        self.input.setFocus()

    def update_area_dots(self):
        if not hasattr(self,'area_dots'):return
        from .stages import color
        if hasattr(self,'engine') and self.engine.currentIndex()==0:
            from .design_history import refresh_chip
            chip=refresh_chip(self)
            if hasattr(self,'exit_design_button'):self.exit_design_button.setVisible(bool(chip))
            if chip:
                self.image_area_ids=[]
                self.area_dots.setText('<span style="color:#146347">●</span>&nbsp;'+html.escape(chip))
                self.area_dots.setToolTip('Edit Design · Current version. Select New design to return to saved areas.')
                self.area_dots.setAccessibleName(chip)
                self.area_dots.show()
                return
        text=plain(self.input.toPlainText())
        ids=[]
        for m in re.finditer(r'\b(?:areas?|zonas?|selecciones|seleccion|selections?)\s*#?\s*(\d+(?:(?:\s*[,;&+]\s*|\s+(?:and|y|i)\s+)#?\d+)*)',text):
            ids.extend(int(v)-1 for v in re.findall(r'\d+',m[1]))
        if not ids:
            ids=[i for i,(name,_,_) in enumerate(self.saved_areas) if name and re.search(r'(?<!\w)'+re.escape(plain(name))+r'(?!\w)',text)]
        if not ids and not self.free_mode and self.bound is not None:
            multi=getattr(self,'multi_target',None)
            if multi and multi[0] is self.bound:ids=list(multi[1])
            else:
                for i,(_,geom,crs) in enumerate(self.saved_areas):
                    try:
                        g=G(geom)
                        if crs!=self.crs:g.transform(self.transform(crs,self.crs))
                        if g.isGeosEqual(self.bound):ids.append(i)
                    except (ValueError,RuntimeError):continue
        self.image_area_ids=ids
        labels=[];tips=[]
        for i in dict.fromkeys(ids):
            valid=0<=i<len(self.saved_areas)
            tint=color(i).name() if valid else '#ae4738'
            name=self.saved_areas[i][0] if valid else 'Not saved'
            tips.append(f'Area {i+1} · {name}')
            labels.append(f'<span style="color:{tint};font-size:14px">●</span>&nbsp;Area&nbsp;{i+1}'+('' if valid else ' ?'))
        if not labels and not self.free_mode and self.bound is not None:
            labels.append('<span style="color:#1587a6">●</span>&nbsp;Current selection')
        self.area_dots.setText('&nbsp;&nbsp;&nbsp; '.join(labels))
        self.area_dots.setToolTip('\n'.join(tips))
        self.area_dots.setAccessibleName(', '.join(tips))
        self.area_dots.setVisible(bool(labels))

    def submit(self):
        msg=self.input.toPlainText().strip()
        if not msg:return
        from .area_limits import PLANS
        if getattr(self,'agent_plan',None) not in PLANS:
            self.say('Activate your Polar license before sending a design request.')
            return
        if self.engine.currentIndex()==0:
            if self.question or self.stages or self.clarification_history:
                self.say('Complete your catalog request or clear the chat before editing imagery.')
                return
            from . import image_mode
            return self.attempt(image_mode.submit,self,msg)
        self.say(msg,True)
        try:self.attempt(self.chat)
        finally:
            self.input.clear()
            self.refresh_actions()
    def choice(self):
        self.say(self.finish_box.currentText(),True)
        from . import finishes
        try:
            if self.question:self.reply_choice()
            else:finishes.answer(self)
        finally:
            self.input.clear()
            self.refresh_actions()
    def ground_batch(self,rows,zone):
        self.soil_zone=zone
        def finish(k):
            if k:
                from .design import outside_site,parts,photo_key
                base=outside_site([r for r in rows if r[0]=='verde' or r[0].startswith('ground_')],zone)
                other=[r for r in rows if r[0]!='verde' and not r[0].startswith('ground_')]
                cover=[g for name,g,w,a in other if g.type()==W.GeometryType.PolygonGeometry and not photo_key(name)]
                exposed=zone.difference(G.unaryUnion(cover)) if cover else zone
                self.showrows(base+[(k,p,0,None) for p in parts(exposed)]+other,True)
            else:self.showrows(rows,True)
        from . import strata
        from collections import Counter
        previous=self.read(self.current)
        def signature(row):
            k,g,w,a=row
            return k,g.asWkt(7),w
        old=Counter(signature(r) for r in previous)
        additions=[]
        for r in rows:
            token=signature(r)
            if old[token]:old[token]-=1
            else:additions.append(r)
        choices=list(YESNO)
        if zone is not None and additions and strata.can_clear(previous,zone):
            choices.append(('Remove objects · reveal ground','clear','clear|remove objects|quitar objetos'))
        def decide(yes):
            if yes=='clear':return strata.edit(self,zone,extra=additions)
            if yes:return self.choose_ground(finish,False)
            finish(None)
        self.ask_choice('Change the ground under these objects?',choices,decide)

    def put(self,rows,patch=None):
        self.pages.setCurrentIndex(0)
        if not rows: raise ValueError('No matching objects.')
        def finish(key):
            previous=self.read(self.current)
            if key:
                zone=patch
                if zone is None:
                    zone=G.unaryUnion([target_patch(g,w) if g.type()==W.GeometryType.PointGeometry else g for k,g,w,a in rows])
                if not self.free_mode and self.bound is not None:zone=zone.intersection(self.bound)
                previous=surface_patch(previous,zone,key)
            self.showrows(previous+rows)
        self.soil_zone=patch if patch is not None else G.unaryUnion([target_patch(g,w) if g.type()==W.GeometryType.PointGeometry else g for k,g,w,a in rows])
        label=ITEMS[rows[0][0]][0]
        from . import strata
        zone=self.soil_zone
        choices=list(YESNO)
        if strata.can_clear(self.read(self.current),zone):
            choices.append(('Remove objects · reveal ground','clear','clear|remove objects|quitar objetos'))
        def decide(yes):
            if yes=='clear':return strata.edit(self,zone,extra=rows)
            if yes:return self.choose_ground(finish,False)
            finish(None)
        self.ask_choice('Change the ground under '+label+' before placing it?',choices,decide)
    def sized_prompt(self,text):
        s=plain(text)
        if re.search(r'\b(remove|delete|replace|borra|quita|elimina)\b',s):return False
        m=re.search(r'(\d+(?:[.,]\d+)?)\s*(?:m\s*(?:²|\^?2)|sqm|square met(?:er|re)s?|met(?:er|re|ro)s?\s+(?:of area|de area|cuadrados)|m\s+de area)',s)
        linear=False
        if not m:
            m=re.search(r'(?<![\d.,-])(\d+(?:[.,]\d+)?)\s*[- ]?\s*(?:meters?|metres?|metros?|m)\b(?!\s*(?:²|\^?2))',s)
            if not m:return False
            linear=True
        refs=re.findall(r'\b(?:area|selection|seleccion)\s*#?\s*(\d+)\b',s)
        names=find_names(s,{**ALIASES,'casa':'single_building','una casa':'single_building','house':'single_building','hospital':'hospital_footprint','hospital building':'hospital_footprint','building':'single_building','edificio':'single_building','bench':'banco','banco':'banco'})
        if len(names)!=1 or len(refs)>1:return False
        angle=re.search(r'(-?\d+(?:[.,]\d+)?)\s*(?:°|degrees|grados)',s)
        key=names[0][2]
        if linear and not self.can_size(key):return False
        if linear and (re.search(r'\b(?:apart|spacing|spaced|intervals?|between|radius|buffer|from|every|separados?|separadas?|distancia|entre|cada|radio|desde|offset|north|south|east|west|norte|sur|este|oeste|high|tall|altura|benches|bancos)\b',s) or len(re.findall(r'\d+\s*(?:meters?|metres?|metros?|m)\b',s))>1):return False
        value=float(m[1].replace(',','.'))
        if linear:value=value**2/self.image_ratio(key)
        self.size_request(key,value,float(angle[1].replace(',','.')) if angle else 0,int(refs[0]) if refs else None)
        return True
    def size_request(self,key,area,angle,ref=None):
        if not math.isfinite(area) or area<=0 or not math.isfinite(angle):raise ValueError('Enter a positive area in m².')
        if ref is not None:
            self.crs,_=self.named_area_geometries()
            _,self.bound=self.area_ref(ref)
            self.free_mode=False
            self.remember_area()
            self.show_saved_outline()
            self.show_extent(self.bound.boundingBox())
        if self.free_mode or self.bound is None:
            if ITEMS[key][2]=='line': raise ValueError('Use width for routes.')
            self.place(key)
            self.exact_pending=(key,area,angle)
        else:
            self.sized(key,area,angle,spot(self.bound).asPoint(),self.bound)
    def can_size(self,key):
        from . import urban,eco
        if key not in ITEMS or key in eco.KITS or key in ('grupo','rejilla','fila','hospitals') or key.startswith('ground_'):return False
        if key in urban.URBAN:return not urban.URBAN[key].get('scene') and urban.URBAN[key]['group'] not in ('Urban districts','Infrastructure','Parking','Urban roads')
        return ITEMS[key][2]=='point' or key in BUILDING_TYPES or key.startswith('single_') or key.endswith('_footprint')
    def image_ratio(self,key):
        ratio=1.5
        from . import urban,cloud
        if key in urban.URBAN:
            sw,sh=cloud.catalog['files'][urban.name(key,False)][1:]
            ratio=max(sw,sh)/min(sw,sh)
        if ITEMS[key][2]=='point':
            path=os.path.join(os.path.dirname(__file__),'materials',MATERIALS.get(key,'')+'.png')
            size=QImageReader(path).size()
            ratio=size.width()/size.height() if size.isValid() else 1.
        return ratio
    def manual_area(self,key):
        value=self.object_area.value()
        return value if self.size_unit.currentIndex() else value**2/self.image_ratio(key)
    def sized(self,key,area,angle,center,zone=None):
        mode=ITEMS[key][2]
        if mode=='line' or key in ('grupo','rejilla'):raise ValueError('Choose an individual object for sizing in m².')
        ratio=self.image_ratio(key)
        w=math.sqrt(area*ratio)
        footprint=box(center,w,area/w)
        footprint.rotate(angle,center)
        if mode=='point':
            g=G.fromPointXY(center)
            a=G.fromPolylineXY([center,P(center.x(),center.y()+1)])
            a.rotate(angle,center)
        else:
            g=shape(key,[center],w,area/w,8,1,angle)[0][1]
            factor=math.sqrt(area/g.area())
            g=scale_footprint(g,center,factor)
            footprint=g
            w*=factor
            a=None
        if zone is not None and footprint.difference(zone).area()>1e-5:
            raise ValueError('The requested footprint does not fit here. Try a larger selection or a smaller area.')
        self.say(f'{ITEMS[key][0]} · {w:g} m wide · {area:g} m² · {angle:g}°')
        self.put([(key,g,w,a)],footprint)
