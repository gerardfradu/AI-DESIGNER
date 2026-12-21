"""Exact local restoration and exterior feathering for Hard Preserve.

The protected mask is a union of all Hard Preserve geometries rasterized on
exactly the same pixel grid as the source and generated images. Protected
RGBA samples are copied verbatim; only the alpha of the surrounding editable
ring is feathered. No image-generation request or credit is involved.
"""

import numpy as np


def _dilate8(mask):
    padded = np.pad(mask, 1, mode='constant', constant_values=False)
    grown = np.zeros_like(mask, dtype=bool)
    height, width = mask.shape
    for dy in range(3):
        for dx in range(3):
            grown |= padded[dy:dy + height, dx:dx + width]
    return grown


def restore(source, generated, protected, alpha, radius=4):
    """Restore all protected pixels exactly and feather only outside them.

    Parameters are uint8 RGBA arrays for ``source`` and ``generated``, a
    boolean 2-D union mask for one or more protected geometries, and the final
    export alpha channel. Returns independent arrays and never mutates inputs.
    """
    if not isinstance(source, np.ndarray) or not isinstance(generated, np.ndarray):
        raise TypeError('Hard Preserve expects NumPy image arrays.')
    if source.dtype != np.uint8 or generated.dtype != np.uint8:
        raise ValueError('Hard Preserve requires 8-bit source and generated images.')
    if source.ndim != 3 or source.shape[2] != 4 or generated.shape != source.shape:
        raise ValueError('Hard Preserve image dimensions do not match.')
    if not isinstance(protected, np.ndarray) or protected.shape != source.shape[:2]:
        raise ValueError('Hard Preserve mask dimensions do not match.')
    if protected.dtype != np.bool_:
        raise ValueError('Hard Preserve mask must be boolean.')
    if not isinstance(alpha, np.ndarray) or alpha.shape != protected.shape or alpha.dtype != np.uint8:
        raise ValueError('Hard Preserve alpha dimensions or type do not match.')
    if type(radius) is not int or not 0 <= radius <= 64:
        raise ValueError('Hard Preserve transition radius is invalid.')

    out = generated.copy()
    opacity = alpha.copy()
    # Exact RGBA sample restoration, including the alpha channel.
    out[protected] = source[protected]
    opacity[protected] = source[:, :, 3][protected]

    # Feather only the exterior band. The core mask is never included in the
    # transition write, so no protected sample can be changed by this step.
    ring = protected.copy()
    for step in range(1, radius + 1):
        grown = _dilate8(ring)
        border = grown & ~ring
        t = step / (radius + 1)
        smooth = round(255 * t * t * (3 - 2 * t))
        opacity[border] = np.minimum(opacity[border], smooth)
        ring = grown

    # Defensive invariant for future changes to the feathering algorithm.
    if protected.any() and not np.array_equal(out[protected], source[protected]):
        raise RuntimeError('Hard Preserve exact-pixel invariant failed.')
    return out, opacity
