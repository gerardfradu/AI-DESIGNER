# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Gerard Franch / LinkGeo

def classFactory(iface):
    from .panel import Designer
    return Designer(iface)
