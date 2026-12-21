from pathlib import Path
import shutil
from qgis.core import QgsVectorLayer,QgsVectorFileWriter as Writer,QgsFeature
from qgis.PyQt.QtWidgets import QFileDialog,QMessageBox

def save_map(panel):
    if panel.preview or panel.stages or panel.question:
        raise ValueError('Finish or discard your pending design first.')
    name,_=QFileDialog.getSaveFileName(panel.dock,'Save map as a new project copy','','QGIS project (*.qgz)')
    if not name:return
    path=Path(name)
    if path.suffix.lower()!='.qgz':path=Path(name+'.qgz')
    save_copy(panel,path)
    QMessageBox.information(panel.dock,'Save Map',f'Saved {path}\nKeep the data folder beside the project. External files and online layers remain linked.')

def save_copy(panel,path):
    project=panel.project
    folder=path.parent/(path.stem+'_data')
    if path.exists() or folder.exists():raise ValueError('Choose a new project name to keep previous copies intact.')
    layers=list(project.mapLayers().values())
    if any(l.isModified() for l in layers if isinstance(l,QgsVectorLayer)):
        raise ValueError('Save pending layer edits before saving the map.')
    if any(not l.isValid() for l in layers):raise ValueError('Repair missing layer sources first.')
    folder.mkdir()
    sources={}
    def write(doc):
        for tag in ('maplayer','layer-tree-layer'):
            nodes=doc.elementsByTagName(tag)
            for i in range(nodes.count()):
                node=nodes.at(i).toElement()
                ident=node.attribute('id') if tag=='layer-tree-layer' else node.firstChildElement('id').text()
                if ident not in sources:continue
                if tag=='layer-tree-layer':
                    node.setAttribute('source',sources[ident])
                    node.setAttribute('providerKey','ogr')
                else:
                    for key,text in [('datasource',sources[ident]),('provider','ogr')]:
                        el=node.firstChildElement(key)
                        while el.hasChildNodes():el.removeChild(el.firstChild())
                        el.appendChild(doc.createTextNode(text))
    try:
        for i,l in enumerate(layers):
            if not isinstance(l,QgsVectorLayer) or not (l.providerType()=='memory' or l.customProperty('linkgeo/generated',False)):continue
            dest=folder/f'layer_{i}.gpkg'
            opts=Writer.SaveVectorOptions()
            opts.driverName='GPKG'
            opts.layerName='features'
            if l.fields().indexOf('fid')>=0:opts.layerOptions=['FID=lg_row_id']
            res=Writer.writeAsVectorFormatV3(l,str(dest),project.transformContext(),opts)
            if res[0]!=Writer.WriterError.NoError:raise ValueError(str(res[1]))
            copy=QgsVectorLayer(str(dest),'check','ogr')
            if not copy.isValid() or copy.featureCount()!=l.featureCount():raise ValueError('Could not verify '+l.name())
            idx=copy.fields().indexOf('photo')
            if idx>=0 and l.customProperty('linkgeo/generated',False):
                changes={}
                for feat in copy.getFeatures():
                    src=Path(str(feat[idx]))
                    for suffix in ('','_160','_320','_640'):
                        f=src.with_name(src.stem+suffix+src.suffix)
                        if f.exists():shutil.copy2(f,folder/f.name)
                        elif not suffix:raise ValueError('Missing photo for '+l.name())
                    changes[feat.id()]={idx:(folder/src.name).as_posix()}
                if changes and not copy.dataProvider().changeAttributeValues(changes):raise ValueError('Could not save artwork.')
            del copy
            sources[l.id()]='./'+folder.name+'/'+dest.name+'|layername=features'
        old=project.fileName()
        dirty=project.isDirty()

        try:
            if not project.write(str(path)):raise ValueError(project.error())
        finally:

            project.setFileName(old)
            project.setDirty(dirty)
        from qgis.PyQt.QtXml import QDomDocument
        from zipfile import ZipFile,ZIP_DEFLATED
        tmp=folder/'project.tmp'
        with ZipFile(path) as src, ZipFile(tmp,'w',ZIP_DEFLATED) as out:
            for name in src.namelist():
                data=src.read(name)
                if name.endswith('.qgs'):
                    doc=QDomDocument()
                    if not doc.setContent(data)[0]:raise ValueError('Cannot read project XML.')
                    write(doc)
                    data=bytes(doc.toByteArray())
                out.writestr(name,data)
        tmp.replace(path)
    except Exception:
        if path.exists():path.unlink()
        shutil.rmtree(folder,ignore_errors=True)
        raise
