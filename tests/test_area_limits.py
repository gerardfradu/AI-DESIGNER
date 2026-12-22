"""Plan limits are evaluated on metric polygon geometry, not image pixels."""
import unittest
from qgis.core import QgsApplication, QgsGeometry, QgsRectangle, QgsCoordinateReferenceSystem
from linkgeo_designer.area_limits import validate, PLANS
from linkgeo_designer.image_mode import site_metrics, frame

APP=QgsApplication.instance() or QgsApplication([],False)
APP.initQgis()

class Areas(unittest.TestCase):
    def polygon(self, w, h, x=400000, y=4600000):
        return QgsGeometry.fromRect(QgsRectangle(x,y,x+w,y+h))

    def test_exact_limits(self):
        for plan in PLANS:
            side=100 if plan=='Trial' else 500
            g=self.polygon(side,side)
            self.assertEqual(validate(g,plan),[side,side,side*side])
            self.assertEqual(site_metrics(g,plan),validate(g,plan))

    def test_extents_not_just_area(self):
        for plan in PLANS:
            side=100 if plan=='Trial' else 500
            with self.assertRaisesRegex(ValueError,'maximum'):
                validate(self.polygon(side+.1,1),plan)

    def test_disconnected_union(self):
        g=QgsGeometry.unaryUnion([self.polygon(1,1),self.polygon(1,1,400101)])
        self.assertEqual(g.area(),2)
        with self.assertRaisesRegex(ValueError,'full extent'):
            validate(g,'Trial')

    def test_overlap_not_double_counted(self):
        g=QgsGeometry.unaryUnion([self.polygon(70,100),self.polygon(70,100,400030)])
        self.assertEqual(validate(g,'Trial'),[100,100,10000])

    def test_free_legacy_size_and_new_rectangular_site(self):
        self.assertEqual(validate(self.polygon(50,50),'Trial'),[50,50,2500])
        self.assertEqual(validate(self.polygon(100,75),'Trial'),[100,75,7500])
        crs=QgsCoordinateReferenceSystem('EPSG:25831')
        g=self.polygon(100,100)
        self.assertAlmostEqual(frame(g,crs,(2048,1152)).width(),1.36*100*2048/1152,places=7)

    def test_missing_plan_and_wrong_crs(self):
        g=self.polygon(1,1)
        with self.assertRaisesRegex(ValueError,'Polar'):
            validate(g,None)
        with self.assertRaisesRegex(ValueError,'projected CRS'):
            validate(g,'Trial',QgsCoordinateReferenceSystem('EPSG:4326'))

    def test_frame_keeps_paid_cap(self):
        crs=QgsCoordinateReferenceSystem('EPSG:25831')
        with self.assertRaisesRegex(ValueError,'maximum'):
            frame(self.polygon(501,500),crs,(2048,1152))
        self.assertGreater(frame(self.polygon(500,500),crs,(2048,1152)).width(),500)
