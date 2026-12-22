"""Regression cases for numbered area assignment."""
import unittest
from qgis.core import QgsApplication,QgsGeometry as G,QgsRectangle,QgsCoordinateReferenceSystem,QgsPointXY
from qgis.PyQt.QtGui import QImage,QColor
import numpy as np
from linkgeo_designer.area_plan import seed_areas, partition, area_guides, scope
from linkgeo_designer.image_mode import stencil,frame
from linkgeo_designer.strict_masks import enforce, reconcile_edges
from linkgeo_designer.spatial_guides import guided_source
from linkgeo_designer.image_arrays import pixels
from linkgeo_designer.site_review import editable

APP=QgsApplication.instance() or QgsApplication([],False)
APP.initQgis()

def rect(x0,y0,x1,y1):return G.fromRect(QgsRectangle(400000+x0,4600000+y0,400000+x1,4600000+y1))
def rows(geoms,site,bounds):
    return [dict(shape=g,data=d,source='Area') for g,d in seed_areas([(i+1,'site',g,'create object '+str(i+1)) for i,g in enumerate(geoms)],bounds,site)]

class StrictTests(unittest.TestCase):
    def setUp(self):
        self.geoms=[rect(0,0,100,100),rect(10,10,35,35),rect(60,55,90,90)]
        self.site=G.unaryUnion(self.geoms)
        self.size=(1024,576)
        self.bounds=frame(self.site,QgsCoordinateReferenceSystem('EPSG:25831'),self.size)
        self.rows=rows(self.geoms,self.site,self.bounds)
    def test_nested(self):
        zones,notes,blocked=partition(self.rows,self.site,self.site)
        self.assertEqual(len(notes),1)
        self.assertFalse(blocked)
        self.assertEqual(zones[0].area(),10000-625-1050)
        self.assertEqual(zones[1].area(),625)
        self.assertEqual(zones[2].area(),1050)
        for i in zones:
            for j in zones:
                if i!=j:self.assertAlmostEqual(zones[i].intersection(zones[j]).area(),0)
        self.assertAlmostEqual(G.unaryUnion(list(zones.values())).area(),10000)
        guides=area_guides(self.rows,zones,self.bounds)
        self.assertEqual(len(guides[0]['regions'][0]),3)
        self.assertEqual(len({g['color'] for g in guides.values()}),3)
        # Compare actual pixels, including holes and surrounding protected context.
        masks=[pixels(stencil(z,self.bounds,self.size))[:,:,3]==0 for z in zones.values()]
        self.assertFalse(np.any(np.sum(masks,axis=0)>1))
        combined=stencil(self.site,self.bounds,self.size)
        actual=pixels(enforce(combined,self.bounds,list(guides.values())))[:,:,3]==0
        self.assertTrue(np.array_equal(actual,np.any(masks,axis=0)))
        self.assertFalse(np.any(actual & (pixels(stencil(self.site,self.bounds,self.size))[:,:,3]!=0)))
        img=QImage(*self.size,QImage.Format.Format_RGBA8888);img.fill(QColor('gray'))
        marked=guided_source(img,self.bounds,self.site,list(guides.values()))
        # A visible part of each distinct area should contain temporary color.
        original=pixels(img)[:,:,:3]
        modified=np.any(pixels(marked.convertToFormat(QImage.Format.Format_RGBA8888))[:,:,:3]!=original,axis=2)
        for mask in masks:self.assertTrue(np.any(modified & mask))
        self.assertFalse(np.any(modified & ~actual))
    def test_part_overlap_and_tie(self):
        zones,notes,blocked=partition(rows([rect(0,0,60,60),rect(30,0,90,60)],self.site,self.bounds),self.site)
        self.assertEqual(zones[0].area(),1800)
        self.assertEqual(zones[1].area(),3600)
        self.assertTrue(notes and not blocked)
    def test_coincident(self):
        zones,notes,blocked=partition(rows([self.site,self.site],self.site,self.bounds),self.site)
        self.assertEqual(blocked,[1])
        self.assertTrue(zones[0].isEmpty())
    def test_multipart(self):
        g=G.unaryUnion([rect(0,0,10,10),rect(80,80,100,100)])
        features=rows([self.site,g],self.site,self.bounds)
        zones,notes,blocked=partition(features,self.site)
        guides=area_guides(features,zones,self.bounds)
        self.assertEqual(len(features),2)
        self.assertEqual(len(guides[1]['regions']),2)
        self.assertAlmostEqual(zones[0].area(),9500)
    def test_hard_protection(self):
        lock=rect(15,15,20,20)
        zone=editable(self.site,[lock])
        zones,_,_=partition(self.rows,self.site,zone)
        guides=area_guides(self.rows,zones,self.bounds)
        self.assertEqual(zones[1].area(),600)
        self.assertEqual(len(guides[1]['regions'][0]),2)
        alpha=pixels(enforce(stencil(zone,self.bounds,self.size),self.bounds,list(guides.values())))[:,:,3]
        self.assertTrue(np.all(alpha[pixels(stencil(lock,self.bounds,self.size))[:,:,3]==0]==255))
    def test_deleted_inner(self):
        self.rows.pop(1)
        zones,_,_=partition(self.rows,self.site)
        self.assertEqual(zones[0].area(),8950)

    def test_forty_numbered_areas_with_holes(self):
        from linkgeo_designer.payload_validation import _validate_features, MAX_REVIEW_SELECTIONS
        geoms=[self.site]+[rect(3+x*12,3+y*12,9+x*12,9+y*12)
                         for y in range(6) for x in range(7)][:39]
        features=rows(geoms,self.site,self.bounds)
        zones,notes,blocked=partition(features,self.site)
        self.assertEqual(len(zones),MAX_REVIEW_SELECTIONS)
        self.assertFalse(blocked)
        self.assertEqual(sum(g.area() for g in zones.values()),self.site.area())
        guides=area_guides(features,zones,self.bounds)
        self.assertEqual(len(guides[0]['regions'][0]),40)
        self.assertEqual(len(set(g['color'] for g in guides.values())),40)
        payload=[{**{k:g[k] for k in ('name','operation','kind','points','regions','color','anchor','area_id','action')},
                  'instruction':g['detail']} for g in guides.values()]
        _validate_features({'features':payload})
        with self.assertRaisesRegex(ValueError,'40'):
            _validate_features({'features':payload+[payload[-1]]})
        mask=stencil(self.site,self.bounds,self.size)
        actual=pixels(enforce(mask.copy(),self.bounds,list(guides.values())))
        self.assertTrue(np.array_equal(actual,pixels(mask)))

    def test_no_seam_with_rounding_gap_or_protected_hole(self):
        allowed=np.zeros((9,13),dtype=bool)
        allowed[1:8,1:12]=True
        allowed[3:5,3:5]=False
        owner=np.zeros(allowed.shape,dtype=np.uint8)
        owner[:,1:6]=1
        owner[:,7:12]=2
        owner[~allowed]=0
        # A one-pixel internal seam is missed by both rasterized subregions.
        self.assertTrue(np.any(allowed & (owner==0)))
        reconcile_edges(owner,allowed)
        self.assertTrue(np.array_equal(owner>0,allowed))
        self.assertTrue(np.all(owner[3:5,3:5]==0))

    def test_large_unassigned_region_rejected(self):
        allowed=np.ones((10,20),dtype=bool)
        owner=np.zeros(allowed.shape,dtype=np.uint8)
        owner[:,:3]=1
        with self.assertRaisesRegex(ValueError,'do not cover'):
            reconcile_edges(owner,allowed)

if __name__=='__main__':unittest.main()
