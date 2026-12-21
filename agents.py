"""Two-step welcome, inline chat activation and module instructions."""
from qgis.PyQt.QtCore import Qt,QTimer,QUrl
from qgis.PyQt.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QLabel,QLineEdit,
 QPushButton,QFrame,QAbstractItemView,QDialog,QTextBrowser,QDialogButtonBox)
from qgis.PyQt.QtGui import QIcon,QPixmap,QPainter,QPen,QColor,QDesktopServices
from . import cloud,area_limits

FREE_CHECKOUT='https://buy.polar.sh/polar_cl_6lENnARL7m4Jj4cdS5qKXr6MeZYXTYawQbt3C3J31GB'
PLANS_URL='https://linkgeo.netlify.app/ai-designer/#plans'
PLAN_CARDS=(
 ('Free','€0 / month','1 image · 2K · up to 1 ha','3 AI Catalog tasks · 3 manual imports'),
 ('Pro','€15 / month','50 images · 2K · up to 25 ha','200 AI Catalog tasks · 50 manual imports'),
 ('Pro Plus','€23 / month','100 images · 2K or 4K · up to 25 ha','400 AI Catalog tasks · 100 manual imports'),
)

def open_link(url):
    return QDesktopServices.openUrl(QUrl(url))

def add_plan_options(p,layout):
    """Show service plans in Settings; pricing and upgrades live on LinkGeo."""
    heading=QLabel('<b>Choose your plan</b>')
    heading.setStyleSheet('font-size:16px;color:#214737;')
    layout.addWidget(heading)
    p.plan_cards=[]
    for name,price,images,catalog in PLAN_CARDS:
        card=QFrame()
        card.setObjectName('designerPlan')
        card.setStyleSheet('QFrame#designerPlan{background:#ffffff;border:1px solid #d5e5dc;border-radius:10px;}')
        column=QVBoxLayout(card)
        column.setContentsMargins(10,8,10,8)
        column.setSpacing(3)
        row=QHBoxLayout()
        label=QLabel('<b>'+name+'</b>')
        label.setStyleSheet('font-size:14px;color:#154934;')
        price_label=QLabel(price)
        price_label.setStyleSheet('font-size:13px;font-weight:600;color:#2b654d;')
        row.addWidget(label);row.addStretch();row.addWidget(price_label)
        column.addLayout(row)
        for text in (images,catalog):
            line=QLabel(text);line.setWordWrap(True)
            line.setStyleSheet('font-size:12px;color:#334e42;')
            column.addWidget(line)
        layout.addWidget(card)
        p.plan_cards.append(card)
    note=QLabel('All plans include Review, Before / After, Edit Design and Motion for generated designs. Monthly allowances reset each month. Annual Pro Plus: €250/year on LinkGeo.')
    note.setWordWrap(True)
    note.setStyleSheet('font-size:12px;color:#496256;')
    layout.addWidget(note)
    p.view_plans=QPushButton('View plans on LinkGeo ↗')
    p.view_plans.setObjectName('main')
    p.view_plans.setToolTip(PLANS_URL)
    p.view_plans.clicked.connect(lambda:open_link(PLANS_URL))
    layout.addWidget(p.view_plans)

def lock_icon():
 pm=QPixmap(40,40);pm.fill(Qt.GlobalColor.transparent)
 qp=QPainter(pm);qp.setRenderHint(QPainter.RenderHint.Antialiasing)
 qp.setPen(QPen(QColor('#53685f'),3));qp.drawRoundedRect(12,5,16,23,8,8)
 qp.setBrush(QColor('#53685f'));qp.drawRoundedRect(7,17,26,18,3,3)
 qp.setPen(QPen(QColor('white'),3));qp.drawLine(20,23,20,29);qp.end()
 return QIcon(pm)

def resolution_access(combo,plan,lock):
 plus=plan=='Pro Plus'
 if not plus:combo.setCurrentIndex(0)
 item=combo.model().item(1)
 item.setEnabled(plus)
 item.setIcon(QIcon() if plus else lock)
 item.setToolTip('4K · Pro Plus' if plus else 'Upgrade to Pro Plus to unlock 4K')
 combo.setToolTip('One credit per image at either resolution.' if plus else 'Free includes one 2K edit per month up to 100 × 100 m. Pro includes 2K. Upgrade to Pro Plus for 4K.')

MODULES = (
 ('🗺️  AI Designer Pro',
  '1. Load a visible aerial image in QGIS.\n'
  '2. Open Selections → Draw area or import a polygon → Save selection.\n'
  '3. Choose AI Designer Pro, write your prompt and press Send (↑).\n'
  '4. Check the area, source and output, then click Review crop.\n'
  '5. In Review, use + Add Selection to mark what to add, change, preserve or remove. Click Generate Design.\n'
  '6. Compare Before / After, or use Edit Design and History to create a new version.'),
 ('🧩  AI Designer Catalog',
  '1. Choose AI Designer Catalog to describe a layout, or click Import manually from catalog.\n'
  '2. For manual placement choose Import freely or Import to selection; choose an object.\n'
  '3. Place it on the map or in your saved area.\n'
  '4. Review the preview and click Apply, or Discard to cancel.'),
 ('🎬  AI Designer Motion',
  '1. Generate a design with AI Designer Pro.\n'
  '2. Open AI Designer Motion from the top bar.\n'
  '3. Add Route, click start, bends and destination, then Configure route (or import a line).\n'
  '4. Choose the object, quantity, speed, size and style. Click Save Route.\n'
  '5. Set the duration, press Play to preview and select Export to MP4 to save your video.'),
)

def show_modules(p):
 p.empty_chat.hide()
 p.feed.show()
 p.feed.stop_following()
 for title,body in MODULES:
  p.feed.append_message(body,heading=title,follow=False)
 p.feed.verticalScrollBar().setValue(0)

def enter_chat(p):
 p.editor_bar.show()
 p.engine.setCurrentIndex(0)
 p.pages.setCurrentIndex(0)
 p.feed.stop_following()
 QTimer.singleShot(0,lambda:p.feed.verticalScrollBar().setValue(0))
 if p.agent_plan in area_limits.PLANS:p.input.setFocus()
 else:p.agent_key.setFocus()

def set_plan(p,plan):
 plan=plan if plan in area_limits.PLANS else None
 previous=getattr(p,'agent_plan',None)
 resolution_access(p.image_size,plan,p.agent_lock)
 p.agent_plan=plan
 active=plan is not None
 item=p.engine.model().item(0)
 item.setEnabled(active)
 # Default to Pro on initial activation, without changing the chosen mode on usage refresh.
 if not active or previous is None:p.engine.setCurrentIndex(0)
 item.setIcon(QIcon() if active else p.agent_lock)
 item.setToolTip('Generate, enhance or remove' if active else 'Locked · Activate your license')
 p.engine.setToolTip('Switch agent' if active else 'Activate your Polar license to edit.')
 p.license_box.setVisible(not active)
 p.composer.setEnabled(active)
 for control in (p.save_map_button,p.selection_button,p.motion_button,p.catalog_remove_button,
                 p.free_button,p.fit_button,p.catalog_size_box,p.photo_tools,*p.catalog_tools):
  control.setEnabled(active)
 if not active:p.selection_window.hide()
 p.cards.setDragDropMode(QAbstractItemView.DragDropMode.DragOnly if active else QAbstractItemView.DragDropMode.NoDragDrop)
 p.cards.setDragEnabled(active)
 p.catalog_open_button.setText('Import manually from catalog' if active else 'Browse free catalog')
 p.area_limit_label.setText(area_limits.label(plan))

def setup(p,chat):
 # A compact activation card inside the chat; there is no intermediate agent page.
 box=p.license_box=QFrame()
 box.setObjectName('licenseCard')
 box.setStyleSheet('QFrame#licenseCard{background:#eff6f1;border:1px solid #d5e5dc;border-radius:12px;}')
 form=QVBoxLayout(box)
 form.setContentsMargins(8,5,8,5)
 form.setSpacing(3)
 heading=QLabel('<b>Activate your license</b>')
 heading.setWordWrap(True)
 p.get_license=QPushButton('Get your free license')
 p.get_license.setToolTip('Get a free AI Designer license from Polar')
 p.get_license.clicked.connect(lambda:open_link(FREE_CHECKOUT))
 p.get_license.setStyleSheet('QPushButton{padding:3px 7px;font-size:12px;}')
 title_row=QHBoxLayout()
 title_row.setContentsMargins(0,0,0,0)
 title_row.setSpacing(5)
 title_row.addWidget(heading,1);title_row.addWidget(p.get_license)
 form.addLayout(title_row)
 hint=QLabel('Enter your Polar key below. Browse Catalog without a key.')
 hint.setWordWrap(True)
 hint.setStyleSheet('font-size:12px;color:#496256;')
 form.addWidget(hint)
 p.agent_key=QLineEdit()
 p.agent_key.setEchoMode(QLineEdit.EchoMode.Password)
 p.agent_key.setPlaceholderText('Enter your license key')
 p.agent_key.setText(p.keyfield.text())
 p.agent_key.textChanged.connect(p.keyfield.setText)
 p.keyfield.textChanged.connect(p.agent_key.setText)
 p.agent_continue=QPushButton('Activate')
 p.agent_continue.setObjectName('main')
 row=QHBoxLayout()
 row.addWidget(p.agent_key,1);row.addWidget(p.agent_continue)
 form.addLayout(row)
 p.agent_status=QLabel('')
 p.agent_status.setTextFormat(Qt.TextFormat.PlainText)
 p.agent_status.setWordWrap(True)
 p.agent_status.setStyleSheet('font-size:12px;color:#963d25;')
 p.agent_status.hide()
 form.addWidget(p.agent_status)
 p.agent_key.textChanged.connect(lambda _:p.agent_status.hide())
 chat.insertWidget(chat.indexOf(p.composer),box)
 p.agent_lock=lock_icon()
 set_plan(p,None)
 def activate():
  if not p.agent_continue.isEnabled():return
  p.agent_continue.setEnabled(False);p.agent_continue.setText('Checking…')
  try:
   cloud.check(p)
   if p.agent_plan not in area_limits.PLANS:
    raise ValueError('This license does not include an active Designer plan.')
   p.agent_status.hide()
   p.input.setFocus()
  except Exception as e:
   p.agent_status.setText(str(e));p.agent_status.show()
  finally:
   p.agent_continue.setEnabled(True);p.agent_continue.setText('Activate')
 p.agent_continue.clicked.connect(activate)
 p.agent_key.returnPressed.connect(activate)
 show_modules(p)

def show_instructions(p):
 dialog=QDialog(p.dock)
 dialog.setWindowTitle('AI Designer · Instructions')
 dialog.resize(600,680)
 layout=QVBoxLayout(dialog)
 browser=QTextBrowser()
 browser.setOpenExternalLinks(True)
 browser.setHtml("""<html><body style="font-family:sans-serif;color:#203e31;">
 <h2>Getting started</h2>
 <ol><li>Click <b>Start editing</b> to open the chat.</li>
 <li>Activate your Polar license in the chat or Settings.</li>
 <li>AI Designer Pro is selected by default. Switch to Catalog when you want to place catalog objects; open Motion from the top bar after generating a design.</li></ol>
 <h3>Save a design area</h3>
 <ol><li>Open <b>Selections</b>.</li>
 <li>Choose a drawing mode and click <b>Draw area</b>. Finish the shape (Finish area), or select a polygon in QGIS.</li>
 <li>Click <b>Save selection</b> and name the area. Alternatively use <b>Import area from layer…</b> for selected or all polygons, or Save current as… for the current area.</li>
 <li>Ctrl/Shift-click to choose saved areas, then click <b>Use selected</b>. Toggle outlines independently.</li></ol>
 <p><b>Area limits:</b> Free (Trial) 100 × 100 m / 1 ha (10,000 m²); Pro and Pro Plus 500 × 500 m / 25 ha. The full extent of multiple active areas must fit the limit. Oversized selections are rejected before saving. No credit is spent.</p>
 <h3>🗺️ AI Designer Pro</h3>
 <ol><li>Load a visible aerial raster and save a site using Selections.</li>
 <li>Select AI Designer Pro. Choose Auto, Generate, Enhance or Remove and specify the desired changes in the prompt. Refer to numbered areas, e.g. park in Area 1, parking only in Area 2. Press Send (↑).</li>
 <li>Confirm the area, source, output and site review mode; click <b>Review crop</b>. Free and Pro use 2K; Pro Plus also includes 4K. The crop must fit the plan.</li>
 <li>In Review, click <b>+ Add Selection</b> to draw or import polygons, paths or points. Name each element and assign Add, Preserve, Hard Preserve, Transform or Remove. Use Measurements to check footprints. Hard Preserve restores original protected pixels locally.</li>
 <li>Check each selection and its instructions. Click <b>Generate Design</b>. One image credit per generated version. Spatial guides improve placement but the generative model may deviate from requested footprints.</li>
 <li>Use <b>Before / After</b> to compare the result. To refine it, click Edit Design, write another prompt and mark the changes in Review. Edits default to editing marked shapes only. The local versions share the same grid and one map layer.</li>
 <li>Use <b>History</b> to restore, compare or delete versions; New design exits the edit session. Keep AI_Designer_outputs with your project.</li></ol>
 <p>Review supports up to 40 entries; imported features can be grouped (500 parts per group, up to 4,000 grouped parts per composition).</p>
 <h3>🧩 AI Designer Catalog</h3>
 <ol><li>Choose AI Designer Catalog in the chat and describe a layout, or click <b>Import manually from catalog</b> to browse ready-made objects.</li>
 <li>For manual placement choose <b>Import freely</b> or <b>Import to selection</b>. Search in English or Spanish; right-click to favorite.</li>
 <li>Choose editable objects or illustrative aerial scenes. Set size and rotation for individual objects. Place freely on the map or within your saved selection.</li>
 <li>Review the preview, then click <b>Apply</b> or Discard.</li></ol>
 <p>For solar designs, choose PV module for individual panels or fill a selection; use Solar power estate for large fields. For ground, keep the original surface, match the composition or browse surfaces. A ground-only change does not spend a design task. Photographic details are not individual vector objects.</p>
 <h3>🎬 AI Designer Motion</h3>
 <ol><li>Generate a design and open <b>AI Designer Motion</b> from the top bar.</li>
 <li>Click <b>Add Route</b>, mark start, bends and destination, then click <b>Configure route →</b>. Alternatively import lines from a QGIS layer.</li>
 <li>Choose the object, count, speed, spacing, size, timing, behavior and Artistic or Realistic style. Click <b>Save Route</b>. Double-click a route to edit it. More contains start/end tools, duplicate, reverse, session saving and route export.</li>
 <li>Set the duration, press <b>Play</b>, Pause or scrub the timeline to preview.</li>
 <li>Click <b>Export to MP4</b> and choose the output settings. FFmpeg with libx264 is required; if missing, follow the installation dialog (on Windows: <code>winget install --id Gyan.FFmpeg -e</code>) and restart QGIS, or use More → Configure FFmpeg.</li></ol>
 <p>Motion is authorized by your license and rendered locally without OpenAI or image credits. It is a conceptual illustration rather than a traffic simulation.</p>
 <h3>Credits and files</h3>
 <p>AI image generation and optional site analysis transmit the selected map crop, mask or preview and prompt to LinkGeo and OpenAI. Polar verifies your license. Local Review, history, measurements, comparison and Motion rendering do not use image credits. Catalog preview reservations expire in 15 minutes. Keep your local design history folder with the project.</p>
 <p>Free: 1 image, 3 AI Catalog tasks, 3 manual imports, 10 AI requests/month. Pro: 50 images, 200 AI Catalog tasks, 50 manual imports, 500 AI requests/month. Pro Plus: 100 images, 400 AI Catalog tasks, 100 manual imports, 1,000 AI requests/month. AI requests include chat/clarification and site-analysis calls. Review edits, measurements, comparison and local animation use no extra image credits. Use Save Map and retain the data folder.</p>
 </body></html>""")
 layout.addWidget(browser,1)
 buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
 buttons.rejected.connect(dialog.reject)
 layout.addWidget(buttons)
 dialog.exec()
