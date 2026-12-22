"""Regression cases for grouped import, masks and coordinate budgets."""
import unittest
from qgis.core import QgsApplication,QgsGeometry as G,QgsRectangle,QgsCoordinateReferenceSystem,QgsVectorLayer,QgsFeature,QgsPointXY
from qgis.PyQt.QtGui import QImage,QColor
from linkgeo_designer.payload_validation import validate_group_members, group_budget, _validate_features
from linkgeo_designer.group_guides import group_data,check_editable
from linkgeo_designer.review_metrics import measure
from linkgeo_designer.image_mode import frame,stencil
from linkgeo_designer.spatial_guides import guided_source
from linkgeo_designer.image_arrays import pixels
from linkgeo_designer.site_review import editable
from linkgeo_designer.vector_import import grouped_traces
import numpy as np
APP=QgsApplication.instance() or QgsApplication([],False)
APP.initQgis()

class Groups(unittest.TestCase):
    def setUp(self):
        self.crs=QgsCoordinateReferenceSystem('EPSG:25831')
        self.size=(1024,576)
        self.area=G.fromRect(QgsRectangle(400000,4600000,400100,4600100))
        self.b=frame(self.area,self.crs,self.size)
        self.values=dict(name='Buildings',detail='',action='Add',width=1)
    def test_group_capacity(self):
        member=[[[200,200],[220,200],[220,220],[200,220]]]
        group=dict(geometry_type='polygon',members=[member]*500)
        self.assertEqual(validate_group_members('polygon',group['members']),2000)
        self.assertEqual(group_budget([group]*8),(4000,16000))
        with self.assertRaises(ValueError):group_budget([group]*9)
        with self.assertRaises(ValueError):validate_group_members('polygon',[member]*501)
    def test_group_metadata_and_holes(self):
        member=[[[250,250],[380,250],[380,380],[250,380]],
                [[280,280],[350,280],[350,350],[280,350]]]
        row=dict(name='House',operation='Transform',instruction='Build',kind='polygon',geometry_type='polygon',
                 group_id=1,color='#123456',action='Add',members=[member],hard=False)
        _validate_features({'features':[row]})
        for invalid in [dict(row,members=[]),dict(row,geometry_type='point'),dict(row,hard=True),
                        dict(row,points=member[0]),dict(row,color='invalid')]:
            with self.assertRaises(ValueError):_validate_features({'features':[invalid]})
        data,shape=group_data([member],'polygon',self.b,self.values)
        mask=pixels(stencil(shape,self.b,self.size))
        self.assertEqual(mask[round(.31*self.size[1]),round(.31*self.size[0]),3],255)
        self.assertEqual(mask[round(.265*self.size[1]),round(.265*self.size[0]),3],0)
    def test_visual_preserves_separate_lines_and_points(self):
        size=self.size;img=QImage(*size,QImage.Format.Format_RGBA8888);img.fill(QColor('gray'))
        members=[[[[350,400],[410,400]]],[[[590,400],[650,400]]]]
        result=guided_source(img,self.b,self.area,[dict(members=members,geometry_type='line',group_id=1,
                                                       marker='G1',color='#159a65')])
        sample=pixels(result.convertToFormat(QImage.Format.Format_RGBA8888))
        y=round(.4*size[1])
        self.assertFalse(np.array_equal(sample[y,round(.38*size[0]),:3],[128]*3))
        self.assertFalse(np.array_equal(sample[y,round(.62*size[0]),:3],[128]*3))
        self.assertTrue(np.array_equal(sample[y,round(.5*size[0]),:3],[128]*3))
        point_members=[[[[350,450]]],[[[650,450]]]]
        data,shape=group_data(point_members,'point',self.b,self.values)
        text,summary=measure([dict(data=data,shape=shape)],self.b,self.area,self.crs)
        self.assertEqual(text,['2 points']);self.assertIn('2 points',summary)
        check_editable(point_members,'point',self.b,self.area,'Trees')
        protected=G.fromRect(QgsRectangle(self.b.xMinimum()+self.b.width()*.34,self.b.yMaximum()-self.b.height()*.46,
                                           self.b.xMinimum()+self.b.width()*.36,self.b.yMaximum()-self.b.height()*.44))
        with self.assertRaises(ValueError):check_editable(point_members,'point',self.b,editable(self.area,[protected]),'Trees')
    def test_union_area_not_double_counted(self):
        one=[[[300,300],[400,300],[400,400],[300,400]]]
        two=[[[350,300],[450,300],[450,400],[350,400]]]
        data,shape=group_data([one,two],'polygon',self.b,self.values)
        expected=self.b.width()*.15*self.b.height()*.1
        self.assertAlmostEqual(expected,shape.area(),places=5)
        self.assertEqual(len(data['members']),2)
    def test_metric_group_import_500(self):
        layer=QgsVectorLayer('Polygon?crs=EPSG:25831','Group','memory')
        fs=[]
        for i in range(500):
            x=400000+1+(i%50)*1.8;y=4600000+1+(i//50)*3
            f=QgsFeature();f.setGeometry(G.fromRect(QgsRectangle(x,y,x+1,y+1)));fs.append(f)
        self.assertTrue(layer.dataProvider().addFeatures(fs)[0]);layer.selectAll()
        kind,members=grouped_traces(layer,self.crs,self.b,self.area,True,500,64000)
        self.assertEqual(kind,'polygon');self.assertEqual(len(members),500)
        with self.assertRaises(ValueError):grouped_traces(layer,self.crs,self.b,self.area,True,499,64000)
        with self.assertRaises(ValueError):grouped_traces(layer,self.crs,self.b,self.area,True,500,1999)
