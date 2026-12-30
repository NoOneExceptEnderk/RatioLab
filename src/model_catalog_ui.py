# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Visual family selection. Browsing never changes the working document."""
from copy import deepcopy
from functools import lru_cache
from gi.repository import Gtk, Gdk, Graphene, Pango
from geometry import FAMILIES, VARIANTS, catalog_variants, editor_defaults
from parallel_multistage import tooth_type
from app_paths import resource_path
from ui_language import translate
import gui_workflow


@lru_cache(maxsize=len(FAMILIES))
def _texture(family):
    # GDK's native PNG decoder also works in the frozen runtime without glycin.
    return Gdk.Texture.new_from_filename(str(resource_path(f'model-catalog/{family}-matte.png')))


def catalog_image(app, family):
    texture = _texture(family)
    width, height = texture.get_width(), texture.get_height()
    # Graphene takes columns; leave alpha untouched for the viewport background.
    rows = app.canvas.finish_matrix
    values = [v for column in zip(*rows) for v in (*column, 0.)] + [0., 0., 0., 1.]
    snapshot = Gtk.Snapshot()
    snapshot.push_color_matrix(Graphene.Matrix().init_from_float(values), Graphene.Vec4().init(0, 0, 0, 0))
    texture.snapshot(snapshot, width, height)
    snapshot.pop()
    return snapshot.to_paintable(Graphene.Size().init(width, height))


def sync_thumbnail(app):
    # The sidebar is built before Preview3D. apply_theme supplies the first finish.
    if not hasattr(app, 'canvas') or app.canvas.finish_matrix is None:
        return
    family = list(FAMILIES)[app.selector.get_selected()]
    app.catalog_picture.set_paintable(catalog_image(app, family))


def double_style(family, values):
    # Older drafts may record only the groove width. The face gear is the
    # only pair whose default groove width is zero.
    gap = values.get('gap', 0 if family == 'face' else 1)
    return values.get('double_style', 'joined' if gap == 0 else 'separated')


def apply_selection(app, family, variant, options=None):
    if app.busy:
        return
    app.remember()
    values = deepcopy(app.values.get(family, editor_defaults(family)))
    values.update(options or {})
    if variant is not None:
        values['variant'] = variant
    if family == 'double':
        values['double_style'] = variant
    if family == 'wolfrom' and variant == 'double' and values.get('double_style') == 'separated' and values.get('gap') == 0:
        values.pop('gap')
    if family == 'face' and variant == 'double_helical' and values.get('double_style') == 'separated' and values.get('gap', 0) <= 0:
        values['gap'] = max(values.get('module', 2), getattr(app, 'face_groove_draft', 4.))
        app.raw_edits.get(family, {}).pop('gap', None)
    if family == 'parallel':
        from parallel_multistage import VARIANTS as multistage
        if variant in multistage:
            values.update(bearing_mode='manual', hardware_mode='none')
    if family == app.family and values == app.values.get(family):
        return
    app.values[family] = values
    app.building = True
    app.selector.set_selected(list(FAMILIES).index(family))
    app.family = family
    app.building = False
    app.make_fields()


class Catalog:
    def __init__(self, app, action=None):
        self.app = app
        self.family = app.family
        self.variant = None
        self.extra = {}
        self.window = Gtk.Window(application=app, transient_for=app.stage_ui.parent_window(), modal=True,
                                 title='Model catalog', default_width=970, default_height=660,
                                 css_classes=['reducers', 'model-catalog'])
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        for setter in (root.set_margin_start,root.set_margin_end,root.set_margin_top,root.set_margin_bottom):
            setter(18)
        self.window.set_child(root)
        from stage_ui import button
        if app.stage_ui.multiple and action is None:
            row = Gtk.Box(spacing=8)
            label = f'Stage {app.stage_ui.active+1} of {len(app.stage_ui.rows)} · {gui_workflow.CATALOG[app.family][0]}'
            row.append(Gtk.Label(label=label, xalign=0, wrap=True, width_chars=1, hexpand=True))
            self.arrange = button('Arrange stages', self.open_arranger)
            self.remove = button('Remove stage', self.remove_stage)
            row.append(self.arrange)
            row.append(self.remove)
            root.append(row)
        header = Gtk.Box(spacing=12)
        header.append(Gtk.Label(label='Model catalog', xalign=0, hexpand=True, css_classes=['step-title']))
        close = Gtk.Button(label='×', tooltip_text='Close')
        close.connect('clicked',lambda *_: self.window.close())
        header.append(close)
        for setter in (header.set_margin_start,header.set_margin_end,header.set_margin_top,header.set_margin_bottom):setter(12)
        handle=Gtk.WindowHandle();handle.set_child(header);self.window.set_titlebar(handle)
        self.search = Gtk.SearchEntry(placeholder_text='Search models…', hexpand=True)
        root.append(self.search)
        self.empty=Gtk.Label(label='No matching models.',visible=False,css_classes=['muted'])
        root.append(self.empty)
        content = Gtk.Box(spacing=18, vexpand=True);root.append(content)
        scroll = Gtk.ScrolledWindow(hexpand=True, vexpand=True,
                                   hscrollbar_policy=Gtk.PolicyType.NEVER, min_content_width=380)
        content.append(scroll)
        self.grid = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE,
                                min_children_per_line=3,max_children_per_line=3,homogeneous=True,
                                row_spacing=10,column_spacing=10, valign=Gtk.Align.START)
        scroll.set_child(self.grid)
        self.cards={}
        for family in FAMILIES:
            label=gui_workflow.CATALOG[family][0]
            card=Gtk.Button(css_classes=['catalog-card'])
            box=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=8)
            image=Gtk.Picture.new_for_paintable(catalog_image(self.app, family))
            image.set_can_shrink(True);image.set_content_fit(Gtk.ContentFit.CONTAIN)
            image.set_size_request(-1,100);box.append(image)
            caption=Gtk.Label(label=label,wrap=True,wrap_mode=Pango.WrapMode.WORD_CHAR,
                              xalign=0,max_width_chars=20,width_chars=1)
            box.append(caption);card.set_child(box)
            card.connect('clicked',lambda _, key=family:self.choose(key))
            self.grid.insert(card,-1);self.cards[family]=card
        self.detail=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=12)
        self.detail.set_size_request(260,-1)
        detailscroll=Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, min_content_width=260)
        detailscroll.set_hexpand(False)
        detailscroll.set_child(self.detail);content.append(detailscroll)
        footer=Gtk.Box(spacing=8)
        self.reason=Gtk.Label(xalign=0,hexpand=True,width_chars=1,wrap=True,css_classes=['muted'])
        footer.append(self.reason)
        cancel=Gtk.Button(label='Cancel');cancel.connect('clicked',lambda *_:self.window.close())
        footer.append(cancel)
        self.add = button('Add stage', lambda: self.open_arranger(self.draft()))
        footer.append(self.add)
        self.apply=Gtk.Button(label='Replace stage' if app.stage_ui.multiple else 'Use model',css_classes=['primary'])
        self.apply.connect('clicked',self.commit);footer.append(self.apply);root.append(footer)
        if action:
            self.apply.set_visible(action == 'replace')
            self.add.set_visible(action == 'add')
            if action == 'add':
                self.add.add_css_class('primary')
        self.search.connect('search-changed',lambda *_:self.filter())
        keys=Gtk.EventControllerKey()
        keys.connect('key-pressed',lambda _,key,*args:self.window.close() or True if key==Gdk.KEY_Escape else False)
        self.window.add_controller(keys)
        self.window.connect('close-request',lambda *_:self.closed())
        self.choose(self.family)

    def closed(self):
        self.app.model_catalog=None
        return False

    def filter(self):
        query=self.search.get_text().strip().casefold()
        language=self.app.language.language
        for family,card in self.cards.items():
            label,description=gui_workflow.CATALOG[family]
            card.get_parent().set_visible(query in (translate(label,language)+' '+label+' '+family+' '+description).casefold())
        self.empty.set_visible(not any(card.get_parent().get_visible() for card in self.cards.values()))

    def choose(self,family,variant=None):
        if family!=self.family or not self.extra:
            self.extra=deepcopy(self.app.values.get(family,editor_defaults(family)))
        self.family=family
        variants = catalog_variants(family)
        self.variant = variant or self.extra.get('variant', next(iter(variants), None))
        if family in ('planetary', 'parallel'):
            # Translate the saved construction only in this uncommitted draft.
            self.variant = tooth_type(self.variant)
        child=self.detail.get_first_child()
        while child:
            following=child.get_next_sibling();self.detail.remove(child);child=following
        for key,card in self.cards.items():
            if key==family:card.add_css_class('selected')
            else:card.remove_css_class('selected')
        image=Gtk.Picture.new_for_paintable(catalog_image(self.app, family))
        image.set_can_shrink(True);image.set_content_fit(Gtk.ContentFit.CONTAIN)
        image.set_size_request(-1,160);self.detail.append(image)
        label,description=gui_workflow.CATALOG[family]
        self.detail.append(Gtk.Label(label=label,xalign=0,wrap=True,max_width_chars=28,css_classes=['step-title']))
        self.detail.append(Gtk.Label(label=description,xalign=0,wrap=True,max_width_chars=28,css_classes=['muted']))
        specs = []
        if variants:
            title = 'Tooth type' if family in ('planetary', 'parallel') else 'Variant'
            specs.append(dict(label=title, value=self.variant,
                              choices=[dict(value=k, label=v) for k, v in variants.items()]))
        self.selectors=[]
        if family=='differential':
            from differential_wrist import CONFIGURATIONS
            specs.append(dict(key='configuration',label='Configuration',value=self.extra.get('configuration','wrist'),choices=[dict(value=k,label=v) for k,v in CONFIGURATIONS.items()]))
        if family!='double' and self.variant in ('double','double_helical'):
            from geometry import DOUBLE_STYLES
            if family=='wolfrom':
                self.extra.setdefault('double_style','joined')
            specs.append(dict(key='double_style', label='Double helix construction',
                              value=double_style(family, self.extra),
                              choices=[dict(value=k, label=v) for k, v in DOUBLE_STYLES.items()]))
        for spec in specs:
            self.detail.append(Gtk.Label(label=spec['label'],xalign=0,css_classes=['field-label']))
            control=gui_workflow.choice_dropdown([c['label'] for c in spec['choices']])
            keys=[c['value'] for c in spec['choices']]
            control.set_selected(keys.index(spec['value']))
            def changed(widget,_,keys=keys,key=spec.get('key','variant')):
                value=keys[widget.get_selected()]
                if key in ('configuration','double_style'):
                    self.extra[key]=value
                    self.choose(self.family,self.variant)
                else:self.choose(self.family,value)
            control.connect('notify::selected',changed)
            self.detail.append(control);self.selectors.append(control)
        if not specs:self.detail.append(Gtk.Label(label='Standard',xalign=0,css_classes=['muted']))
        self.check_actions()
        self.app.language.refresh()

    def draft(self):
        values = deepcopy(self.extra)
        if self.variant is not None:
            values['variant'] = self.variant
        return dict(family=self.family, parameters=values, angle=0)

    def check_actions(self):
        import stage_chain
        ui = self.app.stage_ui
        reason = ''
        try:
            stage_chain.drafts([self.draft()])
        except ValueError as error:
            reason = str(error)
        self.apply.set_sensitive(not ui.multiple or not reason)
        try:
            if not self.app.design:
                raise ValueError('Correct the current model before adding a stage.')
            rows = stage_chain.drafts(ui.current())
            if len(rows) == stage_chain.MAX_STAGES:
                reason = 'A transmission supports at most four stages.'
        except ValueError as error:
            reason = str(error)
        self.add.set_sensitive(not reason)
        self.reason.set_text(reason or 'Choose a model, then its variants.')

    def open_arranger(self, new=None):
        from stage_ui import Arranger
        ui = self.app.stage_ui
        if not ui.ready():
            self.reason.set_text('Correct the current model before editing stages.')
            return
        self.window.close()
        Arranger(ui, new)

    def remove_stage(self):
        ui = self.app.stage_ui
        try:
            ui.apply('remove', min(ui.active, len(ui.rows)-2), index=ui.active)
        except ValueError as error:
            self.reason.set_text(str(error))
            return
        self.window.close()

    def commit(self,*_):
        ui = self.app.stage_ui
        if ui.multiple or (ui.rows and self.family == self.app.family and self.add.get_sensitive()):
            try:
                draft = self.draft()
                old = ui.rows[ui.active]
                draft['angle'] = old['angle']
                if draft['family'] == old['family']:
                    selected = draft['parameters']
                    draft['parameters'] = deepcopy(old['parameters'])
                    for key in ('variant', 'double_style'):
                        if key in selected and selected[key] != self.app.values[self.family].get(key):
                            draft['parameters'][key] = selected[key]
                ui.apply('replace', ui.active, index=ui.active, stage=draft)
            except ValueError as error:
                self.reason.set_text(str(error))
                return
            self.window.close()
            return
        if ui.rows:
            ui.leave_single()
        apply_selection(self.app,self.family,self.variant,{key:value for key,value in self.extra.items() if key in ('configuration','double_style')})
        self.window.close()


def show(app, action=None):
    if app.busy:return
    current=getattr(app,'model_catalog',None)
    if current is None:
        current=app.model_catalog=Catalog(app, action)
    current.window.present()
    current.search.grab_focus()


def sync_header(app, values=None):
    family=list(FAMILIES)[app.selector.get_selected()]
    values=values if values is not None else app.values.get(family,editor_defaults(family))
    variant=values.get('variant',next(iter(VARIANTS.get(family,{})),None))
    parts=[]
    if family=='parallel':
        from parallel_multistage import selectors
        count=3 if variant.startswith('three_stage') else 2 if variant.startswith('two_stage') else 1
        teeth=selectors(variant)[1]
        parts=[f"{count} {'stage' if count==1 else 'stages'}",next(c['label'] for c in teeth['choices'] if c['value']==variant)]
    elif variant is not None:
        parts=[VARIANTS[family][variant]]
    if 'configuration' in values and family=='differential':
        from differential_wrist import CONFIGURATIONS
        parts.append(CONFIGURATIONS[values['configuration']])
    if family!='double' and variant in ('double','two_stage_double','three_stage_double','double_helical'):
        from geometry import DOUBLE_STYLES
        parts.append(DOUBLE_STYLES[double_style(family, values)])
    app.catalog_caption.set_text(gui_workflow.CATALOG[family][0])
    app.catalog_summary.set_text(' · '.join(parts) or 'Standard')
    sync_thumbnail(app)
    app.catalog_button.set_sensitive(app.selector.get_sensitive())


def install(app,container):
    # Keep the canonical selection model for project/history restore and existing
    # consumers; the visible control opens the visual catalog instead.
    app.selector.set_visible(False)
    app.catalog_button=Gtk.Button(css_classes=['catalog-opener'])
    box=Gtk.Box(spacing=9)
    # Keep the same 50 x 44 frame in every language; the picture's aspect
    # ratio must not compete with the translated caption for header width.
    frame=Gtk.Overlay(css_classes=['catalog-thumbnail'],valign=Gtk.Align.CENTER)
    frame.set_size_request(50,44)
    app.catalog_picture=Gtk.Picture(can_shrink=True,content_fit=Gtk.ContentFit.CONTAIN)
    frame.add_overlay(app.catalog_picture)
    box.append(frame)
    copy=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=4,hexpand=True)
    app.catalog_caption=Gtk.Label(xalign=0,hexpand=True,wrap=True,width_chars=1,
                                 wrap_mode=Pango.WrapMode.WORD_CHAR,css_classes=['catalog-name'])
    app.catalog_summary=Gtk.Label(xalign=0,wrap=True,width_chars=1,wrap_mode=Pango.WrapMode.WORD_CHAR,css_classes=['catalog-summary'])
    copy.append(app.catalog_caption);copy.append(app.catalog_summary)
    box.append(copy)
    from workspace_ui import workspace_glyph
    symbol=Gtk.Box(valign=Gtk.Align.CENTER,css_classes=['catalog-grid-symbol'])
    glyph=workspace_glyph('layout-grid',symbol)
    glyph.set_content_width(15);glyph.set_content_height(15)
    symbol.append(glyph);box.append(symbol)
    app.catalog_button.set_child(box)
    app.model_dimensions_heading=app.catalog_caption
    from parameter_help_ui import controller
    binding=controller(app).bind_section(app.catalog_caption,copy,control=app.catalog_button)
    app.model_dimensions_heading_row=binding.row
    binding.row.remove(binding.button)
    container.append(app.catalog_button)
    app.catalog_button.set_tooltip_text(None)
    app.catalog_button.connect('clicked',lambda *_:show(app))
    def sync(*_):sync_header(app)
    app.selector.connect('notify::selected',sync)
    app.selector.connect('notify::sensitive',sync)
    sync()
