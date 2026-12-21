"""Local, project-linked image history. No network or license credentials.
A single QGIS layer per design points at the selected immutable version.
"""
import json, os, re, shutil, uuid
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
from qgis.core import QgsRasterLayer,QgsGeometry,QgsRectangle,QgsCoordinateReferenceSystem
from qgis.PyQt.QtCore import Qt,QStandardPaths
from qgis.PyQt.QtGui import QImage,QPainter
from qgis.PyQt.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QListWidget,
    QListWidgetItem,QPushButton,QMessageBox,QInputDialog,QAbstractItemView,QFileDialog)
from .image_arrays import pixels,write_pixels
KEY='linkgeo/image_history'
ACTIVE='linkgeo/image_version'
SIZES=((2048,1152),(1152,2048),(3840,2160),(2160,3840))

def root(panel):
    return Path(panel.project.homePath() or QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation))/'AI_Designer_outputs'

def now():return datetime.now(timezone.utc).isoformat(timespec='seconds')
def atomic_json(path,record):
    tmp=path.with_name('.'+path.name+'.'+uuid.uuid4().hex+'.tmp')
    try:
        with tmp.open('x',encoding='utf-8') as stream:
            json.dump(record,stream,ensure_ascii=False,separators=(',',':'),allow_nan=False)
            stream.flush();os.fsync(stream.fileno())
        os.replace(tmp,path)
    finally:
        if tmp.exists():tmp.unlink()

def load(path):
    path=Path(path).resolve()
    if path.name!='History.json' or not path.is_file() or path.stat().st_size>64*1024*1024:
        raise ValueError('The local design history is not available.')
    record=json.loads(path.read_text(encoding='utf-8'))
    if record.get('schema')!=1 or tuple(record.get('size',())) not in SIZES:
        raise ValueError('Unsupported design history format.')
    if not isinstance(record.get('versions'),list) or not record['versions']:
        raise ValueError('No saved versions in this history.')
    return record

def version(record,number):
    for v in record['versions']:
        if v['number']==number:return v
    raise ValueError('That version is no longer available.')

def version_path(manifest,v):
    name=v['file']
    if not isinstance(name,str) or not re.fullmatch(r'Version_[0-9]+_[a-f0-9]{32}\.tif',name):
        raise ValueError('Invalid version filename.')
    return Path(manifest).parent/name

def active(layer,record):
    try:return version(record,int(layer.customProperty(ACTIVE,1)))
    except (TypeError,ValueError):raise ValueError('The map points at an unavailable version.')

def label(record,v):
    return f"Design {record['number']} · V{v['number']}"

def layer_name(record,v):return 'AI generated · '+label(record,v)+' · '+record['name']

def layers(panel):
    return [l for l in panel.project.mapLayers().values()
            if isinstance(l,QgsRasterLayer) and l.isValid() and
            (l.customProperty(KEY,'') or l.name().startswith('AI generated') or
             re.fullmatch(r'AI_(?:Generate|Enhance|Remove)_(?:2K|4K)_[a-f0-9-]{36}\.tif',Path(l.source()).name,re.I))]

def next_number(panel):
    numbers=[]
    # Only valid histories have a stable design number in this project.
    for layer in layers(panel):
        try:
            if layer.customProperty(KEY,''):numbers.append(int(load(layer.customProperty(KEY))['number']))
        except (ValueError,OSError,KeyError,TypeError):pass
    return max(numbers,default=0)+1

def create_record(panel,bounds,crs,site,size,name,legacy=False):
    folder=root(panel)/('Design_'+uuid.uuid4().hex)
    folder.mkdir(parents=True,exist_ok=False)
    record=dict(schema=1,number=next_number(panel),name=str(name)[:120],size=list(size),
        bounds=[bounds.xMinimum(),bounds.yMinimum(),bounds.xMaximum(),bounds.yMaximum()],
        crs=crs.toWkt(),site=site.asWkt(14),legacy=legacy,versions=[],next_version=1)
    return folder/'History.json',record

def grid(record):
    crs=QgsCoordinateReferenceSystem();crs.createFromWkt(record['crs'])
    b=QgsRectangle(*record['bounds'])
    site=QgsGeometry.fromWkt(record['site'])
    if not crs.isValid() or b.isEmpty() or site.isEmpty() or not site.isGeosValid():
        raise ValueError('Invalid local design georeferencing.')
    return b,crs,site,tuple(record['size'])

def new_version(record,msg,job,features,parent=None):
    n=int(record['next_version'])
    return dict(number=n,file=f'Version_{n:03d}_{uuid.uuid4().hex}.tif',prompt=msg,
                job=str(uuid.UUID(str(job))),features=features,parent=parent,created=now())

def commit(manifest,record,v):
    if not version_path(manifest,v).is_file():raise ValueError('Version image could not be saved.')
    if manifest.exists():
        on_disk=load(manifest)
        if on_disk!=record:
            raise ValueError(f'The history changed in another session. The new image is retained as {version_path(manifest,v)}.')
    record['versions'].append(v);record['next_version']=int(v['number'])+1
    atomic_json(manifest,record)

def save_base(manifest,image):
    if not image.save(str(Path(manifest).parent/'Original.png'),'PNG'):
        raise ValueError('Could not save the original image locally.')

def rgba_raster(path,record):
    from osgeo import gdal
    b,crs,_,(w,h)=grid(record)
    ds=gdal.Open(str(path),gdal.GA_ReadOnly)
    if ds is None or (ds.RasterXSize,ds.RasterYSize)!=(w,h) or ds.RasterCount!=4:
        raise ValueError('The design raster is missing or has incompatible dimensions.')
    try:
        expected=(b.xMinimum(),b.width()/w,0,b.yMaximum(),0,-b.height()/h)
        if not np.allclose(ds.GetGeoTransform(),expected,rtol=0,atol=1e-7):
            raise ValueError('The version georeferencing has changed.')
        source_crs=QgsCoordinateReferenceSystem();source_crs.createFromWkt(ds.GetProjection())
        if source_crs!=crs:raise ValueError('The version CRS has changed.')
        if any(ds.GetRasterBand(i).DataType!=gdal.GDT_Byte for i in range(1,5)):raise ValueError('Expected an 8-bit RGBA image.')
        data=ds.ReadAsArray().transpose(1,2,0).copy()
    finally:ds=None
    im=QImage(w,h,QImage.Format.Format_RGBA8888);write_pixels(im,data)
    return im

def original(manifest,record):
    im=QImage(str(Path(manifest).parent/'Original.png')).convertToFormat(QImage.Format.Format_RGBA8888)
    if (im.width(),im.height())!=tuple(record['size']):raise ValueError('The original image is missing or invalid.')
    return im

def composite(background,overlay):
    im=background.copy()
    painter=QPainter(im);painter.drawImage(0,0,overlay);painter.end()
    return im

def view(manifest,record,v):
    return composite(original(manifest,record),rgba_raster(version_path(manifest,v),record))

def merge(parent,result,alpha,hard=None,legacy=False):
    """Apply a patch to the immutable RGBA pixel grid. Preserve all unaffected
    RGBA bytes, even transparent RGB; local Hard Preserve does not write."""
    old=pixels(parent.convertToFormat(QImage.Format.Format_RGBA8888))
    new=pixels(result.convertToFormat(QImage.Format.Format_RGBA8888))
    if old.shape!=new.shape or alpha.shape!=old.shape[:2]:raise ValueError('Incompatible edit pixel grid.')
    a=np.asarray(alpha,dtype=np.uint8).copy()
    if hard is not None:a[hard]=0
    if legacy:a[old[:,:,3]==0]=0
    if not np.any(a):raise ValueError('No editable pixels remain in this design.')
    # Bounded scratch allocations at 4K. Use source-over on straight RGBA.
    for y in range(0,old.shape[0],128):
        sub=old[y:y+128];incoming=new[y:y+128];patch=a[y:y+128]
        changed=patch>0
        if not changed.any():continue
        dst=sub[changed].astype(np.float32)
        src=incoming[changed].astype(np.float32)
        sa=patch[changed].astype(np.float32)/255
        da=dst[:,3]/255
        out_a=sa+da*(1-sa)
        rgb=(src[:,:3]*sa[:,None]+dst[:,:3]*(da*(1-sa))[:,None])/out_a[:,None]
        dst[:,:3]=np.rint(rgb)
        dst[:,3]=np.rint(out_a*255)
        sub[changed]=np.clip(dst,0,255).astype(np.uint8)
    im=QImage(parent.width(),parent.height(),QImage.Format.Format_RGBA8888);write_pixels(im,old)
    return im

def tag(layer,manifest,record,v):
    layer.setCustomProperty(KEY,str(Path(manifest).resolve()))
    layer.setCustomProperty(ACTIVE,v['number'])
    layer.setName(layer_name(record,v))

def add_initial(panel,manifest,record,v):
    layer=QgsRasterLayer(str(version_path(manifest,v)),layer_name(record,v))
    if not layer.isValid():raise ValueError('Cannot open saved design version.')
    tag(layer,manifest,record,v)
    panel.project.addMapLayer(layer)
    return layer

def switch(panel,layer,manifest,record,v):
    target=version_path(manifest,v)
    check=QgsRasterLayer(str(target),'Check')
    if not check.isValid():raise ValueError('Version file is not available.')
    del check
    old_source,old_name=layer.source(),layer.name()
    layer.setDataSource(str(target),layer_name(record,v),'gdal')
    if not layer.isValid():
        layer.setDataSource(old_source,old_name,'gdal')
        raise ValueError('Could not change active version. The previous file is still saved.')
    tag(layer,manifest,record,v)
    node=panel.project.layerTreeRoot().findLayer(layer.id())
    if node:node.setItemVisibilityChecked(True)
    layer.triggerRepaint();panel.project.setDirty(True)
    if hasattr(panel.canvas,'refresh'):panel.canvas.refresh()

def context(panel,layer):
    path=layer.customProperty(KEY,'')
    if not path:
        path=adopt(panel,layer)
    manifest=Path(path).resolve()
    source=Path(layer.source()).resolve()
    # QGIS can relocate relative raster paths if the entire project folder
    # moves; recover the manifest beside the actual version, never guess.
    if source.parent!=manifest.parent and (source.parent/'History.json').is_file():
        candidate=source.parent/'History.json'
        rr=load(candidate);vv=active(layer,rr)
        if source==version_path(candidate,vv).resolve():
            manifest=candidate;layer.setCustomProperty(KEY,str(manifest))
    record=load(manifest)
    v=active(layer,record)
    if source!=version_path(manifest,v).resolve():
        raise ValueError('Map source no longer matches the saved version.')
    return manifest,record,v

def adopt(panel,layer):
    """Import a legacy LinkGeo generated TIFF, never a generic raster.
    Derive its site from the visible alpha footprint; keep the old file intact.
    """
    from osgeo import gdal
    from .image_mode import capture
    from qgis.PyQt.QtWidgets import QMessageBox
    source=Path(layer.source())
    match=re.search(r'([a-f0-9-]{36})\.tif$',source.name,re.I)
    ds=gdal.Open(str(source)) if source.is_file() else None
    if ds is None or not match or not (ds.GetMetadataItem('SOURCE') or '').startswith('AI generated · LinkGeo Designer'):
        raise ValueError('Select an original AI Designer generated GeoTIFF.')
    try:
        w,h=ds.RasterXSize,ds.RasterYSize
        if (w,h) not in SIZES or ds.RasterCount!=4:raise ValueError('Unsupported legacy image dimensions.')
        gt=ds.GetGeoTransform()
        if gt[2] or gt[4] or gt[1]<=0 or gt[5]>=0:raise ValueError('Legacy image is not north-up.')
        alpha=ds.GetRasterBand(4).ReadAsArray()
        rows=np.flatnonzero(np.any(alpha>0,axis=1));cols=np.flatnonzero(np.any(alpha>0,axis=0))
        if not len(rows) or not len(cols):raise ValueError('Legacy design has no visible pixels.')
        b=QgsRectangle(gt[0],gt[3]+h*gt[5],gt[0]+w*gt[1],gt[3])
        site=QgsGeometry.fromRect(QgsRectangle(gt[0]+cols[0]*gt[1],gt[3]+(rows[-1]+1)*gt[5],
                                             gt[0]+(cols[-1]+1)*gt[1],gt[3]+rows[0]*gt[5]))
        crs=layer.crs()
    finally:ds=None
    stack=panel.canvas.layers()
    if layer not in stack:raise ValueError('Show the legacy design and its original raster in QGIS first.')
    under=[l for l in stack[stack.index(layer)+1:] if isinstance(l,QgsRasterLayer) and l.isValid()]
    if not under:raise ValueError('Show the original raster below the legacy design first.')
    if QMessageBox.question(panel.dock,'Create local design history',
        'Use the visible rasters beneath this design as the original background? The existing GeoTIFF will not be deleted.',
        QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.Cancel)!=QMessageBox.StandardButton.Yes:raise ValueError('Cancelled.')
    base=capture(panel,under,b,crs,(w,h))
    manifest,record=create_record(panel,b,crs,site,(w,h),layer.name().split(' · ')[-1],True)
    job=str(uuid.UUID(match[1]))
    v=new_version(record,'Imported existing AI Designer composition',job,[])
    try:
        save_base(manifest,base)
        shutil.copy2(source,version_path(manifest,v))
        commit(manifest,record,v)
        switch(panel,layer,manifest,record,v)
    except Exception:
        if not manifest.exists():shutil.rmtree(manifest.parent,ignore_errors=True)
        raise
    return str(manifest)

def target(panel):
    ident=getattr(panel,'edit_design_id',None)
    if not ident:return None
    layer=panel.project.mapLayer(ident)
    if not isinstance(layer,QgsRasterLayer) or not layer.isValid():
        raise ValueError('The selected design is no longer in this project. Exit Edit Design and select another.')
    manifest,record,v=context(panel,layer)
    return layer,manifest,record,v

def refresh_chip(panel):
    ident=getattr(panel,'edit_design_id',None)
    if not ident:return None
    layer=panel.project.mapLayer(ident)
    if layer is None:return 'Design unavailable'
    # Avoid reading or parsing the complete history on every keystroke.
    return str(layer.customProperty('linkgeo/image_chip','') or layer.name())

def begin(panel,layer):
    manifest,record,v=context(panel,layer)
    panel.edit_design_id=layer.id()
    layer.setCustomProperty('linkgeo/image_chip',label(record,v)+' · '+record['name'])
    panel.motion_design=None
    panel.motion_layer_id=layer.id()
    if hasattr(panel,'engine'):
        panel.engine.setCurrentIndex(0)
        panel.image_action.setCurrentText('Enhance')
        panel.pages.setCurrentIndex(0)
        panel.update_area_dots()
        panel.input.setFocus()
    panel.say('Editing '+label(record,v)+'. Describe the changes, then mark the parts to edit in Review.')

def end(panel):
    panel.edit_design_id=None
    panel.motion_design=None
    panel.update_area_dots()
    panel.input.setFocus()

def open_saved(panel):
    name,_=QFileDialog.getOpenFileName(panel.dock,'Open local design history',str(root(panel)),'Designer history (History.json)')
    if not name:return None
    path=Path(name).resolve();record=load(path)
    for layer in layers(panel):
        existing=layer.customProperty(KEY,'')
        if existing and Path(existing).resolve()==path:return layer
    v=max(record['versions'],key=lambda x:x['number'])
    # Check the matching grid before adding the raster to the map.
    rgba_raster(version_path(path,v),record)
    return add_initial(panel,path,record,v)

def choose_layer(panel):
    choices=layers(panel)
    if not choices:
        if QMessageBox.question(panel.dock,'AI Designer','No current design in the map. Open a locally saved design history?',
                QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.Cancel)!=QMessageBox.StandardButton.Yes:return None
        return open_saved(panel)
    items=[f'{i+1}. {l.name()}' for i,l in enumerate(choices)]+['Open saved history…']
    idx=next((i for i,l in enumerate(choices) if l.id()==getattr(panel,'edit_design_id',None)),0)
    name,ok=QInputDialog.getItem(panel.dock,'Choose design','Composition',items,idx,False)
    if not ok:return None
    index=items.index(name)
    return choices[index] if index<len(choices) else open_saved(panel)

def choose_edit(panel):
    layer=choose_layer(panel)
    if layer is not None:begin(panel,layer)

def history(panel,layer=None):
    if layer is None:layer=choose_layer(panel)
    if layer is None:return
    manifest,record,current=context(panel,layer)
    dialog=QDialog(panel.dock);dialog.setWindowTitle('AI Designer · Version history')
    dialog.resize(640,480);layout=QVBoxLayout(dialog)
    header=QLabel();header.setTextFormat(Qt.TextFormat.PlainText);header.setWordWrap(True);layout.addWidget(header)
    listing=QListWidget();listing.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection);layout.addWidget(listing,1)
    detail=QLabel('');detail.setWordWrap(True);detail.setTextFormat(Qt.TextFormat.PlainText);layout.addWidget(detail)
    actions=QHBoxLayout();layout.addLayout(actions)
    def selected():
        return [version(record,int(item.data(Qt.ItemDataRole.UserRole))) for item in listing.selectedItems()]
    def one():
        result=selected()
        if len(result)!=1:raise ValueError('Select exactly one version.')
        return result[0]
    def safe(fn):
        try:fn()
        except (ValueError,OSError,RuntimeError,KeyError,TypeError) as exc:QMessageBox.warning(dialog,'Version history',str(exc))
    def refresh():
        header.setText(f"Design {record['number']} · "+record['name'])
        listing.clear()
        for v in reversed(record['versions']):
            item=QListWidgetItem(f"V{v['number']}"+(' · '+v['title'] if v.get('title') else '')+f"  ·  {v['created'][:16].replace('T',' ')}"+('  ·  Active' if v['number']==current['number'] else ''))
            item.setData(Qt.ItemDataRole.UserRole,v['number']);listing.addItem(item)
            if v['number']==current['number']:listing.setCurrentItem(item)
        show_detail()
    def show_detail():
        vv=selected()
        prompt=vv[0]['prompt'] if len(vv)==1 else 'Select two versions with Ctrl to compare them.'
        detail.setText(prompt[:400]+('…' if len(prompt)>400 else ''));detail.setToolTip(prompt)
    listing.itemSelectionChanged.connect(show_detail)
    def restore(edit=False):
        nonlocal current
        v=one();switch(panel,layer,manifest,record,v);current=v
        panel.motion_design=None;panel.motion_layer_id=layer.id()
        if getattr(panel,'edit_design_id',None)==layer.id():
            layer.setCustomProperty('linkgeo/image_chip',label(record,v)+' · '+record['name'])
            panel.update_area_dots();panel.motion_design=None
        refresh()
        if edit:dialog.accept();begin(panel,layer)
    def compare_versions():
        vv=sorted(selected(),key=lambda v:v['number'])
        from .compare_view import compare
        if len(vv)==1:compare(dialog,original(manifest,record),view(manifest,record,vv[0]),[])
        elif len(vv)==2:compare(dialog,view(manifest,record,vv[0]),view(manifest,record,vv[1]),[])
        else:raise ValueError('Select one version to compare with the original, or Ctrl-click two versions.')
    def rename():
        name,ok=QInputDialog.getText(dialog,'Rename design','Name',text=record['name'])
        if not ok:return
        if not name.strip():raise ValueError('Enter a name.')
        record['name']=name.strip()[:120];atomic_json(manifest,record)
        tag(layer,manifest,record,current);layer.setCustomProperty('linkgeo/image_chip',label(record,current)+' · '+record['name'])
        panel.project.setDirty(True);panel.update_area_dots();refresh()
    def rename_version():
        v=one()
        name,ok=QInputDialog.getText(dialog,'Rename version','Title',text=v.get('title',''))
        if ok:
            v['title']=name.strip()[:100]
            atomic_json(manifest,record);refresh()
    def delete():
        v=one()
        if v['number']==current['number']:raise ValueError('Restore another version before deleting the active one.')
        file=version_path(manifest,v)
        if any(isinstance(l,QgsRasterLayer) and Path(l.source()).resolve()==file.resolve() for l in panel.project.mapLayers().values()):
            raise ValueError('This version is still in use by another map layer.')
        if QMessageBox.question(dialog,'Delete version',f"Delete V{v['number']} from disk? Other project files referencing this version may no longer open it.",
            QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        # Remove from history first, then delete the image; no other versions modified.
        old=list(record['versions']);record['versions']=[x for x in old if x['number']!=v['number']]
        try:atomic_json(manifest,record)
        except Exception:record['versions']=old;raise
        try:file.unlink(missing_ok=True)
        except OSError:
            record['versions']=old;atomic_json(manifest,record);raise
        refresh()
    for title,fn in [('Restore',restore),('Edit Design',lambda:restore(True)),('Compare',compare_versions),('Rename design',rename),('Rename version',rename_version),('Delete',delete)]:
        btn=QPushButton(title);actions.addWidget(btn);btn.clicked.connect(lambda checked=False,f=fn:safe(f))
    close=QPushButton('Close');layout.addWidget(close);close.clicked.connect(dialog.accept)
    refresh();dialog.exec()

def retained_routes(features,zone,bounds):
    """Reuse only prior paths that do not touch the new edit area."""
    from qgis.core import QgsPointXY
    def geometry(points):
        return QgsGeometry.fromPolylineXY([QgsPointXY(bounds.xMinimum()+p[0]*bounds.width()/1000,
                                  bounds.yMaximum()-p[1]*bounds.height()/1000) for p in points])
    result=[]
    for f in features:
        if f.get('kind')!='line' or f.get('operation')=='Remove' or f.get('action')=='Remove':continue
        if f.get('members'):
            members=[m for m in f['members'] if len(m[0])>=2 and not zone.intersects(geometry(m[0]))]
            if members:result.append(dict(f,members=members))
        elif len(f.get('points',[]))>=2 and not zone.intersects(geometry(f['points'])):result.append(f)
    return result
