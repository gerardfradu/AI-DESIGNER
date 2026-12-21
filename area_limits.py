"""Shared site-size validation. Coordinates are in the design's metric CRS."""
import math
from qgis.core import QgsUnitTypes

PLANS = ('Trial', 'Pro', 'Pro Plus')

class FreeAreaLimitError(ValueError):
    """Only a valid Free selection that exceeds the existing metric cap."""
def label(plan):
    if plan == 'Trial':
        return 'Free · max. 100 × 100 m · 1 ha'
    if plan in PLANS:
        return f'{plan} · max. 500 × 500 m · 25 ha'
    return 'Activate your Polar license to save an area.'

def validate(geometry, plan, crs=None):
    if plan not in PLANS:
        raise ValueError('Activate your Polar license in Settings before saving or editing an area.')
    if crs is not None and (not crs.isValid() or crs.mapUnits() != QgsUnitTypes.DistanceUnit.DistanceMeters):
        raise ValueError('The design area must be measured in a projected CRS in metres.')
    if geometry.isEmpty() or not geometry.isGeosValid():
        raise ValueError('Choose a valid polygon with a positive area.')
    b = geometry.boundingBox()
    metrics = [b.width(), b.height(), geometry.area()]
    if any(not math.isfinite(v) or v <= 0 for v in metrics):
        raise ValueError('Choose a valid polygon with a positive area.')
    if plan == 'Trial':
        side, area, side_tol, area_tol, name = 100, 10000, .000001, .00001, 'Free'
    else:
        side, area, side_tol, area_tol, name = 500, 250000, .0001, .01, plan
    if max(metrics[:2]) > side + side_tol or metrics[2] > area + area_tol:
        message = (f'{name} · Your selection measures {metrics[0]:,.2f} × {metrics[1]:,.2f} m '
                   f'({metrics[2]:,.2f} m²). The maximum is {side} × {side} m ({area:,} m²), '
                   'including the full extent when combining areas. ')
        if plan == 'Trial':
            raise FreeAreaLimitError(message + 'Upgrade to Pro to design areas up to 500 × 500 m (25 ha). '
                                     'Open Settings to upgrade, or choose a smaller area. No credit used.')
        raise ValueError(message + 'Choose a smaller area. No credit used.')
    return metrics

def check_save(panel, geometry, crs):
    try:
        return validate(geometry, getattr(panel, 'agent_plan', None), crs)
    except ValueError as exc:
        from qgis.PyQt.QtWidgets import QMessageBox
        parent = getattr(panel, 'selection_window', None)
        if parent is None or not parent.isVisible():
            parent = getattr(panel, 'dock', None)
        title = 'Upgrade to Pro' if isinstance(exc, FreeAreaLimitError) else 'Cannot save or activate area'
        QMessageBox.warning(parent, title, str(exc))
        raise
