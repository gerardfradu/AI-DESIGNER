"""One independent pixel ownership mask per effective numbered area.
The model is called only once. The combined mask is the hard raster limit.
"""
import numpy as np
from .image_arrays import pixels


def reconcile_edges(owner, allowed, max_steps=2):
    """Assign rasterization-only cracks at internal region boundaries.

    Work exclusively inside the authoritative union mask. Each filled pixel
    has a single owner; do not expand beyond a narrow boundary. A large
    unassigned area signals inconsistent geometry and aborts generation.
    """
    for _ in range(max_steps):
        if not np.any(allowed & (owner == 0)):
            return
        previous = owner.copy()
        h, w = owner.shape
        for dy, dx in ((0,1),(1,0),(0,-1),(-1,0),(1,1),(1,-1),(-1,1),(-1,-1)):
            dst_y = slice(max(0,dy), min(h,h+dy))
            dst_x = slice(max(0,dx), min(w,w+dx))
            src_y = slice(max(0,-dy), min(h,h-dy))
            src_x = slice(max(0,-dx), min(w,w-dx))
            dst = owner[dst_y,dst_x]
            src = previous[src_y,src_x]
            claims = (dst==0) & allowed[dst_y,dst_x] & (src!=0)
            dst[claims] = src[claims]
    if np.any(allowed & (owner == 0)):
        raise ValueError('Numbered area masks do not cover the editable site. Review the area geometries.')


def enforce(mask, bounds, visual):
    from .image_mode import stencil
    areas = [item for item in visual if item.get('area_id') and item.get('geometry') is not None]
    if not areas:
        return mask
    # Keep one byte per pixel regardless of the number of areas.
    allowed = pixels(mask)[:,:,3]==0
    owner = np.zeros(allowed.shape, dtype=np.uint8)
    size = (mask.width(),mask.height())
    for slot,item in enumerate(areas,1):
        try:
            occupied = pixels(stencil(item['geometry'],bounds,size))[:,:,3]==0
        except ValueError as exc:
            raise ValueError(f"A{item['area_id']} is too small at this resolution.") from exc
        claims = occupied & allowed & (owner==0)
        if not claims.any():
            raise ValueError(f"A{item['area_id']} has no editable pixels at this resolution.")
        owner[claims]=slot
    # Exact QGIS union is authoritative. Reconcile only the occasional shared
    # edge pixel missed when individual parts are rasterized independently.
    # Preserve the continuous outer mask and all original protection holes.
    reconcile_edges(owner,allowed)
    return mask
