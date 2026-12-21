import math
from qgis.PyQt.QtCore import Qt, QPointF, QRectF
from qgis.PyQt.QtGui import QColor, QPainter, QPen, QPixmap, QPolygonF
from qgis.PyQt.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QInputDialog,
    QActionGroup, QDoubleSpinBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QMenu, QMessageBox, QPushButton, QToolButton,
    QVBoxLayout, QWidget,
)
from qgis.core import QgsGeometry as G, QgsPointXY
from . import cloud
from .edit_feedback import stage
from .image_mode import encode, stencil
from .review_semantics import (
    contract_operation, feature_instruction, infer_action, suggested_names,
)
from .payload_validation import (point_ring, MAX_REVIEW_SELECTIONS, MAX_GROUP_MEMBERS,
    MAX_GROUP_TOTAL_MEMBERS, MAX_GROUP_TOTAL_VERTICES, group_budget)
from .group_guides import group_data, draw_group, check_editable
from .site_review import ReviewCanvas, _inspection_prompt, _trace, analysis_preview, editable, protected_shape
from .image_arrays import pixels,write_pixels
from .area_plan import area_color, AREA_COLORS, partition, area_guides, polygon_parts, geometry_regions
from .spatial_guides import geometry_path, draw_area_label


_ACTION_COLORS = {
    'Preserve': '#298566',
    'Hard Preserve': '#7949b8',
    'Transform': '#d48a19',
    'Add': '#3579bd',
    'Remove': '#cb4e59',
}
_ACTION_LABELS = ('Preserve', 'Hard Preserve', 'Transform', 'Add', 'Remove')
_ACTION_ICONS = {'Preserve': '●', 'Hard Preserve': '◆', 'Transform': '↻', 'Add': '＋', 'Remove': '−'}
_MAX_FEATURES = MAX_REVIEW_SELECTIONS


def _route_name(prompt):
    names = suggested_names(prompt)
    if 'Pedestrian Path' in names:
        return 'Pedestrian Path'
    if 'Road' in names:
        return 'Road'
    return 'Detected route'


def _default_action(name, prompt, kind, detected=False):
    action = infer_action(name, prompt, kind)
    if action:
        return action
    if detected:
        return 'Preserve'
    return 'Add' if kind in ('line', 'point') else 'Transform'


def _shape_points(bounds, points, width=None):
    return protected_shape(bounds, points, width)


class _SelectionRow(QWidget):
    def __init__(self, feature, index, visibility_changed, edit_clicked, delete_clicked):
        super().__init__()
        self.setObjectName('reviewSelectionRow')
        layout = QHBoxLayout(self)
        layout.setContentsMargins(5, 3, 5, 3)
        layout.setSpacing(6)
        self.visible = QCheckBox()
        self.visible.setChecked(feature.get('visible', True))
        self.visible.setToolTip('Show or hide geometry')
        self.visible.stateChanged.connect(lambda state: visibility_changed(index, state == Qt.CheckState.Checked))
        layout.addWidget(self.visible)

        swatch = QLabel()
        swatch.setFixedSize(9, 25)
        color = feature['data'].get('color',area_color(feature['data']['area_id'])) if feature['data'].get('area_id') else _ACTION_COLORS.get(feature['data']['action'], '#7a7f87')
        if 'members' in feature['data'] and feature['data']['action']!='Hard Preserve':
            color=feature['data'].get('color',area_color(index+1))
        swatch.setStyleSheet(f'background:{color};border-radius:3px')
        layout.addWidget(swatch)

        labels = QVBoxLayout()
        labels.setSpacing(1)
        name = QLabel(feature['data']['name'])
        name.setStyleSheet('font-weight:600;color:#20242a')
        if 'members' in feature['data']:
            name.setText(name.text()+f" · {len(feature['data']['members'])} parts")
            name.setToolTip('Grouped selection · one shared name, action and instruction')
        action_name = feature['data']['action']
        action = QLabel(_ACTION_ICONS.get(action_name, '•') + '  ' + action_name + (' · AI' if feature.get('source') == 'AI' else ''))
        rgb = QColor(color).getRgb()
        action.setStyleSheet(f'font-size:11px;font-weight:600;color:{color};background:rgba({rgb[0]},{rgb[1]},{rgb[2]},24);border-radius:5px;padding:2px 6px')
        labels.addWidget(name)
        labels.addWidget(action)
        if feature['data'].get('area_id'):
            field = QLineEdit()
            field.setMaxLength(400)
            field.setPlaceholderText('Summarize the long area brief' if feature['data'].get('long_detail') else 'Area instruction · defaults to prompt')
            field.setText(feature['data'].get('detail',''))
            field.textChanged.connect(lambda text: feature['data'].update(detail=text))
            labels.addWidget(field)
        layout.addLayout(labels, 1)

        edit = QToolButton()
        edit.setText('Edit')
        edit.setToolTip('Edit selection')
        edit.clicked.connect(lambda: edit_clicked(index, edit))
        layout.addWidget(edit)
        remove = QToolButton()
        remove.setText('X')
        remove.setToolTip('Delete selection')
        remove.clicked.connect(lambda: delete_clicked(index))
        layout.addWidget(remove)


def _selection_dialog(parent, prompt, tool, existing=None):
    dialog = QDialog(parent)
    dialog.setWindowTitle('Save Selection As')
    form = QFormLayout(dialog)

    name = QComboBox()
    name.setEditable(True)
    name.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
    name.addItems(suggested_names(prompt))
    name.lineEdit().setMaxLength(100)
    form.addRow('Name', name)
    action = QComboBox()
    action.addItems(_ACTION_LABELS)
    form.addRow('Action', action)

    width = QDoubleSpinBox()
    width.setRange(.5, 500)
    existing_data = existing.get('data', {}) if existing else {}
    width.setValue(float(existing_data.get('width') or existing_data.get('radius') or 6))
    width.setSuffix(' m')
    width_row = QWidget()
    width_layout = QHBoxLayout(width_row)
    width_layout.setContentsMargins(0, 0, 0, 0)
    width_layout.addWidget(width)
    is_line = [tool == 'line' or bool(existing and existing_data.get('kind') == 'line')]
    width_label = 'Radius' if tool == 'point' else 'Width'
    if tool == 'point':
        form.addRow('Radius', width_row)
    else:
        width_row.hide()
    action.setToolTip('Hard Preserve restores original pixels. Paths use a fixed internal protection footprint; use polygons for precise protection.')

    more = QToolButton()
    more.setText('More')
    more.setCheckable(True)
    form.addRow(more)
    extra = QLineEdit()
    extra.setMaxLength(400 if existing_data.get('area_id') else 180)
    extra.setPlaceholderText('Optional instruction')
    form.addRow('Instruction', extra)
    extra.setVisible(False)
    more.toggled.connect(extra.setVisible)

    action_touched = [False]
    changing_action = [False]

    def suggest_action(label):
        semantic_kind = 'point' if tool == 'point' else 'line' if is_line[0] else 'polygon'
        inferred = infer_action(label, prompt, semantic_kind)
        if not inferred:
            inferred = existing_data.get('action') if existing else _default_action(label, prompt, tool)
        changing_action[0] = True
        action.setCurrentText(inferred if inferred in _ACTION_LABELS else 'Transform')
        changing_action[0] = False

    def name_changed(label):
        if label == 'Custom Name' and not existing:
            name.setEditText('')
            return
        is_line[0] = (
            tool == 'line'
            or bool(existing and existing_data.get('kind') == 'line')
            or (tool == 'freehand' and any(
                term in label.casefold()
                for term in ('path', 'road', 'trail', 'camino', 'sendero', 'carretera')
            ))
        )
        width_row.setVisible(tool == 'point')
        if not action_touched[0]:
            suggest_action(label)

    def action_changed(_):
        if not changing_action[0]:
            action_touched[0] = True

    name.currentTextChanged.connect(name_changed)
    action.currentIndexChanged.connect(action_changed)
    if existing:
        name.setEditText(existing['data']['name'])
        action.setCurrentText(existing['data']['action'])
        extra.setText(existing['data'].get('detail', ''))
        more.setChecked(bool(extra.text()))
        action_touched[0] = False
    else:
        name.setCurrentIndex(-1)
        name.setEditText('')
        action.setCurrentText(_default_action('', prompt, 'point' if tool == 'point' else 'line' if is_line[0] else 'polygon'))
        action_touched[0] = False

    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
    form.addRow(buttons)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    if not dialog.exec():
        return None

    label = name.currentText().strip()
    if not label:
        QMessageBox.information(parent, 'Selection', 'Enter a selection name.')
        return None
    return {
        'name': label,
        'action': action.currentText(),
        'width': width.value(),
        'detail': extra.text().strip(),
    }


def review(p, im, mask, bounds, area, mode, prompt, tier, analyse, site=None, crs=None, selected=(), local_only=False):
    info = {}
    inspection_error = ''
    if analyse:
        preview = analysis_preview(im, mask)
        p.say('Reading the site and checking visible features…')
        try:
            with stage(p, 'Checking objects, roads and entrances'):
                info = cloud.call(p, 'images/edit', dict(
                    phase='inspect', site=site, action=mode,
                    dimensions=[preview.width(), preview.height()],
                    preview=encode(preview), side=bounds.width(),
                    prompt=_inspection_prompt(prompt),
                ))
        except ValueError as error:
            inspection_error = str(error)
            info = {}
    if not isinstance(info, dict):
        info = {}

    if mode == 'Auto':
        detected_mode = info.get('action')
        mode = detected_mode if detected_mode in ('Generate', 'Enhance', 'Remove') else 'Generate'

    target = _trace(info.get('target', []), 1, 24) if info.get('target') else []
    routes = []
    primary = _trace(info.get('route', []))
    if primary:
        routes.append(primary)
    branches = info.get('branches', [])
    if isinstance(branches, (list, tuple)):
        routes.extend(points for points in (_trace(branch) for branch in branches[:5]) if points)

    features = []
    omitted = [False]

    def append_feature(shape, data, source='AI', route_guide=False, strict=False):
        if len(features) >= _MAX_FEATURES:
            omitted[0] = True
            return False
        features.append({
            'shape': shape,
            'data': data,
            'source': source,
            'visible': True,
            'route_guide': route_guide,
            'strict': strict,
        })
        return True

    from .area_plan import seed_areas, scope
    for part, data in seed_areas(selected, bounds, area):
        if not append_feature(part, data, source='Area'):
            raise ValueError(f'Up to {_MAX_FEATURES} numbered areas per image. Select fewer areas.')
    if selected:
        target = []
        routes = []
    protections = info.get('protect', [])
    if isinstance(protections, (list, tuple)):
        for index, outline in enumerate(protections[:6]):
            points = _trace(outline, 3, 128)
            if not points:
                continue
            try:
                shape = _shape_points(bounds, points)
            except ValueError:
                continue
            if area.intersects(shape):
                append_feature(shape, dict(
                    name=f'Existing feature {index + 1}', action='Preserve',
                    operation='Preserve', kind='polygon', points=points,
                    width=None, detail='', geometry_type='polygon',
                ), strict=True)

    route_label = _route_name(prompt)
    for index, points in enumerate(routes[:6]):
        line_width = 6.0
        try:
            shape = _shape_points(bounds, points, line_width)
        except ValueError:
            continue
        if not area.intersects(shape):
            continue
        label = route_label if index == 0 else f'{route_label} {index + 1}'
        action = _default_action(label, prompt, 'line', detected=True)
        append_feature(shape, dict(
            name=label, action=action, operation=contract_operation(action),
            kind='line', points=points, width=line_width, detail='',
            geometry_type='line',
        ), route_guide=True)

    detected = info.get('features', [])
    if isinstance(detected, (list, tuple)):
        route_keys = {tuple(tuple(point) for point in line) for line in routes}
        for item in detected[:_MAX_FEATURES]:
            if len(features) >= _MAX_FEATURES:
                omitted[0] = True
                break
            if not isinstance(item, dict):
                continue
            label = str(item.get('name', 'Detected feature')).strip()[:100] or 'Detected feature'
            raw_kind = item.get('kind')
            kind = 'line' if raw_kind == 'line' else 'polygon'
            geometry_type = 'point' if raw_kind == 'point' else kind
            points = _trace(
                item.get('points', []),
                1 if geometry_type == 'point' else 2 if kind == 'line' else 3,
                1 if geometry_type == 'point' else 128,
            )
            if not points or (kind == 'line' and tuple(tuple(point) for point in points) in route_keys):
                continue
            try:
                line_width = float(item.get('width') or 6) if kind == 'line' else None
                if line_width is not None and (not math.isfinite(line_width) or line_width <= 0):
                    continue
                center = points[0] if geometry_type == 'point' else None
                if center is not None:
                    points = point_ring(center, item.get('width') or 6, bounds.width(), bounds.height())
                shape = _shape_points(bounds, points, line_width)
            except (TypeError, ValueError):
                continue
            if not area.intersects(shape):
                continue
            inferred = infer_action(
                label, prompt, 'point' if geometry_type == 'point' else kind,
            )
            server_action = str(item.get('operation', '')).title()
            if inferred:
                action = inferred
            elif server_action in _ACTION_LABELS:
                action = server_action
            else:
                action = _default_action(label, prompt, kind, detected=True)
            append_feature(shape, dict(
                name=label, action=action, operation=contract_operation(action),
                kind=kind, points=points, width=line_width,
                detail=str(item.get('instruction', '')),
                geometry_type=geometry_type, center=center,
                radius=float(item.get('width') or 6) if geometry_type == 'point' else None,
            ), route_guide=kind == 'line')

    screen = QApplication.primaryScreen()
    available = screen.availableGeometry() if screen else None
    max_width = min(1280, available.width() - 430) if available else 1000
    max_height = min(820, available.height() - 210) if available else 700
    thumb = im.scaled(max(480, max_width), max(320, max_height),
                      Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    image_width, image_height = thumb.width(), thumb.height()
    base_image = thumb.copy()
    outside = pixels(stencil(area, bounds, (image_width, image_height)))[:, :, 3] > 0
    base_pixels = pixels(base_image)
    base_pixels[outside, :3] //= 2
    write_pixels(base_image, base_pixels)

    dialog = QDialog(p.dock)
    dialog.setWindowTitle('Review')
    dialog.setMinimumSize(760, 500)
    dialog.setStyleSheet(
        'QDialog{background:#f4f5f7;color:#20242a}'
        'QListWidget{background:white;border:1px solid #dfe2e6;border-radius:8px}'
        'QListWidget::item{padding:4px 3px;border-bottom:1px solid #eef1f3}'
        'QToolButton,QPushButton{padding:5px 9px;border-radius:6px}'
        'QPushButton:hover,QToolButton:hover{background:#e8f0f3}'
    )
    outer = QVBoxLayout(dialog)
    outer.setContentsMargins(12, 10, 12, 12)
    outer.setSpacing(8)

    toolbar = QHBoxLayout()
    title = QLabel('Review')
    title.setStyleSheet('font-size:16px;font-weight:600')
    toolbar.addWidget(title)
    toolbar.addStretch(1)

    canvas = ReviewCanvas()
    canvas.setFixedSize(image_width, image_height)
    canvas.setCursor(Qt.CursorShape.CrossCursor)
    for label, callback in (
        ('+', canvas.zoom_in), ('−', canvas.zoom_out), ('Fit', canvas.fit),
    ):
        button = QToolButton()
        button.setText(label)
        button.setToolTip({'+' : 'Zoom in', '−': 'Zoom out', 'Fit': 'Fit to area'}[label])
        button.clicked.connect(callback)
        toolbar.addWidget(button)
    pan_button = QToolButton()
    pan_button.setText('Pan')
    pan_button.setCheckable(True)
    pan_button.toggled.connect(
        lambda checked: (
            setattr(canvas, 'pan_enabled', checked),
            canvas.setCursor(Qt.CursorShape.OpenHandCursor if checked else Qt.CursorShape.CrossCursor),
        )
    )
    toolbar.addWidget(pan_button)

    local = QCheckBox('Edit marked shapes only')
    local.setChecked(local_only)
    local.setToolTip('Limit the final mask to manual or imported edits. Leave off for a full site design.')
    toolbar.addWidget(local)
    advanced = QToolButton()
    advanced.setText('…')
    advanced.setToolTip('Advanced options')
    advanced_menu = QMenu(advanced)
    strict_action = advanced_menu.addAction('Strict AI preservation instructions')
    strict_action.setCheckable(True)
    mode_menu = advanced_menu.addMenu('Image mode')
    mode_actions = {}
    mode_group = QActionGroup(mode_menu)
    mode_group.setExclusive(True)
    for option in ('Generate', 'Enhance', 'Remove'):
        act = mode_menu.addAction(option)
        act.setCheckable(True)
        act.setChecked(option == mode)
        mode_group.addAction(act)
        mode_actions[option] = act
    for option, act in mode_actions.items():
        act.triggered.connect(lambda checked, selected=option: set_mode(selected, checked))
    advanced.setMenu(advanced_menu)
    advanced.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
    toolbar.addWidget(advanced)
    outer.addLayout(toolbar)

    body = QHBoxLayout()
    body.setSpacing(10)
    body.addWidget(canvas, 1)
    side = QVBoxLayout()
    header = QHBoxLayout()
    header.addWidget(QLabel('Selections'))
    count_label = QLabel()
    count_label.setStyleSheet('color:#747b85;font-size:11px')
    header.addStretch(1)
    header.addWidget(count_label)
    side.addLayout(header)
    area_notice = QLabel()
    area_notice.setWordWrap(True)
    area_notice.setStyleSheet('font-size:11px;color:#40505e;padding:5px;background:#e8f0f3;border-radius:4px')
    area_notice.setVisible(bool(selected))
    side.addWidget(area_notice)
    selection_list = QListWidget()
    selection_list.setMinimumWidth(280)
    selection_list.setMaximumWidth(360)
    side.addWidget(selection_list, 1)
    metrics_button = QPushButton("Measurements")
    side.addWidget(metrics_button)
    metrics_text = [""]
    metrics_button.clicked.connect(lambda: QMessageBox.information(dialog, "Spatial measurements", metrics_text[0]))
    body.addLayout(side)
    outer.addLayout(body, 1)

    drawing_bar = QHBoxLayout()
    drawing_status = QLabel()
    undo_button = QToolButton()
    undo_button.setText('Undo')
    finish_button = QPushButton('Finish')
    cancel_draw_button = QToolButton()
    cancel_draw_button.setText('Cancel')
    drawing_bar.addWidget(drawing_status, 1)
    drawing_bar.addWidget(undo_button)
    drawing_bar.addWidget(finish_button)
    drawing_bar.addWidget(cancel_draw_button)
    outer.addLayout(drawing_bar)
    for widget in (drawing_status, undo_button, finish_button, cancel_draw_button):
        widget.setVisible(False)

    footer = QHBoxLayout()
    add_button = QToolButton()
    add_button.setText('+ Add Selection')
    add_button.setToolTip('Draw a polygon, path, point or freehand selection, or import from a QGIS layer')
    add_button.setMinimumHeight(38)
    add_button.setStyleSheet('QToolButton{background:#146347;color:white;font-weight:700;border-radius:8px;padding:8px 12px;}QToolButton:hover{background:#198056;}QToolButton:disabled{background:#a1b7ab;color:white;}')
    add_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
    add_menu = QMenu(add_button)
    add_button.setMenu(add_menu)
    for tool, label in (
        ('polygon', 'Polygon'), ('line', 'Path / Road'),
        ('point', 'Point'), ('freehand', 'Freehand'),
    ):
        action = add_menu.addAction(label)
        action.triggered.connect(lambda checked=False, selected=tool: begin_add(selected))
    add_menu.addSeparator()
    add_menu.addAction("Import from QGIS layer…").triggered.connect(lambda: import_layer())
    side.insertWidget(side.indexOf(selection_list),add_button)
    footer.addStretch(1)
    cancel_button = QPushButton('Cancel')
    generate_button = QPushButton('Generate Design')
    generate_button.setDefault(True)
    footer.addWidget(cancel_button)
    footer.addWidget(generate_button)
    outer.addLayout(footer)

    state = {
        'draft': [],
        'tool': None,
        'finished': False,
        'editing': None,
        'drag_vertex': None,
        'strict': False,
        'mode': mode,
        'omitted': omitted[0],
    }

    def set_mode(selected, checked=True):
        if not checked:
            return
        state['mode'] = selected
        for option, act in mode_actions.items():
            act.setChecked(option == selected)

    def draw():
        if selected or local.isChecked() or state['strict'] or any(f['data']['action'] == 'Hard Preserve' for f in features):
            try:
                visible_zone = current_zone()
                image = thumb.copy()
                outside = pixels(stencil(visible_zone, bounds, (image_width, image_height)))[:, :, 3] > 0
                image_pixels = pixels(image)
                image_pixels[outside, :3] //= 2
                write_pixels(image, image_pixels)
            except ValueError:
                image = base_image.copy()
        else:
            image = base_image.copy()
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        def xy(point):
            return QPointF(point[0] * image_width / 1000, point[1] * image_height / 1000)

        effective = {}
        if selected:
            try:
                effective, overlaps, blocked = partition(features, area, current_zone())
                message = 'Strict Area · smaller areas take priority. One image for all.'
                if overlaps:
                    message += '\nOverlap: ' + '; '.join(overlaps[:3])
                    if len(overlaps)>3: message += f' (+{len(overlaps)-3})'
                if blocked:
                    message += '\nNo space left in '+', '.join('A'+str(n) for n in blocked)+'. Edit or remove these areas.'
                clipped=[features[i]['data']['area_id'] for i,g in effective.items() if g.isEmpty()
                         and features[i]['data']['area_id'] not in blocked and features[i]['data']['action']!='Hard Preserve']
                if clipped:
                    message += '\nExcluded by protection or local mask: '+', '.join('A'+str(n) for n in clipped)
                area_notice.setText(message)
                area_notice.setToolTip('\n'.join(overlaps))
            except ValueError as exc:
                area_notice.setText(str(exc))
            # Draw the actual non-overlapping polygons, including holes.
            for index, shape in effective.items():
                feature = features[index]
                if shape.isEmpty() or not feature.get('visible',True):
                    continue
                number = feature['data']['area_id']
                color = QColor(feature['data'].get('color',area_color(number)))
                fill = QColor(color); fill.setAlpha(42)
                path = geometry_path(shape, bounds, image_width, image_height)
                painter.fillPath(path, fill)
                painter.setPen(QPen(color, 3 if selection_list.currentRow()==index else 1.5))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawPath(path)
                draw_area_label(painter, shape, bounds, image_width, image_height, 'A'+str(number), color)
        for index, feature in enumerate(features):
            if not feature.get('visible', True):
                continue
            data = feature['data']
            if 'members' in data:
                group_color=_ACTION_COLORS['Hard Preserve'] if data['action']=='Hard Preserve' else data.get('color',area_color(index+1))
                draw_group(painter,data['members'],data['geometry_type'],QRectF(0,0,image_width,image_height),
                           group_color,'G'+str(index+1),selection_list.currentRow()==index)
                continue
            if data.get('area_id') and index in effective and not effective[index].isEmpty():
                continue
            color = QColor(_ACTION_COLORS.get(data['action'], '#7a7f87'))
            painter.setPen(QPen(color, 3 if selection_list.currentRow() == index else 2))
            points = data['points']
            if data.get('area_id'):
                if data['action']=='Hard Preserve' or index not in effective:
                    painter.drawPath(geometry_path(feature['shape'],bounds,image_width,image_height))
                continue
            if data['kind'] == 'line':
                if len(points) > 1:
                    painter.drawPolyline(QPolygonF([xy(point) for point in points]))
            elif len(points) >= 3:
                painter.drawPolygon(QPolygonF([xy(point) for point in points]))
            if data.get('geometry_type') == 'point' and points:
                center = xy(data.get('center', points[0]))
                painter.drawEllipse(center, 5, 5)

        painter.setPen(QPen(QColor('#dc7c24'), 3))
        for point in target:
            painter.drawEllipse(xy(point), 7, 7)

        if state['draft']:
            painter.setPen(QPen(QColor('#2167c5'), 2))
            draft_points = [xy(point) for point in state['draft']]
            if len(draft_points) > 1:
                painter.drawPolyline(QPolygonF(draft_points))
            for point in draft_points:
                painter.drawEllipse(point, 3, 3)
        painter.end()
        canvas.setPixmap(QPixmap.fromImage(image))
        count_label.setText(
            f'{len(features)} / {_MAX_FEATURES}' + (' groups · '+str(sum(len(f['data'].get('members',[None])) for f in features))+' parts' if any('members' in f['data'] for f in features) else '')
            + (' · limit reached' if len(features)>=_MAX_FEATURES else '')
            + (' · AI suggestions omitted' if state['omitted'] else '')
            + (' · AI review unavailable' if inspection_error else '')
        )
        count_label.setToolTip(inspection_error)

    def refresh_list(selected=None):
        current = selection_list.currentRow() if selected is None else selected
        # Assign distinct colors across the current A and G legend.
        reserved={f['data'].get('color') for f in features if f['data'].get('area_id')}
        available_colors=iter(c for c in AREA_COLORS if c not in reserved)
        for f in features:
            if 'members' in f['data']:f['data']['color']=next(available_colors)
        selection_list.clear()
        try:
            from .review_metrics import measure
            measured=features
            if selected:
                allocated, _, _ = partition(features, area)
                measured=[dict(f,shape=allocated[i]) if i in allocated and f['data']['action']!='Hard Preserve' else f
                          for i,f in enumerate(features)]
            measurements, metrics_text[0] = measure(measured, bounds, area, crs or p.crs)
        except Exception as error:
            measurements = ["Measurement unavailable"] * len(features)
            metrics_text[0] = str(error)
        for index, feature in enumerate(features):
            item = QListWidgetItem()
            row = _SelectionRow(
                feature, index, set_visible, edit_menu, delete_feature,
            )
            row.setToolTip(measurements[index])
            measurement_label = QLabel(measurements[index])
            measurement_label.setWordWrap(True)
            measurement_label.setStyleSheet("font-size:10px;color:#555")
            row.layout().itemAt(2).layout().addWidget(measurement_label)
            item.setSizeHint(row.sizeHint())
            selection_list.addItem(item)
            selection_list.setItemWidget(item, row)
        if features:
            selection_list.setCurrentRow(max(0, min(current, len(features) - 1)))
        draw()

    def set_visible(index, visible):
        if 0 <= index < len(features):
            features[index]['visible'] = visible
            draw()

    def delete_feature(index):
        if 0 <= index < len(features):
            if state['tool'] is not None: reset_drawing()
            features.pop(index)
            refresh_list(min(index, max(0, len(features) - 1)))

    def build_entry(points, tool, values, editing=None):
        label = values['name']
        is_line = tool == 'line' or (
            tool == 'freehand' and any(
                term in label.casefold()
                for term in ('path', 'road', 'trail', 'camino', 'sendero', 'carretera')
            )
        )
        geometry_type = tool
        if tool == 'point':
            center = points[0]
            points = point_ring(center, values['width'], bounds.width(), bounds.height())
            geometry_type = 'point'
        kind = 'line' if is_line else 'polygon'
        line_width = values['width'] if is_line else None
        shape = _shape_points(bounds, points, line_width)
        if editing is not None and features[editing]['data'].get('area_id') and state.get('area_ring') is not None:
            original=features[editing]['shape']
            polygons=[part.asPolygon() for part in polygon_parts(original)]
            part_index,ring_index=state['area_ring']
            vertices=[QgsPointXY(bounds.xMinimum()+v[0]*bounds.width()/1000,
                                bounds.yMaximum()-v[1]*bounds.height()/1000) for v in points]
            polygons[part_index][ring_index]=vertices+[vertices[0]]
            shape=G.fromMultiPolygonXY(polygons) if len(polygons)>1 else G.fromPolygonXY(polygons[0])
            if not shape.isGeosValid() or shape.isEmpty() or shape.area()<=0:
                raise ValueError('This edited ring creates an invalid area. Move the vertices or cancel.')
            points=geometry_regions(shape,bounds)[0][0]
        if not area.intersects(shape):
            raise ValueError('Selection must be inside the chosen area.')
        data = {
            'name': label,
            'action': values['action'],
            'operation': contract_operation(values['action']),
            'kind': kind,
            'points': points,
            'width': line_width,
            'detail': values['detail'],
            'geometry_type': geometry_type,
        }
        if geometry_type == 'point':
            data['center'] = list(center)
            data['radius'] = values['width']
        feature = {
            'shape': shape,
            'data': data,
            'source': 'Manual',
            'visible': True if editing is None else features[editing].get('visible', True),
            'route_guide': kind == 'line',
            'strict': False,
        }
        if editing is None:
            if len(features) >= _MAX_FEATURES:
                raise ValueError(f'Review supports up to {_MAX_FEATURES} selections.')
            features.append(feature)
            return len(features) - 1
        previous = features[editing]['data']
        if previous.get('area_id'):
            data['area_id'] = previous['area_id']
            data['color'] = previous.get('color',area_color(previous['area_id']))
            feature['source'] = 'Area'
        features[editing] = feature
        return editing

    def append_group(members,kind,values,editing=None):
        data,shape=group_data(members,kind,bounds,values)
        if editing is not None:data['color']=features[editing]['data'].get('color',area_color(editing+1))
        if not area.intersects(shape):raise ValueError('Selection must be inside the chosen area.')
        budget=[f['data'] for i,f in enumerate(features) if i!=editing]+[data]
        group_budget(budget)
        feature=dict(shape=shape,data=data,source='Manual',visible=True if editing is None else features[editing].get('visible',True),
                     route_guide=False,strict=False)
        if editing is None:
            if len(features)>=_MAX_FEATURES:raise ValueError(f'Review supports up to {_MAX_FEATURES} groups.')
            features.append(feature)
            return len(features)-1
        features[editing]=feature
        return editing

    def group_values(data):
        return dict(name=data['name'],action=data['action'],detail=data.get('detail',''),
                    width=data.get('radius') or data.get('width') or 6)

    def import_layer():
        from .vector_import import layers, traces, grouped_traces
        available_layers = layers()
        if not available_layers:
            QMessageBox.information(dialog, 'Import', 'Load a vector layer in QGIS first.')
            return
        chooser = QDialog(dialog)
        chooser.setWindowTitle('Import from QGIS layer')
        form = QFormLayout(chooser)
        layer_box = QComboBox()
        for layer in available_layers:
            layer_box.addItem(layer.name())
        form.addRow('Layer', layer_box)
        scope = QComboBox()
        scope.addItems(['Selected entities in QGIS', 'All entities in review area'])
        form.addRow('Import', scope)
        grouping = QComboBox()
        grouping.addItems(['Group with shared instructions (recommended)', 'Separate selection per geometry'])
        form.addRow('Selection mode',grouping)
        hint=QLabel(f'One group = up to {MAX_GROUP_MEMBERS} separate parts with shared instructions. Larger layers are split automatically. {MAX_GROUP_TOTAL_MEMBERS:,} grouped parts and {MAX_GROUP_TOTAL_VERTICES:,} grouped vertices per design. Maximum {_MAX_FEATURES} Review entries including numbered areas.')
        hint.setWordWrap(True)
        form.addRow(hint)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(chooser.accept)
        buttons.rejected.connect(chooser.reject)
        form.addRow(buttons)
        if not chooser.exec():
            return
        layer = available_layers[layer_box.currentIndex()]
        start = len(features)
        try:
            if start>=_MAX_FEATURES:raise ValueError(f'Review supports up to {_MAX_FEATURES} groups.')
            grouped=grouping.currentIndex()==0
            if grouped:
                used_parts,used_vertices=group_budget([f['data'] for f in features])
                tool,members=grouped_traces(layer,crs or p.crs,bounds,area,scope.currentIndex()==0,
                    min(MAX_GROUP_MEMBERS*(_MAX_FEATURES-start),MAX_GROUP_TOTAL_MEMBERS-used_parts),
                    MAX_GROUP_TOTAL_VERTICES-used_vertices)
                if not members:raise ValueError('No supported geometries in the review area.')
            else:
                items, skipped = traces(layer, crs or p.crs, bounds, area,
                                        scope.currentIndex() == 0, _MAX_FEATURES-start)
                if not items:
                    raise ValueError('No supported geometries in the review area. Polygon holes and complex outlines may be skipped.')
                if skipped and QMessageBox.question(dialog, 'Import',
                        f'{skipped} unsupported parts will be skipped. Continue?',
                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                    return
                tool=items[0][0]
            values = _selection_dialog(dialog, prompt, tool, {'data': {
                'name': layer.name()[:100], 'action': 'Add', 'kind': tool, 'width': 6}})
            if not values:return
            if grouped:
                chunks=[members[i:i+MAX_GROUP_MEMBERS] for i in range(0,len(members),MAX_GROUP_MEMBERS)]
                for i,chunk in enumerate(chunks,1):
                    props=dict(values)
                    if len(chunks)>1:props['name']=values['name'][:86]+f' · {i}/{len(chunks)}'
                    append_group(chunk,tool,props)
            else:
                for tool,points in items:build_entry(points,tool,values)
        except Exception as error:
            del features[start:]
            QMessageBox.warning(dialog, 'Import', str(error))
            return
        refresh_list(start)

    def save_draft(tool, points, editing=None):
        existing = features[editing] if editing is not None else None
        if existing and state.get('group_ring') is not None:
            data=existing['data'];i,j=state['group_ring']
            members=[[list(path) for path in member] for member in data['members']]
            members[i][j]=points
            try:append_group(members,data['geometry_type'],group_values(data),editing)
            except ValueError as error:
                QMessageBox.information(dialog,'Selection',str(error));return
            reset_drawing();refresh_list(editing);return
        values = _selection_dialog(dialog, prompt, tool, existing)
        if not values:
            return
        try:
            index = build_entry(points, tool, values, editing)
        except ValueError as error:
            QMessageBox.information(dialog, 'Selection', str(error))
            return
        reset_drawing()
        refresh_list(index)

    def reset_drawing():
        state.update(draft=[], tool=None, finished=False, editing=None, drag_vertex=None, area_ring=None,group_ring=None)
        canvas.on_click = None
        canvas.on_move = None
        canvas.on_release = None
        canvas.setCursor(Qt.CursorShape.OpenHandCursor if pan_button.isChecked() else Qt.CursorShape.CrossCursor)
        for widget in (drawing_status, undo_button, finish_button, cancel_draw_button):
            widget.setVisible(False)
        add_button.setEnabled(True)
        draw()

    def finish_drawing():
        points = list(state['draft'])
        tool = state['tool']
        editing = state['editing']
        minimum = 1 if tool == 'point' else 2 if tool == 'line' else 3
        if len(points) < minimum:
            QMessageBox.information(
                dialog, 'Selection',
                'Mark at least two points for a path or three corners for a polygon.',
            )
            return
        save_draft(tool, points, editing)

    def begin_add(tool, existing_index=None, area_ring=None,group_ring=None):
        if len(features) >= _MAX_FEATURES and existing_index is None:
            QMessageBox.information(dialog, 'Selections', f'Review supports up to {_MAX_FEATURES} selections.')
            return
        state.update(
            draft=[], tool=tool, finished=False, editing=existing_index,
            drag_vertex=None, area_ring=area_ring,group_ring=group_ring,
        )
        if existing_index is not None:
            data = features[existing_index]['data']
            state['tool'] = data.get('geometry_type', data['kind'])
            if group_ring is not None:
                i,j=group_ring
                state['draft']=[list(v) for v in data['members'][i][j]]
            elif area_ring is not None:
                part_index,ring_index=area_ring
                part=polygon_parts(features[existing_index]['shape'])[part_index]
                state['draft']=geometry_regions(part,bounds)[0][ring_index]
            elif state['tool'] == 'point':
                state['draft'] = [list(data['center'])]
            else:
                state['draft'] = [list(point) for point in data['points']]
            drawing_status.setText('Drag a vertex, then Finish')
        else:
            drawing_status.setText({
                'polygon': 'Click corners',
                'line': 'Click route points',
                'point': 'Click a location',
                'freehand': 'Draw on the image',
            }.get(tool, 'Draw on the image'))
        for widget in (drawing_status, undo_button, finish_button, cancel_draw_button):
            widget.setVisible(True)
        add_button.setEnabled(False)
        canvas.setCursor(Qt.CursorShape.CrossCursor)
        canvas.on_click = add_point
        canvas.on_move = move_point
        canvas.on_release = release_point
        draw()

    def add_point(event):
        point = canvas.source_position(event.pos())
        if point is None:
            return
        if state['editing'] is not None:
            draft = state['draft']
            distances = [
                math.hypot((point[0] - vertex[0]) * image_width / 1000,
                           (point[1] - vertex[1]) * image_height / 1000)
                for vertex in draft
            ]
            if distances and min(distances) <= 18:
                state['drag_vertex'] = distances.index(min(distances))
            return
        if state['tool'] == 'point':
            state['draft'] = [point]
            save_draft('point', list(state['draft']))
            return
        if len(state['draft']) < 128:
            state['draft'].append(point)
        draw()

    def move_point(event):
        point = canvas.source_position(event.pos())
        if point is None:
            return
        if state['drag_vertex'] is not None:
            state['draft'][state['drag_vertex']] = point
            draw()
            return
        if state['tool'] == 'freehand' and state['editing'] is None:
            if not state['draft']:
                state['draft'].append(point)
            elif math.hypot(
                (point[0] - state['draft'][-1][0]) * image_width / 1000,
                (point[1] - state['draft'][-1][1]) * image_height / 1000,
            ) >= 2.5 and len(state['draft']) < 128:
                state['draft'].append(point)
            draw()

    def release_point(event):
        if state['drag_vertex'] is not None:
            state['drag_vertex'] = None
            return
        if state['tool'] == 'freehand' and state['editing'] is None:
            finish_drawing()

    def undo_point():
        if state['draft']:
            state['draft'].pop()
            draw()

    def cancel_drawing():
        reset_drawing()

    undo_button.clicked.connect(undo_point)
    finish_button.clicked.connect(finish_drawing)
    cancel_draw_button.clicked.connect(cancel_drawing)

    def edit_properties(index):
        if not 0 <= index < len(features):
            return
        feature = features[index]
        tool = feature['data'].get('geometry_type', feature['data']['kind'])
        values = _selection_dialog(dialog, prompt, tool, feature)
        if not values:
            return
        try:
            data = dict(feature['data'])
            if 'members' in data:
                append_group(data['members'],data['geometry_type'],values,index)
                refresh_list(index);return
            if data['kind'] == 'line':
                data['width'] = values['width']
                shape = _shape_points(bounds, data['points'], data['width'])
            elif data.get('geometry_type') == 'point':
                data['radius'] = values['width']
                data['points'] = point_ring(
                    data['center'], values['width'], bounds.width(), bounds.height(),
                )
                shape = _shape_points(bounds, data['points'])
            else:
                shape = feature['shape']
            if not area.intersects(shape):
                raise ValueError('Selection must be inside the chosen area.')
            data.update({
                'name': values['name'],
                'action': values['action'],
                'operation': contract_operation(values['action']),
                'detail': values['detail'],
            })
            features[index] = {
                **feature,
                'shape': shape,
                'data': {
                    **data,
                },
            }
        except (TypeError, ValueError) as error:
            QMessageBox.information(dialog, 'Selection', str(error))
            return
        refresh_list(index)

    def edit_menu(index, button):
        if not 0 <= index < len(features):
            return
        menu = QMenu(button)
        geometry = menu.addAction('Edit geometry')
        properties = menu.addAction('Edit name or action')
        group=features[index]['data'].get('members')
        remove_member=menu.addAction('Remove a member') if group else None
        if group:geometry.setText('Edit member geometry')
        choice = menu.exec(button.mapToGlobal(button.rect().bottomLeft()))
        if group and choice is remove_member:
            n,ok=QInputDialog.getInt(dialog,'Remove member','Part number',1,1,len(group))
            if not ok:return
            if len(group)==1:delete_feature(index);return
            data=features[index]['data']
            try:append_group(group[:n-1]+group[n:],data['geometry_type'],group_values(data),index)
            except ValueError as error:QMessageBox.information(dialog,'Selection',str(error));return
            refresh_list(index);return
        if choice is geometry:
            f=features[index]
            if group:
                n,ok=QInputDialog.getInt(dialog,'Edit member','Part number',1,1,len(group))
                if not ok:return
                j=0
                if len(group[n-1])>1:
                    labels=['Exterior']+[f'Hole {k}' for k in range(1,len(group[n-1]))]
                    label,ok=QInputDialog.getItem(dialog,'Edit member','Choose ring',labels,0,False)
                    if not ok:return
                    j=labels.index(label)
                begin_add(f['data']['geometry_type'],index,group_ring=(n-1,j));return
            ring_selection=None
            if f['data'].get('area_id'):
                parts=polygon_parts(f['shape'])
                choices=[(j,k) for j,part in enumerate(parts) for k,_ in enumerate(part.asPolygon())]
                if len(choices)>1:
                    labels=[f'Part {j+1} · '+('Exterior' if k==0 else f'Hole {k}') for j,k in choices]
                    label,ok=QInputDialog.getItem(dialog,'Edit area','Choose polygon ring',labels,0,False)
                    if not ok:return
                    ring_selection=choices[labels.index(label)]
                else:ring_selection=(0,0)
            begin_add(f['data']['kind'],index,ring_selection)
        elif choice is properties:
            edit_properties(index)

    def current_zone():
        protected = [
            feature['shape'] for feature in features
            if feature['data']['action'] == 'Hard Preserve'
        ]
        return editable(scope(G(area), features, selected, local.isChecked()), protected)

    def cancel():
        dialog.reject()

    cancel_button.clicked.connect(cancel)
    def approve():
        try:
            if state['tool'] is not None:
                raise ValueError('Finish or cancel the current drawing first.')
            zone = current_zone()
            if selected:
                allocated, _, blocked = partition(features, area, zone)
                if blocked:
                    raise ValueError('No area remains for '+', '.join('A'+str(n) for n in blocked)+'. Edit or remove the overlapping areas.')
                if any(f['data'].get('long_detail') and not f['data'].get('detail') for f in features):
                    raise ValueError('Summarize each long area instruction (up to 400 characters).')
                area_guides(features, allocated, bounds)
            group_budget([f['data'] for f in features])
            from qgis.core import QgsPointXY
            for f in features:
                d=f['data']
                if f['source']!='Manual' or d['action'] in ('Preserve','Hard Preserve'): continue
                if 'members' in d:
                    check_editable(d['members'],d['geometry_type'],bounds,zone,d['name'])
                elif d.get('center'):
                    x,y=d['center']
                    if not zone.contains(QgsPointXY(bounds.xMinimum()+x*bounds.width()/1000,bounds.yMaximum()-y*bounds.height()/1000)):
                        raise ValueError('Place '+d['name']+' inside the editable area.')
                elif f['shape'].intersection(zone).area()<=0:
                    raise ValueError(d['name']+' is outside the editable area.')
        except ValueError as exc:
            QMessageBox.information(dialog,'Review',str(exc))
            return
        dialog.accept()
    local.toggled.connect(lambda _: draw())
    generate_button.clicked.connect(approve)
    selection_list.currentRowChanged.connect(lambda _: draw())
    strict_action.toggled.connect(lambda checked: state.update(strict=checked))
    strict_action.toggled.connect(lambda _: draw())

    def rebuild_routes():
        lines = [f for f in features if f.get('route_guide')
                 and f['data']['kind'] == 'line'
                 and f['data']['action'] in ('Add', 'Transform')]
        lines.sort(key=lambda f: (f.get('source') != 'Manual', f['data']['action'] != 'Add'))
        return ([f['data']['points'] for f in lines[:6]],
                lines[0]['data'].get('width') if lines else None)

    refresh_list()
    dialog.resize(
        min(available.width() - 30, image_width + 390) if available else image_width + 390,
        min(available.height() - 30, image_height + 145) if available else image_height + 145,
    )
    if not dialog.exec():
        return None

    try:
        zone = current_zone()
    except ValueError as error:
        QMessageBox.information(p.dock, 'Review', str(error))
        return None

    routes, corridor = rebuild_routes()
    manual = [f['data'] for f in features if f['source']=='Manual' and f['data']['action'] in ('Add','Transform','Remove')]
    if manual:
        target = []
        routes = [d['points'] for d in manual if d['kind']=='line' and d['action']!='Remove' and 'members' not in d][:6]
    if manual or selected:
        corridor = None
    route, extra_routes = (routes[0] if routes else []), routes[1:]
    visual = []
    payload_features = []
    allocated_guides = area_guides(features, partition(features, area, zone)[0], bounds) if selected else {}
    for index, feature in sorted(enumerate(features), key=lambda row: row[1].get('source') != 'Manual'):
        data = feature['data']
        action = data['action']
        item=dict(name=data['name'], operation=contract_operation(action),
                  kind=data['kind'], points=[list(v) for v in data['points']], width=data.get('width'))
        if 'members' in data:
            # Compact contract: no single representative polygon/line can
            # replace the actual members. The raster carries every footprint.
            item.pop('points',None)
            item.update(group_id=index+1,color=data['color'],members=data['members'],
                geometry_type=data['geometry_type'],action='Preserve' if action=='Hard Preserve' else action,
                hard=action=='Hard Preserve',instruction=data.get('detail','') or action+' '+data['name'])
            if action!='Hard Preserve':
                visual.append(dict(data,group_id=item['group_id'],color=item['color'],marker='G'+str(index+1)))
        elif feature['source']=='Manual' and action in ('Add','Transform','Remove'):
            item.update(action=action,marker=len(visual)+1)
            if data.get('center'): item['center']=data['center']
            visual.append(dict(data, marker=item['marker']))
            item['instruction']=data.get('detail','') or action+' '+data['name']
        elif index in allocated_guides:
            region=allocated_guides[index]
            # Each area has exactly one ID and one instruction. Exterior + holes
            # are the EFFECTIVE region; do not send the original overlapping outline.
            item.update(area_id=data['area_id'],action=action,points=region['points'],
                        regions=region['regions'],anchor=region['anchor'],color=region['color'])
            item['instruction']=data.get('detail','') or 'Use only the original brief for this numbered area.'
            visual.append(region)
        elif data.get('area_id') and action!='Hard Preserve':
            # Completely clipped by Hard Preserve or local-edit mode. Do not send
            # an instruction for an area with no editable pixels.
            continue
        else:
            item['instruction']=feature_instruction(data['name'], action, extra='' if action=='Hard Preserve' and data.get('area_id') else data.get('detail',''), integrate=not state['strict'])
        payload_features.append(item)

    return state['mode'], zone, dict(
        features=payload_features,
        target=target,
        route=route,
        branches=extra_routes,
        summary=str(info.get('summary', ''))[:360] if analyse and 'action' in info else '',
        corridor=corridor,
    ), visual, [G(f['shape']).intersection(area) for f in features if f['data']['action'] == 'Hard Preserve']
