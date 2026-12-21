"""Edit operations for editable design layers."""
import math

from qgis.PyQt.QtWidgets import QDialog, QDialogButtonBox, QLabel, QTableWidget, QTableWidgetItem, QVBoxLayout
from qgis.core import QgsFeature, QgsGeometry, QgsPointXY, QgsSpatialIndex, QgsWkbTypes

from .photos import photo_key,subframe
from .strata import eligible,CUT
from .design import ITEMS, TREE_TYPES, parts, resolve_item, scale_footprint, union

GREEN = {'verde','isla','parterre','woodland','shrubbery','groundcover','meadow','dry','crop',
         'vine','reed','orchard','marsh','rain_garden','garden','garden_plot','medical_garden',
         'grass_meadow','park_flowerbed','forest_floor','drought_grass','lavender_meadow'}
GREEN.update(('ground_grass_natural','ground_grass_meadow','ground_grass_mown'))
PATHS = {'camino','trail','gravel_path','boardwalk','tarmac','esplanade','cycle','puente',
         'path_decomposed_granite','path_flagstone','path_cobble','path_red_brick','white_limestone',
         'wet_cobblestones','brick_red','granite_gray','stone_steps','dark_gravel','oak_deck','street_concrete'}
PLAY = {'play_castle','juegos','swing','slide','climbing_frame','seesaw','carousel','play_tower','climbing_dome',
        'play_sandpit','swing_double','rubber_play','wood_chips','nature_play','splash_pad'}
from .finishes import FAMILY
PATHS.update(k for k,f in FAMILY.items() if f=="path")
from .design import EXTRA_ROUTES
PATHS.update(k for k in EXTRA_ROUTES if k.endswith('_walk'))
GROUPS = {'Paths':PATHS,'Play areas':PLAY,'Trees':set(TREE_TYPES),'Green surfaces':GREEN}


def number(value, lower, upper, label):
    try:
        result=float(value)
    except (TypeError, ValueError):
        raise ValueError(f'Enter a valid {label}.') from None
    if not math.isfinite(result) or not lower<=result<=upper:
        raise ValueError(f'{label.capitalize()} must be between {lower:g} and {upper:g}.')
    return result


def group_names(value):
    name=str(value).strip()
    group=next((items for label,items in GROUPS.items() if label.casefold()==name.casefold()),None)
    if group is not None:
        return group
    item=resolve_item(name)
    if item is None:
        raise ValueError(f'Unknown catalog item or group: {name}')
    return {item}


class Revision:
    def _active_boundary(self):
        if self.bound is None or self.free_mode:
            return None
        return self.bound

    def edit_selection(self,edits):
        if not isinstance(edits,list) or not 1<=len(edits)<=24:
            raise ValueError('Provide one to 24 edit operations.')
        features=self.read(self.current,True)
        if not any(selected for _,selected in features):
            raise ValueError('Select the objects to edit in the current design layers.')
        rows=features
        changes=[]
        boundary=self._active_boundary()
        for operation in edits:
            if not isinstance(operation,dict):
                raise ValueError('Each edit must be an object.')
            action=operation.get('operation')
            if action not in ('move','rotate','replace','remove','resize'):
                raise ValueError(f'Unsupported selection edit: {action}')
            target=operation.get('item','Selected')
            kinds=None if str(target).casefold()=='selected' else group_names(target)
            new_kind=resolve_item(operation.get('replacement','')) if action=='replace' else None
            if action=='replace' and new_kind is None:
                raise ValueError('Choose a replacement from the catalog.')
            if action=='resize':
                width=number(operation.get('width'),.1,10000,'width')
            elif action=='move':
                dx=number(operation.get('dx',0),-10000,10000,'eastward distance')
                dy=number(operation.get('dy',0),-10000,10000,'northward distance')
            elif action=='rotate':
                degrees=number(operation.get('degrees'),-360,360,'rotation')
            next_rows=[]
            count=0
            for row,selected in rows:
                key,g,old_width,a=row
                if not selected or (kinds is not None and key not in kinds):
                    next_rows.append((row,selected))
                    continue
                count+=1
                if action=='remove':
                    continue
                geom=QgsGeometry(g)
                axis=QgsGeometry(a) if a is not None else None
                if action=='move':
                    geom.translate(dx,dy)
                    if axis is not None and not photo_key(key):
                        axis.translate(dx,dy)
                elif action=='rotate':
                    center=geom.centroid().asPoint()
                    if geom.type()==QgsWkbTypes.GeometryType.PointGeometry and axis is None:
                        axis=QgsGeometry.fromPolylineXY([center,QgsPointXY(center.x(),center.y()+1)])
                    geom.rotate(degrees,center)
                    if photo_key(key):
                        axis=subframe(g,axis,geom,degrees)
                    elif axis is not None:
                        axis.rotate(degrees,center)
                elif action=='replace':
                    if photo_key(key):
                        raise ValueError('Use Cover with lawn or import a replacement scene in this area.')
                    target_type=QgsWkbTypes.GeometryType.PointGeometry if ITEMS[new_kind][2]=='point' or new_kind in ('fila','rejilla') else QgsWkbTypes.GeometryType.PolygonGeometry
                    if geom.type()!=target_type or (target_type==QgsWkbTypes.GeometryType.PolygonGeometry and ITEMS[key][2]!=ITEMS[new_kind][2]):
                        raise ValueError(f'{ITEMS[new_kind][0]} needs a compatible geometry.')
                    key=new_kind
                elif action=='resize':
                    if geom.type()!=QgsWkbTypes.GeometryType.PointGeometry:
                        if axis is None or photo_key(key):
                            size=geom.boundingBox().width()
                            if size<=0:
                                raise ValueError('The selected shape has no measurable width.')
                            geom=scale_footprint(geom,geom.centroid().asPoint(),width/size)
                        else:
                            geom=axis.buffer(width/2,12)
                        if boundary is not None:
                            pieces=parts(geom.intersection(boundary))
                            geom=QgsGeometry.unaryUnion(pieces) if pieces else QgsGeometry()
                    old_width=width
                if geom.isEmpty():
                    raise ValueError('The edited object does not fit in the active area.')
                if boundary is not None and not key.startswith('detail_') and action in ('move','rotate'):
                    if geom.type()==QgsWkbTypes.GeometryType.PointGeometry:
                        outside=not boundary.intersects(geom)
                    else:
                        outside=geom.difference(boundary).area()>.001
                    if outside:
                        raise ValueError('The selected feature would leave the saved area.')
                next_rows.append(((key,geom,old_width,axis),True))
            if not count:
                raise ValueError(f'No selected objects match {target}.')
            detail=''
            if action=='resize':
                detail=f' to {width:g} m'
            elif action=='move':
                directions=[]
                if dx: directions.append(f'{abs(dx):g} m '+('east' if dx>0 else 'west'))
                if dy: directions.append(f'{abs(dy):g} m '+('north' if dy>0 else 'south'))
                detail=' '+(' and '.join(directions) or 'by 0 m')
            elif action=='rotate':
                detail=f' by {degrees:g}°'
            elif action=='replace':
                detail=f' with {ITEMS[new_kind][0]}'
            changes.append(f'{action.capitalize()} {count} × {target}'+detail)
            rows=next_rows
        self.showrows([row for row,_ in rows],allow_empty=True)
        self.info.setText(' · '.join(changes)+'. '+self.info.text())

