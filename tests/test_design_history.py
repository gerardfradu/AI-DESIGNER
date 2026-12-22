import os,tempfile,types,unittest,uuid
import numpy as np
from pathlib import Path
from qgis.core import QgsApplication,QgsRectangle,QgsGeometry,QgsCoordinateReferenceSystem,QgsProject
from qgis.PyQt.QtGui import QImage,QColor
from linkgeo_designer import design_history as dh,image_mode as im
from linkgeo_designer.image_arrays import pixels,write_pixels
APP=QgsApplication.instance() or QgsApplication([],False)
APP.initQgis()

class DesignHistoryTests(unittest.TestCase):
    def image(self,w,h,color):
        out=QImage(w,h,QImage.Format.Format_RGBA8888);out.fill(QColor(*color));return out

    def test_patch_preserves_unedited_pixels(self):
        dst=self.image(13,15,(150,80,40,255));src=self.image(13,15,(30,180,90,255))
        a=np.zeros((15,13),np.uint8);a[2:10,3:8]=255
        keep=np.zeros_like(a,bool);keep[4:6,4:6]=True
        out=pixels(dh.merge(dst,src,a,keep))
        unchanged=(a==0)|keep
        self.assertTrue(np.array_equal(out[unchanged],pixels(dst)[unchanged]))
        self.assertTrue(np.array_equal(out[~unchanged],pixels(src)[~unchanged]))

    def test_blending_partial_alpha(self):
        dst=self.image(3,3,(200,40,20,0));src=self.image(3,3,(20,40,200,255))
        a=np.zeros((3,3),np.uint8);a[1,1]=128
        out=pixels(dh.merge(dst,src,a))
        self.assertEqual(tuple(out[1,1]),(20,40,200,128))

    def test_legacy_restricts_transparent_pixels(self):
        dst=self.image(3,3,(10,20,30,0));data=pixels(dst);data[0,0]=[1,2,3,255];write_pixels(dst,data)
        src=self.image(3,3,(80,120,190,255));a=np.full((3,3),255,np.uint8)
        out=pixels(dh.merge(dst,src,a,legacy=True))
        self.assertEqual(tuple(out[1,1]),(10,20,30,0))
        self.assertEqual(tuple(out[0,0]),(80,120,190,255))

    def test_4k_exact_outside(self):
        dst=self.image(3840,2160,(23,45,67,255));src=self.image(3840,2160,(200,25,100,255))
        a=np.zeros((2160,3840),np.uint8);a[100:120,50:65]=255
        out=pixels(dh.merge(dst,src,a))
        self.assertTrue(np.array_equal(out[a==0],pixels(dst)[a==0]))
        self.assertEqual(tuple(out[110,60]),(200,25,100,255))

    def test_manifest_version_grid_and_conflicts(self):
        with tempfile.TemporaryDirectory() as tmp:
            project=QgsProject();project.setPresetHomePath(tmp)
            p=types.SimpleNamespace(project=project)
            crs=QgsCoordinateReferenceSystem('EPSG:25831')
            site=QgsGeometry.fromRect(QgsRectangle(400000,4600000,400045,4600040));size=(2048,1152);b=im.frame(site,crs,size)
            path,record=dh.create_record(p,b,crs,site,size,'Test')
            src=self.image(*size,(1,2,3,255));mask=im.stencil(site,b,size)
            dh.save_base(path,src)
            v=dh.new_version(record,'first',uuid.uuid4(),[])
            im.export(dh.version_path(path,v),src,mask,b,crs)
            dh.commit(path,record,v)
            self.assertEqual(dh.load(path),record)
            self.assertEqual(dh.grid(record)[1],crs)
            self.assertFalse(dh.rgba_raster(dh.version_path(path,v),record).isNull())
            with self.assertRaises(ValueError):dh.version_path(path,{'file':'../unrelated.tif'})
            stale=dh.load(path)
            record['name']='Changed';dh.atomic_json(path,record)
            new=dh.new_version(stale,'second',uuid.uuid4(),[],1);dh.version_path(path,new).touch()
            with self.assertRaisesRegex(ValueError,'another session'):dh.commit(path,stale,new)
