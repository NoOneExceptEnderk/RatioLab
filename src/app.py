#!/usr/bin/python3
# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""GTK 4 desktop companion with a local 3D preview and automatic geometry refresh."""
from parallel_multistage import VARIANTS as PARALLEL_MULTISTAGE_VARIANTS
import json
from copy import copy, deepcopy
from pathlib import Path
from datetime import datetime
import threading
import traceback
import sys
from concurrent.futures import CancelledError
import app_paths
app_paths.prepare_native_runtime()
app_paths.prepare_application_identity()
import gi
gi.require_version('Gtk','4.0')
from gi.repository import Gtk, GLib, Gdk, Gio
app_paths.require_gtk_version(Gtk)
from geometry import FAMILIES,SPECS,VARIANTS,INTEGER,get_specs,editor_defaults,generate,is_double,DOUBLE_STYLES,HARMONIC_OUTPUTS
from connection import Client,connect_or_launch
import fusion_connection
from preview3d import Preview3D
import preview3d
from geometry_refresh import LatestOnly,Request
from catalog import BEARINGS,MODES,FITS,SUPPORTED
import bom
import stl_export
import cad_export
import profile_export
import package_export
import io_controls
import motion_controls
from motion import SPEED_KEYS, same_geometry, update_operating_rates
import gui_workflow
import result_controls
from export_feedback import ExportResult
import workspace_ui
from project_ui import ProjectActions
from kinematics import options as io_options,default as io_default,TRIPLES as IO_TRIPLES
import hardware_catalog as hw

BASE=app_paths.SOURCE_ROOT
GLib.set_prgname(app_paths.APP_ID)
GLib.set_application_name('RatioLab')
GENERATED=app_paths.default_output_dir()
LABELS=[gui_workflow.CATALOG.get(key,(label,''))[0] for key,label in FAMILIES.items()]


def prepare_geometry(request,current):
    """Pure CPU work: request-owned values, shared existing geometry/scene code."""
    if not current():return None
    from rust_geometry import control_scope
    class Superseded(Exception):pass
    def check():
        if not current():raise Superseded()
    try:
        with control_scope(check):
            quality=getattr(request,'quality',None)
            if getattr(request, 'stages', None):
                import stage_chain
                design = stage_chain.generate(request.stages, quality=quality)
            else:
                design=generate(request.family,deepcopy(request.values),**({'quality':quality} if quality else {}))
            check()
            scene=preview3d.build_scene(design,*request.view_flags,frame_explosion=True)
            check()
            return design,scene
    except Superseded:return None

class ReducerApp(ProjectActions, Gtk.Application):
    def __init__(self):
        super().__init__(application_id=app_paths.APP_ID, flags=Gio.ApplicationFlags.HANDLES_OPEN)
        self.quality={};self.values={};self.design=None;self.family='parallel';self.busy=False;self.pending=0;self.building=False;self.variant_model_family=None;self.last_valid_family=None;self.connected=False;self.fusion_connected=False
    def do_open(self, files, n_files, hint):
        if not hasattr(self, 'win'):
            self.do_activate()
        if not self.project_alive:
            return
        self.win.present()
        # A cold launch reaches do_open before GTK's first idle. Let the
        # normal modal queue hold all paths behind any recovery prompts.
        if self.recovery_idle and not (self.project_dialog or self.busy or self._protecting):
            GLib.source_remove(self.recovery_idle)
            self.offer_recovery()
        for file in files:
            path = file.get_path()
            if path:
                self.request_open(path)
            else:
                self.status_text('No local project file selected. The document is unchanged.')

    def do_activate(self):
        if hasattr(self,'win'):
            # A late activation must not remap a workspace after teardown.
            if not getattr(self,'project_alive',False):return
            # Launching RatioLab returns to the workspace. The optional model
            # catalog may still be open from an earlier activation.
            catalog=getattr(self,'model_catalog',None)
            if catalog is not None:catalog.window.close()
            self.win.present()
            return
        self.BASE=BASE;self.output_dir=GENERATED;self.file_buttons=[];self.reset_values=None
        self.output_dir=app_paths.saved_output_dir(legacy_root=BASE)
        self.workspace_preferences = app_paths.ui_preferences(app_paths.load_preferences(legacy_root=BASE))
        self.families = FAMILIES
        workspace_ui.build(self, LABELS)
        from tooth_tip_ui import Controller as ToothTips
        self.tooth_tips = ToothTips(self)
        from empty_fields import Controller as EmptyFields
        self.empty_fields=EmptyFields(self)
        from field_correction_ui import Controller as FieldCorrection
        self.field_correction = FieldCorrection(self)
        from language_ui import Controller as Language
        self.language = Language(self)
        from stage_ui import Controller as StageController
        self.stage_ui = StageController(self)
        if hasattr(self, 'parameter_help'):
            self.parameter_help.refresh_language()
        self.canvas.zoom_speed = self.workspace_preferences['zoom_speed']
        self.canvas.rotation_speed = self.workspace_preferences['rotation_speed']
        self.canvas.invert_zoom = self.workspace_preferences['invert_zoom']
        self._geometry_waiting=False
        self.geometry_worker=LatestOnly(prepare_geometry,
            lambda callback,*args:GLib.idle_add(callback,*args,priority=GLib.PRIORITY_DEFAULT),
            self.geometry_completed)
        self.win.connect('unrealize',lambda *_:self.geometry_worker.close())
        self.make_fields()
        self.update_playback_bar()
        self.init_projects()
        if self.design:self.components.refreshed(self.design)
        if self.design:self.gear_measurement.refreshed(self.design)
        if self.design:self.backlash.refreshed(self.design)
        self.workspace_plane.open()
        self.win.present()
        self.updates.start()
        GLib.timeout_add(500, self.check_graphics)
    def select_view(self,name):
        self.canvas.view(name)
    def on_view_changed(self,canvas,name):
        for key,button in self.view_buttons.items():button.set_active(key==name)
    def connect_cad(self):
        try:result=connect_or_launch(self.output_dir)
        except Exception:
            GLib.idle_add(self.set_connection,False);raise
        GLib.idle_add(self.set_connection,True)
        return result
    def set_connection(self,connected):
        self.connected=connected
        if connected:self.active_cad='solidcraft'
        self.cad_hint.set_text('Adds a new group to the open CAD document.' if connected else 'Launches or connects to SolidCraft and adds a new group.')
        self.connection_label.set_text('● Connected' if connected else '● Disconnected')
        if connected:self.connection_label.add_css_class('connected')
        else:self.connection_label.remove_css_class('connected')
        gui_workflow.sync_cad_action(self)
        return False
    def set_fusion_connection(self,status=None):
        self.fusion_connected=status is not None
        self.fusion_has_document=bool(status and status.get('document'))
        if status is not None:self.active_cad='fusion'
        label=self.fusion_connection_label
        if status is None:
            label.set_text('○ Disconnected')
            label.remove_css_class('connected')
            self.fusion_hint.set_text(fusion_connection.START_HELP+' Transfers STEP solids with RatioLab parameter metadata; Fusion timeline features are not regenerated.')
        else:
            document=status.get('document')
            label.set_text('● Connected · '+(document['name'] if document else 'no design document'))
            label.add_css_class('connected')
            self.fusion_hint.set_text('Adds a new group of STEP solids to the active Fusion design. RatioLab parameters are stored as metadata. '+('' if document else 'Open a design document first.'))
        gui_workflow.sync_cad_action(self)
        return False
    def install_fusion_addin(self):
        try:
            path=fusion_connection.install_addin()
        finally:
            GLib.idle_add(self.set_fusion_connection,None,priority=GLib.PRIORITY_DEFAULT)
        return f'Fusion add-in installed in {path}. Stop and restart RatioLabBridge if it was already running. '+fusion_connection.START_HELP
    def connect_fusion(self):
        try:
            with fusion_connection.Client() as client:status=client.status()
        except Exception:
            GLib.idle_add(self.set_fusion_connection,None,priority=GLib.PRIORITY_DEFAULT)
            raise
        GLib.idle_add(self.set_fusion_connection,status,priority=GLib.PRIORITY_DEFAULT)
        return 'Fusion connected. '+('Active design: '+status['document']['name'] if status['document'] else 'Open a design document before creating the model.')
    def update_metrics(self,design):
        result_controls.update(self,design)
    def check_graphics(self):
        error=self.canvas.failure or self.canvas.get_error()
        if error:self.status_text(f'3D preview unavailable: {error}')
        return False
    def status_text(self,text):
        self.status.set_text(text)
        self.status.set_tooltip_text(text)
    def read_values(self):
        self.error_field=None
        options=getattr(self,'option_values',{})
        mixed=self.family=='planetary' and options.get('variant')=='mixed'
        result={} if mixed else dict(self.values.get(self.family,{}))
        result.update(options)
        if self.family=='spur':
            # A fresh Spur form hides inactive catalog controls. Include their
            # defaults for the same geometry comparison as a loaded project.
            from catalog import options as bearing_options
            result={**bearing_options(self.family,{}),**hw.options(self.family,{}),**result}
        # Match normalized_parameters: a standard body is implicit. Otherwise
        # opening a dialog replaces an unchanged design as if RPM had changed.
        if not mixed and result.get('construction_preset')=='standard':
            result.pop('construction_preset')
        from precise_numbers import attach
        for key,spin in self.inputs.items():
            try:attach(result,key,gui_workflow.numeric_value(spin))
            except ValueError:
                self.error_field=key;spin.add_css_class('field-error')
                from parameter_errors import ParameterError
                raise ParameterError('number.incomplete', (key,), 'Complete the numeric value: '+self.input_labels[key], kind='input')
            else:spin.remove_css_class('field-error')
        if hasattr(self,'motion_rpm'):
            from math import isfinite
            try:
                rpm=(self.motion_rpm if self.motion_rate_editing else
                     gui_workflow.numeric_value(self.motion_speed_text))
                low,high=self.motion_rate_limits
                if not isfinite(rpm) or not low<=rpm<=high:raise ValueError()
            except ValueError:
                self.error_field='input_rpm'
                from parameter_errors import ParameterError
                raise ParameterError('number.incomplete', ('input_rpm',), 'Complete a valid input speed.', kind='input')
            attach(result,'input_rpm',rpm)
            if not self.motion_rate_editing:self.motion_input_invalid=False
            if self.motion_input_invalid:self.error_field='input_rpm'
            self.motion_rpm=rpm
        if self.family in VARIANTS:
            keys=self.parallel_tooth_keys if self.family=='parallel' else list(VARIANTS[self.family])
            result['variant']=keys[self.variant_selector.get_selected()]
        return result
    def collect_fields(self):
        values=super().collect_fields()
        # Recovery/history retain the draft text separately from the speed
        # currently driving the model, including a complete unconfirmed number.
        if hasattr(self,'motion_rpm') and self.motion_rate_editing:
            from precise_numbers import attach
            attach(values, 'input_rpm', self.motion_rpm)
        return values
    def restore_raw_fields(self):
        committed=getattr(self,'motion_rpm',None)
        super().restore_raw_fields()
        if committed is not None and self.motion_rate_editing:
            self.motion_rpm=committed
    def change_variant(self,*args):
        if self.building:return
        self.remember();self.make_fields()
    def change_stage_count(self,*args):
        if self.building or self.family!='parallel':return
        self.rebuild_options({'variant':self.parallel_stage_keys[self.stage_selector.get_selected()]})
    def change_view_options(self,*args):
        if not hasattr(self,'view_options') or getattr(self,'explode_syncing',False):return
        if args and args[0] is self.view_options['exploded']:
            self.set_explosion(float(args[0].get_active()));return
        amount=self.explode_slider.get_value()
        self.canvas.set_options(self.view_options['support'].get_active(),self.view_options['housing'].get_active(),amount,self.view_options['section'].get_active())
        self.hidden_hint.set_visible(bool(self.canvas.scene and not self.canvas.scene.parts))
    def sync_explosion_control(self):
        self.explode_syncing=True
        try:
            self.explode_slider.set_value(self.canvas.exploded)
            self.view_options['exploded'].set_active(bool(self.canvas.exploded))
        finally:self.explode_syncing=False
    def set_explosion(self,amount):
        self.explode_syncing=True
        try:self.explode_slider.set_value(amount)
        finally:self.explode_syncing=False
        self.change_view_options()
    def view_state(self):
        """Assembly display filters restored after isolation or inspection."""
        return dict(support=self.view_options['support'].get_active(),
                    housing=self.view_options['housing'].get_active(),
                    exploded=self.canvas.exploded,
                    section=self.view_options['section'].get_active())
    def restore_view_state(self,state):
        for key,value in state.items():
            if key=='exploded':self.set_explosion(value)
            else:self.view_options[key].set_active(value)
    def remember(self):
        if hasattr(self,'inputs'):self.collect_fields()
    def rebuild_options(self, changes):
        if self.stage_ui.rows:
            from stage_chain import drafts
            try:
                drafts([dict(family=self.family, parameters={**self.values[self.family], **changes}, angle=0)])
            except ValueError as error:
                self.make_fields()
                self.status_text(str(error))
                return
        self.remember()
        self.values[self.family].update(changes)
        if self.family=='wolfrom' and changes.get('double_style')=='separated' and self.values[self.family].get('gap')==0:
            # A joined project has canonical gap=0 but no editable groove.
            # Seed the newly exposed field; restore_raw_fields retains any draft.
            self.values[self.family].pop('gap')
        for key in changes:self.raw_edits.get(self.family,{}).pop(key,None)
        self.make_fields()
    def change_family(self,*args):
        if self.building:return
        self.remember();self.family=list(FAMILIES)[self.selector.get_selected()];self.make_fields()
    def make_fields(self):
        if hasattr(self, 'field_correction'):self.field_correction.edited(None)
        if hasattr(self,'empty_fields'):self.empty_fields.discard()
        if hasattr(self,'tooth_tips'):self.tooth_tips.close()
        self.building=True
        self.hardware_warning_labels={}
        advanced_open=getattr(self,'advanced_expander',None) and self.advanced_expander.get_expanded()
        gui_workflow.preserve_scroll(self)
        if self.pending:GLib.source_remove(self.pending);self.pending=0
        for key in ('geometry','bearings','hardware','shaft_connections','loads','housing'):
            body=self.sections[key][1];child=body.get_first_child()
            while child:
                nxt=child.get_next_sibling();body.remove(child);child=nxt
        self.advanced_expander=gui_workflow.ParameterSection('Advanced tooth geometry', bool(advanced_open))
        self.advanced_fields=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=10)
        self.advanced_expander.set_child(self.advanced_fields)
        field_target=self.sections['geometry'][1]
        values=self.values.get(self.family,editor_defaults(self.family));variants=VARIANTS.get(self.family,{})
        self.variant_box.set_visible(False)  # Canonical models remain; edits live in the illustrated catalog.
        variant=values.get('variant',next(iter(variants),None))
        previous=getattr(self,'mixed_editor',None)
        if previous:previous.handle.close()
        self.mixed_editor=None
        self.construction_selector=None
        mixed=self.family=='planetary' and variant=='mixed'
        if self.sync_search_available() and self.combination_search.window:
            self.combination_search.window.close()
        if self.family=='planetary' and mixed!=('stage_count' in values):
            from mixed_ui import switch_schema
            values=switch_schema(self,values,variant)
        self.stage_box.set_visible(self.family=='parallel')
        self.stage_notice.set_visible(self.family=='parallel')
        if self.family=='parallel':
            from parallel_multistage import selectors, SELECTOR_NOTICE
            stage,teeth=selectors(variant)
            self.parallel_stage_keys=[c['value'] for c in stage['choices']]
            self.parallel_tooth_keys=[c['value'] for c in teeth['choices']]
            for control,spec in ((self.stage_selector,stage),(self.variant_selector,teeth)):
                labels=[c['label'] for c in spec['choices']]
                model=control.get_model()
                # Keep the model alive while its selected notification is running.
                if [model.get_string(i) for i in range(model.get_n_items())]!=labels:
                    control.set_model(Gtk.StringList.new(labels))
            stage_selected=self.parallel_stage_keys.index(variant)
            if self.stage_selector.get_selected()!=stage_selected:self.stage_selector.set_selected(stage_selected)
            self.stage_notice.set_text(SELECTOR_NOTICE)
            self.stage_selector.set_tooltip_text(SELECTOR_NOTICE)
            self.variant_selector.set_tooltip_text(SELECTOR_NOTICE)
            selected=self.parallel_tooth_keys.index(variant)
        elif self.variant_model_family!=self.family:
            self.variant_model_family=self.family
            self.variant_selector.set_model(Gtk.StringList.new(list(variants.values()) or ['Standard']))
        if self.family!='parallel':selected=list(variants).index(variant) if variant in variants else 0
        self.variant_model_family=self.family
        if self.variant_selector.get_selected()!=selected:self.variant_selector.set_selected(selected)
        import model_catalog_ui
        model_catalog_ui.sync_header(self,values)
        self.inputs={};self.input_labels={};self.input_pages={};self.field_values=values;self.option_values={k:values[k] for k in ('bearing_mode','bearing','fit','hardware_mode','hardware_screw','hardware_shim','hardware_retaining','hardware_keys','hardware_bolts','hardware_shims','double_style','harmonic_output','io_scheme','io_scheme2','eccentric_design','output_interface','carrier_style','ratio_mode','spiral_hand','configuration') if k in values}
        self.bearing_selector = None
        def choice(key,label,choices,default,target=None):
            target=target or field_target
            target.append(Gtk.Label(label=label,xalign=0,css_classes=['field-label']))
            dropdown=gui_workflow.choice_dropdown(list(choices.values()))
            keys=list(choices);dropdown.set_selected(keys.index(values.get(key,default)))
            self.option_values[key]=values.get(key,default)
            def change(widget,*args):
                if self.building:return
                current=self.collect_fields()
                selected=keys[widget.get_selected()]
                if mixed:
                    changes={key:selected}
                    if key.startswith('kind'):
                        body='body'+key[-1]
                        dormant='_inactive_'+body
                        changes[dormant]=current[body]
                        changes[body]=current.get(dormant,'standard')
                    self.rebuild_options(changes)
                    return
                current[key]=selected
                if key=='double_style' and self.family=='face':
                    if current[key]=='joined' and current.get('gap',0)>0:self.face_groove_draft=current['gap']
                    if current[key]=='separated' and current.get('gap',0)<=0:current['gap']=getattr(self,'face_groove_draft',4.)
                if key=='hardware_mode' and self.family in ('parallel','internal'):current['hardware_bolts']=False
                if key=='eccentric_design':
                    if current[key]=='fdm_bolted':
                        from printed_shaft import SUPPORTED_SCHEMES
                        current.update(bearing_mode='manual',hardware_mode='none')
                        if current.get('io_scheme') not in SUPPORTED_SCHEMES:current['io_scheme']=SUPPORTED_SCHEMES[0]
                changes={k:v for k,v in current.items() if k not in self.inputs and k!='input_rpm'}
                self.rebuild_options(changes)
            dropdown.connect('notify::selected',change);target.append(dropdown)
            return dropdown
        if mixed:
            from mixed_ui import StageEditor
            specs=get_specs(self.family,variant)
            self.mixed_editor=StageEditor(self,values,choice,previous.selected if previous else 3)
            self.finish_fields(values,self.mixed_editor.active_specs(specs))
            return
        from construction_presets import choices
        presets=choices(self.family,variant,values) if self.family in ('differential','cycloidal') else choices(self.family,variant)
        if presets:
            if values.get('construction_preset','standard') not in presets:
                values['construction_preset']='standard'
            self.construction_selector=choice('construction_preset','Construction preset',presets,
                                              'standard',self.sections['housing'][1])
        else:
            values.pop('construction_preset',None)
        multistage = self.family == 'parallel' and variant in PARALLEL_MULTISTAGE_VARIANTS
        self.differential_selectors={}
        if self.family=='differential':
            from differential_wrist import OUTPUT_INTERFACES,CARRIER_STYLES,CONFIGURATIONS,ratio_labels
            self.differential_selectors['configuration']=choice('configuration','Differential configuration',CONFIGURATIONS,'wrist')
            self.differential_selectors['ratio_mode']=choice('ratio_mode','Side / transverse tooth ratio',ratio_labels(values),'custom')
            self.differential_selectors['output_interface']=choice('output_interface','Output connection',OUTPUT_INTERFACES,'flange',self.sections['housing'][1])
            self.differential_selectors['carrier_style']=choice('carrier_style','Carrier construction',CARRIER_STYLES,'open',self.sections['housing'][1])
            if variant=='spiral':
                from differential_wrist import SPIRAL_HANDS
                self.differential_selectors['spiral_hand']=choice('spiral_hand','Local side spiral hand',SPIRAL_HANDS,1)
        double=is_double(self.family,variant)
        while (child:=self.eccentric_design_box.get_first_child()):self.eccentric_design_box.remove(child)
        self.eccentric_design_box.set_visible(self.family=='cycloidal')
        self.eccentric_preset_refresh=None
        if self.family=='cycloidal':
            from printed_shaft import DESIGNS
            self.eccentric_design_selector=choice('eccentric_design','Eccentric shaft construction',DESIGNS,'integral',self.eccentric_design_box)
            if self.option_values.get('eccentric_design')=='standard':
                self.eccentric_design_box.append(gui_workflow.text('Bored cams require an anti-rotation connection and axial retention completed in CAD.'))
            if self.option_values.get('eccentric_design') in ('d_shaft','keyed_shaft'):
                self.eccentric_design_box.append(gui_workflow.text('Cam bores for an external shaft. Shaft bodies are omitted; complete the shaft and axial retention in CAD.'))
            if self.option_values.get('eccentric_design')=='keyed_shaft':
                preset=Gtk.Button(label='Apply example keyed dimensions')
                preset.set_tooltip_text('Sets input shaft Ø6 mm, eccentric seat Ø18 mm and disc thickness 10 mm; bearing catalog becomes manual. Other parameters are preserved.')
                def apply_keyed_preset(*args):
                    from printed_shaft import KEYED_PRESET
                    self.rebuild_options(KEYED_PRESET)
                preset.connect('clicked',apply_keyed_preset);self.eccentric_design_box.append(preset)
                self.keyed_preset_button=preset
            if self.option_values.get('eccentric_design')!='fdm_bolted':
                from printed_shaft import interface_presets
                proposals=interface_presets(values)
                self.eccentric_preset_options=proposals
                self.eccentric_design_box.append(gui_workflow.text('DIN keyway presets · checked against current geometry'))
                selector=gui_workflow.choice_dropdown([p['label']+('' if p['available'] else ' · does not fit') for p in proposals])
                initial=next((i for i,p in enumerate(proposals) if p['shaft_diameter_mm']==values.get('input_shaft') and p['available']),
                             next((i for i,p in enumerate(proposals) if p['available']),0))
                selector.set_selected(initial)
                apply=Gtk.Button(label='Apply DIN keyway preset')
                reason=gui_workflow.text('')
                updating=[False];signature=[None]
                def update_preset(*args):
                    if updating[0] or selector.get_selected()>=len(proposals):return
                    proposal=proposals[selector.get_selected()]
                    apply.set_sensitive(proposal['available']);reason.set_text(proposal['reason'])
                def refresh_presets(current):
                    key=json.dumps({k:v for k,v in current.items() if k not in ('input_rpm','input_torque','efficiency')},sort_keys=True)
                    if signature[0]==key:return
                    signature[0]=key;selected=selector.get_selected();updating[0]=True
                    proposals[:]=interface_presets(current)
                    selector.get_model().splice(0,selector.get_model().get_n_items(),[p['label']+('' if p['available'] else ' · does not fit') for p in proposals])
                    selector.set_selected(min(selected,len(proposals)-1));updating[0]=False;update_preset()
                def apply_preset(*args):
                    proposed=proposals[selector.get_selected()]
                    try:current_values=self.read_values()
                    except ValueError:return
                    current=next(p for p in interface_presets(current_values) if p['id']==proposed['id'])
                    if current['available']:self.rebuild_options(current['parameters'])
                selector.connect('notify::selected',update_preset);apply.connect('clicked',apply_preset)
                update_preset()
                for widget in (selector,apply,reason):self.eccentric_design_box.append(widget)
                self.eccentric_preset_selector=selector;self.eccentric_preset_apply=apply
                self.eccentric_preset_refresh=refresh_presets
        printed=self.family=='cycloidal' and self.option_values.get('eccentric_design')=='fdm_bolted'
        if printed:
            self.eccentric_design_box.append(gui_workflow.text('6804 seat: Ø32 mm + allowance; disc ≥14.7 mm. Apply the preset only to replace shaft/disc dimensions.'))
            preset=Gtk.Button(label='Apply compatible FDM dimensions')
            preset.set_tooltip_text('Sets input shaft Ø17 mm, bearing seat Ø32.2 mm, disc thickness 16 mm and the default two-bolt clearances. Other main dimensions are preserved.')
            def apply_printed_preset(*args):
                from printed_shaft import PRESET
                self.rebuild_options(PRESET)
            preset.connect('clicked',apply_printed_preset);self.eccentric_design_box.append(preset)
            self.printed_preset_button=preset
        if double and self.family!='double':
            style_control=choice('double_style','Double helix construction',DOUBLE_STYLES,model_catalog_ui.double_style(self.family, values))
            if self.family=='face':self.face_style_selector=style_control
        io_controls.build(self,values,variant,choice)
        from shaft_connections import PORT_LABELS, PROFILES, ports, profile_key, targets
        connection_ports = ports(self.family)
        section, body = self.sections['shaft_connections']
        section.set_visible(bool(connection_ports))
        self.shaft_connection_fields = {}
        available = targets(self.family, dict(values, variant=variant)) if connection_ports else {}
        for port in connection_ports:
            group = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7)
            body.append(group)
            self.shaft_connection_fields[port] = group
            key = profile_key(port)
            dropdown = choice(key, PORT_LABELS[port], PROFILES, 'standard', group)
            if self.stage_ui.rows:
                dropdown.set_sensitive(False)
                dropdown.set_tooltip_text('Stage chains require circular shaft connections.')
            elif port not in available and self.option_values[key] == 'standard':
                dropdown.set_sensitive(False)
                group.append(gui_workflow.text('This member has no supported shaft bore for a shaped connection.'))
            if key not in values:
                self.option_values.pop(key, None)
        self.sections['bearings'][0].set_visible(True)
        field_target=self.sections['bearings'][1]
        if self.family == 'cycloidal':
            from catalog import RING_ROLLER_CHOICES
            self.ring_roller_bearing_selector = choice('ring_roller_bearing', 'Ring rollers',
                                                       RING_ROLLER_CHOICES, 'none')
            self.ring_roller_bearing_selector.set_sensitive(self.option_values['io_scheme'].split('_')[1] != 'ring')
        from bushings import fields as bushing_fields, unavailable as bushing_unavailable
        self.bushing_selectors = {}
        for key, label, choices in bushing_fields(self.family):
            dropdown = choice(key, label, choices, 'none')
            # A missing optional field and an explicit choice of 'none' have
            # the same display. Preserve the authored form across stage binds.
            if key not in values:
                self.option_values.pop(key, None)
            self.bushing_selectors[key] = dropdown
            unavailable_reason = bushing_unavailable(key, dict(values, **self.option_values))
            if unavailable_reason:
                dropdown.set_sensitive(False)
                field_target.append(Gtk.Label(label=unavailable_reason, xalign=0, wrap=True, css_classes=['muted']))
        if self.family in SUPPORTED and not printed and not multistage:
            modes=dict(MODES)
            if self.family in ('parallel','internal'):modes.pop('gear')
            self.bearing_selector = choice('bearing_mode','Standard fit',modes,'manual')
            if self.family in ('parallel','internal'):
                from pair_assembly import GEAR_REASON
                disabled=Gtk.Button(label='Bearing in bore · unavailable');disabled.set_sensitive(False);field_target.append(disabled)
                field_target.append(Gtk.Label(label=GEAR_REASON+(' Catalog support covers the pinion shaft only; ring output is not supported.' if self.family=='internal' else ''),xalign=0,wrap=True))
            if self.option_values.get('bearing_mode')!='manual':
                choice('bearing','NSK bearing · d × D × B',{k:b.label for k,b in BEARINGS.items()},'608' if self.family=='cycloidal' else '626')
                choice('fit','Seat dimensions',FITS,'nominal')
                b=BEARINGS[self.option_values['bearing']]
                link=Gtk.LinkButton.new_with_label(b.url,'Official NSK datasheet ↗')
                link.connect('activate-link',lambda button:gui_workflow.open_link(self,button.get_uri()))
                field_target.append(link)
                field_target.append(Gtk.Label(label='Linked dimensions are shown after calculation. Assembly options add available retainers.',xalign=0,wrap=True,css_classes=['muted']))
        else:
            from pair_assembly import STUDY_REASON,PRINT_REASON
            disabled=Gtk.Button(label='Automatic bearing catalog · unavailable');disabled.set_sensitive(False);field_target.append(disabled)
            from parallel_multistage import CATALOG_REASON
            from bevel_pair import CATALOG_REASON as BEVEL_CATALOG_REASON
            from hypoid_geometry import CATALOG_REASON as HYPOID_CATALOG_REASON
            from rack_geometry import CATALOG_REASON as RACK_CATALOG_REASON
            from face_geometry import CATALOG_REASON as FACE_CATALOG_REASON
            field_target.append(Gtk.Label(label=FACE_CATALOG_REASON if self.family=='face' else RACK_CATALOG_REASON if self.family=='rack' else HYPOID_CATALOG_REASON if self.family=='hypoid' else BEVEL_CATALOG_REASON if self.family=='bevel' else CATALOG_REASON if multistage else PRINT_REASON if printed else STUDY_REASON,xalign=0,wrap=True))
            if multistage:
                self.option_values.update(bearing_mode='manual', hardware_mode='none')
        self.sections['hardware'][0].set_visible(True)
        field_target=self.sections['hardware'][1]
        if self.family in hw.SUPPORTED and not printed and not multistage:
            choice('hardware_mode','Hardware and assembly',hw.MODES,'none')
            if self.option_values['hardware_mode']=='standard':
                for key,label in [('retaining','Retaining rings and grooves'),('keys','Compatible keys and keyways'),('bolts','Flange screws, nuts and holes'),('shims','Shims and spacers')]:
                    if self.family == 'cycloidal' and key == 'bolts':continue
                    name='hardware_'+key;check=Gtk.CheckButton(label=label);default=False if self.family in ('parallel','internal') and key=='bolts' else True;check.set_active(values.get(name,default));self.option_values[name]=values.get(name,default)
                    if self.family in ('parallel','internal') and key=='bolts':
                        from pair_assembly import BOLT_REASON
                        check.set_sensitive(False);check.set_tooltip_text(BOLT_REASON)
                    def toggled(widget,key=name):
                        if self.building:return
                        self.rebuild_options({key:widget.get_active()})
                    check.connect('toggled',toggled);field_target.append(check)
                    if self.family in ('parallel','internal'):
                        from pair_assembly import hardware_warnings
                        warning=hardware_warnings(self.family,values).get(key)
                        note=Gtk.Label(label=warning or '',xalign=0,wrap=True,css_classes=['muted']);note.set_visible(bool(warning));field_target.append(note);self.hardware_warning_labels[key]=note
                if self.family != 'cycloidal':
                    fastener=choice('hardware_screw','Flange fasteners',{k:k for k in hw.FASTENERS},'M3')
                    if self.family in ('parallel','internal'):
                        from pair_assembly import BOLT_REASON
                        fastener.set_sensitive(False);field_target.append(Gtk.Label(label=BOLT_REASON,xalign=0,wrap=True))
                choice('hardware_shim','DIN 988 shim thickness',hw.SHIM_THICKNESSES,'.5')
                field_target.append(Gtk.Label(label='Automatic dimensions and quantities; remaining connections are listed in the BOM.',xalign=0,wrap=True,css_classes=['muted']))
        else:
            from pair_assembly import STUDY_REASON,PRINT_REASON
            disabled=Gtk.Button(label='Automatic hardware · unavailable');disabled.set_sensitive(False);field_target.append(disabled)
            from parallel_multistage import CATALOG_REASON
            from bevel_pair import CATALOG_REASON as BEVEL_CATALOG_REASON
            from hypoid_geometry import CATALOG_REASON as HYPOID_CATALOG_REASON
            from rack_geometry import CATALOG_REASON as RACK_CATALOG_REASON
            from face_geometry import CATALOG_REASON as FACE_CATALOG_REASON
            field_target.append(Gtk.Label(label=FACE_CATALOG_REASON if self.family=='face' else RACK_CATALOG_REASON if self.family=='rack' else HYPOID_CATALOG_REASON if self.family=='hypoid' else BEVEL_CATALOG_REASON if self.family=='bevel' else CATALOG_REASON if multistage else PRINT_REASON if printed else STUDY_REASON,xalign=0,wrap=True))
            if multistage:
                self.option_values.update(bearing_mode='manual', hardware_mode='none')
        specs=get_specs(self.family,variant,self.option_values.get('double_style'))
        if self.family=='differential':
            from differential_wrist import labelled_specs
            specs=labelled_specs(specs,values)
        if self.option_values.get('bearing_mode','manual')!='manual':
            specs+=[('shoulder','Minimum axial margin [mm]',1,.5,5,.5)]
            if self.option_values.get('fit')=='custom':specs+=[('seat_allowance','Seat diameter allowance [mm]',0,-.08,.8,.01),('shaft_allowance','Shaft diameter allowance [mm]',0,-.8,.08,.01)]
        self.finish_fields(values,specs)

    def finish_fields(self,values,specs):
        motion_controls.configure(self,values,specs)
        gui_workflow.geometry_groups(self, specs)
        gui_workflow.update_family(self)
        if self.mixed_editor:
            self.mixed_editor.finish()
            if not hasattr(self,'_support_before_mixed'):
                self._support_before_mixed=self.view_options['support'].get_active()
                self.view_options['support'].set_active(True)
        elif hasattr(self,'_support_before_mixed'):
            self.view_options['support'].set_active(self._support_before_mixed)
            del self._support_before_mixed
        self.restore_raw_fields()
        self.stage_ui.editor_ready()
        self.building=False
        if self.family == 'differential' and not getattr(self, '_differential_supports_shown', False):
            self._differential_supports_shown = True
            self.view_options['support'].set_active(True)
        generated=self.refresh()
        self.project_changed()
        # Option rebuilds record after normalization; bind to the resulting
        # revision only when this very rebuild generated valid geometry.
        if generated and hasattr(self,'components'):self.components.refreshed(self.design)
        if generated and hasattr(self,'gear_measurement'):self.gear_measurement.refreshed(self.design)
        if generated and hasattr(self,'backlash'):self.backlash.refreshed(self.design)
    def changed(self,*args,complete_group=False):
        if self.building or getattr(self,'_settling_motion_inputs',False) or args and getattr(args[0], '_numeric_setting', False):
            return
        if hasattr(self,'empty_fields'):self.empty_fields.changed()
        if args and ',' in args[0].get_text():
            widget = args[0]
            position = widget.get_position()
            widget.set_text(widget.get_text().replace(',', '.'))
            widget.set_position(position)
            return
        key=next((key for key,w in self.inputs.items() if args and w is args[0]),'input_rpm')
        self.field_correction.edited(key if args and (key in self.inputs or args[0] is self.motion_speed_text) else None)
        if hasattr(self,'tooth_tips'):self.tooth_tips.edited(key)
        if key in SPEED_KEYS and self.design is not None:
            try:
                values=self.read_values()
                if same_geometry(self.design,self.family,values):
                    self.project_changed((self.family,key),complete_group=complete_group)
                    self.refresh()
                    return
            except ValueError:
                pass
        self.invalidate_geometry_request()
        self.project_changed((self.family,key),complete_group=complete_group)
        self.send_btn.set_sensitive(False)
        self.fusion_send_btn.set_sensitive(False)
        self.export_menu.set_sensitive(False)
        self.empty.set_text('Geometry out of date · updating…')
        self.empty.set_visible(True)
        self.metric_cards.set_sensitive(False)
        if args:
            self.canvas.invalidate_motion()
        if self.pending:
            GLib.source_remove(self.pending)
        self.pending = GLib.timeout_add(80, self.auto_refresh)

    def invalidate_geometry_request(self):
        if hasattr(self,'geometry_worker'):self.geometry_worker.invalidate()
        self._geometry_waiting=False

    def stop_geometry_timer(self):
        if self.pending:
            GLib.source_remove(self.pending);self.pending=0
        self._geometry_waiting=False

    def auto_refresh(self):
        # Keep this real GLib source alive until preparation finishes. Existing
        # callers may use `not pending` to mean the accepted model is ready.
        if self._geometry_waiting or not self.win.get_mapped():return True
        reconcile_token=self.project_reconcile_token()
        try:
            values=self.read_values()
            if self.family=='cycloidal' and getattr(self,'eccentric_preset_refresh',None):self.eccentric_preset_refresh(values)
            if same_geometry(self.design,self.family,values):
                self.pending=0;self.refresh();return False
            request=Request(self.family,deepcopy(values),
                (self.canvas.show_support,self.canvas.show_housing),
                self.document.token[0],reconcile_token,deepcopy(self.quality),
                self.stage_ui.candidate(values) if self.stage_ui.rows else None,
                activation=self.tabs.stamp())
            self._geometry_waiting=True
            self.geometry_worker.submit(request)
            return True
        except Exception as error:
            self.pending=0;self.refresh_failed(error);return False

    def geometry_completed(self,request,result,error):
        # Only the main thread reads widgets, reconciles history or touches GL.
        if not getattr(self,'project_alive',False):return
        if request.activation is not None and request.activation != self.tabs.stamp():return
        self._geometry_waiting=False
        if not self.win.get_mapped():return
        if request.document_identity!=self.document.token[0] or request.family!=self.family:return
        try:
            values=self.read_values()
            if values!=request.values or (request.quality or {})!=self.quality:return
            if request.stages != (self.stage_ui.candidate(values) if self.stage_ui.rows else None):return
            if request.view_flags!=(self.canvas.show_support,self.canvas.show_housing):return
            self.stop_geometry_timer()
            if error is not None:self.refresh_failed(error)
            else:
                design,scene=result
                self.apply_design(design,values,request.reconcile_token,prepared_scene=scene)
        except Exception as caught:
            self.stop_geometry_timer();self.refresh_failed(caught)

    def settle_project(self):
        # Saving or starting an operation explicitly confirms the focused RPM
        # entry, just as Enter/focus loss does. Ordinary refreshes keep its draft.
        if hasattr(self,'end_motion_rate_drag'):self.end_motion_rate_drag()
        if hasattr(self,'commit_motion_rate'):self.commit_motion_rate()
        # SpinButton.update emits transient changes even for unchanged values.
        # The parent records and validates the complete batch after all updates.
        self._settling_motion_inputs=True
        try:return super().settle_project()
        finally:self._settling_motion_inputs=False

    def config(self):
        # A requested export/save is a confirmation; a repaint is not. Invalid
        # drafts stay visible and recoverable without stopping the last motion.
        if hasattr(self,'end_motion_rate_drag'):self.end_motion_rate_drag()
        if hasattr(self,'commit_motion_rate'):self.commit_motion_rate()
        if getattr(self,'motion_input_invalid',False):
            raise ValueError('Complete a valid input speed.')
        return super().config()

    def apply_motion_rate(self,group=None,now=None):
        """Record live speed revisions immediately; checkpoint after the burst."""
        if self.building:return
        if hasattr(self,'document') and self.project_alive and not self.project_restoring:
            if self.stage_ui.rows and group is not None:
                group = (self.stage_ui.active, group)
            snapshot=self.project_snapshot()
            for name in ('interference','combination_search','components','gear_measurement','backlash'):
                controller=getattr(self,name,None)
                if controller:controller.changed(snapshot)
            # Keep a physical drag in one undo step even if it pauses or crosses
            # the saved RPM. A revision from another action ends this grouping.
            transaction=(group,self.document.token)
            continued=now is not None and getattr(self,'_motion_rate_transaction',None)==transaction
            if self.stage_ui.rows and now is None:
                # Enter settles the draft already recorded on typing, even
                # after a pause or recovery where the edit group has expired.
                prior = self.document.current
                continued = (prior.get('pending_stage') == self.stage_ui.active
                             and 'input_rpm' in prior['raw'].get(self.family, {})
                             and 'input_rpm' not in prior.get('automatic', {}).get(self.family, ()))
            changed=(self.document.reconcile(snapshot) if continued else
                     self.document.record(snapshot,group,now=now))
            if changed:
                if now is not None:self._motion_rate_transaction=(group,self.document.token)
                self.undo_reset.set_visible(False)
                self.undo_button.set_sensitive(self.document.index>0 and not self.busy)
                self.redo_button.set_sensitive(False)
                self.update_project_caption(title_only=True)
                if getattr(self,'motion_document_pending',0):GLib.source_remove(self.motion_document_pending)
                self.motion_document_pending=GLib.timeout_add(250,self.flush_motion_document)
        self.refresh()

    def flush_motion_document(self):
        if getattr(self,'motion_document_pending',0):
            GLib.source_remove(self.motion_document_pending);self.motion_document_pending=0
        if getattr(self,'project_alive',False):self.update_document()
        return False

    def refresh(self):
        """Authoritative synchronous refresh for explicit operations and loads."""
        self.invalidate_geometry_request();self.stop_geometry_timer()
        reconcile_token=self.project_reconcile_token()
        try:
            values=self.read_values()
            if self.stage_ui.rows:
                design, reuse = self.stage_ui.generate(values)
                return self.apply_design(design, values, reconcile_token, reuse_scene=reuse)
            if self.family=='cycloidal' and getattr(self,'eccentric_preset_refresh',None):self.eccentric_preset_refresh(values)
            rate_only=same_geometry(self.design,self.family,values)
            from geometry_quality import with_quality, settings
            reuse=rate_only and settings(self.design).get('preview_mm')==self.quality.get('preview_mm')
            current=self.design if rate_only and self.design.values==values else update_operating_rates(self.design,values) if rate_only else None
            design=with_quality(current,self.quality) if rate_only else generate(self.family,values,**({'quality':self.quality} if self.quality else {}))
            return self.apply_design(design,values,reconcile_token,reuse_scene=reuse)
        except Exception as error:return self.refresh_failed(error)

    def apply_design(self,design,values,reconcile_token,*,reuse_scene=False,prepared_scene=None):
        if design.stages:
            sheets = self.stage_ui.mapped_sheets(design)
        # A restore or programmatic edit can arrive before the first entrance
        # finishes, without generating a pointer or keyboard event.
        self.workspace_plane.finish()
        self.field_correction.edited(None)
        self.canvas.set_design(design,reuse_scene=reuse_scene,prepared_scene=prepared_scene,
                               placement=self.stage_ui.placing, reset_phase=self.stage_ui.permuting)
        if design.stages:
            self.component_sheets = sheets
            self.stage_ui.accepted(design, reuse_scene)
        self.design = design
        normalized = design.analysis['stage_parameters'][self.stage_ui.active]['values'] if design.stages else design.values
        if hasattr(self,'tooth_tips'):self.tooth_tips.refreshed()
        # Returning an invalid draft to the accepted values can reuse the same
        # Design instance. Canvas identity alone therefore cannot distinguish a
        # redraw from this successful validation. Restore validity here, at the
        # acceptance boundary, without rebuilding the mesh or resetting phase.
        if not self.canvas.motion_valid:
            self.canvas.motion_valid=True
            self.canvas.emit('motion-state')
        if getattr(self,'hardware_warning_labels',None):
            from pair_assembly import hardware_warnings
            warnings=hardware_warnings(self.family,normalized)
            for key,note in self.hardware_warning_labels.items():note.set_text(warnings.get(key,''));note.set_visible(key in warnings)
        if self.mixed_editor:
            # The engine only receives the visible schema. Keep the other
            # stage drafts and decimal expressions in the document.
            self.collect_fields()
        else:
            self.values[self.family] = values
        linked = set()
        mode = values.get('bearing_mode', 'manual')
        if mode != 'manual':
            if self.family in ('spur', 'helical', 'double'):
                linked = {'bore'}
            elif self.family in ('parallel','internal'):
                linked = {'bore','output_bore'} if self.family=='parallel' else {'bore'}
            elif self.family == 'planetary' and mode == 'shaft':
                linked = {'bore'}
            elif self.family == 'cycloidal':
                linked = {'bore'} if mode == 'gear' else {'input_shaft', 'output_shaft'}
        printed = (self.family == 'cycloidal'
                   and normalized.get('eccentric_design') == 'fdm_bolted')
        if printed:
            linked.add('bore')
        if self.family=='differential' and design.values['ratio_mode']!='custom':linked.add('output_teeth')
        self.building = True
        for key, spin in self.inputs.items():
            if key in normalized and (mode != 'manual' or key in linked):
                gui_workflow.set_numeric_value(spin,normalized[key])
            spin.set_sensitive(key not in linked)
            if key in linked:
                spin.add_css_class('derived')
                if self.family=='differential' and key=='output_teeth':
                    from differential_wrist import ratio_labels
                    source=ratio_labels(design.values)[design.values['ratio_mode']]+'; choose Custom tooth counts to edit'
                    spin.set_tooltip_text('Linked to '+source+'. Use Change source below.')
                else:source = 'printed shaft bearing seat' if printed and key=='bore' else 'NSK '+str(normalized.get('bearing', ''))+' and selected fit'
                if not (self.family=='differential' and key=='output_teeth'):spin.set_tooltip_text('Linked to '+source+'. Change its source in Assembly.')
                if key in self.linked_notes:
                    box, note = self.linked_notes[key];note.set_text('Linked to '+source);box.set_visible(True)
            else:
                spin.remove_css_class('derived')
                spin.set_tooltip_text(self.input_labels[key])
                if key in self.linked_notes:self.linked_notes[key][0].set_visible(False)
        self.building = False
        if self.family == 'wolfrom':
            from wolfrom import dimensions
            q = dimensions(normalized) if design.stages else design.analysis['wolfrom']
        for key, label in self.geometry_derived.items():
            if self.family == 'wolfrom':
                if key == 'planets':
                    label.set_text(str(q['fixed_ring_teeth']))
                else:
                    label.set_text(gui_workflow.roundtrip_text(q['module2_mm'], digits=12))
                    label.set_tooltip_text(f"m2 = m1 × (S + P1) / (Ro − P2) = {q['module2_mm']!r} mm. Derived from the accepted design; only the first layer module is editable.")
                continue
            value = (normalized['sun'] + 2*normalized['planet']
                     if key=='planets' else normalized['pins']-1)
            label.set_text(str(int(value)))
        if getattr(self,'mixed_editor',None):self.mixed_editor.update(design)
        else:io_controls.update(self, design)
        # A rate-only edit shares the validated construction. Recomputing the
        # full BOM on every pointer event scans all tooth contours needlessly.
        if not reuse_scene:
            purchases = sum(row['quantity'] for row in bom.build(design)['rows']
                            if row['category'] == 'PURCHASE')
            count = len(design.parts)
            if purchases:
                summary = (f'1 component · {purchases} to purchase' if count == 1 else
                           f'{count} components · {purchases} to purchase')
            else:
                summary = '1 component' if count == 1 else f'{count} components'
            self.bom_summary.set_text(summary)
            self.bom_summary.set_tooltip_text('BOM: 1 component to purchase' if purchases == 1 else
                                              f'BOM: {purchases} components to purchase')
        self.metric_cards.set_sensitive(True)
        self.update_metrics(design)
        self.metrics.set_text('\n'.join(design.metrics))
        self.notes.set_text('\n\n'.join(design.notes))
        gui_workflow.update_geometry_warning(self, design)
        self.hidden_hint.set_visible(bool(self.canvas.scene and not self.canvas.scene.parts))
        self.last_valid_family = self.family
        self.parameter_error.set_visible(False)
        for feedback in self.field_feedback.values():feedback.set_visible(False)
        self.error_reveal.set_visible(False)
        operating_valid=not getattr(self,'motion_input_invalid',False)
        if operating_valid and self.motion_rate_editing:
            # A paused draft can still display the committed rate. Never send
            # that model to CAD on behalf of an incomplete input.
            low, high = self.motion_rate_limits
            try:
                operating_valid = low <= gui_workflow.numeric_value(self.motion_speed_text) <= high
            except ValueError:
                operating_valid = False
        self.error_fields=() if operating_valid else ('input_rpm',)
        self.error_field=None if operating_valid else 'input_rpm'
        self.export_menu.set_sensitive(not self.busy and operating_valid)
        self.empty.set_visible(False)
        self.send_btn.set_sensitive(not self.busy and operating_valid)
        self.fusion_send_btn.set_sensitive(not self.busy and operating_valid)
        self.live_label.set_text('✓ Geometry generated')
        self.status.remove_css_class('error')
        if not self.busy:
            self.status_text('✓ Geometry generated' if operating_valid else '')
        self.reconcile_project(reconcile_token)
        self.interference.refreshed(design)
        self.combination_search.refreshed(design)
        self.components.refreshed(design)
        self.gear_measurement.refreshed(design)
        self.backlash.refreshed(design)
        if hasattr(self, 'tabs') and not self.project_restoring:
            self.remember_valid_design()
        return operating_valid

    def refresh_failed(self,error):
        from parameter_errors import compact
        self.workspace_plane.finish()
        if getattr(self,'mixed_editor',None):self.mixed_editor.update(None)
        message=compact(error)
        if hasattr(self,'tooth_tips'):self.tooth_tips.invalid()
        self.building = False
        # Wolfrom rejection retains the accepted document geometry. The
        # invalid values/raw text remain editable recovery drafts, while
        # export actions and the canvas motion-valid flag stay blocked.
        if self.family != 'wolfrom' or self.design is None or self.design.family != 'wolfrom':
            self.design = None
        if self.stage_ui.rows and not self.project_restoring and hasattr(self, 'document'):
            snapshot = self.project_snapshot()
            if snapshot['stages'] == self.document.current.get('stages') and self.document.reconcile(snapshot):
                self.update_document()
        self.components.invalidate('Invalid configuration · selection cleared')
        self.gear_measurement.invalidate('Invalid configuration · measurement cleared')
        self.backlash.invalidate('Invalid configuration · proposal cleared')
        self.interference.invalidate('Invalid configuration · check blocked')
        self.combination_search.invalidate('Invalid configuration · search blocked')
        self.export_menu.set_sensitive(False)
        self.fusion_send_btn.set_sensitive(False)
        io_controls.update(self, None)
        if self.last_valid_family != self.family:
            self.canvas.set_design(None)
        self.canvas.invalidate_motion()
        retained = self.canvas.design is not None
        if not retained:
            self.warning_bar.set_visible(False)
        self.empty.set_visible(False)
        # The viewport identifies the failing stage. In its ordinary editor
        # retain the original field diagnostic and its correction targets.
        local_error = error
        if (self.stage_ui.rows and error.__cause__ is not None
                and str(error).startswith(f'Stage {self.stage_ui.active+1}: ')):
            local_error = error.__cause__
        gui_workflow.show_parameter_error(self, local_error)
        self.field_correction.offer(local_error)
        guidance = ('! Export blocked · preview and results show the last valid configuration.'
                    if retained else '! Export blocked · correct the configuration.')
        self.geometry_error_label.set_text(message)
        self.geometry_error_label.set_tooltip_text(message)
        self.warning_context.set_text(guidance)
        self.warning_context.set_visible(True)
        self.geometry_notice_error = message
        self.geometry_error_bar.set_visible(True)
        self.update_preview_notices()
        self.hidden_hint.set_visible(False)
        self.metric_cards.set_sensitive(False)
        for label in self.geometry_derived.values():label.set_text('—')
        self.metrics.set_text('Results out of date · ' + message)
        self.send_btn.set_sensitive(False)
        self.live_label.set_text('● Update required')
        self.status.remove_css_class('error')
        self.status_text('')
        return False

    def reset_defaults(self,*args):
        if self.busy:return
        if self.stage_ui.rows:
            ui = self.stage_ui
            try:
                ui.apply('replace', ui.active, repair=True, index=ui.active,
                         stage=dict(ui.rows[ui.active], parameters=editor_defaults(self.family)))
            except ValueError as error:
                self.status_text(str(error))
            return
        self.project_changed();self.document.barrier()
        self.values[self.family]=editor_defaults(self.family);self.raw_edits[self.family]={}
        self.make_fields();self.undo_reset.set_visible(True)
        self.status_text('Default parameters restored. Use Undo to restore your edits.')
    def undo_defaults(self,*args):
        self.undo_project();self.undo_reset.set_visible(False)
    def export_ready(self):
        if self.busy:return False
        if self.refresh():return True
        self.export_feedback.failed('Complete a valid configuration before exporting.')
        return False
    def export(self,*args):
        if not self.export_ready():return
        try:
            target=Path(self.output_dir).absolute()/f'{self.family}-{datetime.now():%Y%m%d-%H%M%S-%f}.package'
            design=self.design;config=self.config()
            def work(png):
                folder=package_export.export(design,config,target,png)
                return ExportResult('Package',(folder,),f'Complete STEP, STL, SVG/DXF, configuration, CAD script, preview and reports package saved: {folder}')
            self.components.export_with_preview(work)
        except Exception as e:
            self.status_text(str(e));self.export_feedback.failed(str(e))
    def export_step(self,*args,phase_marks='none'):
        if not self.export_ready():return
        design=self.design
        target=Path(self.output_dir).absolute()/f'{self.family}-{datetime.now():%Y%m%d-%H%M%S-%f}.step-export'
        def work():
            folder,metadata=cad_export.export(design,target,phase_marks=phase_marks)
            return ExportResult('STEP',(folder,),f'STEP in millimetres: assembly and {len(metadata)} components saved in {folder}')
        self.background(work,export_job=True)
    def export_profiles(self,*args):
        if not self.export_ready():return
        design=self.design
        target=Path(self.output_dir).absolute()/f'{self.family}-{datetime.now():%Y%m%d-%H%M%S-%f}.profiles-export'
        def work():
            folder,metadata=profile_export.export(design,target)
            return ExportResult('SVG / DXF profiles',(folder,),f'SVG/DXF in millimetres saved in {folder} · see profiles.json: helical/deformed sections are not extrusion profiles')
        self.background(work,export_job=True)
    def export_stl(self,*args):
        if not self.export_ready():return
        design=self.design
        stem=Path(self.output_dir).absolute()/f'{self.family}-{datetime.now():%Y%m%d-%H%M%S-%f}'
        def work():
            assembly,parts=stl_export.export(design,stem)
            parts_folder=stem.parent/(stem.name+'.stl-parts')
            return ExportResult('STL',(assembly,parts_folder),f'STL in millimetres: {assembly.name} and {len(parts)} components in {parts_folder.name} · folder {stem.parent}')
        self.background(work,export_job=True)
    def show_bom(self,*args):
        if self.busy:return
        if (window:=getattr(self,'bom_window',None)) is not None:
            window.present();return window
        if not self.refresh():return
        from bom_ui import show
        return show(self,self.design)
    def show_calculations(self,*args):
        from calculation_reader import show
        return show(self)
    def show_model_notes(self,*args):
        from calculation_reader import show
        return show(self, notes=True)
    def export_bom(self,*args):
        if not self.export_ready():return
        design=self.design
        stem=Path(self.output_dir).absolute()/f'{self.family}-{datetime.now():%Y%m%d-%H%M%S-%f}'
        def work():
            result=bom.export(design,stem)
            suffixes=['.bom.txt','.bom.csv','.bom.json','.calculations.txt','.calculations.json']
            if result['machining']:suffixes.append('.machining.json')
            return ExportResult('BOM and calculations',tuple(Path(str(stem)+suffix) for suffix in suffixes),
                                f'BOM TXT, CSV and JSON saved in {stem.parent}')
        self.background(work,export_job=True)
    def background(self,work,*,export_job=False):
        if self.busy:return
        if export_job:self.export_feedback.begin()
        self.busy=True;self.spinner.start();self.update_playback_bar()
        self.components.update()
        self.send_btn.set_sensitive(False); self.connect_btn.set_sensitive(False); self.selector.set_sensitive(False); self.fields.set_sensitive(False);self.variant_box.set_sensitive(False);self.io_frame.set_sensitive(False)
        self.fusion_install_btn.set_sensitive(False);self.fusion_connect_btn.set_sensitive(False);self.fusion_send_btn.set_sensitive(False);self.export_menu.set_sensitive(False)
        for button in self.file_buttons: button.set_sensitive(False)
        self.status_text('Operation in progress… please wait.');self.live_label.set_text('● Working')
        def run():
            result=None;cancelled=False
            try:
                result=work()
                if export_job and not isinstance(result,ExportResult):raise RuntimeError('The export did not return a completed result.')
                failed=False;message=result.message if isinstance(result,ExportResult) else result if isinstance(result,str) else 'Model created in SolidCraft. Save it from CAD as .solidcraft or export it as STEP.'
            except CancelledError:
                failed=True;cancelled=True;message='The operation was cancelled.'
            except Exception as e:
                failed=True;message=str(e); traceback.print_exc()
            # Keep short completion callbacks responsive when animations keep the loop busy.
            GLib.idle_add(done,result,message,failed,cancelled,priority=GLib.PRIORITY_DEFAULT)
        def done(result,message,failed,cancelled):
            if failed:self.status.add_css_class('error')
            else:self.status.remove_css_class('error')
            if export_job:
                if failed:self.export_feedback.failed(message,cancelled)
                else:self.export_feedback.completed(result)
            self.busy=False;self.spinner.stop();self.update_playback_bar()
            self.components.update()
            self.gear_measurement.background_finished()
            for button in self.file_buttons: button.set_sensitive(True)
            self.fusion_install_btn.set_sensitive(True);self.fusion_connect_btn.set_sensitive(True);self.fusion_send_btn.set_sensitive(self.design is not None)
            self.connect_btn.set_sensitive(True); self.selector.set_sensitive(True); self.fields.set_sensitive(True);self.variant_box.set_sensitive(True);self.io_frame.set_sensitive(True);self.live_label.set_text('● Live update'); self.send_btn.set_sensitive(self.design is not None); self.export_menu.set_sensitive(self.design is not None); self.status_text(message); self.update_document()
            self.drain_opens()
            return False
        threading.Thread(target=run,daemon=True).start()
    def send(self,*args):
        if self.busy or not self.refresh():return
        design=self.design
        config = self.config() if design.stages else None
        visible_roles={'gear'}
        if self.canvas.show_support:visible_roles.add('support')
        if self.canvas.show_housing:visible_roles.add('housing')
        # A new unique group on every send, even if the preview is unchanged.
        def work():
            self.connect_cad()
            self.output_dir.mkdir(parents=True,exist_ok=True)
            stem=f'{design.family}-{design.token}'
            (self.output_dir/(stem+'.config.json')).write_text(json.dumps(config or {'format':'solidcraft-riduttori/1','family':design.family,'parameters':design.values},indent=2),encoding='utf-8')
            assets=self.output_dir/(stem+'.assets');design.prepare_assets(assets)
            (self.output_dir/(stem+'.script.json')).write_text(json.dumps({'commands':design.commands(assets)},indent=2),encoding='utf-8')
            bom.export(design,self.output_dir/stem)
            with Client() as c:
                GLib.idle_add(self.set_connection,True)
                result=c.insert(design,visible_roles=visible_roles,asset_dir=assets)
                try:c.execute('assembly.bom',component=f'Reducers_{design.family}_{design.token}',path=str(self.output_dir/(stem+'.solidcraft-bom.csv')),format='csv')
                except Exception as error:return f'Model created. BOM TXT/CSV/JSON saved in {self.output_dir}. Native CSV export failed: {error}. Do not send the model again.'
                return f'Model created in SolidCraft. BOM TXT, CSV, JSON and native CSV saved in {self.output_dir}. Save the document from CAD.'
        self.background(work)
    def send_parametric(self):
        if self.busy or not self.refresh():
            return
        design = self.design

        def work():
            from solidcraft_link import insert
            self.connect_cad()
            with Client() as client:
                result = insert(client, design)
            if result['mode'] == 'native_za':
                return 'Native ZA pair created. Edit its SolidCraft dimensions and regenerate the pair from the RatioLab CAD menu.'
            if result['mode'] == 'linked':
                if result['sampling_adjusted']:
                    return 'Linked model created with adjusted axial sampling for SolidCraft. Edit its dimensions in CAD and regenerate it in RatioLab.'
                return 'Linked model created. Edit its dimensions in SolidCraft, then regenerate it from the RatioLab CAD menu.'
            return 'Parametric model created. Edit its dimensions in SolidCraft under Change Parameters.'

        self.background(work)

    def regenerate_parametric(self):
        if self.busy:
            return

        def work():
            from solidcraft_link import regenerate
            with Client() as client:
                updated = regenerate(client)
            if updated:
                if updated.get('native_za'):
                    return 'Native ZA pair regenerated from the SolidCraft parameters.'
                if updated['sampling_adjusted']:
                    return 'Linked model regenerated with adjusted axial sampling for SolidCraft.'
                return 'Linked model regenerated from the SolidCraft parameters.'
            return 'The SolidCraft parameters have not changed.'

        self.background(work)

    def send_fusion(self,*args):
        if self.busy or not self.refresh():return
        design=copy(self.design)
        design.component_sheets=deepcopy(getattr(self,'component_sheets',{}))
        output_dir=self.output_dir
        visible_roles={'gear'}
        if self.canvas.show_support:visible_roles.add('support')
        if self.canvas.show_housing:visible_roles.add('housing')
        def work():
            try:
                with fusion_connection.Client() as client:
                    result=client.insert(design,output_dir,visible_roles)
                    # Query again after import: active documents can change in
                    # Fusion while RatioLab's worker is preparing STEP files.
                    try:status=client.status()
                    except Exception:
                        GLib.idle_add(self.set_fusion_connection,None,priority=GLib.PRIORITY_DEFAULT)
                    else:GLib.idle_add(self.set_fusion_connection,status,priority=GLib.PRIORITY_DEFAULT)
            except Exception:
                GLib.idle_add(self.set_fusion_connection,None,priority=GLib.PRIORITY_DEFAULT)
                raise
            return f"Model created in Fusion as STEP solids. Save the Fusion document. Package, BOM and RatioLab parameters saved in {result['package_path']}."
        self.background(work)


def main(argv=None):
    return ReducerApp().run(sys.argv if argv is None else argv)


if __name__=='__main__':
    raise SystemExit(main())
