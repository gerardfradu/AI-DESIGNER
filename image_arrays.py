import numpy as np
from qgis.PyQt.QtGui import QImage


def pixels(image):
    if image.isNull():
        raise ValueError('Cannot read pixels from a null image.')
    source = image if image.depth() == 32 else image.convertToFormat(QImage.Format.Format_RGBA8888)
    width, height = source.width(), source.height()
    row_bytes = width * 4
    stride = source.bytesPerLine()
    if stride < row_bytes:
        raise ValueError('Unexpected image row stride.')
    pointer = source.constBits()
    pointer.setsize(stride * height)
    rows = np.frombuffer(pointer, np.uint8).reshape(height, stride)
    return rows[:, :row_bytes].reshape(height, width, 4).copy()


def write_pixels(image, data):
    if image.isNull() or image.depth() != 32:
        raise ValueError('Cannot write pixels to this image format.')
    height, width = image.height(), image.width()
    if data.shape != (height, width, 4) or data.dtype != np.uint8:
        raise ValueError('Pixel data does not match the image dimensions or format.')
    row_bytes = width * 4
    pointer = image.bits()
    stride = image.bytesPerLine()
    if stride < row_bytes:
        raise ValueError('Unexpected image row stride.')
    pointer.setsize(stride * height)
    rows = np.frombuffer(pointer, np.uint8).reshape(height, stride)
    rows[:, :row_bytes] = data.reshape(height, row_bytes)
