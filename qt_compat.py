"""Small compatibility helpers for Qt5 and Qt6."""
from qgis.PyQt.QtCore import QT_VERSION, QMetaType, QVariant

def string_field_type():
    if QT_VERSION < 0x060000:
        return QVariant.String
    return QMetaType.Type.QString
