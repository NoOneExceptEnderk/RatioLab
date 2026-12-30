# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Technical workspace composition. Geometry and file operations live in app.py."""
from functools import cache
from pathlib import Path
import cairo
import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Graphene', '1.0')
from gi.repository import Gtk, Gdk, Gio, Graphene, Pango
import gui_workflow
from language_ui import accessible_label
import motion_controls
from preview3d import Preview3D
from math import cos, sin, hypot, atan2, pi, ceil, floor, log10

# Colors are shared by the workspace, its dialogs and popovers. The light
# palette follows the preserved initial web theme without changing the layout.
THEMES = ('dark', 'light')
from theme_preferences import BASE_PALETTES as _PALETTES
import theme_preferences

_CSS_TEMPLATE = '''
window.reducers { background: @rl_window; color: @rl_text; font-size: 14px; }
/* Native themes can set foregrounds on child nodes (notably spinbutton text).
   Reset those nodes to inheritance before applying our semantic colors. */
.reducers * { color: inherit; }
.reducers button:disabled, .reducers entry:disabled, .reducers spinbutton:disabled,
.reducers dropdown:disabled, .reducers checkbutton:disabled, .reducers textview:disabled { color: @rl_muted; }
.reducers selection { background: @rl_accent; color: @rl_on_accent; }
.reducers checkbutton check { background: @rl_input; border-color: @rl_line; box-shadow: none; }
.reducers checkbutton check:checked { background: @rl_accent; color: @rl_on_accent; border-color: @rl_accent; }
.reducers checkbutton:focus-visible check { outline: 2px solid @rl_focus; outline-offset: 1px; }
.reducers separator { background: @rl_line; }
.reducers paned > separator { background: @rl_line; background-image: none; box-shadow: none; border: 0; padding: 0; margin: 0; min-width: 1px; min-height: 1px; }
.reducers headerbar { background: @rl_window; border-bottom: 1px solid @rl_line; box-shadow: none; min-height: 48px; }
.reducers headerbar windowcontrols button { background: transparent; border: 0; box-shadow: none; }
.reducers .cube-actions button { min-width: 19px; min-height: 19px; padding: 4px; background: transparent; border-color: transparent; }
.reducers .cube-actions button:hover { background: @rl_hover; border-color: @rl_line; }
.reducers .cube-actions button:checked { background: @rl_selected; border-color: @rl_accent; color: @rl_accent; }
.reducers button { background: @rl_surface; color: @rl_text; border: 1px solid @rl_line; border-radius: 5px; box-shadow: none; min-height: 28px; padding: 4px 10px; }
.reducers button:hover { background: @rl_hover; }
.reducers button.flat { background: transparent; border-color: transparent; }
.reducers button:focus-visible, .reducers entry:focus, .reducers spinbutton:focus-within { outline: 2px solid @rl_focus; outline-offset: 1px; }
.reducers button:disabled { opacity: 0.5; }
.reducers.recovery-popup .recovery-heading { padding: 15px 20px; border-bottom: 1px solid @rl_line; }
.reducers.recovery-popup .recovery-detail { padding: 18px 20px; }
.reducers.recovery-popup .recovery-actions { padding: 12px 20px; }
.reducers.recovery-popup .recovery-actions flowboxchild { padding: 0; }
window.reducers.close-card { background: transparent; box-shadow: none; }
.reducers .close-panel {
  background: @rl_surface; border: 1px solid @rl_line; border-radius: 16px;
  margin: 12px; box-shadow: 0 4px 12px @rl_panel_shadow;
}
.reducers .close-header { padding: 15px 18px 0 22px; }
.reducers .close-header button { padding: 0; min-width: 28px; min-height: 28px; }
.reducers .close-dot { color: @rl_warning; font-size: 10px; }
.reducers .close-body { padding: 15px 23px 24px; }
.reducers .close-question { font-size: 21px; font-weight: 650; }
.reducers .close-name { font-size: 16px; font-weight: 650; }
.reducers .close-file { padding: 12px; background: @rl_input; border: 1px solid @rl_line; border-radius: 10px; }
.reducers .close-thumb { transform: scale(1.48); }
.reducers .close-hint { color: mix(@rl_muted, @rl_text, .3); }
.reducers .close-actions { padding: 16px 22px; border-top: 1px solid @rl_line; }
.reducers .close-actions button { min-width: 66px; border-radius: 7px; }
.reducers .close-actions button.discard { color: mix(@rl_error, @rl_text, .5); }
@keyframes focus-out {
  from { opacity: 1; transform: scale(1); } to { opacity: 0; transform: scale(.945); }
}
.reducers .close-panel.focus-in {
  animation: enter-model 300ms cubic-bezier(.33333,1,.66667,1), enter-fade 235ms cubic-bezier(.33333,0,.66667,1);
}
.reducers .close-panel.focus-out { animation: focus-out 165ms ease-in both; }
.reducers.settings-panel .settings-heading { padding: 12px 20px; border-bottom: 1px solid @rl_line; }
.reducers.stage-manager .settings-heading { background: @rl_surface; color: @rl_text; }
.reducers.stage-manager .workspace-plane { background: mix(@rl_window, @rl_view_background, .38); }
.reducers.stage-manager .stage-tools {
  margin: 12px; padding: 4px; background: alpha(@rl_window, .92);
  border: 1px solid @rl_line; border-radius: 9px;
}
.reducers.stage-manager .stage-rail { padding: 12px 16px 16px; border-top: 1px solid @rl_line; }
.reducers.stage-manager .stage-rail button { padding: 3px 8px; min-height: 24px; font-size: 13px; }
.reducers.stage-manager .stage-rail button.stage-card { padding: 7px; }
.reducers.stage-manager .stage-controls { background: @rl_surface; padding: 14px 18px; }
.reducers.stage-manager .stage-controls .settings-page-title { font-size: 19px; }
.reducers.stage-manager .stage-accent, .reducers.stage-manager button.selected .field-label { color: @rl_accent; font-weight: 600; }
.reducers.stage-manager .stage-tools button { font-size: 13px; min-height: 22px; padding: 3px 8px; background: transparent; border-color: transparent; }
.reducers.stage-manager .stage-tools checkbutton { padding: 3px 6px; font-size: 13px; }
.reducers.stage-manager .stage-presets button { font-size: 12px; min-width: 22px; padding: 1px 3px; }
.reducers.stage-manager .stage-tools button:hover, .reducers.stage-manager .stage-rail button:hover { background: @rl_hover; }
.reducers.stage-manager .stage-tools button.selected, .reducers.stage-manager .stage-presets button.selected {
  background: @rl_selected; color: @rl_accent; border-color: @rl_accent;
}
.reducers.stage-manager .stage-tools button.stage-dial:checked {
  background: @rl_warning_bg; color: @rl_warning; border-color: @rl_warning_line;
}
.reducers.stage-manager .stage-tools checkbutton:disabled { opacity: .45; }
.reducers.stage-manager scale { padding: 6px 0; }
.reducers.stage-manager scale trough { min-height: 5px; background: @rl_trough; border: 0; box-shadow: none; }
.reducers.stage-manager scale slider { min-width: 18px; min-height: 18px; margin: -7px 0; background: @rl_accent; border-radius: 50%; border: 0; }
.reducers.stage-manager scale marks { color: @rl_muted; font-size: 12px; }
.reducers.settings-panel .settings-tabs { padding: 18px 12px; border-right: 1px solid @rl_line; background: @rl_surface; }
.reducers.settings-panel .settings-tabs button { background: transparent; border: 1px solid transparent; border-radius: 5px; padding: 11px 10px; }
.reducers.settings-panel .settings-tabs button:checked { color: @rl_text; background: @rl_selected; border-color: @rl_line; }
.reducers.settings-panel .settings-tabs button:hover { background: @rl_hover; }
.reducers.settings-panel .settings-page { padding: 22px 24px; }
.reducers.settings-panel .settings-page-title { font-size: 22px; font-weight: 600; padding-bottom: 5px; }
.reducers.settings-panel .settings-row { min-height: 32px; }
.reducers.settings-panel .settings-row dropdown { min-width: 160px; }
.reducers.settings-panel.mcp-settings-active .settings-heading { background: @rl_surface; }
.reducers.settings-panel .mcp-workspace,
.reducers.settings-panel .mcp-list { background: @rl_surface; border: 1px solid @rl_line; border-radius: 9px; }
.reducers.settings-panel .mcp-workspace { padding: 12px 14px; }
.reducers.settings-panel .mcp-section { font-size: 15px; font-weight: 600; }
.reducers.settings-panel .mcp-row { min-height: 45px; padding: 7px 12px; }
.reducers.settings-panel .mcp-row + .mcp-row { border-top: 1px solid @rl_line; }
.reducers.settings-panel .mcp-row:hover { background: alpha(@rl_hover, 0.56); }
.reducers.settings-panel .mcp-client-name { font-size: 14px; font-weight: 600; }
.reducers.settings-panel .mcp-filename { font-family: monospace; }
.reducers.settings-panel button.mcp-add { background: @rl_selected; border-color: @rl_line; font-weight: 600; }
.reducers.settings-panel button.mcp-add:hover { background: @rl_hover; border-color: @rl_accent; }
.reducers.settings-panel button.mcp-icon-action { min-width: 28px; padding: 4px; color: @rl_muted; }
.reducers.settings-panel button.mcp-icon-action:hover { background: @rl_hover; color: @rl_text; }
.reducers.settings-panel .mcp-empty { padding: 16px; }
.reducers.settings-panel .mcp-client-scroll scrollbar { background: @rl_window; border: 0; }
.reducers.settings-panel .mcp-client-scroll scrollbar trough { background: @rl_window; }
.reducers.settings-panel .mcp-client-scroll scrollbar slider { background: @rl_muted; border: 2px solid @rl_window; }
.reducers.settings-panel .settings-shortcut { color: @rl_muted; font-size: 12px; font-family: monospace; }
.reducers.settings-panel .settings-shortcuts .settings-row { min-height: 26px; }
.reducers.settings-panel .shortcut-binding { min-width: 156px; font-family: monospace; font-size: 12px; }
.reducers.settings-panel .shortcut-binding.custom-binding { border-color: @rl_accent; }
.reducers .shortcut-recorder { padding: 14px; background: @rl_surface; border: 1px solid @rl_accent; border-radius: 5px; }
.reducers .shortcut-recorder .recorded-shortcut { padding: 12px; background: @rl_input; border: 1px solid @rl_line; border-radius: 5px; font-family: monospace; font-size: 16px; }
.reducers.settings-panel .settings-footer { padding: 12px 20px; }
.reducers.settings-panel .theme-card { padding: 7px; border: 2px solid @rl_line; background: @rl_surface; }
.reducers.settings-panel .theme-card:checked { border-color: @rl_accent; background: @rl_selected; }
.reducers.settings-panel .theme-card label { font-size: 12px; }
.reducers.settings-panel .theme-color-entry { font-family: monospace; min-width: 86px; }
.reducers.settings-panel .theme-colors > title { padding: 8px 0; font-size: 14px; }
.reducers.settings-panel flowboxchild { padding: 0; }
.reducers .theme-file-chooser .view { background: @rl_input; color: @rl_text; }
.reducers .theme-file-chooser placessidebar, .reducers .theme-file-chooser placessidebar list { background: @rl_surface; color: @rl_text; }
.reducers .theme-file-chooser row:selected { background: @rl_selected; color: @rl_text; }
.reducers .theme-file-chooser row:hover { background: @rl_hover; }
 .reducers .studio-header { min-height: 60px; padding: 0 15px; border-bottom: 1px solid @rl_line; background: @rl_window; }
.reducers .studio-header button { font-size: 14px; line-height: 1.45em; min-height: 20px; padding: 6px 9px; }
.reducers .studio-header menubutton > button { font-size: 14px; }
.reducers .studio-header button.update-badge { border-radius: 999px; font-size: 13px; padding: 3px 12px; }
.reducers .studio-header button.update-badge:hover { background: shade(@rl_accent, 0.92); }
.reducers .studio-project > button { background: transparent; border-color: transparent; }
.reducers .file-menu > contents { padding: 4px 0; border-radius: 5px; background: @rl_surface; }
.reducers .file-menu button.model, .reducers .file-menu modelbutton { border: 0; border-radius: 0; background: transparent; background-image: none; box-shadow: none; padding: 6px 14px; min-height: 22px; font-size: 14px; }
.reducers .file-menu button.model:hover, .reducers .file-menu button.model:focus,
.reducers .file-menu modelbutton:hover, .reducers .file-menu modelbutton:focus { background: @rl_hover; color: @rl_text; }
.reducers .file-menu modelbutton:focus-visible { outline: 2px solid @rl_focus; outline-offset: -2px; }
.reducers .file-menu separator { margin: 4px 10px; }
.reducers .studio-header windowcontrols button { background: transparent; border: 0; box-shadow: none; min-height: 28px; padding: 4px; }
.reducers .brand-name { font-size: 11px; font-weight: 600; }
.reducers .project-home { background: @rl_window; padding: 14px; }
.reducers .project-home .home-sidebar { background: @rl_surface; border: 1px solid @rl_line; border-radius: 12px; padding: 10px; }
.reducers .project-home button.flat { padding: 10px 12px; border-radius: 7px; }
.reducers .project-home button.flat:hover { background: @rl_hover; }
.reducers .project-home .home-heading { font-size: 21px; font-weight: 600; }
.reducers .project-home .home-row { border-bottom: 1px solid @rl_line; }
.reducers .project-home .home-active {
  border: 1px solid mix(@rl_line, @rl_accent, .32);
  border-radius: 13px;
  background-image: linear-gradient(100deg, mix(@rl_window, @rl_accent, .13), @rl_window 90%);
  padding: 5px;
}
.reducers .project-home .home-active button.flat:hover { background: alpha(@rl_accent, .08); }
.reducers .project-home .home-model { transform: scale(1.48); }
.reducers .project-home .home-current { font-size: 19px; font-weight: 650; }
.reducers .project-home .home-active-label { color: @rl_accent; font-weight: 600; }
.reducers .project-home .home-draft { color: @rl_warning; }
.reducers .project-home .home-compact button.flat { padding: 5px 12px; }
.reducers .project-home .home-detail { font-size: 12px; }
.reducers .project-home .home-back { color: @rl_accent; }
.reducers .studio-header .document-name { font-weight: 400; }
.reducers .studio-header .muted { font-size: 11px; }
.reducers .studio-toolbar { padding: 7px 12px; border-bottom: 1px solid @rl_line; }
.reducers .studio-toolbar button { border-color: transparent; font-size: 14px; min-height: 24px; padding: 4px 9px; }
.reducers .family-chip { color: @rl_muted; font-size: 11px; line-height: 1.45em; padding: 3px 6px; margin-left: 7px; border: 1px solid @rl_line; border-radius: 4px; }
.reducers .eyebrow { color: @rl_muted; font-size: 11px; letter-spacing: 1px; padding-bottom: 3px; }
.reducers .sidebar dropdown > button { font-size: 12px; line-height: 1.45em; min-height: 24px; padding: 3px 7px; }
.reducers .sidebar spinbutton { font-size: 12px; line-height: 1.45em; }
.reducers .sidebar spinbutton.parameter-input { min-height: 32px; }
.reducers .sidebar spinbutton.parameter-input button { min-width: 12px; padding: 0; }
.reducers .sidebar spinbutton.parameter-input text { padding-left: 9px; padding-right: 9px; }
.reducers .sidebar spinbutton.parameter-input:focus-within text { padding-right: 9px; }
.reducers .sidebar .quick-search-opener { min-height: 24px; padding: 4px 9px; margin-top: 3px; font-size: 12px; }
.reducers .sidebar .parameter-heading { font-size: 12px; font-weight: 400; }
.reducers .sidebar button.model-restore { font-size: 12px; line-height: 1.45em; }
.reducers .sidebar .field-label { line-height: 1.45em; }
.reducers .sidebar .geometry-disclosure > expander-widget > box > title label { line-height: 1.45em; }
.reducers .sidebar .geometry-disclosure > expander-widget > box > title { line-height: 1.45em; padding: 11px 0; font-size: 12px; font-weight: 400; border-top: 1px solid @rl_line; border-radius: 0; }
.reducers .sidebar .geometry-disclosure > expander-widget > box > title > expander { min-width: 10px; min-height: 10px; -gtk-icon-size: 10px; }
.reducers .sidebar .geometry-disclosure { margin-top: 13px; }
/* The two short strokes are paint, not text in the accessible name. */
.reducers.parameter-ribbons .sidebar .geometry-disclosure { margin-top: 0; }
.reducers.parameter-ribbons .sidebar .parameter-section > expander-widget > box > title {
  min-height: 24px; padding: 6px 29px 6px 11px; border: 0; border-radius: 7px;
  color: @rl_text; font-size: 12px; font-weight: 500; line-height: 1.4em;
  background-color: mix(@rl_surface, @rl_hover, 0.35);
  background-image: linear-gradient(currentColor, currentColor), linear-gradient(currentColor, currentColor),
                    linear-gradient(to right, @rl_selected 42%, alpha(@rl_selected, 0) 58%);
  background-position: calc(100% - 11px) center, calc(100% - 16px) center, 100% 0;
  background-size: 12px 2px, 2px 12px, 250% 100%;
  background-repeat: no-repeat;
  transition: background-position 415ms ease-out, background-size 240ms ease-out,
              background-color 190ms ease-out, color 190ms ease-out;
}
.reducers.parameter-ribbons .sidebar .parameter-section > expander-widget > box > title > expander {
  min-width: 0; min-height: 0; -gtk-icon-size: 0; margin: 0; padding: 0; opacity: 0;
}
.reducers.parameter-ribbons .sidebar .parameter-section > expander-widget > box > title:hover {
  color: @rl_accent; background-color: @rl_hover;
}
.reducers.parameter-ribbons .sidebar .parameter-section.expanded > expander-widget > box > title {
  color: @rl_selected_ink;
  background-position: calc(100% - 11px) center, calc(100% - 16px) center, 0 0;
  background-size: 12px 2px, 2px 0, 250% 100%;
}
.reducers.parameter-ribbons .sidebar .parameter-section > expander-widget:focus-visible {
  outline: 2px solid @rl_field_label; outline-offset: 1px; border-radius: 7px;
}
.reducers.parameter-ribbons .sidebar .parameter-section > revealer > box { padding-top: 10px; }
.reducers.parameter-ribbons .sidebar .parameter-section > revealer > .parameter-group { padding-bottom: 0; }
@keyframes parameter-rise {
  from { opacity: 0; transform: translateY(12px) scale(0.97); }
  to { opacity: 1; transform: translateY(0) scale(1); }
}
.reducers.parameter-ribbons .sidebar .reveal-fields > revealer > box > * {
  animation: parameter-rise 225ms ease-out 190ms backwards;
}
.reducers.parameter-ribbons .sidebar .reveal-fields > revealer > box > :first-child { animation-delay: 50ms; }
.reducers.parameter-ribbons .sidebar .reveal-fields > revealer > box > :nth-child(2) { animation-delay: 120ms; }
.reducers .sidebar .primary-geometry { padding-bottom: 2px; }
.reducers .model-picker .step-title { font-weight: 500; line-height: 1.45em; }
.reducers .parameter-pair { padding-bottom: 0; }
.reducers .sidebar { background: @rl_window; }
.reducers .model-picker { padding: 6px 6px 0; }
.reducers .model-picker .field-label { line-height: 1.15em; }
.reducers .model-picker dropdown > button { min-height: 18px; padding: 1px 7px; }
.reducers .field-label { color: @rl_muted; font-size: 12px; }
.reducers .muted, .reducers .result-title, .reducers .result-detail { color: @rl_muted; font-size: 12px; }
.reducers .step-title, .reducers .parameter-heading { font-weight: 600; font-size: 14px; }
.reducers .action-title { font-weight: 600; color: @rl_text; }
.reducers dropdown > button { background: @rl_input; border: 1px solid @rl_line; border-radius: 4px; min-height: 31px; padding: 3px 8px; }
.reducers spinbutton { background: @rl_input; border: 1px solid @rl_line; border-radius: 4px; min-height: 30px; }
.reducers spinbutton button { background: transparent; border: 0; min-width: 16px; padding: 2px; }
.reducers entry { background: @rl_input; color: @rl_text; border: 1px solid @rl_line; border-radius: 4px; min-height: 30px; }
.reducers .page-nav { padding: 0 9px; margin-top: 6px; border-top: 1px solid @rl_line; border-bottom: 1px solid @rl_line; }
.reducers .page-nav button { background: transparent; border: 0; border-bottom: 2px solid transparent; border-radius: 0; padding: 9px 3px; font-size: 12px; min-width: 42px; }
.reducers switch.theme-switch { min-width: 32px; min-height: 16px; padding: 2px; border-radius: 12px; border: 1px solid @rl_line; background: @rl_trough; }
.reducers switch.theme-switch:checked { background: @rl_accent; border-color: @rl_accent; }
.reducers switch.theme-switch slider { min-width: 14px; min-height: 14px; margin: 0; border-radius: 50%; background: #ffffff; border: 0; box-shadow: none; }

.reducers .page-nav button.dimensions-tab { min-width: 72px; }
.reducers .page-nav button.assembly-tab { min-width: 59px; }
.reducers .page-nav button:checked { background: transparent; color: @rl_accent; border-bottom-color: @rl_accent; box-shadow: none; }
.reducers .parameter-scroll { padding: 4px 14px 12px; }
.reducers .parameter-group { padding-bottom: 12px; }
.reducers .sidebar-actions { padding: 9px 12px; border-top: 1px solid @rl_line; }
.reducers .sidebar-actions button { font-size: 12px; }
.reducers expander > title { padding: 9px 0; font-weight: 500; font-size: 13px; }
.reducers button.primary, .reducers menubutton.primary > button { background: @rl_accent; color: @rl_on_accent; border-color: @rl_accent; font-weight: 600; }
.reducers .viewbar { padding: 0; background: transparent; border: 0; }
.reducers .viewbar button { min-height: 24px; font-size: 14px; padding: 4px 10px; }
.reducers .viewbar button:checked { background: @rl_selected; border-color: @rl_accent; }
.reducers .viewbar button:checked, .reducers .viewbar button:checked label { color: @rl_accent; }
.reducers .viewbar checkbutton { font-size: 12px; }
.reducers .preview-frame { background: @rl_preview; }
.reducers .preview-state { background: @rl_preview_state; color: @rl_preview_text; border: 1px solid @rl_preview_line; border-radius: 4px; padding: 5px 9px; font-size: 12px; }
.reducers .playback-bar { padding: 6px 14px; border-top: 1px solid @rl_line; border-bottom: 1px solid @rl_line; }
.reducers .playback-bar button { font-size: 14px; line-height: 1.45em; min-height: 20px; padding: 6px 9px; }
.reducers .playback-bar > box > label { font-size: 11px; line-height: 1.45em; }
.reducers .playback-bar.enlarged-transport button { padding-top: 3px; padding-bottom: 3px; }
.reducers .playback-bar.compact-transport { padding-top: 0; padding-bottom: 0; }
.reducers .playback-bar.compact-transport button.motion-connections { font-size: 12px; }
.reducers .stage-results + .compact-transport .motion-transport-row .muted { font-size: 11px; }
.reducers .stage-results + .compact-transport .motion-phase { padding: 3px 4px; }
.reducers .playback-bar entry { font-size: 12px; line-height: 1.45em; min-height: 18px; padding: 5px 7px; }
.reducers .playback-bar entry { font-variant-numeric: tabular-nums; }
.reducers .results-strip { background: @rl_surface; border-top: 1px solid @rl_line; padding: 10px 18px; }
.reducers .metric-card { padding: 0 20px; background: transparent; border-radius: 0; border-left: 1px solid @rl_line; }
.reducers .results-strip flowboxchild:first-child .metric-card { padding-left: 0; border-left: 0; }
.reducers .result-number { color: @rl_number; font-size: 28px; font-weight: 500; line-height: 1.2em; }
.reducers .result-small { color: @rl_number; font-size: 20px; font-weight: 500; }
.reducers .result-unit { color: @rl_muted; font-size: 15px; }
.reducers .result-title { font-size: 13px; line-height: 1.45em; margin-bottom: 0; }
.reducers .result-detail { font-size: 11px; line-height: 1.45em; margin-top: 0; }
.reducers .results-strip > flowboxchild { padding: 0; }
.reducers .metric-card:disabled { opacity: 0.5; }
.reducers .warning-bar { background: @rl_warning_bg; border: 1px solid @rl_warning_line; border-radius: 8px; padding: 9px 12px; }
.reducers .warning-bar.invalid { background: @rl_error_bg; border-color: @rl_invalid_line; }
.reducers .warning-bar.invalid .study { color: @rl_error; }
.reducers button.viewport-notice-count { background: @rl_warning_bg; border-color: @rl_warning_line; color: @rl_warning; min-height: 19px; padding: 3px 7px; font-size: 12px; }
.reducers button.viewport-notice-count.invalid { background: @rl_error_bg; border-color: @rl_invalid_line; color: @rl_error; }
.reducers button.notice-close { min-height: 20px; min-width: 20px; padding: 0; }
.reducers .study { color: @rl_warning; font-size: 12px; }
.reducers .error { color: @rl_error; font-size: 12px; }
.reducers .derived { background: @rl_derived; }
.reducers .derived-output { background: @rl_input; border: 1px solid @rl_line; border-left: 2px solid @rl_accent; border-radius: 4px; padding: 4px 8px; font-size: 16px; min-width: 42px; }
.reducers .field-error { border-color: @rl_field_error; }
.reducers button.field-limit-action {
  min-height: 24px; padding: 3px 10px; border-radius: 7px; font-weight: 600;
  color: mix(@rl_text, @rl_accent, 0.35); background: mix(@rl_window, @rl_accent, 0.10);
  border-color: mix(@rl_line, @rl_accent, 0.55);
}
.reducers button.field-limit-action:hover { background: mix(@rl_window, @rl_accent, 0.18); border-color: @rl_accent; }
.reducers button.field-limit-action:active { background: mix(@rl_window, @rl_accent, 0.27); }
.reducers .field-feedback { padding: 2px 0 3px; }
.reducers .io-role { min-height: 26px; }
.reducers .io-inline > :first-child { min-width: 58px; }
.reducers .io-value { font-size: 13px; font-weight: 500; }
.reducers .io-inline .io-value { padding: 3px 7px; }
.reducers .io-output .io-value { color: @rl_accent; }
.reducers .io-role dropdown > button { padding-right: 4px; line-height: 1.16em; }
.reducers .io-result { color: @rl_io_result; font-size: 12px; }
.reducers button.catalog-opener { background: @rl_hover; border: 0; border-radius: 5px; padding: 6px; min-height: 48px; }
.reducers button.catalog-opener:hover { background: @rl_active; }
.reducers .catalog-thumbnail { background: @rl_view_background; border-radius: 4px; }
.reducers .catalog-grid-symbol { color: @rl_muted; }
.reducers .catalog-name { font-size: 13px; line-height: 1.15em; font-weight: 500; }
.reducers .catalog-summary { font-size: 11px; line-height: 1.15em; color: @rl_muted; }
.reducers .motion-sidebar { padding: 12px; }
.reducers .motion-section-title { min-height: 25px; font-size: 13px; }
.reducers .drive-member-card { padding: 3px 2px; min-height: 24px; border: 1px solid @rl_line; border-radius: 5px; background: @rl_input; }
.reducers .drive-member-card radio { min-width: 0; min-height: 0; -gtk-icon-size: 0; margin: 0; padding: 0; border: 0; opacity: 0; }
.reducers .drive-member-card:hover { background: @rl_hover; }
.reducers .drive-member-card:checked { background: @rl_selected; color: @rl_selected_ink; border-color: @rl_accent; }
.reducers .drive-member-name { font-size: 12px; font-weight: 500; }
.reducers .drive-member-card:checked .drive-member-name { font-weight: 600; }
.reducers .drive-reset { font-size: 11px; color: @rl_muted; padding: 6px 7px; min-height: 0; border: 0; }

.reducers .footer { padding: 8px 15px; border-top: 1px solid @rl_line; }
.reducers .footer button { font-size: 12px; }
.reducers .status { color: @rl_status; font-size: 12px; }
.reducers .status.error { color: @rl_error; }
.reducers .connected { color: @rl_status; }
/* Motion hierarchy: preserve the two-row transport and exact rate controls. */
.reducers .playback-bar .motion-play { background: @rl_accent; color: @rl_on_accent; border-color: @rl_accent; }
.reducers .playback-bar .motion-play.playing { background: @rl_selected; color: @rl_accent; }
.reducers .playback-bar .motion-phase { padding: 3px 8px; border-left: 1px solid @rl_line; }
.reducers .motion-input-row { border-top: 1px solid @rl_line; padding-top: 4px; }
.reducers .playback-bar button { padding-top: 4px; padding-bottom: 4px; }
.reducers .playback-bar entry.motion-rate { background: @rl_input; border-color: @rl_io_line; }
.reducers .playback-bar .motion-step { min-width: 18px; padding-left: 4px; padding-right: 4px; }
.reducers .playback-bar button.motion-direction { min-width: 26px; min-height: 24px; padding: 3px 4px; }
.reducers .playback-bar .motion-direction:checked { background: @rl_selected; color: @rl_accent; border-color: @rl_accent; }
.reducers .io-stage { border: 1px solid @rl_line; border-radius: 5px; }
.reducers .io-stage > label { font-size: 12px; color: @rl_text; }
.reducers .io-stage .io-role .field-label { font-size: 11px; color: @rl_muted; }
.reducers .motion-demos button { font-size: 11px; min-height: 22px; padding: 3px 7px; }
.reducers .motion-notes > title, .reducers .motion-notes > expander-widget > box > title { padding: 4px 0; }
.reducers .motion-notes > expander-widget > box > title label { font-size: 12px; font-weight: 400; color: @rl_muted; }
.reducers .motion-input-error { color: @rl_error; font-size: 12px; }
.reducers popover > contents { background: alpha(@rl_surface, 0.89); color: @rl_text; border: 1px solid @rl_line; border-radius: 10px; padding: 12px; box-shadow: 0 12px 35px alpha(@rl_preview, 0.35); }
.reducers popover list, .reducers popover listview { background: transparent; color: @rl_text; }
.reducers popover row:selected { background: alpha(@rl_accent, 0.14); color: @rl_accent; }
.reducers popover row:hover, .reducers popover modelbutton:hover { background: @rl_hover; }
.reducers dropdown > button { background: @rl_surface; border-radius: 6px; }
.reducers dropdown > button:hover { background: @rl_hover; }
.reducers dropdown > button:checked { background: @rl_selected; border-color: @rl_accent; color: @rl_accent; }

.reducers .catalog-card { padding: 10px; background: @rl_surface; border-radius: 8px; }
.reducers .catalog-card.selected { border-color: @rl_accent; background: @rl_selected; }
.reducers button.stage-card { padding: 9px; background: @rl_surface; border-radius: 8px; }
.reducers button.stage-gap { min-width: 24px; padding: 1px; border: 0; color: @rl_muted; background: transparent; }
.reducers button.stage-gap:hover, .reducers button.stage-gap.selected { background: @rl_selected; color: @rl_accent; }
.reducers .stage-navigation {
  padding: 5px; background: @rl_window; border: 1px solid @rl_line;
  border-radius: 10px; box-shadow: 0 3px 12px alpha(black, 0.26);
}
.reducers .stage-navigation > separator { margin: 0 1px; }
.reducers .stage-modes { padding-left: 6px; border-left: 1px solid @rl_line; }
.reducers .stage-menu .stage-modes { border-left-color: transparent; }
.reducers .stage-picker > button, .reducers button.stage-mode, .reducers button.chain-toggle {
  min-height: 31px; padding: 0 10px; font-size: 13px; background: transparent; border-color: transparent;
}
.reducers button.chain-toggle { min-width: 31px; padding: 0; }
.reducers .stage-picker > button {
  min-width: 112px; font-weight: 600; color: @rl_accent; background: @rl_surface; border-color: @rl_line;
}
.reducers popover.stage-menu > contents {
  background: @rl_surface; padding: 6px; box-shadow: 0 4px 12px alpha(@rl_preview, 0.35);
}
.reducers button.stage-choice { padding: 7px 8px; font-size: 13px; border-color: transparent; }
.reducers .stage-ratio { font-size: 12px; color: @rl_field_label; }
.reducers button.stage-choice:hover, .reducers button.chain-toggle:hover,
.reducers button.stage-mode:hover { background: @rl_hover; }
.reducers button.stage-choice:checked { color: @rl_selected_ink; background: @rl_selected; }
.reducers .stage-picker > button:hover, .reducers .stage-picker > button:checked,
.reducers button.stage-mode:checked { color: @rl_selected_ink; background: @rl_selected; border-color: @rl_accent; }
.reducers button.stage-card.selected {
  box-shadow: inset 0 0 0 1px @rl_accent; color: @rl_accent; background: @rl_selected;
}
.reducers .catalog-card label { font-size: 13px; min-height: 36px; }
.reducers.model-catalog flowboxchild { padding: 0; }
.reducers.model-catalog picture { background: @rl_view_background; border-radius: 5px; }
.reducers .choice-row { padding: 7px 9px; }
.reducers .choice-popover > contents { padding: 5px; border-radius: 8px; box-shadow: 0 4px 12px alpha(@rl_preview, 0.3); }
.reducers .choice-popover row { padding: 0; margin: 1px 0; min-height: 0; }
.reducers .choice-popover .choice-row { padding: 5px 8px; min-height: 20px; font-size: 14px; }
.reducers .choice-tick { opacity: 0; }
.reducers .choice-popover row:selected .choice-tick { opacity: 1; }
.reducers .choice-popover scrolledwindow, .reducers .choice-popover listview { padding: 0; border: 0; }
.reducers progressbar trough { background: @rl_trough; }
.reducers progressbar progress { background: @rl_accent; border-color: @rl_accent; }
.reducers .tool-dock { background: alpha(@rl_surface, 0.89); border: 1px solid @rl_line; border-radius: 10px; }
.reducers .cad-split { border-spacing: 0; border: 1px solid @rl_line; border-radius: 6px; background: @rl_surface; }
.reducers .studio-header .cad-split button { font-size: 12px; line-height: 1.45em; min-height: 18px; padding: 7px 9px; border: 0; border-radius: 0; background: transparent; }
.reducers .studio-header .cad-split menubutton > button { border-left: 1px solid @rl_line; padding: 7px; }
.reducers .studio-header .cad-split button:hover { background: @rl_hover; }
.reducers button.export-blocked, .reducers menubutton.export-blocked > button,
.reducers .studio-header .cad-split.export-blocked button,
.reducers .cad-popover.cad-popover button.export-blocked {
    background: @rl_error_bg; color: @rl_error; border-color: @rl_error_line; opacity: 1;
}
.reducers .studio-header .cad-split.export-blocked { border-color: @rl_error_line; }
.reducers .header-popover > contents { background: @rl_surface; border: 1px solid @rl_line; border-radius: 9px; padding: 12px; }
.reducers .header-popover .header-menu-title { font-size: 14px; font-weight: 500; line-height: 1.45em; margin-bottom: 3px; }
.reducers .cad-popover .cad-connection-row { padding: 10px 0; border-top: 1px solid @rl_line; }
.reducers .cad-popover .cad-connection-name { font-size: 14px; line-height: 1.45em; }
.reducers .cad-popover .cad-connection-status { font-size: 11px; line-height: 1.45em; color: @rl_muted; }
.reducers .cad-popover .cad-connected { color: @rl_accent; }
.reducers .header-popover.header-popover button { font-size: 12px; line-height: 1.45em; min-height: 18px; padding: 6px 9px; border: 1px solid @rl_line; border-radius: 6px; background: transparent; }
.reducers .cad-popover .cad-connection-row button { font-size: 14px; }
.reducers .header-popover button.flat { border-color: transparent; }
.reducers .header-popover button:hover { background: @rl_hover; }
.reducers .header-popover .header-menu-footer { padding-top: 8px; border-top: 1px solid @rl_line; }
.reducers .header-popover .header-menu-footer button { padding: 6px 3px; }
.reducers .export-popover .header-menu-footer flowboxchild { padding: 0; }
.reducers .tool-nav { padding: 13px 14px; border-bottom: 1px solid @rl_line; }
.reducers .tool-dock.display-panel { background: @rl_surface; }
.reducers .tool-dock.tool-workspace { background: @rl_surface; box-shadow: 0 5px 16px alpha(black, .24); }
.reducers .tool-workspace .tool-nav { padding: 5px 10px; background: mix(@rl_surface, @rl_accent, .045); }
.reducers .tool-workspace .tool-nav .overlay-category { font-size: 10px; color: @rl_accent; }
.reducers .tool-workspace .tool-drawing { background: @rl_view_background; border-right: 1px solid @rl_line; }
.reducers .tool-workspace .heading { color: @rl_accent; }
.reducers .tool-workspace label { font-variant-numeric: tabular-nums; }
.reducers .display-panel .tool-nav { padding-top: 5px; padding-bottom: 5px; }
.reducers .display-options dropdown > button { padding-top: 3px; padding-bottom: 3px; }
.reducers .display-options flowboxchild { padding: 0; }
.reducers .bom-preview-panel { background: @rl_surface; border: 1px solid @rl_line; border-radius: 5px; padding: 6px; }
.reducers .bom-table list { background: @rl_input; }
.reducers .bom-row-content { padding: 7px 9px; }
.reducers .bom-row-content label { font-variant-numeric: tabular-nums; }
.reducers .bom-table-heading { background: @rl_surface; }
.reducers .bom-table row { border-bottom: 1px solid @rl_line; padding: 0; }
.reducers .bom-table row:selected { box-shadow: inset 3px 0 @rl_accent; }
.reducers .bom-table row:selected { background: @rl_selected; color: @rl_text; }
.reducers .bom-details { border-top: 1px solid @rl_line; padding-top: 10px; }
.reducers .bom-cad { padding: 7px 9px; background: @rl_surface; border-left: 2px solid @rl_line; }
.reducers .bom-count { color: @rl_accent; }
.reducers.bom-window .support-warning { border-left: 2px solid @rl_accent; padding: 5px 9px; background: @rl_input; color: @rl_text; }
.reducers.bom-window .linked button { padding: 4px 8px; }
.reducers.bom-window .linked button:checked { background: @rl_selected; color: @rl_text; border-color: @rl_accent; }
.reducers .report-index { background: @rl_surface; border-right: 1px solid @rl_line; padding: 18px 12px; }
.reducers .report-index button { background: transparent; padding: 9px; }
.reducers .report-index button:checked { color: @rl_text; background: @rl_selected; border-color: @rl_accent; }
.reducers .report-row { padding: 10px 6px; border-bottom: 1px solid @rl_line; }
.reducers .report-key { font-weight: 600; }
.reducers .report-value { font-size: 16px; font-weight: 600; font-variant-numeric: tabular-nums; color: @rl_accent; }
.reducers .report-note { color: @rl_muted; line-height: 1.45em; }
.reducers.calculation-reader expander > title { padding: 12px 4px; background: @rl_surface; }
.reducers.calculation-reader expander:focus-visible > title { outline: 2px solid @rl_focus; outline-offset: -2px; }
.reducers .report-row button { padding: 4px 10px; color: @rl_accent; }
.reducers .tool-nav button { padding: 3px 7px; font-size: 12px; }
.reducers .overlay-category { color: @rl_muted; font-size: 11px; }
.reducers .tool-nav .step-title { font-size: 14px; font-weight: 500; }
.reducers .tool-chooser button { background: transparent; border: 0; min-height: 20px; padding: 10px; font-size: 14px; line-height: 1.45em; }
.reducers .tool-chooser button:hover { background: @rl_active; }
.reducers .tool-nav button:checked { border-color: @rl_accent; background: @rl_selected; }
.reducers .tool-dock list { background: @rl_input; border: 1px solid @rl_line; border-radius: 4px; }
.reducers .tool-dock row { padding: 8px; border-bottom: 1px solid @rl_line; }
.reducers .display-options dropdown > button row { border-bottom: 0; }
.reducers .tool-dock row:selected { background: @rl_selected; color: @rl_text; }
.reducers textview text { background: @rl_input; color: @rl_text; }
.reducers .tool-dock flowboxchild { padding: 0; }
.reducers .tool-dock .sidebar-actions { padding: 3px 12px; }
.reducers .search-proposal-summary { font-weight: 600; padding: 6px 0; }
.reducers.enlarged-text .results-strip { padding-top: 10px; padding-bottom: 10px; }
.reducers .measurement { background: @rl_input; border: 1px solid @rl_line; border-radius: 5px; padding: 10px; font-variant-numeric: tabular-nums; }
.reducers .document-name { font-weight: 600; }
.reducers .playback-bar scale { padding: 4px 0; min-height: 18px; }
.reducers .playback-bar scale trough { min-height: 4px; background: @rl_trough; border: 0; box-shadow: none; }
.reducers .playback-bar scale highlight { background: @rl_accent; border-color: @rl_accent; box-shadow: none; }
.reducers .playback-bar scale slider { min-width: 18px; min-height: 18px; margin: -7px 0; padding: 0; background: @rl_accent; border-color: @rl_accent; box-shadow: none; }
/* The playing phase is an activity cue, filled independently of its value. */
.reducers .playback-bar scale.motion-phase-scale trough { min-height: 8px; border-radius: 5px; }
.reducers .playback-bar scale.motion-phase-scale slider { margin-top: -5px; margin-bottom: -5px; }
.reducers .playback-bar scale.motion-phase-scale.playing trough {
  background: transparent;
}
.reducers .playback-bar scale.motion-phase-scale.playing highlight { background: transparent; border-color: transparent; }
.reducers .playback-bar scale.motion-phase-scale.playing slider { opacity: 0; }
.reducers .explode-control scale trough { min-height: 4px; background: @rl_trough; border-color: @rl_trough; box-shadow: none; }
.reducers .explode-control scale highlight { background: @rl_accent; border-color: @rl_accent; box-shadow: none; }
.reducers .explode-control scale slider { min-width: 18px; min-height: 18px; margin: -7px 0; padding: 0; background: @rl_slider; border-color: @rl_slider; box-shadow: none; }
'''

_PLANE_CSS = '''
@define-color panel_edge mix(@rl_line, @rl_muted, 0.12);
window.reducers.armonia.solid-csd, window.reducers.armonia.csd {
  border-color: @rl_line; outline-color: @rl_line; box-shadow: none;
}
.reducers.armonia .workspace-plane, .reducers.armonia .project-home { background: @rl_view_background; }
.reducers.armonia .workspace-plane > windowhandle { margin: 12px 12px 0; }
.reducers.armonia .studio-toolbar, .reducers.armonia .workspace-split { margin: 12px 12px 0; }
.reducers.armonia .footer { margin: 12px; }
.reducers.armonia .workspace-split > separator { min-width: 12px; background: transparent; }
.reducers.armonia .workspace-split > separator:hover {
  background: linear-gradient(to right, transparent 43%, @rl_accent 43%, @rl_accent 57%, transparent 57%);
}
.reducers.armonia .studio-header, .reducers.armonia .studio-toolbar, .reducers.armonia .sidebar,
.reducers.armonia .results-strip .metric-card, .reducers.armonia .playback-bar, .reducers.armonia .footer {
  background: @rl_window; border: 0; border-radius: 16px;
  box-shadow: inset 0 0 0 1px @panel_edge, 0 5px 12px @rl_panel_shadow;
}
.reducers.armonia .studio-header, .reducers.armonia .footer { background: @rl_input; }
.reducers.armonia .footer { min-height: 20px; border-radius: 12px; }
.reducers.armonia .studio-toolbar menubutton > button { background: transparent; }
.reducers.armonia .studio-toolbar button, .reducers.armonia .studio-project > button,
.reducers.armonia .studio-header .cad-split:not(.export-blocked) button { color: @rl_field_label; }
.reducers.armonia .studio-header .cad-split:not(.export-blocked) { background: @rl_window; }
.reducers.armonia .studio-header windowcontrols button:hover, .reducers.armonia .studio-toolbar button:hover,
.reducers.armonia .studio-project > button:hover { color: @rl_text; background: @rl_hover; }
.reducers.armonia .family-chip { background: @rl_surface; color: @rl_field_label; border-color: transparent; }
.reducers.armonia button.catalog-opener { background: @rl_surface; box-shadow: inset 0 0 0 1px @rl_line; border-radius: 7px; }
.reducers.armonia .catalog-grid-symbol, .reducers.armonia .quick-search-opener image { color: @rl_accent; }
.reducers.armonia .sidebar .quick-search-opener { background: @rl_window; border-color: @panel_edge; color: @rl_field_label; }
.reducers.armonia .sidebar .quick-search-opener:hover, .reducers.armonia button.catalog-opener:hover { background: @rl_hover; }
.reducers.armonia .page-nav { border-top-color: transparent; }
.reducers.armonia .page-nav button:checked { background: linear-gradient(transparent, alpha(@rl_accent, 0.07)); }
.reducers.armonia .sidebar .field-label { color: @rl_field_label; }
.reducers.armonia .sidebar entry:not(.field-error), .reducers.armonia .sidebar spinbutton:not(.field-error),
.reducers.armonia .sidebar dropdown > button { border-color: @panel_edge; border-radius: 5px; }
.reducers.armonia .sidebar entry:not(.field-error):focus-within,
.reducers.armonia .sidebar spinbutton:not(.field-error):focus-within { border-color: @rl_accent; }
.reducers.armonia .preview-frame, .reducers.armonia .results-strip { background: transparent; border: 0; }
.reducers.armonia .viewbar button:not(:checked), .reducers.armonia .cube-actions button:not(:checked) {
  background: @rl_window; color: @rl_preview_text; border-color: @rl_line; border-radius: 6px;
}
.reducers.armonia .viewbar button:not(:checked):hover, .reducers.armonia .cube-actions button:not(:checked):hover {
  background: @rl_active; color: @rl_accent;
}
.reducers.armonia .results-strip { padding: 0; }
.reducers.armonia .results-strip flowboxchild + flowboxchild { padding-left: 6px; }
.reducers.armonia .results-strip flowboxchild:not(:last-child) { padding-right: 6px; }
.reducers.armonia .results-strip flowboxchild .metric-card {
  padding: 10px 18px; background: mix(@rl_surface, @rl_window, 0.27);
}
.reducers.armonia.enlarged-text .stage-results flowboxchild .metric-card {
  padding-top: 8px; padding-bottom: 8px;
}
.reducers.armonia .results-strip .result-title { color: @rl_field_label; }
.reducers.armonia .results-strip flowboxchild:first-child .result-number,
.reducers.armonia .results-strip flowboxchild:first-child .result-small { color: @rl_accent; }
.reducers.armonia .playback-bar { margin-top: 12px; padding-top: 7px; padding-bottom: 7px; }
.reducers.armonia .playback-bar.compact-transport { padding-top: 1px; padding-bottom: 1px; }
.reducers.armonia .playback-bar .motion-play { background: @rl_selected; color: @rl_accent; border-color: mix(@rl_selected, @rl_accent, 0.45); }
.reducers.armonia .playback-bar .motion-play.playing { background: @rl_accent; color: @rl_on_accent; }
.reducers.armonia .playback-bar scale slider { background: @rl_slider; box-shadow: inset 0 0 0 3px @rl_accent; }
@keyframes enter-fade { from { opacity: 0; } to { opacity: 1; } }
@keyframes enter-model { from { transform: scale(0.91); } to { transform: scale(1); } }
.reducers.opening .workspace-model {
  animation: enter-model 300ms cubic-bezier(0.33333,1,0.66667,1), enter-fade 235ms cubic-bezier(0.33333,0,0.66667,1);
}
'''


def _entrance_css():
    # Short edge-relative travel at the reference size, capped for wide panels.
    for name, selector, delay, axis, distance in (
            ('header', '.studio-header', 425, 'Y', -62),
            ('toolbar', '.studio-toolbar', 390, 'Y', -82),
            ('sidebar', '.sidebar', 540, 'X', -115),
            ('tools', '.viewbar', 485, 'X', 86),
            ('cube', '.navigation-controls', 485, 'X', 86),
            ('left', '.results-strip flowboxchild:first-child', 430, 'Y', 115),
            ('middle', '.results-strip flowboxchild:nth-child(2)', 400, 'Y', 115),
            ('right', '.results-strip flowboxchild:nth-child(3)', 440, 'Y', 115),
            ('playback', '.playback-bar', 465, 'Y', 86),
            ('footer', '.footer', 520, 'Y', 55)):
        yield f'''
@keyframes enter-{name} {{
  from {{ transform: translate{axis}({distance}px); }} to {{ transform: translate{axis}(0); }}
}}
.reducers.opening {selector} {{
  animation: enter-{name} 520ms cubic-bezier(0.33333,1,0.66667,1) {delay}ms backwards,
             enter-fade 413ms cubic-bezier(0.33333,0,0.66667,1) {delay}ms backwards;
}}
'''


def _home_css():
    """Local transforms leave the editor, scroll positions and header stationary."""
    for name, shift, scale in (
            ('sidebar', 18, 1), ('command', 16, 1), ('heading', 14, 1),
            ('row', 28, .97), ('thumb', 0, .70)):
        yield f'''@keyframes home-in-{name} {{
            from {{ opacity: 0; transform: translateY({shift}px) scale({scale}); }}
            to {{ opacity: 1; transform: translateY(0) scale(1); }}
        }}'''
    for name, shift, scale in (
            ('sidebar', 14, 1), ('command', 10, 1), ('heading', 10, 1),
            ('row', 17, .98), ('thumb', 0, .78)):
        yield f'''@keyframes home-out-{name} {{
            from {{ opacity: 1; transform: translateY(0) scale(1); }}
            to {{ opacity: 0; transform: translateY({shift}px) scale({scale}); }}
        }}'''
    def rule(selector, name, duration, delay, closing=False):
        direction = 'out' if closing else 'in'
        easing = 'ease-in' if closing else ('ease-out' if name == 'row' else 'cubic-bezier(.33333,1,.66667,1)')
        return (f'.project-home.home-{direction} {selector} {{'
                f' animation: home-{direction}-{name} {duration}ms {easing} {delay}ms both; }}\n')
    yield rule('.home-sidebar', 'sidebar', 235, 0)
    yield rule('.home-sidebar', 'sidebar', 165, 145, True)
    yield rule('.home-heading', 'heading', 200, 145)
    yield rule('.home-heading', 'heading', 140, 90, True)
    for i in range(6):
        yield rule(f'.home-command-{i}', 'command', 190, 10+i*30)
        yield rule(f'.home-command-{i}', 'command', 120, 95+(5-i)*15, True)
    for i in range(5):
        yield rule(f'.home-rise-{i}', 'row', 235, 205+i*55)
        yield rule(f'.home-rise-{i} .home-thumb', 'thumb', 200, 283+i*55)
    for i in range(4):
        yield rule(f'.home-fall-{i}', 'row', 145, 20+i*32, True)
        yield rule(f'.home-fall-{i} .home-thumb', 'thumb', 105, i*32, True)


class WorkspacePlane(Gtk.Box):
    """One camera-aligned surface under the live controls and transparent GLArea."""

    def __init__(self, app):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, css_classes=['workspace-plane'])
        self.app = app
        self.progress = 1.
        self.home_page = None
        self.cached_key = self.cached_grid = None
        self.tick = 0

    def open(self):
        view = self.app.canvas
        if not (view.workspace_plane and view.scene and view.scene.parts and
                self.get_settings().get_property('gtk-enable-animations')):
            return
        self.progress = 0.
        self.start = self.waiting = None
        self.tick = self.add_tick_callback(self._advance)
        self.connect('unmap', lambda *_: self.finish())
        self.input = Gtk.EventControllerLegacy(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        self.input.connect('event', self._interrupt)
        self.app.win.add_controller(self.input)

    def _interrupt(self, controller, event):
        # PyGObject may omit the event argument on the legacy controller.
        event = event or controller.get_current_event()
        if event is None:
            return False
        if event.get_event_type() in (Gdk.EventType.BUTTON_PRESS, Gdk.EventType.KEY_PRESS,
                                      Gdk.EventType.TOUCH_BEGIN, Gdk.EventType.SCROLL):
            self.finish()
        return False

    def finish(self):
        if self.tick:
            self.remove_tick_callback(self.tick)
            self.tick = 0
            self.app.win.remove_controller(self.input)
            self.app.win.remove_css_class('opening')
            self.progress = 1.
            self.queue_draw()

    def _advance(self, widget, clock):
        view = self.app.canvas
        now = clock.get_frame_time()/1000
        if (view.failure or view.get_error() or not view.scene or
                not self.get_settings().get_property('gtk-enable-animations')):
            self.finish()
            return False
        if self.start is None:
            if not view.render_serial:
                # Fail open if a driver never delivers a first frame.
                if self.waiting is None:
                    self.waiting = now
                elif now-self.waiting > 1500:
                    self.finish()
                return bool(self.tick)
            self.start = now
            self.app.win.add_css_class('opening')
        elapsed = now-self.start
        if elapsed >= 1060:
            self.finish()
            return False
        self.progress = max(0., min(1., (elapsed-235)/765))
        self.queue_draw()
        return True

    def do_snapshot(self, snapshot):
        view = self.app.canvas
        if self.tick and self.start is None:
            # GTK must still visit the GLArea to realize its first actual model.
            snapshot.push_opacity(0)
            Gtk.Box.do_snapshot(self, snapshot)
            snapshot.pop()
            return
        grid_opacity = 1.
        if self.home_page is not None and self.home_page.get_visible():
            grid_opacity -= self.home_page.get_opacity()
        if (grid_opacity > 0 and view.workspace_plane
                and view.scene and not view.tooth_detail and
                view.get_mapped() and self.progress > 0):
            ok, rect = self.app.preview_overlay.compute_bounds(self)
            if ok:
                if grid_opacity < 1:
                    snapshot.push_opacity(grid_opacity)
                self._plane(snapshot, view, rect)
                if grid_opacity < 1:
                    snapshot.pop()
        Gtk.Box.do_snapshot(self, snapshot)

    def _plane(self, snapshot, view, rect):
        from component_geometry import project
        width, height = self.get_width(), self.get_height()
        x, y, w, h = rect.get_x(), rect.get_y(), rect.get_width(), rect.get_height()
        color = view.palette['grid']
        scene = view.scene
        mask_scale = self.get_scale_factor() if self.progress < 1 else None
        key = (width, height, x, y, w, h, view.camera_state(), scene.center, scene.bounds,
               view.ground_z, color, self.major_grid, mask_scale)
        def point(world):
            a, b = project(world, view.camera_center, view.camera_radius, view.zoom,
                           view.yaw, view.tilt, w, h, view.roll)
            return x+a, y+b

        if key != self.cached_key:
            self.cached_grid = self._grid(width, height, scene, color, point, mask_scale)
            self.cached_key = key
        if self.progress == 1:
            self.cached_grid.snapshot(snapshot, width, height)
        else:
            self._wave(snapshot, *point(scene.center), width, height, color)

    def _grid(self, width, height, scene, color, point, mask_scale):
        from view_navigation import grid_lines
        # Keep the pitch stable while the visible assembly moves in exploded view.
        lo, hi = self.app.canvas.framing_bounds or scene.bounds
        span = max(hi[0]-lo[0], hi[1]-lo[1], 10)
        step = 10**floor(log10(span/8))
        if span/step > 16:
            step *= 2
        cx, cy, _ = self.app.canvas.camera_target
        ground = self.app.canvas.ground_z
        origin = point((cx, cy, ground))
        u, v = (tuple(a-b for a, b in zip(point(p), origin))
                for p in ((cx+step, cy, ground), (cx, cy+step, ground)))
        lines = list(grid_lines(width, height, origin, u, v))
        # During the wave only the coverage of the lines is needed. Keep that
        # mask at device resolution, then cache a normal node for playback.
        if mask_scale:
            mask = cairo.ImageSurface(cairo.FORMAT_A8, width*mask_scale, height*mask_scale)
            mask.set_device_scale(mask_scale, mask_scale)
            cr = cairo.Context(mask)
        else:
            layer = Gtk.Snapshot()
            cr = layer.append_cairo(Graphene.Rect().init(0, 0, width, height))
        cr.set_line_width(1.12)
        for major in (False, True):
            for strong, x1, y1, x2, y2 in lines:
                if strong == major:
                    cr.move_to(x1, y1)
                    cr.line_to(x2, y2)
            ink = self.major_grid if major else color
            cr.set_source_rgb(*ink)
            cr.stroke()
        del cr
        if mask_scale:
            return mask
        return layer.to_paintable(Graphene.Size().init(width, height))

    def _wave(self, snapshot, x, y, width, height, color):
        t = self.progress
        reach = hypot(max(x, width-x), max(y, height-y)/.82)
        feather = reach*.257
        edge = reach*1.3*(.56*(1-(1-t)**1.55)+.44*t)
        inner = max(0., 1-feather/edge)
        strength = min(1., edge/feather)
        tint = tuple(.66*a+.34*b for a, b in zip(color, self.accent))
        # Only the broad feather needs interpolation. Sample it on a small
        # surface, then apply it to the sharp grid in one compositing pass.
        step = 12
        tile = cairo.ImageSurface(cairo.FORMAT_ARGB32, ceil(width/step), ceil(height/step))
        brush = cairo.Context(tile)
        brush.translate(x/step, y/step)
        brush.scale(1, .82)
        fade = cairo.RadialGradient(0, 0, 0, 0, 0, edge/step)
        fade.add_color_stop_rgba(inner, *color, strength)
        fade.add_color_stop_rgba(inner+.47*(1-inner), *tint, .53*strength)
        fade.add_color_stop_rgba(1, *color, 0)
        brush.set_source(fade)
        brush.paint()
        source = cairo.SurfacePattern(tile)
        source.set_matrix(cairo.Matrix(xx=1/step, yy=1/step))
        source.set_extend(cairo.EXTEND_PAD)
        left, top = max(0, x-edge), max(0, y-edge*.82)
        right, bottom = min(width, x+edge), min(height, y+edge*.82)
        if right > left and bottom > top:
            cr = snapshot.append_cairo(Graphene.Rect().init(left, top, right-left, bottom-top))
            cr.set_source(source)
            cr.mask_surface(self.cached_grid)


class StatusLabel(Gtk.Label):
    """Full text remains accessible; a tooltip is useful only after ellipsis."""
    def do_query_tooltip(self,x,y,keyboard_mode,tooltip):
        if self.get_layout().is_ellipsized():
            tooltip.set_text(self.get_text())
            return True
        return False


@cache
def png_icon(filename):
    from app_paths import resource_path
    return cairo.ImageSurface.create_from_png(str(resource_path(filename)))


def draw_png_icon(cr, width, height, filename, color):
    source = png_icon(filename)
    iw, ih = source.get_width(), source.get_height()
    scale = min(width / iw, height / ih)
    cr.set_source_rgba(color.red, color.green, color.blue, color.alpha)
    cr.translate((width - iw * scale) / 2, (height - ih * scale) / 2)
    cr.scale(scale, scale)
    cr.mask_surface(source)


def draw_notice_icon(cr, width, height, kind, color):
    draw_png_icon(cr, width, height, f'viewport-{kind}.png', color)


def workspace_glyph(name, color_source):
    """Self-contained outline symbols, available in frozen builds without themes."""
    size={'cad-link': 19, 'setup-guide': 20}.get(name, 16)
    area=Gtk.DrawingArea(content_width=size,content_height=size)
    area.glyph_name=name
    def draw(widget,cr,width,height):
        name=widget.glyph_name
        color_widget=color_source.get_first_child() if isinstance(color_source,Gtk.MenuButton) else color_source
        color=color_widget.get_style_context().get_color()
        if name == 'setup-guide':
            draw_png_icon(cr, width, height, 'setup-guide.png', color)
            return
        if color_source.has_css_class('export-blocked'):
            draw_notice_icon(cr, width, height, 'error', color)
            return
        alpha=color.alpha*(.5 if name in ("undo","redo","folder","plug","cad-link","download") and not color_source.get_sensitive() else 1)
        cr.set_source_rgba(color.red,color.green,color.blue,alpha)
        cr.scale(width/24,height/24)
        cr.set_line_width(2)
        cr.set_line_cap(1)
        cr.set_line_join(1)
        def line(x1,y1,x2,y2):
            cr.move_to(x1,y1);cr.line_to(x2,y2)
        def arc(radius,x,y,large=False,sweep=True):
            # SVG circular endpoint arc, used by the reference outline paths.
            start_x,start_y=cr.get_current_point()
            dx,dy=(start_x-x)/2,(start_y-y)/2
            square=dx*dx+dy*dy
            radius=max(radius,square**.5)
            factor=(max(0,(radius*radius-square)/square))**.5
            if large==sweep:factor=-factor
            cx,cy=(start_x+x)/2+factor*dy,(start_y+y)/2-factor*dx
            first,last=atan2(start_y-cy,start_x-cx),atan2(y-cy,x-cx)
            if sweep:
                while last<first:last+=2*pi
                cr.arc(cx,cy,radius,first,last)
            else:
                while last>first:last-=2*pi
                cr.arc_negative(cx,cy,radius,first,last)
        if name=='layout-grid':
            for x,y in ((3,3),(14,3),(14,14),(3,14)):
                cr.new_sub_path()
                for cx,cy,start in ((x+6,y+1,-pi/2),(x+6,y+6,0),(x+1,y+6,pi/2),(x+1,y+1,pi)):
                    cr.arc(cx,cy,1,start,start+pi/2)
                cr.close_path()
        elif name=='cad-link':
            # Lucide box + link, composed exactly as the approved 19px preview.
            # Copyright/licence notices for both paths are included in COPYRIGHT.
            cr.save();cr.scale(24/19,24/19)
            cr.save()
            cr.rectangle(0,0,19,19);cr.new_sub_path()
            for x,y,start in ((17,11,-pi/2),(17,17,0),(11,17,pi/2),(11,11,pi)):
                cr.arc(x,y,3,start,start+pi/2)
            cr.close_path();cr.set_fill_rule(1);cr.clip()
            cr.scale(16/24,16/24);cr.set_line_width(1.9)
            cr.move_to(21,8);arc(2,20,6.27,sweep=False)
            cr.line_to(13,2.27);arc(2,11,2.27,sweep=False)
            cr.line_to(4,6.27);arc(2,3,8,sweep=False)
            cr.line_to(3,16);arc(2,4,17.73,sweep=False)
            cr.line_to(11,21.73);arc(2,13,21.73,sweep=False)
            cr.line_to(20,17.73);arc(2,21,16,sweep=False);cr.close_path()
            cr.move_to(3.3,7);cr.line_to(12,12);cr.line_to(20.7,7)
            line(12,22,12,12);cr.stroke();cr.restore()
            cr.save();cr.translate(8.5,8.5);cr.scale(11/24,11/24);cr.set_line_width(2.3)
            cr.move_to(10,13);arc(5,17.54,13.54,sweep=False)
            cr.line_to(20.54,10.54);arc(5,13.47,3.47,sweep=False);cr.line_to(11.75,5.18)
            cr.move_to(14,11);arc(5,6.46,10.46,sweep=False)
            cr.line_to(3.46,13.46);arc(5,10.53,20.53,sweep=False);cr.line_to(12.24,18.82)
            cr.stroke();cr.restore();cr.restore()
        elif name=='check':
            cr.move_to(4,12);cr.line_to(9,17);cr.line_to(20,6)
        elif name=='stage-arrow':
            cr.move_to(5,9);cr.line_to(12,16);cr.line_to(19,9)
        elif name=='stage-detail':
            for x,y,dx,dy in ((3,3,5,5),(21,3,-5,5),(21,21,-5,-5),(3,21,5,-5)):
                cr.move_to(x+dx,y);cr.line_to(x,y);cr.line_to(x,y+dy)
            cr.move_to(12,7);cr.line_to(17,10);cr.line_to(17,15)
            cr.line_to(12,18);cr.line_to(7,15);cr.line_to(7,10);cr.close_path()
        elif name=='stage-assembly':
            cr.move_to(12,3);cr.line_to(2,8);cr.line_to(12,13);cr.line_to(22,8);cr.close_path()
            for y in (12,16):
                cr.move_to(2,y);cr.line_to(12,y+5);cr.line_to(22,y)
        elif name=='globe':
            cr.arc(12,12,10,0,2*pi)
            cr.new_sub_path()
            cr.save();cr.translate(12,12);cr.scale(.45,1);cr.arc(0,0,10,0,2*pi);cr.restore()
            line(2,12,22,12)
        elif name=='home':
            cr.move_to(3,11);cr.line_to(12,3);cr.line_to(21,11)
            cr.move_to(6,9);cr.line_to(6,21);cr.line_to(18,21);cr.line_to(18,9)
        elif name=='back':
            cr.move_to(14,5);cr.line_to(7,12);cr.line_to(14,19)
        elif name=='plus':
            line(4,12,20,12);line(12,4,12,20)
        elif name=='save':
            cr.move_to(3,3);cr.line_to(16,3);cr.line_to(21,8)
            cr.line_to(21,21);cr.line_to(3,21);cr.close_path()
            cr.rectangle(7,3,8,6);cr.rectangle(7,14,10,7)
        elif name=='close':
            line(6,6,18,18);line(18,6,6,18)
        elif name=='fit':
            for coords in ((3,9,3,3),(3,3,9,3),(15,3,21,3),(21,3,21,9),(21,15,21,21),(21,21,15,21),(9,21,3,21),(3,21,3,15)):line(*coords)
        elif name=='pan':
            cr.move_to(8,13);cr.line_to(8,4);cr.curve_to(8,2,11,2,11,4);cr.line_to(11,10)
            cr.line_to(11,3);cr.curve_to(11,1,14,1,14,3);cr.line_to(14,10)
            cr.line_to(14,5);cr.curve_to(14,3,17,3,17,5);cr.line_to(17,11)
            cr.line_to(17,8);cr.curve_to(17,6,20,6,20,8);cr.line_to(20,15)
            cr.curve_to(20,23,10,24,7,19);cr.line_to(3,13);cr.curve_to(2,10,5,9,8,13)
        elif name=='sliders':
            for coords in ((3,4,10,4),(14,4,21,4),(3,12,8,12),(12,12,21,12),
                           (3,20,12,20),(16,20,21,20),(14,2,14,6),(8,10,8,14),(16,18,16,22)):
                line(*coords)
        elif name=='wrench':
            cr.move_to(14.7,6.3)
            cr.curve_to(14.31,6.69,14.31,7.31,14.7,7.7)
            cr.line_to(16.3,9.3)
            cr.curve_to(16.69,9.69,17.31,9.69,17.7,9.3)
            cr.line_to(21.47,5.53)
            cr.curve_to(23.01,9.93,17.93,15.01,13.53,13.47)
            cr.line_to(6.62,20.38)
            cr.curve_to(5.79,21.21,4.45,21.21,3.62,20.38)
            cr.curve_to(2.79,19.55,2.79,18.21,3.62,17.38)
            cr.line_to(10.53,10.47)
            cr.curve_to(8.99,6.07,14.07,.99,18.47,2.53)
            cr.close_path()
        elif name in ('undo','redo'):
            if name=='redo':cr.translate(24,0);cr.scale(-1,1)
            cr.move_to(8,4);cr.line_to(3,9);cr.line_to(8,14)
            cr.move_to(3,9);cr.line_to(14,9)
            arc(6,14,21)
        elif name=='folder':
            cr.move_to(3,7);cr.line_to(3,5);cr.line_to(9,5);cr.line_to(11,7);cr.line_to(20,7);cr.line_to(20,9)
            cr.move_to(3,9);cr.line_to(22,9);cr.line_to(19,20);cr.line_to(2,20);cr.close_path()
        elif name=='plug':
            line(8,3,10,7);line(16,3,14,7)
            cr.move_to(6,7);cr.line_to(18,7);cr.line_to(18,11)
            arc(6,6,11)
            cr.close_path()
            line(12,17,12,21)
        elif name=='download':
            line(12,3,12,15)
            cr.move_to(8,11);cr.line_to(12,15);cr.line_to(16,11)
            cr.move_to(4,16);cr.line_to(4,21);cr.line_to(20,21);cr.line_to(20,16)
        elif name=='list':
            for y in (5,12,19):
                cr.rectangle(3,y-1,2,2);line(9,y,21,y)
        elif name=='search':
            cr.arc(10,10,6,0,2*pi);line(15,15,21,21)
        elif name=='warning':
            cr.move_to(12,3);cr.line_to(22,21);cr.line_to(2,21);cr.close_path()
            line(12,9,12,14);line(12,17,12,17.1)
        elif name=='ruler':
            cr.move_to(3,17);cr.line_to(17,3);cr.line_to(21,7);cr.line_to(7,21);cr.close_path()
            for coords in ((8,12,11,15),(12,8,15,11),(16,4,19,7)):line(*coords)
        elif name=='backlash':
            line(3,5,3,19);line(21,5,21,19);line(7,12,17,12)
            cr.move_to(10,9);cr.line_to(7,12);cr.line_to(10,15)
            cr.move_to(14,9);cr.line_to(17,12);cr.line_to(14,15)
        elif name=='report':
            cr.move_to(14,3);cr.line_to(5,3);cr.line_to(5,21);cr.line_to(19,21);cr.line_to(19,8);cr.close_path()
            cr.move_to(14,3);cr.line_to(14,8);cr.line_to(19,8)
            line(8,12,16,12);line(8,16,14,16)
        elif name=='notes':
            cr.arc(12,12,9,0,2*pi);line(12,11,12,17);line(12,7,12,7.1)
        elif name=='play':
            cr.move_to(7,4);cr.line_to(20,12);cr.line_to(7,20);cr.close_path()
        elif name=='pause':
            cr.rectangle(6,4,4,16);cr.rectangle(14,4,4,16)
        elif name in ('rotation-positive', 'rotation-negative'):
            if name == 'rotation-positive':
                cr.translate(24, 0)
                cr.scale(-1, 1)
            cr.set_line_width(2.5)
            cr.arc(12,13,8,-.04*pi,1.5*pi)
            cr.stroke()
            cr.move_to(11,1)
            cr.line_to(18,5)
            cr.line_to(11,9)
            cr.close_path()
            cr.fill()
            cr.arc(12,13,2,0,2*pi)
            cr.fill()
        elif name=='reset':
            cr.move_to(3,11);arc(9,5.9,17.7,large=True)
            cr.move_to(3,4);cr.line_to(3,11);cr.line_to(10,11)
        elif name=='io':
            line(3,7,21,7);line(3,17,21,17)
            cr.move_to(17,3);cr.line_to(21,7);cr.line_to(17,11)
            cr.move_to(7,13);cr.line_to(3,17);cr.line_to(7,21)
        elif name=='settings':
            line(20,7,11,7);line(14,17,5,17)
            cr.new_sub_path();cr.arc(17,17,3,0,2*pi)
            cr.new_sub_path();cr.arc(7,7,3,0,2*pi)
        elif name=='help':
            cr.arc(12,12,10,0,2*pi)
            cr.new_sub_path()
            cr.move_to(9.09,9)
            arc(3,14.92,10)
            cr.curve_to(14.92,12,11.92,13,11.92,13)
            line(11.92,17,11.93,17)
        elif name=='gear':
            for i in range(32):
                angle=-pi/2+i*pi/16
                radius=10 if i%4<2 else 7.5
                x,y=12+radius*cos(angle),12+radius*sin(angle)
                if i==0:cr.move_to(x,y)
                else:cr.line_to(x,y)
            cr.close_path()
            cr.new_sub_path();cr.arc(12,12,3,0,2*pi)
        elif name=='appearance':
            line(12,2,12,4)
            cr.move_to(13,8.129)
            arc(6,5.873,11,large=True)
            arc(4,13,8.129,sweep=False)
            cr.close_path()
            line(19,3,17.5,4.5)
            line(20,10,22,10)
        cr.stroke()
    area.set_draw_func(draw)
    return area


def decorate_action(button, icon_name, *, vector=False):
    """Add a native symbolic icon while preserving the action and label API."""
    parent=button.get_parent()
    previous=button.get_prev_sibling()
    parent.remove(button)
    wrapper=Gtk.Overlay()
    wrapper.set_child(button)
    image=workspace_glyph(icon_name,button) if vector else Gtk.Image.new_from_icon_name(icon_name)
    if not vector:image.set_pixel_size(14)
    button.workspace_icon=image
    image.set_halign(Gtk.Align.START)
    image.set_valign(Gtk.Align.CENTER)
    image.set_margin_start(7 if icon_name=='cad-link' else 10)
    image.set_can_target(False)
    wrapper.add_overlay(image)
    def inset(widget):
        if isinstance(widget,Gtk.Label) and widget.get_text()==button.get_label():
            widget.set_margin_start(22 if vector else 20)
            return True
        child=widget.get_first_child()
        while child:
            if inset(child):return True
            child=child.get_next_sibling()
        return False
    inset(button)
    image.set_sensitive(button.get_sensitive())
    button.connect('notify::sensitive',lambda *_: image.set_sensitive(button.get_sensitive()))
    if vector:button.connect('state-flags-changed',lambda *_: image.queue_draw())
    wrapper.set_visible(button.get_visible())
    button.connect('notify::visible',lambda *_: wrapper.set_visible(button.get_visible()))
    parent.insert_child_after(wrapper,previous)
    return wrapper


def theme_css(theme='dark', text_scale=0, customizations=None):
    """Build one complete palette so scaling never restores a previous theme."""
    import re
    theme = theme if theme in THEMES else 'dark'
    factor = (1, 1.25, 1.5)[text_scale]
    colors = theme_preferences.palette(theme, customizations)
    colors['selected_ink'] = theme_preferences.accent_ink(colors['accent'], colors['selected'])
    colors['panel_shadow'] = 'alpha(black, 0.43)' if theme == 'dark' else 'alpha(black, 0.13)'
    definitions = ''.join(f'@define-color rl_{key} {value};\n' for key, value in colors.items())
    background = theme_preferences.hex_color(theme_preferences.viewport(theme, customizations)['background'])
    definitions += f'@define-color rl_view_background {background};\n'
    scaled = re.sub(r'font-size: (\d+)px',
                    lambda match: f'font-size: {int(match[1])*factor:g}px',
                    _CSS_TEMPLATE)
    return (definitions + scaled + _PLANE_CSS + ''.join(_entrance_css()) + ''.join(_home_css())).encode('utf-8')


# Preserve the original public constant for consumers of the default dark style.
CSS = theme_css()


def apply_animations(app, mode):
    # GtkSettings is local to this process. Reset releases our override so
    # future desktop preference changes also take effect in system mode.
    settings = app.win.get_settings()
    if mode == 'system':
        settings.reset_property('gtk-enable-animations')
    else:
        settings.set_property('gtk-enable-animations', mode == 'on')
    if not settings.get_property('gtk-enable-animations'):
        app.workspace_plane.finish()


def apply_theme(app):
    """Apply display preferences without refreshing geometry or document state."""
    scale = app.text_size.get_selected() if hasattr(app, 'text_size') else 0
    if scale:app.win.add_css_class('enlarged-text')
    else:app.win.remove_css_class('enlarged-text')
    config = app.workspace_preferences.get('theme_customizations')
    app.workspace_plane.finish()
    app.workspace_style.load_from_data(theme_css(app.workspace_theme, scale, config))
    if hasattr(app, 'canvas'):
        palette = theme_preferences.viewport(app.workspace_theme, config)
        colors = theme_preferences.palette(app.workspace_theme, config)
        app.workspace_plane.accent = theme_preferences.rgb(colors['accent'])
        light = theme_preferences.luminance(theme_preferences.hex_color(palette['background'])) >= .179
        app.workspace_plane.major_grid = tuple(c*.93 if light else min(1., c*1.38) for c in palette['grid'])
        matrix = theme_preferences.finish_matrix(colors, palette)
        if app.canvas.finish_matrix != matrix:
            from model_catalog_ui import sync_thumbnail
            app.canvas.finish_matrix = matrix
            sync_thumbnail(app)
            if getattr(app, 'home', None) and app.home_button.get_active():
                app.home.refresh()
        app.canvas.set_theme(app.workspace_theme, palette)
        search = getattr(app, 'combination_search', None)
        if search and getattr(search, 'preview', None):
            search.preview.set_theme(app.workspace_theme, palette)
    if hasattr(app, 'axes'):
        app.axes.queue_draw()
    panel = getattr(app, 'settings', None)
    if panel is not None and panel.dialog is not None and hasattr(panel, 'theme_editor'):
        panel.theme_editor.refresh()


def change_theme(app, widget):
    app.workspace_theme = THEMES[widget.get_selected()]
    app.theme_switch.set_active(app.workspace_theme == 'light')
    app.theme_switch.set_tooltip_text('Light' if app.workspace_theme == 'light' else 'Dark')
    apply_theme(app)
    save_ui_preference(app, theme=app.workspace_theme)


def save_ui_preference(app, **changes):
    from app_paths import save_preferences
    app.workspace_preferences.update(changes)
    try:
        save_preferences(legacy_root=app.BASE, **app.workspace_preferences)
        app.theme_error.set_visible(False)
        if hasattr(app, 'language'):
            app.language.error.set_visible(False)
    except OSError:
        # Keep the usable session preference even on a read-only user profile.
        app.theme_error.set_visible(True)
        app.status_text('Changed for this session. Could not save preference.')


def change_text_size(app):
    apply_theme(app)
    if hasattr(app, 'io_box'):
        gui_workflow.layout_motion_rows(app)
    save_ui_preference(app, text_scale=(1, 1.25, 1.5)[app.text_size.get_selected()])

def margins(widget, value):
    for setter in (widget.set_margin_start, widget.set_margin_end,
                   widget.set_margin_top, widget.set_margin_bottom):
        setter(value)


def install_navigation(app, overlay):
    from navigation_cube import NavigationCube
    navigation=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=2,css_classes=['navigation-controls'])
    navigation.set_halign(Gtk.Align.END);navigation.set_valign(Gtk.Align.START)
    navigation.set_margin_top(54);navigation.set_margin_end(14)
    cube=NavigationCube(app.canvas, app.workspace_preferences['language']);navigation.append(cube)
    row=Gtk.Box(spacing=2,halign=Gtk.Align.CENTER,css_classes=['cube-actions'])
    app.pan_button=Gtk.ToggleButton(tooltip_text='Pan · drag with the left button when enabled')
    app.pan_button.set_child(workspace_glyph('pan',app.pan_button))
    def toggle_pan(button):
        app.canvas.pan_mode=button.get_active()
        app.canvas.set_cursor_from_name('grab' if button.get_active() else 'default')
    app.pan_button.connect('toggled',toggle_pan)
    for label,icon,tip,callback in [('Home','home','Isometric view and fit',lambda *_:app.select_view('iso')),
                                    ('Fit','fit','Fit model in the current orientation',lambda *_:fit_camera(app))]:
        button=Gtk.Button(label=label,tooltip_text=tip)
        button.set_child(workspace_glyph(icon,button));button.connect('clicked',callback);row.append(button)
    for button in (row.get_first_child(),row.get_last_child(),app.pan_button,app.view_menu):
        button.add_css_class('flat')
    row.append(app.pan_button);row.append(app.view_menu)
    navigation.append(row);overlay.add_overlay(navigation)
    overlay.set_measure_overlay(navigation,False)
    app.axes=cube;app.navigation_cube=cube;app.navigation_controls=navigation


def position_display_panel(overlay, child, allocation, panel, button):
    if child is not panel:
        return False
    valid, anchor = button.compute_bounds(overlay)
    if not valid:
        return False
    right = round(anchor.get_x() + anchor.get_width())
    top = round(anchor.get_y() + anchor.get_height()) + 6
    _, natural_width, _, _ = panel.measure(Gtk.Orientation.HORIZONTAL, -1)
    width = min(natural_width, right)
    _, natural_height, _, _ = panel.measure(Gtk.Orientation.VERTICAL, width)
    # On a short viewport keep the panel against the right edge, clear of
    # the model centre. Its close button stays above the navigation controls.
    top = min(top, max(54, overlay.get_height() - natural_height - 4))
    available_height = overlay.get_height() - top - 4
    allocation.x = right - width
    allocation.y = top
    allocation.width = width
    # In a short window, leave enough room to scroll the controls below the header.
    root = overlay.get_root()
    valid, viewport = overlay.compute_bounds(root)
    if valid:
        window_space = root.get_height() - round(viewport.get_y()) - top - 4
        available_height = max(available_height, min(160, window_space))
    allocation.height = min(natural_height, max(1, available_height))
    return True


def fit_camera(app):
    app.canvas.zoom=1.;app.canvas.pan_offset=(0.,0.,0.)
    app.canvas.queue_render();app.canvas.emit('view-changed','custom')


def install_preview_notices(app, overlay):
    def label(lines, visible=True):
        return Gtk.Label(xalign=0, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR,
                         width_chars=1, max_width_chars=48, lines=lines, hexpand=True,
                         visible=visible, ellipsize=Pango.EllipsizeMode.END,
                         css_classes=['study'])

    def card(invalid=False):
        classes = ['warning-bar', 'invalid'] if invalid else ['warning-bar']
        return Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4,
                       visible=False, css_classes=classes)

    def heading(parent, message, kind):
        row = Gtk.Box(spacing=6)
        row.append(message)
        close = Gtk.Button(label='×', valign=Gtk.Align.START, tooltip_text='Close',
                           css_classes=['flat', 'notice-close'])
        accessible_label(app, close, 'Close')
        close.connect('clicked', lambda _: select_notice(kind, close=True))
        row.append(close)
        parent.append(row)

    def action(parent, title, callback):
        button = Gtk.Button(label=title, halign=Gtk.Align.END, css_classes=['flat'])
        button.connect('clicked', callback)
        parent.append(button)
        return button

    def show_warning_details(button):
        if geometry_error.get_visible() and app.canvas.design is not None:
            from engineering import report_text
            gui_workflow.show_report(app, 'Nominal calculation report', report_text(app.canvas.design))
        else:
            app.show_calculations(button)

    app.warning_bar = warning = card()
    app.study = label(3)
    heading(warning, app.study, 'warning')
    app.warning_details = action(warning, 'Details', show_warning_details)
    app.geometry_error_bar = geometry_error = card(invalid=True)
    app.geometry_error_label = label(3)
    heading(geometry_error, app.geometry_error_label, 'error')
    app.warning_context = label(2, visible=False)
    geometry_error.append(app.warning_context)
    app.error_reveal = action(geometry_error, 'Go to field', lambda _: gui_workflow.reveal_error(app))

    rpm_notice = card(invalid=True)
    app.motion_rate_error.set_max_width_chars(48)
    app.motion_rate_error.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
    app.motion_rate_error.set_hexpand(True)
    heading(rpm_notice, app.motion_rate_error, 'error')
    errors = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    errors.append(geometry_error)
    errors.append(rpm_notice)
    pages = Gtk.Stack(hhomogeneous=False, vhomogeneous=False)
    pages.add_named(warning, 'warning')
    pages.add_named(errors, 'error')
    notice = Gtk.Revealer(child=pages, halign=Gtk.Align.END, valign=Gtk.Align.END,
                          transition_type=Gtk.RevealerTransitionType.SLIDE_UP, transition_duration=160)
    counters = Gtk.Box(spacing=5, halign=Gtk.Align.START, valign=Gtk.Align.END, can_target=False)
    for widget in (notice, counters):
        margins(widget, 12)
        overlay.add_overlay(widget)
        overlay.set_measure_overlay(widget, False)
        overlay.set_clip_overlay(widget, True)

    buttons = {}
    for kind, title in (('warning', 'Warnings'), ('error', 'Errors')):
        classes = ['viewport-notice-count'] + (['invalid'] if kind == 'error' else [])
        button = Gtk.Button(visible=False, tooltip_text=title, css_classes=classes)
        content = Gtk.Box(spacing=5)
        icon = Gtk.DrawingArea(content_width=14, content_height=14)
        def draw(widget, cr, width, height, kind=kind, button=button):
            color = button.get_style_context().get_color()
            draw_notice_icon(cr, width, height, kind, color)
        icon.set_draw_func(draw)
        count_label = Gtk.Label()
        content.append(icon)
        content.append(count_label)
        button.set_child(content)
        button.connect('clicked', lambda _, kind=kind: select_notice(kind))
        counters.append(button)
        buttons[kind] = (button, count_label)
    app.notice_counter = buttons['warning'][0]
    app.error_counter = buttons['error'][0]

    app.geometry_notice_messages = ()
    app.geometry_notice_error = ''
    app.motion_notice_message = ''
    warning_key = error_key = None
    opened = ''
    def update(*_):
        nonlocal warning_key, error_key, opened
        identity = getattr(getattr(app, 'document', None), 'identity', None)
        warnings = app.geometry_notice_messages if warning.get_visible() else ()
        active_errors = tuple(filter(None, (
            app.geometry_notice_error if geometry_error.get_visible() else '',
            app.motion_notice_message if app.motion_rate_error.get_visible() else '',
        )))
        blocked = bool(active_errors)
        for action in (app.export_menu, app.cad_action, app.cad_split, app.send_btn, app.fusion_send_btn):
            if action.has_css_class('export-blocked') == blocked:
                continue
            if blocked:
                action.add_css_class('export-blocked')
            else:
                action.remove_css_class('export-blocked')
            icon = getattr(action, 'workspace_icon', None)
            if icon is not None:
                icon.queue_draw()
        next_warning = (identity, warnings) if warnings else None
        next_error = (identity, active_errors) if active_errors else None
        if next_error and next_error != error_key:
            opened = 'error'
        elif next_warning and not next_error and next_warning != warning_key:
            opened = 'warning'
        elif opened == 'error' and not next_error:
            opened = 'warning' if next_warning else ''
        elif opened == 'warning' and not next_warning:
            opened = 'error' if next_error else ''
        warning_key, error_key = next_warning, next_error
        rpm_notice.set_visible(app.motion_rate_error.get_visible())
        canvas_visible = app.canvas.get_visible()
        notice.set_visible(canvas_visible)
        counters.set_visible(canvas_visible)
        for kind, count in (('warning', len(warnings)), ('error', len(active_errors))):
            button, count_label = buttons[kind]
            button.set_visible(count > 0)
            count_label.set_text(str(count))
            button.update_state([Gtk.AccessibleState.EXPANDED], [int(opened == kind)])
        if opened:
            pages.set_visible_child_name(opened)
        notice.set_reveal_child(bool(opened))

    def select_notice(kind, close=False):
        nonlocal opened
        update()
        opened = '' if close or opened == kind else kind
        update()
        if close:
            buttons[kind][0].grab_focus()

    app.update_preview_notices = update
    app.preview_notice = notice
    for widget in (warning, geometry_error, app.motion_rate_error, app.canvas):
        widget.connect('notify::visible', update)
    update()


def build(app, labels):
    from app_paths import APP_ID, resource_path, load_preferences, configure_gtk_text
    configure_gtk_text(Gtk)
    brand_dir = resource_path('branding')
    # A flat PNG lookup has no registered sizes, so GTK cannot populate native
    # window icons. Keep a standard hicolor theme for source, wheels and bundles.
    Gtk.IconTheme.get_for_display(Gdk.Display.get_default()).add_search_path(str(resource_path('icons')))
    Gtk.Window.set_default_icon_name(APP_ID)
    app.win = Gtk.ApplicationWindow(application=app, title='RatioLab · Gears & reducers')
    app.win.set_icon_name(APP_ID)
    app.win.add_css_class('reducers')
    app.win.add_css_class('armonia')
    app.win.add_css_class('parameter-ribbons')
    app.win.set_default_size(1600, 1000)
    provider = Gtk.CssProvider()
    saved_theme = load_preferences(legacy_root=app.BASE).get('theme', 'dark')
    app.workspace_theme = saved_theme if saved_theme in THEMES else 'dark'
    provider.load_from_data(theme_css(app.workspace_theme))
    app.workspace_style = provider
    Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), provider,
                                              Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    # A display owns its providers independently of the window. Retiring a
    # workspace must not leave its selectors participating in later layouts.
    app.win.connect('unrealize', lambda window: Gtk.StyleContext.remove_provider_for_display(
        window.get_display(), provider))
    root = app.workspace_plane = WorkspacePlane(app)
    if app.workspace_preferences['animations'] != 'system':
        apply_animations(app, app.workspace_preferences['animations'])
    app.win.set_child(root)
    header = Gtk.Box(spacing=12, css_classes=['studio-header'])
    header_start = Gtk.Box(spacing=12, valign=Gtk.Align.CENTER, hexpand=True)
    header_actions = Gtk.Box(spacing=12, valign=Gtk.Align.CENTER)
    header.append(header_start)
    header.append(header_actions)
    app.header_bar, app.header_start = header, header_start
    header_handle = Gtk.WindowHandle()
    header_handle.set_child(header)
    brand = Gtk.Box(spacing=6, valign=Gtk.Align.CENTER)
    logo = Gtk.Image.new_from_gicon(Gio.FileIcon.new(Gio.File.new_for_path(str(brand_dir/'ratiolab-icon.png'))))
    logo.set_pixel_size(20)
    brand.append(logo)
    brand.append(Gtk.Label(label='RatioLab', css_classes=['brand-name']))
    brand._ratiolab_no_translate = True
    brand.set_can_target(False)
    header_start.append(brand)
    app.header_brand = brand
    app.home_button = Gtk.ToggleButton(css_classes=['flat'])
    home_icon = workspace_glyph('home', app.home_button)
    home_icon.set_valign(Gtk.Align.CENTER)
    home_icon.set_halign(Gtk.Align.CENTER)
    app.home_button.set_child(home_icon)
    app.home_button.set_tooltip_text('Project home')
    header_start.append(app.home_button)
    title_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1, hexpand=True)
    title_box.set_halign(Gtk.Align.START)
    app.project_title = Gtk.Label(label='Untitled', xalign=0, max_width_chars=28, ellipsize=Pango.EllipsizeMode.MIDDLE, css_classes=['document-name'])
    def project_caption(label, *_):
        value = label.get_text()
        if value.startswith('RatioLab · '):label.set_text(value[len('RatioLab · '):])
    app.project_title.connect('notify::label', project_caption)
    title_box.append(app.project_title)
    app.document_label = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.MIDDLE,
                                  max_width_chars=40, css_classes=['muted'])
    title_box.append(app.document_label)
    project_menu = Gtk.MenuButton(label='File', css_classes=['flat','studio-project'])
    project_menu.set_direction(Gtk.ArrowType.NONE)
    project_menu.set_tooltip_text('Project files and recent documents')
    project_popup = Gtk.PopoverMenu.new_from_model(Gio.Menu())
    project_popup.add_css_class('file-menu')
    project_popup.set_has_arrow(False)
    project_popup.set_halign(Gtk.Align.START)
    project_menu.set_popover(project_popup)
    app.project_menu = project_menu
    app.file_menu = project_menu
    app.file_command_buttons = {}
    header_start.append(project_menu)
    header_start.append(title_box)
    for command, title, callback in [('new','New project', app.new_project), ('open','Open project…', app.load_dialog),
                            ('save','Save', app.save_dialog), ('save-as','Save As…', app.save_as_dialog),
                            ('recent','Recent projects…', app.show_recent),
                            ('close','Close project', app.close_active_project)]:
        button = Gtk.Button(label=title)
        button.connect('clicked', lambda b, fn=callback: (project_popup.popdown(), fn(b)))
        app.file_command_buttons[command] = button
        app.file_buttons.append(button)
    from update_ui import Controller
    app.updates = Controller(app, header_actions.append)
    update_button = app.updates.button
    update_button.workspace_icon = workspace_glyph('download', update_button)
    update_button.workspace_icon.set_valign(Gtk.Align.CENTER)
    update_button.connect('state-flags-changed', lambda *_: update_button.workspace_icon.queue_draw())
    update_content = Gtk.Box(spacing=6)
    update_button.set_child(update_content)
    update_content.append(update_button.workspace_icon)
    update_content.append(app.updates.badge_label)
    gui_workflow.install_cad(app)
    app.cad_split.set_overflow(Gtk.Overflow.HIDDEN)
    header_actions.append(app.cad_split)
    gui_workflow.install_exports(app)
    app.export_menu.set_label("Export")
    header_actions.append(app.export_menu)
    release_notes = Gtk.Button(label='Release notes and updates…')
    release_notes.connect('clicked', lambda *_: (project_popup.popdown(), app.updates.show(manual=True)))
    app.file_command_buttons['updates'] = release_notes
    window_controls = Gtk.WindowControls(side=Gtk.PackType.END)
    header_actions.append(window_controls)
    child=header_actions.get_first_child()
    while child:
        child.set_valign(Gtk.Align.CENTER)
        child=child.get_next_sibling()
    decorate_action(app.cad_action,'cad-link',vector=True)
    decorate_action(app.export_menu,'download',vector=True)
    for send_action in (app.send_btn, app.fusion_send_btn):
        decorate_action(send_action, 'cad-link', vector=True)
    # Keep client-side window controls and native drag/double-click handling,
    # but place the handle on the same continuous plane as the rest of the UI.
    app.win.set_titlebar(Gtk.Box(visible=False))
    root.append(header_handle)
    pages = Gtk.Overlay(vexpand=True)
    root.append(pages)
    root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    pages.set_child(root)
    secondary = Gtk.Box(spacing=3, css_classes=['studio-toolbar'])
    app.secondary_toolbar = secondary
    root.append(secondary)
    for icon, title, name, callback, hint in [
            ('edit-undo-symbolic', 'Undo', 'undo_button', app.undo_project, 'Undo · Ctrl+Z'),
            ('edit-redo-symbolic', 'Redo', 'redo_button', app.redo_project, 'Redo · Ctrl+Shift+Z / Ctrl+Y')]:
        button = Gtk.Button(label=title, css_classes=['flat'])
        button.set_tooltip_text(hint)
        button.connect('clicked', callback)
        secondary.append(button)
        setattr(app, name, button)
    app.family_chip = Gtk.Label(ellipsize=Pango.EllipsizeMode.END, max_width_chars=45, css_classes=['family-chip'])
    app.family_chip.set_valign(Gtk.Align.CENTER)
    secondary.append(app.family_chip)
    secondary.append(Gtk.Box(hexpand=True))
    # Retain the programmatic switch API used by integrations. The visible
    # color-mode control belongs to Settings > Appearance, not this toolbar.
    app.theme_switch = Gtk.Switch(active=app.workspace_theme == 'light', css_classes=['theme-switch'])
    app.language_menu = Gtk.MenuButton(label='Language', css_classes=['flat'])
    app.language_popover = Gtk.Popover()
    app.language_menu.set_popover(app.language_popover)
    secondary.append(app.language_menu)
    decorate_action(app.language_menu,'globe',vector=True)
    for button,icon in ((app.undo_button,'undo'), (app.redo_button,'redo')):
        decorate_action(button,icon,vector=True)
    content = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL, css_classes=['workspace-split'])
    content.set_wide_handle(False)
    content.set_position(230)
    content.set_shrink_start_child(False)
    content.set_shrink_end_child(False)
    content.set_resize_start_child(False)
    content.set_vexpand(True)
    app.workspace_paned = content
    root.append(content)
    left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, css_classes=['sidebar'])
    app.parameter_panel = left
    left.set_size_request(230, -1)
    content.set_start_child(left)
    picker = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1, css_classes=['model-picker'])
    left.append(picker)
    app.model_picker = picker
    app.model_dimensions_heading_row = Gtk.Box(spacing=6)
    app.model_dimensions_heading = gui_workflow.text('Family', 'field-label')
    app.model_dimensions_heading.set_hexpand(True)
    model_field=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=1)
    picker.append(model_field)
    app.selector = gui_workflow.searchable_dropdown(labels)
    app.selector.set_selected(list(app.families).index(app.family))
    app.selector.connect('notify::selected', app.change_family)
    model_field.append(app.selector)
    import model_catalog_ui
    model_catalog_ui.install(app, model_field)
    app.find_combinations_button = Gtk.Button(css_classes=['quick-search-opener'])
    search_row = Gtk.Box(spacing=7)
    search_caption = Gtk.Label(label='Find combinations…', xalign=0, hexpand=True, wrap=True,
                               width_chars=1, wrap_mode=Pango.WrapMode.WORD_CHAR)
    search_row.append(search_caption)
    search_icon = workspace_glyph('search', app.find_combinations_button)
    search_icon.set_content_width(15)
    search_icon.set_content_height(15)
    search_icon.set_valign(Gtk.Align.CENTER)
    search_row.append(search_icon)
    app.find_combinations_button.set_child(search_row)
    app.find_combinations_button.connect('clicked', lambda *_: app.combination_search.open(quick=True))
    model_field.append(app.find_combinations_button)
    app.family_hint = gui_workflow.text('', 'study')
    app.family_hint.set_visible(False)
    picker.append(app.family_hint)
    app.variant_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
    app.variant_box.set_margin_top(2)
    app.stage_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
    app.stage_box.append(gui_workflow.text('Number of stages', 'field-label'))
    app.stage_selector = gui_workflow.choice_dropdown(['1', '2', '3'])
    app.stage_selector.connect('notify::selected', app.change_stage_count)
    app.stage_box.append(app.stage_selector)
    app.variant_box.append(app.stage_box)
    app.variant_caption = gui_workflow.text('Tooth type', 'field-label')
    app.variant_box.append(app.variant_caption)
    app.variant_selector = gui_workflow.choice_dropdown(['Standard'])
    app.variant_selector.connect('notify::selected', app.change_variant)
    app.variant_box.append(app.variant_selector)
    app.stage_notice = gui_workflow.text('', 'study')
    app.stage_notice.set_wrap(True)
    app.variant_box.append(app.stage_notice)
    picker.append(app.variant_box)
    gui_workflow.install_sections(app, left)
    reset_row = Gtk.Box(spacing=5, css_classes=['sidebar-actions'])
    app.reset_button = Gtk.Button(label='Reset defaults', css_classes=['flat'])
    app.reset_button.connect('clicked', app.reset_defaults)
    app.reset_button.set_tooltip_text('Restore defaults for this model. Undo reset is available afterwards.')
    app.file_buttons.append(app.reset_button)
    app.file_command_buttons['reset-defaults'] = app.reset_button
    app.undo_reset = Gtk.Button(label='Undo reset', css_classes=['flat'])
    app.undo_reset.set_visible(False)
    app.undo_reset.connect('clicked', app.undo_defaults)
    app.file_buttons.append(app.undo_reset)
    app.file_command_buttons['undo-reset'] = app.undo_reset
    right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    right.set_hexpand(True)
    content.set_end_child(right)
    toolbar = Gtk.Box(spacing=6, css_classes=['viewbar'])
    app.preview_toolbar = toolbar
    toolbar.set_halign(Gtk.Align.END)
    toolbar.set_valign(Gtk.Align.START)
    margins(toolbar, 13)
    app.canvas = Preview3D()
    app.canvas.workspace_plane = True
    app.project_menu.set_valign(Gtk.Align.CENTER)
    app.canvas.set_size_request(320, 220)
    app.canvas.set_theme(app.workspace_theme)
    app.view_buttons = {}
    views = Gtk.Box(spacing=4)
    for title, key in [('3D', 'iso'), ('Top', 'top'), ('Front', 'front')]:
        button = Gtk.ToggleButton(label=title)
        if app.view_buttons:
            button.set_group(next(iter(app.view_buttons.values())))
        button.connect('clicked', lambda _, v=key: app.select_view(v))
        views.append(button)
        app.view_buttons[key] = button
    app.camera_presets=views
    app.view_buttons['iso'].set_active(True)
    app.canvas.connect('view-changed', app.on_view_changed)
    fit = Gtk.Button(label='Fit')
    fit.set_tooltip_text('Fit model and restore the isometric view')
    fit.connect('clicked', lambda _: app.select_view('iso'))
    views.append(fit)
    toolbar.append(Gtk.Box(hexpand=True))
    app.pick_mode = gui_workflow.choice_dropdown(['Navigate', 'Select', 'Measure'])
    app.pick_mode.set_selected(1)
    app.pick_mode.set_tooltip_text('Navigate: orbit and zoom. Select: click surfaces; Ctrl/Shift adds. Measure: pick two surface points.')
    visibility = Gtk.ToggleButton(tooltip_text='Display options')
    app.view_menu = visibility
    from workspace_tools import Dock, viewport_panel
    view_panel = viewport_panel()
    view_panel.add_css_class('display-panel')
    margins(view_panel, 0)
    view_header = Gtk.Box(spacing=3, css_classes=['tool-nav'])
    view_header.append(Gtk.Label(label='Display options', xalign=0, hexpand=True,
                                 wrap=True, css_classes=['step-title']))
    close_view = Gtk.Button(icon_name='window-close-symbolic', css_classes=['flat'])
    close_view.set_tooltip_text('Close dialog')
    close_view.connect('clicked', lambda _: visibility.set_active(False))
    view_header.append(close_view)
    view_panel.append(view_header)
    view_scroll = Gtk.ScrolledWindow(propagate_natural_height=True,
                                     hscrollbar_policy=Gtk.PolicyType.NEVER)
    view_panel.append(view_scroll)
    view_body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5,
                        css_classes=['display-options'])
    margins(view_body, 8)
    view_body.set_margin_top(5)
    view_body.set_margin_bottom(5)
    view_scroll.set_child(view_body)
    app.view_panel=view_panel
    # Canonical preset controls retained for integrations; the cube is visible.
    interaction = Gtk.Box(spacing=8)
    interaction_label = Gtk.Label(label='Interaction', xalign=0, wrap=True,
                                  css_classes=['muted'])
    interaction_label.set_mnemonic_widget(app.pick_mode)
    interaction.append(interaction_label)
    interaction.append(app.pick_mode)
    view_body.append(interaction)
    # Keep the existing theme preference API behind the direct on/off control.
    app.theme_selector = gui_workflow.choice_dropdown(['Dark', 'Light'])
    app.theme_selector.set_selected(THEMES.index(app.workspace_theme))
    app.theme_error = Gtk.Label(label='Changed for this session. Could not save preference.', visible=False)
    app.theme_selector.connect('notify::selected', lambda widget, *_: change_theme(app, widget))
    app.theme_switch.connect('notify::active', lambda widget, *_:
                             app.theme_selector.set_selected(1 if widget.get_active() else 0))
    # Shared preference controls also back the Settings panel.
    app.text_size = gui_workflow.choice_dropdown(['100%', '125%', '150%'])
    app.text_size.set_selected((1, 1.25, 1.5).index(app.workspace_preferences['text_scale']))
    app.text_size.connect('notify::selected', lambda *_: change_text_size(app))
    apply_theme(app)

    app.view_options = {}
    filters = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, column_spacing=8,
                          row_spacing=2, max_children_per_line=3)
    view_body.append(filters)
    for key, title in [('support','Supports'), ('housing','Housing'), ('exploded','Exploded'), ('section','Section')]:
        check = Gtk.CheckButton(label=title)
        check.set_tooltip_text('Preview only. Export always uses nominal coordinates and its explicit component scope.')
        check.connect('toggled', app.change_view_options)
        # Keep the old binary API for existing integrations. The continuous
        # slider below is the only visible explosion control.
        if key != 'exploded':
            filters.append(check)
        app.view_options[key] = check
    from phase_markers import MODES as phase_modes
    phase_options = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, column_spacing=8,
                                row_spacing=2, max_children_per_line=2)
    for key, title in (('phase_dimples', 'Phase dimples'), ('phase_lines', 'Phase lines')):
        caption = Gtk.Label(label=title, xalign=0, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR)
        check = Gtk.CheckButton(child=caption, active=True)
        phase_options.append(check)
        app.view_options[key] = check
    dimples, lines = (app.view_options[key] for key in ('phase_dimples', 'phase_lines'))

    def show_phase_markers(_check):
        mode = phase_modes[dimples.get_active() + 2 * lines.get_active()]
        search = getattr(app, 'combination_search', None)
        for view in (app.canvas, getattr(search, 'preview', None)):
            if view is not None:
                view.phase_marks = mode
                view.queue_render()

    for check in (dimples, lines):
        check.connect('toggled', show_phase_markers)
    view_body.append(phase_options)
    view_body.append(Gtk.Separator())
    explode_box = Gtk.Box(spacing=8, css_classes=['explode-control'])
    explode_title=Gtk.Label(label='Explode',xalign=0)
    explode_box.append(explode_title)
    app.explode_slider=Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL,0.,1.,.01)
    app.explode_slider.set_digits(2)
    app.explode_slider.set_draw_value(True)
    app.explode_slider.set_value_pos(Gtk.PositionType.RIGHT)
    app.explode_slider.set_hexpand(True)
    accessible_label(app, app.explode_slider, 'Explode')
    app.explode_slider.set_tooltip_text('Preview only · assembled 0 to fully exploded 1. Pauses motion except for mixed stages. Exports use nominal coordinates.')
    app.explode_slider.connect('value-changed',app.change_view_options)
    explode_box.append(app.explode_slider)
    view_body.append(explode_box)
    app.canvas.connect('display-state',lambda *_:app.sync_explosion_control())
    overlay = Gtk.Overlay(css_classes=['preview-frame'])
    # Animate the composition, not the non-auto-rendering GLArea. Transforming
    # the latter can discard its cached texture until the next camera event.
    model = Gtk.Box(css_classes=['workspace-model'])
    model.append(app.canvas)
    overlay.set_child(model)
    overlay.set_vexpand(True)
    app.viewport_paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL, vexpand=True)
    app.viewport_paned.set_start_child(overlay)
    app.viewport_paned.set_shrink_start_child(False)
    app.viewport_paned.set_shrink_end_child(False)
    app.viewport_paned.set_resize_start_child(True)
    right.append(app.viewport_paned)
    app.preview_overlay = overlay
    app.search_preview = Gtk.Overlay(visible=False)
    overlay.add_overlay(app.search_preview)
    overlay.set_measure_overlay(app.search_preview, False)
    app.search_preview_caption = Gtk.Label(label='Proposal preview', halign=Gtk.Align.START,
                                           valign=Gtk.Align.START, css_classes=['preview-state'])
    margins(app.search_preview_caption, 15)
    app.search_preview.add_overlay(app.search_preview_caption)
    app.search_preview_caption.set_can_target(False)
    app.tools = Dock(app, app.viewport_paned, toolbar)
    visibility.set_child(workspace_glyph('sliders',visibility))
    decorate_action(app.tools.menu,"wrench",vector=True)
    def toggle_view(button):
        if button.get_active():
            app.tools.hide()
        view_panel.set_visible(button.get_active())
    visibility.connect('toggled', toggle_view)
    app.empty = Gtk.Label(label='Generating geometry…', css_classes=['preview-state'])
    app.empty.set_halign(Gtk.Align.START)
    app.empty.set_valign(Gtk.Align.START)
    margins(app.empty, 15)
    overlay.add_overlay(app.empty)
    app.hidden_hint = Gtk.Label(label='No visible components · enable Supports or Housing',
                               wrap=True, css_classes=['muted'])
    app.hidden_hint.set_halign(Gtk.Align.CENTER)
    app.hidden_hint.set_valign(Gtk.Align.CENTER)
    app.hidden_hint.set_visible(False)
    overlay.add_overlay(app.hidden_hint)
    install_navigation(app, overlay)
    app.workspace_extras = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    right.append(app.workspace_extras)
    playback = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, css_classes=['playback-bar'])
    motion_controls.install(app, playback)
    install_preview_notices(app, overlay)
    # Keep the tool overlay above the cube and preview hints.
    for panel in (app.tools.box,):
        overlay.remove_overlay(panel)
        overlay.add_overlay(panel)
        overlay.set_measure_overlay(panel, False)
    overlay.add_overlay(view_panel)
    overlay.set_measure_overlay(view_panel, False)
    overlay.connect('get-child-position', position_display_panel, view_panel, visibility)
    overlay.add_overlay(toolbar)
    overlay.set_measure_overlay(toolbar, False)
    from interference_ui import Controller
    app.interference = Controller(app, app.tools)
    from combination_search_ui import Controller as SearchController
    app.combination_search = SearchController(app, app.tools)
    from combination_search import FAMILIES as SEARCH_FAMILIES
    from tool_capabilities import search_restriction
    def search_available(*_):
        family = list(app.families)[app.selector.get_selected()]
        chain = getattr(app, 'stage_ui', None) and app.stage_ui.rows
        reason = search_restriction(family, app.values.get(family, {}).get('variant'), chain)
        supported = family in SEARCH_FAMILIES and not reason
        app.find_combinations_button.set_sensitive(app.selector.get_sensitive() and supported)
        app.find_combinations_button.set_tooltip_text(None if supported else
            reason or 'Choose a supported reducer with a single input/output ratio.')
        return reason
    app.sync_search_available = search_available
    app.selector.connect('notify::selected', search_available)
    app.selector.connect('notify::sensitive', search_available)
    search_available()
    from components_ui import Controller as ComponentsController
    app.components = ComponentsController(app, app.tools)
    from gear_measurement_ui import Controller as MeasurementController
    app.gear_measurement = MeasurementController(app, app.tools)
    from backlash_ui import Controller as BacklashController
    app.backlash = BacklashController(app, app.tools)
    # Keep controller construction order for dependencies; present the approved
    # tool order using the same existing action rows and handlers.
    for tool in ('components','interference','gear_measurement','backlash'):
        row=app.tools.controllers[tool].button.get_parent()
        app.tools.commands.remove(row)
        app.tools.commands.append(row)
    def pick_mode_changed(*_):
        mode = app.pick_mode.get_selected()
        if mode == 2:
            app.components.open()
        if app.components.window:
            app.components.measure.set_active(mode == 2)
    app.pick_mode.connect('notify::selected', pick_mode_changed)
    app.metric_cards = Gtk.FlowBox(css_classes=['results-strip'])
    app.metric_cards.set_selection_mode(Gtk.SelectionMode.NONE)
    app.metric_cards.set_column_spacing(0)
    app.metric_cards.set_min_children_per_line(3)
    app.metric_cards.set_max_children_per_line(3)
    app.metric_cards.set_homogeneous(True)
    app.workspace_extras.append(app.metric_cards)
    app.workspace_extras.append(playback)
    # Full text stays available through reports and notes, rather than occupying
    # a second permanent results area below the viewport.
    app.metrics = Gtk.Label(selectable=True)
    app.notes = Gtk.Label(selectable=True)
    app.full_results_expander = Gtk.Expander()
    app.results_title = Gtk.Label(label='Results')
    from export_feedback import Controller as ExportFeedback
    app.export_feedback = ExportFeedback(app,root)
    footer = Gtk.Box(spacing=12, css_classes=['footer'])
    app.spinner = Gtk.Spinner()
    footer.append(app.spinner)
    app.status = StatusLabel(xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.END, css_classes=['status'])
    footer.append(app.status)
    app.bom_summary = Gtk.Label(css_classes=['muted'])
    footer.append(app.bom_summary)
    app.live_label = Gtk.Label(label='✓ Geometry generated', css_classes=['muted'])
    # Kept as a state label for status/tooltips; no redundant live-update badge.
    for title, fn in [('Bill of materials', app.show_bom), ('Calculation report', app.show_calculations),
                       ('Model notes', app.show_model_notes)]:
        b = Gtk.Button(label=title, css_classes=['flat'])
        b.connect('clicked', fn)
        app.tools.add_action(b)
        app.file_buttons.append(b)
    root.append(footer)
    gui_workflow.install_shortcuts(app)
    from settings_ui import install as install_settings
    install_settings(app)
    from file_menu_ui import Controller as FileMenu
    app.file_menu_controller = FileMenu(app)
    from project_home import ProjectHome
    app.home = ProjectHome(app, pages)
