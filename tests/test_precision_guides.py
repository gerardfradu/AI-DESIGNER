"""Precision guidance regression: exact bounds, labels, holes and centers."""
import unittest
import numpy as np
from qgis.core import QgsApplication,QgsGeometry as G,QgsRectangle,QgsCoordinateReferenceSystem
from qgis.PyQt.QtGui import QImage,QColor
from linkgeo_designer.spatial_guides import guided_source,compact_caption
from linkgeo_designer.area_plan import seed_areas,partition,area_guides
from linkgeo_designer.image_mode import frame,stencil
from linkgeo_designer.image_arrays import pixels
from linkgeo_designer.site_review import editable
APP=QgsApplication.instance() or QgsApplication([],False)
APP.initQgis()

def rect(x,y,X,Y):return G.fromRect(QgsRectangle(400000+x,4600000+y,400000+X,4600000+Y))

class PrecisionGuides(unittest.TestCase):
    def setUp(self):
        self.size=(1024,576)
        self.site=rect(0,0,100,100)
        self.b=frame(self.site,QgsCoordinateReferenceSystem('EPSG:25831'),self.size)
        self.img=QImage(*self.size,QImage.Format.Format_RGBA8888);self.img.fill(QColor('gray'))
    def sample(self,array,x,y):
        col=round((400000+x-self.b.xMinimum())*self.size[0]/self.b.width())
        row=round((self.b.yMaximum()-4600000-y)*self.size[1]/self.b.height())
        return array[row,col,:3]
    def test_exact_regions_visible_with_hole_and_protection(self):
        parking=rect(58,15,80,40);play=rect(60,55,90,78)
        zone=editable(self.site,[rect(64,22,68,28)])
        rows=[dict(shape=g,data=d,source='Area') for g,d in seed_areas(
            [(1,'Site',self.site,'Create a Mediterranean park'),(2,'Play',play,'Add a playground'),
             (3,'Parking',parking,'Create a parking lot')],self.b,self.site)]
        effective,_,_=partition(rows,self.site,zone)
        guides=list(area_guides(rows,effective,self.b).values())
        result=guided_source(self.img,self.b,zone,guides)
        raw=pixels(result.convertToFormat(QImage.Format.Format_RGBA8888))
        original=pixels(self.img)
        allowed=pixels(stencil(zone,self.b,self.size))[:,:,3]==0
        self.assertTrue(np.array_equal(raw[~allowed,:3],original[~allowed,:3]))
        self.assertTrue(np.array_equal(self.sample(raw,65,25),[128,128,128]))
        # Small parking allocation has a visibly different, stronger tint
        # rather than a marker on a nearly invisible original image.
        self.assertGreater(np.max(np.abs(self.sample(raw,61,17).astype(int)-128)),20)
        self.assertFalse(np.array_equal(self.sample(raw,61,17),self.sample(raw,52,17)))
        self.assertTrue(np.all(original[:,:,:3]==128))
    def test_custom_label_shortened_not_reinterpreted(self):
        self.assertEqual(compact_caption('Create a parking lot'),'parking lot')
        self.assertEqual(compact_caption('Añadir una pérgola de madera'),'pérgola de madera')
        self.assertLessEqual(len(compact_caption('An extremely long custom name of a specific plaza')),32)
    def test_manual_vertex_and_center(self):
        path=[[350,400],[440,400],[440,550]]
        visual=[dict(kind='line',points=path,marker=1,name='Path',action='Add'),
                dict(kind='polygon',points=[[590,450],[620,450],[620,480],[590,480]],
                     center=[605,465],marker=2,name='Bench',action='Add')]
        result=guided_source(self.img,self.b,self.site,visual)
        arr=pixels(result.convertToFormat(QImage.Format.Format_RGBA8888))
        def at(x,y):return arr[round(y*self.size[1]/1000),round(x*self.size[0]/1000),:3]
        self.assertFalse(np.array_equal(at(605,465),[128]*3))
        self.assertFalse(np.array_equal(at(395,400),[128]*3))
        self.assertFalse(np.array_equal(at(440,500),[128]*3))
        # No invented diagonal between the ends of the L.
        self.assertTrue(np.array_equal(at(395,475),[128]*3))
    def test_exact_restore_odd_stride_and_4k(self):
        from linkgeo_designer.spatial_guides import _restore_protected_guide_pixels
        for width,height in ((17,69),(3840,2160)):
            original=QImage(width,height,QImage.Format.Format_RGBA8888);original.fill(QColor(21,83,147,255))
            target=QImage(width,height,QImage.Format.Format_RGB888);target.fill(QColor(147,83,21))
            mask=QImage(width,height,QImage.Format.Format_RGBA8888);mask.fill(QColor('white'))
            # A transparent row/pixel (editable) must remain the new guide.
            edit_y=height//2;edit_x=width//2
            mask.setPixelColor(edit_x,edit_y,QColor(0,0,0,0))
            _restore_protected_guide_pixels(target,original,mask)
            self.assertEqual(target.pixelColor(0,0),QColor(21,83,147))
            self.assertEqual(target.pixelColor(width-1,height-1),QColor(21,83,147))
            self.assertEqual(target.pixelColor(edit_x,edit_y),QColor(147,83,21))
