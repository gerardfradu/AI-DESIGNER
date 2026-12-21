"""Catalog finishes and continuation of a partially specified design."""
import re
import unicodedata

# key, catalog label, swatch, recognized words in prompts and replies
PALETTES={
 'roof':[
 ('single_building','Single Building','#bb5936','terracotta|terracota|teja|red|rojo|roja|orange|naranja|teula|vermell|vermella'),
 ('single_slate','Single Building · Slate','#545860','slate|pizarra|gris oscuro|gris oscura|dark grey|dark gray|black|negro|negra|gris|gray|grey'),
 ('single_brown','Single Building · Brown','#815038','brown|marron|cafe|chocolate|marro'),
 ('single_white','Single Building · White','#ddd8cf','white|blanco|blanca|blanc|cream|crema|ivory')],
 'road':[
 ('layout_road','Layout Road','#606064','asphalt|asfalto|black|negro|negra|gris|gray|grey|dark|oscura|oscuro|gris oscuro|dark grey|dark gray|roadway'),
 ('road_light','Layout Road · Light grey','#aaa9a1','light grey|light gray|gris claro|gris clara|clara|claro|hormigon|concrete|white|blanca|blanco'),
 ('road_red','Layout Road · Red','#a55f50','red|rojo|roja|terracotta|terracota|vermell|vermella')],
 'path':[
 ('layout_path','Layout Path','#decaad','beige|sand|arena|tierra|tan|warm|marron|brown|sorra|park|parque'),
 ('path_pale','Layout Path · Light grey','#bbb9b2','gris|grey|gray|light grey|light gray|gris claro|gris clara|cemento|hormigon|concrete|white|blanco|blanca'),
 ('path_red','Layout Path · Red','#b86c5b','red|rojo|roja|terracotta|terracota|vermell|vermella'),
 ('path_dark','Layout Path · Charcoal','#58585a','charcoal|black|negro|negra|dark|oscuro|oscura|gris oscuro|gris oscura|dark grey|dark gray|asphalt|asfalto')]
}
FAMILY={item[0]:family for family,options in PALETTES.items() for item in options}
ROOFS={k for k in FAMILY if FAMILY[k]=='roof'}
STRIPS=set(FAMILY)-ROOFS
LABELS={'roof':'Single Building','path':'Layout Path','road':'Layout Road'}
NAMES={'roof':['Terracotta','Slate grey','Brown','White'],'road':['Asphalt grey','Light grey','Red'],'path':['Beige','Light grey','Red','Charcoal']}
def norm(s):
    return ''.join(c for c in unicodedata.normalize('NFD',str(s).lower()) if not unicodedata.combining(c)).strip()

def match(family,text,reply=False):
    s=norm(text)
    if reply:
        for i,ordinal in enumerate(('first|primera|primero','second|segunda|segundo','third|tercera|tercero','fourth|cuarta|cuarto')):
            if i<len(PALETTES[family]) and re.search(r'\b(?:'+str(i+1)+'|'+ordinal+r')\b',s):
                return PALETTES[family][i][0]
    hits=[]
    for key,_,_,terms in PALETTES[family]:
        for word in sorted(terms.split('|'),key=len,reverse=True):
            if word in ('park','parque','roadway'): continue
            for m in re.finditer(r'\b'+word+r'\b',s):
                hits.append((m.start(),m.end(),key))
    keys={k for a,b,k in hits if not any(x<=a and y>=b and (a,b)!=(x,y) for x,y,_ in hits)}
    return next(iter(keys)) if len(keys)==1 else None

def local_plan(text,width):
    if re.search(r'\b(remove|delete|elimina|quita|resize|mueve|move|replace|eliminar|borra|campus|layout roadway|urban park|parque urbano)\b',text):
        return
    found=[f for f,pattern in (
        ('roof',r'single building|single house|one house|una casa|casa|vivienda|una vivienda|un solo edificio|edificio unico|tejado|cubierta de una casa|house roof|una teulada'),
        ('road',r'carretera|calzada|calle|road|street|carrer'),
        ('path',r'camino|sendero|path|footpath|walkway|cami'))
        if re.search(r'\b(?:'+pattern+r')\b',text)]
    if len(found)!=1: return
    family=found[0]
    if family!='roof' and re.search(r'\b(park|parque|parc|river|rio|gravel|grava|brick|ladrillo|wood|madera|cobble|adoquin)\b',text) and not re.search(r'\b(como|like|igual|layout)\b',text): return
    plan={'action':'add','item':LABELS[family],'color':text}
    if width and family!='roof': plan['width']=width
    return plan

def candidates(plan):
    if not isinstance(plan,dict): return
    if plan.get('action') in ('remove','resize','edit_selection','fill_buildings'): return
    if 'item' in plan and not plan.get('_finish_set'):
        from .design import resolve_item
        k=resolve_item(plan['item'])
        family=FAMILY.get(k) or {'camino':'path','asphalt':'road'}.get(k)
        if family and (k in ('camino','asphalt',PALETTES[family][0][0]) or 'color' in plan):
            yield plan,family
    for field in ('areas','objects','connections'):
        for child in plan.get(field) or []:
            yield from candidates(child)

def plan_finishes(panel,plan):
    for obj,family in candidates(plan):
        chosen=match(family,obj.get('color',''))
        if not chosen:
            panel.pending_finish=(plan,obj,family,panel.state(),panel.input.toPlainText())
            panel.finish_box.clear()
            from qgis.PyQt.QtGui import QIcon,QColor,QPixmap
            for i,(key,_,color,_) in enumerate(PALETTES[family]):
                pix=QPixmap(26,18)
                pix.fill(QColor(color))
                panel.finish_box.addItem(QIcon(pix),f'{i+1} · {NAMES[family][i]}',key)
            panel.finish_title.setText(LABELS[family]+' · Choose a finish')
            panel.finish_widget.show()
            panel.input.clear()
            panel.input.setPlaceholderText('Reply with a number or colour, then press Enter')
            panel.info.setText('Choose a finish above or type its number. Your design is on hold.')
            return
        apply_choice(obj,family,chosen)
    panel.execute(plan)

def apply_choice(obj,family,key):
    obj['item']=next(item[1] for item in PALETTES[family] if item[0]==key)
    obj.pop('color',None)
    obj['_finish_set']=True

def close_choice(panel):
    if not getattr(panel,'pending_finish',None): return
    original=panel.pending_finish[-1]
    panel.pending_finish=None
    panel.finish_widget.hide()
    panel.input.setPlaceholderText(panel.prompt_hint)
    panel.input.setPlainText(original)
    panel.info.setText('Finish selection cancelled.')

def answer(panel,text=None):
    if not getattr(panel,'pending_finish',None): return
    plan,obj,family,state,_=panel.pending_finish
    if panel.state()!=state:
        close_choice(panel)
        raise ValueError('The design or area changed. Generate again for the new selection.')
    if norm(text) in ('cancel','cancelar','salir'):
        return close_choice(panel)
    key=match(family,text,True) if text is not None else panel.finish_box.currentData()
    if not key:
        raise ValueError('Choose one of the listed colours or enter its number.')
    apply_choice(obj,family,key)
    close_choice(panel)
    plan_finishes(panel,plan)
