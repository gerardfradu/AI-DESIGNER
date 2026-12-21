from .cloud import BASE
import json
import math
from qgis.PyQt.QtCore import QUrl,QTimer
from qgis.PyQt.QtNetwork import QNetworkAccessManager,QNetworkRequest
from qgis.PyQt.QtWidgets import QDialog,QDialogButtonBox,QLabel,QPlainTextEdit,QVBoxLayout
from .design import ITEMS,TREE_TYPES,resolve_item,resolve_preset,plain
from .planner import DIRECTIONS,INSTRUCTIONS,MAX_OBJECT_GROUPS,catalog_context,matching_aliases

class Online:
    def cancel_request(self):
        if self.reply is not None:
            reply=self.reply
            self.reply=None
            reply.abort()
            self.info.setText('Request cancelled.')

    def send(self,path,data,content_type,callback):
        if self.reply is not None: raise ValueError('Another request is running.')
        token=self.keyfield.text().strip()
        if token.startswith('sk-') or not token or not token.isascii() or any(c.isspace() for c in token):
            raise ValueError('Enter your Polar license.')
        if not hasattr(self,'network'): self.network=QNetworkAccessManager(self)
        req=QNetworkRequest(QUrl(BASE+path))
        req.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,QNetworkRequest.RedirectPolicy.ManualRedirectPolicy)
        req.setRawHeader(b'Authorization',b'Bearer '+token.encode())
        req.setRawHeader(b'Content-Type',content_type)
        reply=self.network.post(req,data)
        self.reply=reply
        timer=QTimer(reply)
        timer.setSingleShot(True)
        timer.timeout.connect(reply.abort)
        timer.start(60000)
        self.info.setText('Waiting for Designer…')
        def finished():
            timer.stop()
            reply.deleteLater()
            if self.reply is not reply: return
            self.reply=None
            code=reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
            if code!=200:
                message={401:'Check your Polar license.',429:'Designer monthly limit reached.',
                         403:'Check your Designer license.'}.get(code)
                try:
                    detail=json.loads(bytes(reply.readAll())).get('detail')
                    if isinstance(detail,str) and code in (400,403,404,409,422,429,503):
                        message=detail[:800]
                except (ValueError,TypeError,AttributeError):
                    pass
                self.info.setText(message or f'Designer request failed ({code or "connection or timeout"}).')

                return
            try:
                payload=json.loads(bytes(reply.readAll()))
                callback(payload)
            except Exception as exc:
                self.info.setText('Could not use response · '+str(exc)[:160])
        reply.finished.connect(finished)

    def state(self):
        self.sync_design_groups()
        return (self.current,self.preview,self.bound,list(self.anchors),self.style.currentIndex(),self.free_mode,self.layout_mode.currentIndex(),
                tuple((name,geometry.asWkt(),crs.authid()) for name,geometry,crs in self.saved_areas),
                [(l.id(),sorted(l.selectedFeatureIds())) for l in self.layers(self.current)])

    clarification_history=()

    def clear_clarification(self):
        self.clarification_history=()
        if hasattr(self,'input') and not self.question and not self.pending_finish:
            self.input.setPlaceholderText(self.prompt_hint)
        if hasattr(self,'cancel_btn'):
            self.refresh_actions()

    def ask(self,text):
        state=self.state()
        context={'request':text,'mode':self.style.currentText(),'placement':'free' if self.free_mode else 'selection','active_area_m2':round(self.bound.area(),1) if self.bound else None,
                 'axis_points':len(self.anchors),'design_layers':[l.name() for l in self.layers(self.current)],
                 'selected_features':sum(len(ids) for _,ids in state[-1])}
        context['layout_rendering']='aerial scene' if self.aerial_mode() else 'individual objects'
        from .finishes import LABELS,NAMES
        context['finish_options']={name:NAMES[k] for k,name in LABELS.items()}
        context['catalog']=catalog_context(self.catalog_category)
        context['saved_areas']=self.named_area_context()
        context['selected_by_item']={layer.name():layer.selectedFeatureCount() for layer in self.layers(self.current) if layer.selectedFeatureCount()}
        conversation=list(self.clarification_history)
        context['clarification_history']=conversation
        context['alias_hints']=matching_aliases(' '.join(t['text'] for t in conversation if t['role']=='user')+' '+text)
        if self.bound is not None:
            bbox=self.bound.boundingBox()
            context['area_size_m']=[round(bbox.width(),1),round(bbox.height(),1)]
        data={'model':'gpt-4.1-mini','response_format':{'type':'json_object'},'max_completion_tokens':4200,
              'messages':[{'role':'system','content':INSTRUCTIONS},{'role':'user','content':json.dumps(context,ensure_ascii=False,separators=(',',':'))}]}
        def receive(payload):
            if state!=self.state(): raise ValueError('Design changed. Send the prompt again.')
            obj=json.loads(payload['choices'][0]['message']['content'])
            if isinstance(obj,dict) and obj.get('action') in ('clarify','unsupported'):
                message=obj.get('message') or obj.get('reason')
                if not isinstance(message,str) or not message.strip():
                    message='Could you describe your design in a little more detail? I can help with objects and layouts from the catalog.'
                message=message.strip()[:1600]
                turns=conversation+[{'role':'user','text':text[:4000]},{'role':'assistant','text':message}]
                self.clarification_history=turns if len(turns)<=6 else turns[:2]+turns[-4:]
                self.input.setPlaceholderText('Reply to Designer or type Cancel…')
                self.info.setText(message+'\nNo design tasks consumed.')
                return
            self.clear_clarification()
            self.review_plan(obj)
        self.send('chat/completions',json.dumps(data).encode(),b'application/json',receive)

    def review_plan(self,obj):
        if not isinstance(obj,dict):
            raise ValueError('The AI plan must be a JSON object.')
        if obj.get('rules') or obj.get('action')=='check_rules':
            raise ValueError('This version cannot verify green coverage or clearance. Please describe the design without those constraints.')
        from .finishes import plan_finishes
        if obj.get('action')=='add' and obj.get('area_m2') is not None:
            key=resolve_item(obj.get('item',''))
            if not key:raise ValueError('Unknown individual object.')
            return self.size_request(key,float(obj['area_m2']),float(obj.get('angle') or 0),obj.get('area'))
        plan_finishes(self,obj)

    @staticmethod
    def plan_spacing(plan,default):
        try:
            spacing=float(plan.get('spacing'))
        except (ValueError,TypeError):
            return default
        return spacing if math.isfinite(spacing) and .5<=spacing<=500 else default

    def execute(self,obj):
        if not isinstance(obj,dict):
            raise ValueError('The AI plan must be a JSON object.')
        return self.execute_action(obj)

    def needs_vectors(self,plan):
        exact=('trees','count','spacing','river_width','path_width','road_width')
        return (plan.get('individual') is True or
                any(plan.get(field) is not None for field in exact))

    def execute_action(self,obj):
        def number(name,default,low=.1,high=10000):
            v=float(obj.get(name) if obj.get(name) is not None else default)
            if not math.isfinite(v) or not low<=v<=high: raise ValueError('Check '+name)
            return v
        if not isinstance(obj,dict):
            raise ValueError('The AI plan must be a JSON object.')
        act=obj.get('action')
        if act=='area_plan' and len(obj.get('areas',[]))>1:
            return self.begin_steps(obj['areas'],obj.get('connections'))
        if act=='guided_layout' and isinstance(obj.get('area'),int) and obj.get('objects') and all(isinstance(o.get('area'),int) for o in obj['objects']):
            tasks=[dict(area=obj['area'],layout=obj['layout'])]
            for o in obj['objects']:
                if len(tasks)==1 or tasks[-1]['area']!=o['area']:
                    tasks.append(dict(area=o['area'],objects=[],surface=obj.get('surface')))
                tasks[-1]['objects'].append(o)
            return self.begin_steps(tasks)
        if act=='guided_layout':
            return self.guided_layout(obj)
        if act=='arrange' and obj.get('base_layout') and obj.get('objects') and all(
                isinstance(o,dict) and ITEMS.get(resolve_item(o.get('item','')),('','',''))[2]=='point'
                for o in obj['objects']):
            return self.guided_layout(dict(obj,layout=obj['base_layout']))
        if act=='area_plan':
            tasks=obj.get('areas',[])
            layouts=[t for t in tasks if isinstance(t,dict) and t.get('action')=='layout']
            extras=[t for t in tasks if isinstance(t,dict) and t.get('action')=='add']
            if (not obj.get('connections') and len(layouts)==1 and extras and len(tasks)==1+len(extras)
                and all(ITEMS.get(resolve_item(t.get('item','')),('','',''))[2]=='point' for t in extras)
                and self.saved_areas):
                _,areas=self.named_area_geometries()
                refs={i+1:g for i,(_,g) in enumerate(areas)}
                main=refs.get(layouts[0].get('area'))
                if main is not None and all(t.get('area') in refs and refs[t['area']].within(main) for t in extras):
                    return self.guided_layout(dict(layouts[0],objects=extras))
            return self.execute_area_plan(obj)
        if act=='fill_buildings':
            return self.execute_building_fill(obj)
        if act in ('lift_detail','cover_detail'):
            return self.photo_edit(act=='lift_detail')
        if act=='edit_selection':
            edits=obj.get('edits',[])
            if any(e.get('operation')=='remove' for e in edits):
                if len(edits)!=1: raise ValueError('Confirm removals separately from other edits.')
                return self.confirm_removal(None)
            return self.edit_selection(edits)
        if act=='check_rules':
            raise ValueError('This version cannot verify green coverage or clearance. Choose a design or edit an object.')
        if act=='arrange':
            return self.arrange(obj['objects'],obj.get('base_layout'),obj.get('replace') is True)
        if act=='measure': return self.measure()
        if act=='unsupported':
            reason=obj.get('reason') or 'Choose a supported object or layout from the catalog.'
            raise ValueError(str(reason)[:160])
        if act in ('layout','add'):
            count_field='trees' if act=='layout' and obj.get('trees') is not None else 'count'
            self.count.setValue(int(number(count_field,24,1,500)))
            self.spacing.setValue(self.plan_spacing(obj,8))
        if act=='layout':
            index=resolve_preset(obj.get('layout',''))
            if index is None: raise ValueError('Choose a supported layout from the catalog.')
            request=(index,number('river_width',12) if obj.get('river_width') is not None else None,
                     number('path_width',3) if obj.get('path_width') is not None else None,
                     number('road_width',7) if obj.get('road_width') is not None else None,
                     self.needs_vectors(obj))
            if self.free_mode or self.bound is None:
                self.capture('mask')
                self.pending_layout=request
                self.info.setText('Draw the target area. The AI design will continue automatically when you finish.')
                return
            return self.compose(*request)
        key=resolve_item(obj.get('item',''))
        if not key and str(obj.get('item','')).casefold()!='selected': raise ValueError('Select a catalog object.')
        if act=='remove': return self.confirm_removal(key)
        from . import urban
        from . import eco
        if key in eco.KITS and act=='add':return eco.kit(self,key)
        if key==eco.MODULE and act in ('add','amount'):
            return eco.panels(self,'fill' if obj.get('fit')=='fill' or obj.get('count') else obj.get('mode',''),int(obj['count']) if obj.get('count') else None,obj.get('angle'))
        if key in eco.SOILS and act=='add':return eco.handle(self,key)
        if key in urban.URBAN and urban.URBAN[key]['group']=='Buildings' and act in ('amount','add') and not obj.get('width'):
            return urban.place_building(self,key,obj.get('mode') or obj.get('fit',''))
        if act=='amount':
            from .guided import BASE_KEYS
            if key not in BASE_KEYS: raise ValueError('Choose a tree or a building type.')
            return self.decide_amount(key,obj.get('mode',''),obj.get('color',''))
        if act in ('remove','resize'):
            if str(obj.get('item','')).casefold()=='selected':
                return self.edit_selection([{'operation':act,'width':obj.get('width')}])
            return self.edit(key,number('width',0) if act=='resize' else 0,act=='remove')
        if act!='add' or not key: raise ValueError('Unsupported request.')
        self.width_m.setValue(number('width',0,0))
        self.length_m.setValue(number('length',0,0))
        self.angle.setValue(number('angle',0,-360,360))
        if ITEMS[key][2]=='point' and obj.get('count') is not None and self.count.value()>1:
            return self.arrange([{'item':ITEMS[key][0],'count':self.count.value(),'fraction':1,
                                  'width':self.width_m.value() or ITEMS[key][3],
                                  'spacing':self.spacing.value()}])
        if not self.free_mode and self.bound is not None:
            return self.place_in_area(key,multiple=False,measured=bool(obj.get('width')) and obj.get('fit')!='fill')
        self.place(key)

    def arrange(self,objects,base_layout=None,replace=False):
        from .design import G,P,box,shape,trees,parts,site_axis,park,outside_site
        from .eco import KITS
        if isinstance(objects,list) and any(isinstance(o,dict) and resolve_item(o.get('item','')) in KITS for o in objects):raise ValueError('Place a furniture set as a separate step.')
        if not isinstance(objects,list) or not 1<=len(objects)<=MAX_OBJECT_GROUPS:
            raise ValueError(f'Specify between 1 and {MAX_OBJECT_GROUPS} groups of objects.')
        preset=resolve_preset(base_layout) if base_layout is not None else None
        if base_layout is not None and preset is None:
            raise ValueError('Choose a supported base layout from the catalog.')
        if self.free_mode or self.bound is None:
            self.capture('mask')
            self.pending_arrange=(objects,base_layout,replace)
            self.info.setText('Draw or select an area. The AI arrangement will continue automatically when you finish.')
            return
        rows=self.arrangement_rows(self.read(self.current),self.bound,objects,preset,replace,self.anchors)
        if not replace and preset is None:
            return self.put(rows[len(self.read(self.current)):])
        self.ground_batch(rows,self.bound)

    def arrangement_rows(self,rows,boundary,objects,preset=None,replace=False,anchors=None,individual=False):
        from .design import G,P,box,shape,trees,parts,site_axis,park,outside_site
        from .eco import KITS
        if isinstance(objects,list) and any(isinstance(o,dict) and resolve_item(o.get('item','')) in KITS for o in objects):raise ValueError('Place a furniture set as a separate step.')
        if not isinstance(objects,list) or not 1<=len(objects)<=MAX_OBJECT_GROUPS:
            raise ValueError(f'Specify between 1 and {MAX_OBJECT_GROUPS} groups of objects.')
        rows=list(rows)
        if replace or preset is not None:
            rows=outside_site(rows,boundary)
        boundaries=parts(boundary)
        reference_points=[{} for _ in boundaries]
        if preset is not None:
            for boundary in boundaries:
                rows.extend(self.layout_rows(boundary,preset,anchors=anchors,individual=individual))
        def value(obj,field,default,low,high):
            v=float(default if obj.get(field) is None else obj[field])
            if not math.isfinite(v) or not low<=v<=high:
                raise ValueError('Invalid '+field)
            return v
        used_ids=set()
        for obj in objects:
            if not isinstance(obj,dict):
                raise ValueError('Every group must be a JSON object.')
            group_id=obj.get('id')
            if group_id is not None and (not isinstance(group_id,str) or not group_id or group_id in used_ids):
                raise ValueError('Object IDs must be unique non-empty strings.')
            if group_id is not None:
                used_ids.add(group_id)
            key=resolve_item(obj.get('item',''))
            if not key: raise ValueError('Unknown object. Try a catalog name.')
            position=plain(str(obj.get('position') or 'center')).replace(' ','').replace('-','')
            if position not in DIRECTIONS:
                raise ValueError('Choose a compass direction or provide x and y.')
            default_x,default_y=DIRECTIONS[position]
            x=value(obj,'x',default_x,0,1)
            y=value(obj,'y',default_y,0,1)
            directed=ITEMS[key][2]=='line' and any(field in obj for field in ('start','end','start_ref','end_ref'))
            fraction=value(obj,'fraction',1 if directed else .35,.03,1)
            count=int(value(obj,'count',12 if key=='grupo' else 1,1,500))
            spacing=self.plan_spacing(obj,6)
            angle=value(obj,'angle',0,-360,360)
            for boundary,references in zip(boundaries,reference_points):
                bounds=boundary.boundingBox()
                center=P(bounds.xMinimum()+bounds.width()*x,bounds.yMinimum()+bounds.height()*y)
                zone=boundary.intersection(box(center,bounds.width()*fraction,bounds.height()*fraction))
                if zone.area()<=0:
                    raise ValueError(f'{ITEMS[key][0]} does not fit every active area. Adjust its position or remove the smaller area.')
                site=max(parts(zone),key=lambda p:p.area())
                spot=site.pointOnSurface().asPoint()
                if group_id is not None:
                    references[group_id]=spot
                width=value(obj,'width',ITEMS[key][3] or site.boundingBox().width()*.8,.01,10000)
                length=value(obj,'length',site.boundingBox().height()*.8,.01,10000)
                if (key in TREE_TYPES and key!='fila') or (ITEMS[key][2]=='point' and count>1):
                    existing=[g for k,g,_,_ in rows if g.type()==0 and zone.intersects(g)]
                    candidates=trees(zone,spacing,min(500,count+len(existing)*2+4),self.seed+len(existing),key=='rejilla')
                    points=[]
                    for row in candidates:
                        if all(row[1].distance(point)>=min(spacing,width*.55) for point in existing):
                            points.append(row)
                            existing.append(row[1])
                            if len(points)==count: break
                    if not points:
                        raise ValueError('No room for more objects in that zone. Reduce their spacing or use a wider zone.')
                    kind='arbol' if key in ('arbol','grupo','rejilla') else key
                    rows.extend((kind,p,width,None) for _,p,_,_ in points)
                elif ITEMS[key][2]=='line':
                    if key!='fila' and not directed and not anchors and (obj.get('fit')=='fill' or (obj.get('fill') and not obj.get('width'))):
                        rows.extend((key,G(poly),width,None) for poly in parts(zone))
                        continue
                    if directed:
                        locations=[]
                        for endpoint in ('start','end'):
                            ref=obj.get(endpoint+'_ref')
                            if ref is not None:
                                if not isinstance(ref,str) or ref not in references or ref==group_id:
                                    raise ValueError('The path must reference a preceding object group.')
                                locations.append(references[ref])
                                continue
                            coord=obj.get(endpoint)
                            if not isinstance(coord,(list,tuple)) or len(coord)!=2:
                                raise ValueError('A directed path needs start and end points.')
                            dx=value({'position':coord[0]},'position',.5,0,1)
                            dy=value({'position':coord[1]},'position',.5,0,1)
                            locations.append(P(bounds.xMinimum()+bounds.width()*dx,bounds.yMinimum()+bounds.height()*dy))
                        axis=G.fromPolylineXY(locations)
                        if axis.length()<.1:
                            raise ValueError('The start and end of the path must be different.')
                        if axis.buffer(width/2,12).intersection(zone).area()<=0:
                            raise ValueError('The path does not cross the saved area.')
                    else:
                        axis=site_axis(site)
                    if key=='fila':
                        markers=shape(key,axis.asPolyline(),width,length,spacing,count,0)
                        rows.extend(row for row in markers[:count] if zone.intersects(row[1]))
                    else:
                        rows.append((key,axis.buffer(width/2,12).intersection(zone),width,axis))
                else:
                    mask=zone if obj.get('fill') is True and ITEMS[key][2]=='area' else None
                    for k,g,w,axis in shape(key,[spot],width,length,spacing,count,angle,mask):
                        if ITEMS[key][2]=='area': g=g.intersection(boundary)
                        rows.append((k,g,w,axis))
        return rows



    def named_area_geometries(self):
        from .design import G,parts
        areas=[]
        target_crs=self.crs if self.current or self.bound is not None else self.saved_areas[0][2]
        for name,geometry,source in self.saved_areas:
            transformed=G(geometry)
            if source!=target_crs:
                transformed.transform(self.transform(source,target_crs))
            areas.append((name,G.unaryUnion(parts(transformed))))
        return target_crs,areas

    def named_area_context(self):
        if not self.saved_areas:
            return []
        _,areas=self.named_area_geometries()
        origin=areas[0][1].boundingBox().center()
        return [{'id':i+1,'name':name,'area_m2':round(g.area(),1),
                 'center_relative_m':[round(g.centroid().asPoint().x()-origin.x(),1),
                                      round(g.centroid().asPoint().y()-origin.y(),1)],
                 'size_m':[round(g.boundingBox().width(),1),round(g.boundingBox().height(),1)],
                 'touches':[j+1 for j,(_,other) in enumerate(areas) if i!=j and g.distance(other)<.1]}
                for i,(name,g) in enumerate(areas)]

    def building_rows(self,rows,boundary,plan):
        from .design import outside_site,parts
        from .sites import building_district
        key=resolve_item(plan.get('item',''))
        result=outside_site(rows,boundary)
        for polygon in parts(boundary):
            result.extend(building_district(polygon,key,plan.get('width'),plan.get('length'),
                          plan.get('spacing',8),plan.get('density',55),plan.get('angle',0),
                          plan.get('count',500),self.seed,plan.get('access',True) is not False))
        return result

    def execute_building_fill(self,plan):
        if self.bound is None or self.free_mode:
            raise ValueError('Save a selection or draw an area to fill with buildings.')
        self.ground_batch(self.building_rows(self.read(self.current),self.bound,plan),self.bound)

    def execute_area_plan(self,plan):
        from .design import G,parts,park,outside_site,W
        from .sites import connect_sites,number
        if not self.saved_areas:
            raise ValueError('Save the numbered areas in Saved areas first.')
        target_crs,areas=self.named_area_geometries()
        def find(identifier):
            if isinstance(identifier,int) and not isinstance(identifier,bool) and 1<=identifier<=len(areas):
                return areas[identifier-1][1]
            for i,(name,geometry) in enumerate(areas):
                if str(identifier).casefold() in (name.casefold(),str(i+1),f'area {i+1}',f'selection {i+1}'):
                    return geometry
            raise ValueError(f'Unknown saved area: {identifier}')
        tasks=plan.get('areas',[])
        links=plan.get('connections',[])
        if not isinstance(tasks,list) or not isinstance(links,list) or not 1<=len(tasks)+len(links)<=24:
            raise ValueError('Use up to 24 area instructions and connections.')
        rows=self.read(self.current)
        affected=[]
        connected=[]
        for link in links:
            if not isinstance(link,dict):
                raise ValueError('Provide two saved areas for each connection.')
            connected.extend((find(link.get('from')),find(link.get('to'))))
        for task in tasks:
            if not isinstance(task,dict):
                raise ValueError('Each area instruction must be an object.')
            boundary=find(task.get('area'))
            affected.append(boundary)
            individual=self.needs_vectors(task) or any(boundary.equals(g) for g in connected)
            action=task.get('action')
            if action=='layout':
                preset=resolve_preset(task.get('layout',''))
                if preset is None:
                    raise ValueError('Choose a supported layout for the area.')
                rows=outside_site(rows,boundary)
                for polygon in parts(boundary):
                    rows.extend(self.layout_rows(polygon,preset,
                                     count=int(number(task.get('trees'),24,1,500)),
                                     spacing=number(task.get('spacing'),8,.5,500),
                                     individual=individual,river=number(task['river_width'],12,.1,10000) if task.get('river_width') is not None else None,
                                     path=number(task['path_width'],3,.1,10000) if task.get('path_width') is not None else None,
                                     road=number(task['road_width'],7,.1,10000) if task.get('road_width') is not None else None))
            elif action=='fill_buildings':
                rows=self.building_rows(rows,boundary,task)
            elif action in ('arrange','add'):
                preset=resolve_preset(task.get('base_layout')) if task.get('base_layout') is not None else None
                if task.get('base_layout') is not None and preset is None:
                    raise ValueError('Unknown base layout.')
                objects=task.get('objects') if action=='arrange' else [
                    dict(task, fraction=1, fill=task.get('width') is None and task.get('length') is None)]
                rows=self.arrangement_rows(rows,boundary,objects,preset,task.get('replace') is True,individual=individual)
            else:
                raise ValueError('Each named area needs layout, arrange, add or fill_buildings.')
        for link in links:
            source,target=find(link.get('from')),find(link.get('to'))
            if source.equals(target):
                raise ValueError('Connect two different saved areas.')
            key=resolve_item(link.get('item','Path'))
            rows.extend(connect_sites(rows,source,target,key,link.get('width'),link.get('allow_gap') is True))
            affected.extend((source,target))
        # The complete multi-site plan is generated before any map layer is changed.
        old_crs=getattr(self,'crs',None)
        old_bound=self.bound
        self.crs=target_crs
        self.bound=G.unaryUnion(affected)
        try:
            self.ground_batch(rows,self.bound)
        except Exception:
            self.crs=old_crs
            self.bound=old_bound
            raise
        self.free_mode=False
        self.anchors=[]
        self.area_source_id=None
        self.placement_override=True
        self.remember_area()
        self.show_saved_outline()
        self.show_extent(self.bound.boundingBox())
        self.info.setText('Multi-area design preview. Apply to keep all areas and connections, or discard.')
