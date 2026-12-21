"""Sport-specific symbol details attached to each editable surface."""
import math
from qgis.core import (QgsGeometryGeneratorSymbolLayer, QgsSymbol, QgsLineSymbol,
                       QgsFillSymbol)


def details(symbol, expression, color, width=None):
    layer = QgsGeometryGeneratorSymbolLayer.create({})
    if width is None:
        layer.setSymbolType(QgsSymbol.SymbolType.Fill)
        child = QgsFillSymbol.createSimple({'color':color,'outline_style':'no'})
    else:
        layer.setSymbolType(QgsSymbol.SymbolType.Line)
        child = QgsLineSymbol.createSimple({'line_color':color,'line_width':str(width),
                                            'line_width_unit':'MapUnit'})
    layer.setGeometryExpression(expression)
    layer.setSubSymbol(child)
    symbol.appendSymbolLayer(layer)


def on_court(wkt):
    # Local drawing coordinates run from -0.5 to +0.5 on either axis.
    # Orient them along the longest side of the current bounding rectangle.
    return f"""
    with_variable('ring',exterior_ring(oriented_bbox($geometry)),
      with_variable('a',point_n(@ring,1),
        with_variable('b',point_n(@ring,2),
          with_variable('c',point_n(@ring,3),
            with_variable('u',distance(@a,@b),
              with_variable('v',distance(@b,@c),
                with_variable('p',centroid(oriented_bbox($geometry)),
                  intersection($geometry,
                    rotate(translate(
                      scale(geom_from_wkt('{wkt}'),max(@u,@v),min(@u,@v),make_point(0,0)),
                      x(@p),y(@p)),
                      degrees(if(@u>@v,azimuth(@a,@b),azimuth(@b,@c)))-90,@p))
                )
              )
            )
          )
        )
      )
    )"""


def markings(symbol, key, realistic):
    chalk = '255,252,239,215'
    if key=='sports_track':
        lanes = ','.join(f'boundary(buffer($geometry,-{i}*area($geometry)/perimeter($geometry)/3.2,24))'
                         for i in range(1,4))
        details(symbol, f'collect_geometries(array(boundary($geometry),{lanes}))', chalk, .105)
        return
    lines = []
    def line(*points):
        lines.append('('+','.join(f'{x:.5f} {y:.5f}' for x,y in points)+')')
    def rectangle(x1,y1,x2,y2):
        line((x1,y1),(x2,y1),(x2,y2),(x1,y2),(x1,y1))
    def arc(x,y,rx,ry,start=0,end=360):
        angles=[math.radians(start+(end-start)*i/48) for i in range(49)]
        line(*[(x+rx*math.cos(a),y+ry*math.sin(a)) for a in angles])
    if key=='football_pitch':
        if realistic:
            stripes=[]
            for index in range(0,16,2):
                left=-.5+index/16
                right=left+1/16
                stripes.append(f'(({left} -0.5,{right} -0.5,{right} 0.5,{left} 0.5,{left} -0.5))')
            details(symbol,on_court('MULTIPOLYGON('+','.join(stripes)+')'),'245,242,179,25')
        rectangle(-.466,-.45,.466,.45)
        line((0,-.45),(0,.45))
        arc(0,0,.081,.121)
        for side in (-1,1):
            rectangle(side*.466,-.267,side*.32,.267)
            rectangle(side*.466,-.122,side*.417,.122)
            rectangle(side*.466,-.049,side*.485,.049)
            arc(side*.368,0,.081,.121,127 if side==1 else -53,233 if side==1 else 53)
            arc(side*.368,0,.002,.003)
    elif key=='tennis_court':
        if realistic:
            details(symbol,on_court('POLYGON((-.335 -.305,.335 -.305,.335 .305,-.335 .305,-.335 -.305))'),
                    '175,77,64,204')
        rectangle(-.335,-.305,.335,.305)
        for y in (-.229,.229):
            line((-.335,y),(.335,y))
        for x in (-.18,.18):
            line((x,-.229),(x,.229))
        line((-.18,0),(.18,0))
        details(symbol,on_court('LINESTRING(0 -.37,0 .37)'),'25,39,35,220',.19)
    elif key=='basketball_court':
        rectangle(-.455,-.434,.455,.434)
        line((0,-.434),(0,.434))
        arc(0,0,.059,.104)
        for side in (-1,1):
            rectangle(side*.455,-.14,side*.263,.14)
            arc(side*.263,0,.059,.104)
            arc(side*.405,0,.22,.38,90 if side==1 else -90,270 if side==1 else 90)
            line((side*.42,-.054),(side*.42,.054))
    elif key=='pool':
        for i in range(1,10):
            y=-.5+i/10
            line((-.48,y),(.48,y))
        chalk='16,70,89,175'
    if lines:
        details(symbol,on_court('MULTILINESTRING('+','.join(lines)+')'),chalk,
                .16 if key=='football_pitch' else .115)
