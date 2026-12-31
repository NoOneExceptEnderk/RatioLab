// SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
// SPDX-License-Identifier: GPL-3.0-only
import {initModelCatalog,selectionSummary} from './model-catalog.js';
import {initChoiceMenus} from './choice-menu.js';
import {EngineClient} from './engine-client.js';
import {BrowserDocument, CHAIN_FORMAT, decimalIdentity, dropStage, stageIncrement, stagePlacement, automaticText, clone, downloadBlob, isParallelMultistage, numberValue, storage} from './document.js';
import {ModelViewer} from './viewer.js';
import {buildBomPanel} from './bom-view.js';
import {initTools} from './tools.js';
import {ratioParts} from './ratio-display.js';
import {LANGUAGES, initLanguage} from './ui-language.js';
import {readPreferences, savePreferences} from './preferences.js';
import {SettingsPanel} from './settings.js';
import {ShortcutController,shortcutLabel,MOUSE_SUMMARIES,COMMANDS as COMMAND_LABELS} from './controls.js';
import {themePalette,viewPalette,hexColor,finishMatrix,accentInk,lightView} from './themes.js';

const defaultPageTitle = document.title;
const $ = id => document.getElementById(id);
const node = (tag, text, className) => { const n = document.createElement(tag); if (text != null) n.textContent = text; if (className) n.className = className; return n; };
const labels = {variant:'Variant', double_style:'Double helix construction', bearing_mode:'Standard fit', bearing:'NSK bearing · d × D × B', fit:'Seat dimensions', hardware_mode:'Standard hardware', hardware_screw:'Screw size', hardware_shim:'Shim thickness', hardware_retaining:'Retaining rings', hardware_keys:'Parallel keys', hardware_bolts:'Assembly bolts', hardware_shims:'Shim washers', seat_allowance:'Bearing seat allowance', shaft_allowance:'Shaft allowance', shoulder:'Bearing shoulder', io_scheme:'Input / output arrangement', io_scheme2:'Second-stage input / output', harmonic_output:'Output member', eccentric_design:'Eccentric shaft construction', configuration:'Differential configuration', output_interface:'Output connection', carrier_style:'Carrier construction', ratio_mode:'Side / output tooth ratio'};
const motionKeys = new Set(['input_rpm','input_b_rpm','output_difference_rpm','input_torque','efficiency','pull_force','io_scheme','io_scheme2','harmonic_output']);
const assemblyKeys = new Set(['plate','housing_wall','rim','stage_gap','carrier_bolt_diameter','spider_pin_diameter','spider_clearance','output_interface','carrier_style','eccentric_design','seat_allowance','shaft_allowance','shoulder']);
const shaftKeys = new Set(['bore','output_bore','wheel_bore','input_shaft','output_shaft','shaft_extension','journal_length','journal_diameter','output_extension','passage_diameter']);
const outputKeys = new Set(['output_count','output_radius','output_pin','flange_radius','bolt_count','bolt_diameter']);
const mainOrder = ['teeth','side_teeth','output_teeth','sun','planet','planets','sun2','planet2','output_ring','pinion','wheel','pins','radius','pin_radius','eccentric','module','width','spiral_angle','width2','layer_gap','disc_gap','helix','gap'];
const doc = new BrowserDocument();
// A file opened from disk can have the same name as a new document.
let openedDocumentIdentity;
const hasDefaultDocumentName = () => doc.name === 'Untitled design' && doc.identity !== openedDocumentIdentity;
const preferences = readPreferences();
let languageUI;
let settingsUI,shortcuts,qualityCompletion=Promise.resolve(),resetRevision=null;
const events = new EventTarget();
let engine, viewer, catalog, schema, design = null, validToken = null, tab = 'dimensions', inspection = 'components';
let startup = true, generationRunning = false, generationTimer, schemaSerial = 0, operationSerial = 0, busy = false;
let playing = false, phase = 0, lastTick = 0, posePending = false, animationFrame = 0;
let poseCompletion = Promise.resolve();
let scrubCompletion = null, scrubTarget = null;
let previousRevision = -1, schemaPending = false, initialClean = true, recovery = storage.readRecovery(), fatal = false;
let fields = new Map(), errors = {}, advancedOpen = false, lastFamily = null;
let toothFocus = null, toothRequest = 0, restoringFieldFocus = false;
// Operating edits retain the last valid motion while blocking source exports.
const speedKeys = new Set(['input_rpm','input_b_rpm','output_difference_rpm']);
let rateEditing = false, rateSource = null, ratePending = false, nominalFrame = null;
let sourceParameters = null;
let activeTool = 'components';
let analysisActive = false, cancellation = null;
let rateCompletion = null, actionConfirmation = false;
let sliderRateQueued = false, speedSliderActive = false;
let speedSliderPreview = null, speedSliderKeyActive = false;
let releasedSpeed = null;
const toolControllers = new Map(), parameterGroupOpen = new Map();
let entrance;
const reducedMotion = globalThis.matchMedia?.('(prefers-reduced-motion: reduce)');
function applyAnimations() {
  const enabled = preferences.animations === 'on' ||
    (preferences.animations === 'system' && !reducedMotion?.matches);
  document.documentElement.dataset.animations = enabled ? 'on' : 'off';
  if (!enabled) entrance?.finish();
}
reducedMotion?.addEventListener('change',applyAnimations);

// Arm once, before the engine loads. The design event is sent only after
// setDesign has drawn a real frame and the result cards have been populated.
function prepareEntrance() {
  if (!viewer.workspacePlane || recovery || !reducedMotion || document.documentElement.dataset.animations === 'off') return;
  const stacked = matchMedia('(max-width: 600px)');
  const root = document.documentElement, grid = $('workspace-grid'), wave = $('grid-wave');
  const workspace = $('model-canvas').closest('.model-workspace');
  const abort = new AbortController(), {signal} = abort;
  let frame, start;
  function finish() {
    abort.abort();
    cancelAnimationFrame(frame);
    delete root.dataset.entrance;
    workspace.classList.remove('keep-gutter');
    grid.style.removeProperty('opacity');
    entrance = null;
  }
  function advance(now) {
    if (!viewer.wave || viewer.lost) return finish();
    if (start == null) {
      start = now;
      // Clipping the sliding panels must not remove an existing scrollbar's
      // space and shift the model sideways for the duration of the animation.
      if (workspace.scrollHeight > workspace.clientHeight) workspace.classList.add('keep-gutter');
      root.dataset.entrance = 'playing';
    }
    const elapsed = now-start;
    if (elapsed >= 1060) return finish();
    const t = Math.max(0,Math.min(1,(elapsed-235)/765));
    if (t > 0) {
      const {x,y,reach} = viewer.wave;
      const edge = reach*1.3*(.56*(1-(1-t)**1.55)+.44*t), feather = reach*.257;
      const inner = Math.max(0,1-feather/edge);
      wave.setAttribute('gradientTransform',`translate(${x} ${y}) scale(${edge} ${edge*.82})`);
      wave.children[0].setAttribute('offset',inner);
      wave.children[1].setAttribute('offset',inner+.47*(1-inner));
      grid.style.opacity = Math.min(1,edge/feather);
    }
    frame = requestAnimationFrame(advance);
  }
  entrance = {finish};
  if (stacked.matches) {
    // The form comes first on phones. Animate it immediately instead of
    // hiding it until the offscreen model is ready.
    root.dataset.entrance = 'compact';
    const timer = setTimeout(finish, 580);
    signal.addEventListener('abort',()=>clearTimeout(timer),{once:true});
  } else {
    root.dataset.entrance = 'waiting';
    events.addEventListener('design',()=>{frame=requestAnimationFrame(advance);},{signal,once:true});
  }
  events.addEventListener('invalidate',finish,{signal});
  stacked.addEventListener('change',finish,{signal});
  for (const type of ['pointerdown','keydown','wheel']) {
    document.addEventListener(type,finish,{capture:true,passive:true,signal});
  }
}

let remainingParametersOpen = false;
const recent = () => storage.recent();
// Keep an offered recovery intact until the user explicitly restores/dismisses
// it. A fresh clean boot must not erase the previous unsaved document.
const saveRecovery = () => recovery ? true : storage.writeRecovery(doc);
const currentToken = () => doc.token();
const isCurrent = token => doc.matches(token);
const currentValid = () => !!design && !!validToken && isCurrent(validToken) && !generationRunning && !schemaPending && !busy && !fatal && !rateEditing && !ratePending;
const selectedIndices = () => [...viewer?.selected ?? []].sort((a,b) => a-b);
const familyDefinition = () => catalog?.families.find(f => f.key === doc.family);
const displayKey = key => labels[key] ?? key.replaceAll('_',' ').replace(/^./,s => s.toUpperCase());

function status(text, kind = '') { $('status-text').textContent = text; $('status-line').className = 'status-line'+(kind ? ' '+kind : ''); }
let warningKey = '', errorKey = '', openNotice = '', previewError = '', stageError = '';
function updateNoticeCounter() {
  const stage = $('stage-message');
  const warnings = design?.warnings ?? [];
  const fatalNotice = !stage.hidden && stage.dataset.error === 'true';
  const error = fatalNotice ? stageError : previewError;
  const exportButton = $('export-document');
  exportButton.dataset.blocked = String(!!error && exportButton.disabled);
  const stale = !$('stale-banner').hidden;
  const warningCount = warnings.length || Number(stale && !error);
  const nextWarning = warningCount ? JSON.stringify([doc.identity, warnings]) : '';
  const nextError = error ? JSON.stringify([doc.identity, error]) : '';
  if (nextError && nextError !== errorKey) openNotice = 'error';
  else if (!nextError && nextWarning && nextWarning !== warningKey) openNotice = 'warning';
  else if (openNotice === 'error' && !nextError) openNotice = nextWarning ? 'warning' : '';
  else if (openNotice === 'warning' && !nextWarning) openNotice = nextError ? 'error' : '';
  warningKey = nextWarning;
  errorKey = nextError;
  for (const [id, kind, count] of [['notice-count', 'warning', warningCount], ['error-count', 'error', Number(!!error)]]) {
    const badge = $(id);
    badge.hidden = !count;
    badge.setAttribute('aria-expanded', String(openNotice === kind));
    const value = $(id+'-value');
    if (value.textContent !== String(count)) value.textContent = String(count);
  }
  const panel = $('viewport-notices');
  panel.dataset.notice = openNotice;
  panel.hidden = !openNotice || (fatalNotice && openNotice === 'error');
  stage.dataset.dismissed = String(openNotice !== 'error');
}
function setPreviewError(text = '') {
  if (text) entrance?.finish();
  previewError = text;
  const notice = $('preview-error');
  notice.textContent = text;
  notice.hidden = !text;
  if (text) {
    $('stage-message').hidden = true;
    status('');
  }
}
function stageMessage(title, detail, {retry = false, loading = false} = {}) {
  if (!loading) entrance?.finish();
  const stage = $('stage-message');
  stageError = loading ? '' : `${title}\n${detail}`;
  stage.dataset.error = String(!loading);
  stage.hidden = false; stage.querySelector('strong').textContent = title;
  stage.querySelector('[data-close-notices]').hidden = loading;
  $('loading-detail').textContent = detail; stage.querySelector('.loading-ring').hidden = !loading; $('retry-engine').hidden = !retry;
  if (!loading) status('');
  updateNoticeCounter();
}
function updateDocumentHeading() {
  // The filename is user data, even when it matches a translation key.
  const localize = languageUI?.translate ?? (source => source);
  const untitled = hasDefaultDocumentName(), dirty = doc.dirty;
  const name = untitled ? localize('Untitled') : doc.name;
  const state = dirty ? 'unsaved changes' : untitled ? 'not saved' : 'saved';
  $('document-name').textContent = name;
  $('document-state').textContent = `${name} · ${localize(state)}`;
  document.title = `${dirty ? '• ' : ''}${untitled ? localize(defaultPageTitle) : `${name} · RatioLab`}`;
}
function updateActions() {
  const valid = currentValid();
  if(doc.stages){
    $('stage-toggle').disabled=busy||generationRunning||schemaPending||ratePending||analysisActive;
    if($('stage-manager').open)syncManager(valid && !analysisActive);
    if(!valid){$('stage-handle').hidden=$('stage-live').hidden=true;$('stage-orbit').setAttribute('hidden','');}
    else if(assembly)viewer.drawStageHandle?.(viewer.canvas.clientWidth,viewer.canvas.clientHeight);
  }
  if (viewer?.wheelGuide) {
    if (!validToken || !isCurrent(validToken)) viewer.wheelGuide.close();
    else viewer.wheelGuide.redraw();
  }
  const documentReady = documentActionReady();
  for (const id of ['save-document','save-as-document','export-document']) $(id).disabled = !documentReady;
  for (const id of ['tool-bom','tool-report']) $(id).disabled = !valid || analysisActive;
  if (analysisActive) for (const id of ['save-document','save-as-document','export-document','reset-motion']) $(id).disabled = true;
  for (const button of $('component-exports')?.querySelectorAll('button') ?? []) {
    const count = viewer?.selected.size ?? 0;
    button.disabled = !valid || analysisActive || (button.id === 'export-component-sheets' ? count !== 1 : count === 0);
  }
  $('tool-notes').disabled = !design;
  const search = design?.tool_capabilities?.search;
  $('find-combinations').disabled = !valid || !search?.available;
  $('find-combinations').title = valid && !search?.available ? search?.reason ?? '' : '';
  for(const button of $('tools-menu-extension').querySelectorAll('[data-tool]')){
    const capability=design?.tool_capabilities?.[button.dataset.tool];
    button.title=valid?(capability?.reason??''):'Complete the model fields and wait for valid geometry.';
    button.dataset.available=String(valid&&capability?.available!==false);
  }
  $('play-motion').disabled = analysisActive || !motionAvailable() || !design?.motion.supported || viewer?.lost;
  $('reset-motion').disabled = analysisActive || !valid || viewer?.lost;
  $('phase-range').disabled = analysisActive || !motionAvailable() || !design?.motion.supported || viewer?.lost;
  syncPhaseStripes();
  $('undo').disabled = !doc.past.length || busy; $('redo').disabled = !doc.future.length || busy;
  $('family').disabled = !catalog || busy; $('model-catalog-open').disabled = !catalog || busy; $('reset-family').disabled = !catalog || busy;
  for (const id of ['new-document','open-document','recent-documents']) $(id).disabled = !catalog || busy || actionConfirmation;
  $('recover-document').hidden = !recovery;
  $('recover-document').disabled = !catalog || busy || actionConfirmation;
  $('undo-reset').hidden=resetRevision!==doc.revision||!doc.past.length;
  for (const button of document.querySelectorAll('[data-export-kind]')) button.disabled = !documentReady;
  $('cancel-generation').hidden = !generationRunning;
  updateDocumentHeading();
  syncMotionControl();
  updateNoticeCounter();
}
function setPlaying(value) {
  if (value) closeToothDetail(false);
  if (value && !analysisActive) events.dispatchEvent(new Event('playstart'));
  playing = value && !analysisActive && motionAvailable() && design.motion.supported && !viewer?.lost;
  $('play-motion').setAttribute('aria-pressed',String(playing));
  $('motion-play-label').textContent = playing ? 'Pause' : 'Play';
  $('playback-hint').textContent = playing ? 'Playing' : '';
  $('phase-range').dataset.playing = String(playing);
  if (!playing) paintTrack($('phase-range'));
  syncPhaseStripes();
  lastTick = 0;
  if (playing) {
    if (!isMixed()) viewer.explosion = 0;
    syncDisplayControls(); viewer.render();
    if (!animationFrame) animationFrame = requestAnimationFrame(tick);
  }
  else { cancelAnimationFrame(animationFrame); animationFrame = 0; }
}
function changeExplosion() {
  if (!isMixed()) setPlaying(false);
  viewer.explosion = Number($('explosion').value);
  syncDisplayControls(); viewer.render();
}
function invalidate(message = 'Updating geometry…') {
  clearFieldCorrection();
  // Python analyses are synchronous. Stop that worker BEFORE callers queue the
  // new schema/import/generation, so a source edit cannot wait behind old work.
  if (analysisActive) { analysisActive = false; sourceParameters = null; engine.cancel('The source changed during analysis.'); }
  minimumJob = null;
  if (toothFocus && (toothFocus.identity !== doc.identity || toothFocus.family !== doc.family)) closeToothDetail(false);
  validToken = null; ++operationSerial; rateEditing = false; rateSource = null; ratePending = false;
  sliderRateQueued = false; speedSliderActive = false; speedSliderPreview = null; speedSliderKeyActive = false;
  scrubTarget = null; setPlaying(false); errors = {};
  setPreviewError();
  if (generationRunning) { generationRunning = false; engine.cancel('A parameter edit superseded the active generation.'); }
  if (design?.family !== (doc.stages?'stage_chain':doc.family)) {
    viewer?.clear(); design = null; phase = 0; renderInspection(); renderMetrics();
    $('model-meta').textContent = 'Nominal geometry · mm'; $('motion-summary').textContent = 'Waiting for valid geometry.';
  }
  $('stale-banner').hidden = !design;
  if (!design && viewer) stageMessage('Preparing model',message,{loading:true});
  status(message,'warning'); updateActions(); events.dispatchEvent(new CustomEvent('invalidate',{detail:{token:currentToken()}}));
}

function linkedFields() {
  const out = new Set(), v = doc.draft?.options ?? {}, mode = v.bearing_mode ?? 'manual', f = doc.family;
  if (isMixed()) return out;
  if (mode !== 'manual') {
    if (['spur','helical','double','parallel','internal'].includes(f) || f === 'planetary' && mode === 'shaft') out.add('bore');
    if (f === 'parallel') out.add('output_bore');
    if (f === 'cycloidal') for (const key of mode === 'gear' ? ['bore'] : ['input_shaft','output_shaft']) out.add(key);
  }
  if (f === 'cycloidal' && v.eccentric_design === 'fdm_bolted') out.add('bore');
  if (f === 'differential' && v.ratio_mode !== 'custom') out.add('output_teeth');
  if (v.fit === 'nominal') { out.add('seat_allowance'); out.add('shaft_allowance'); }
  return out;
}
function linkedDescription(key) {
  if (key === 'output_teeth') return 'Derived from the selected tooth ratio.';
  if (['seat_allowance','shaft_allowance'].includes(key)) return 'Nominal fit uses zero allowance.';
  if (doc.family === 'cycloidal' && doc.draft.options.eccentric_design === 'fdm_bolted' && key === 'bore') return 'Linked to the printed shaft bearing seat.';
  return `Linked to bearing ${doc.draft.options.bearing} and its fit.`;
}
const isMixed = () => doc.mixed;
let mixedStage = 3, mixedIdentity = null;
function mixedKind(n) {
  return doc.draft.options['kind'+n] ?? schema.options.find(s=>s.key==='kind'+n)?.default;
}
function mixedBodyChoices(choices,kind) {
  const allowed = kind === 'parallel' ? ['standard','hub','double_hub','webbed','perforated','spoked']
    : ['standard','single_disc','cage','straight_arms','lobed','skeleton','split_cage'];
  return choices.filter(c=>allowed.includes(c.value));
}
function modelValues() {
  return doc.values(schema,linkedFields());
}
function classify(spec) {
  const key = spec.key;
  if (key === 'construction_preset') return ['assembly','Construction'];
  if (spec.bushing_option) return ['assembly','Bearings & fits'];
  if (spec.shaft_connection_port) return ['assembly',schema.options.find(field => field.shaft_connection_port === spec.shaft_connection_port)?.label];
  if (spec.tooth_tip_group) return ['dimensions', spec.tooth_tip_group];
  if (doc.family === 'parallel' && isParallelMultistage(doc.draft.options.variant)) {
    if (/^layout_angle[23]$/.test(key) || ['stage_gap','hub_wall','assembly_clearance'].includes(key)) return ['assembly','Shaft layout'];
    if (/^intermediate_bore[12]$/.test(key)) return ['dimensions','Shafts & bores'];
    const stage = key.match(/^(pinion|wheel|module|width|helix|gap|pressure|backlash|profile_shift|center_extra)([23]?)$/);
    if (stage) return ['dimensions','Stage '+(stage[2] || '1')];
  }
  if (motionKeys.has(key)) return ['motion', ['input_torque','efficiency','pull_force'].includes(key) ? 'Nominal operating loads' : 'Drive connections'];
  if (key.startsWith('hardware_')) return ['assembly','Standard hardware'];
  if (['bearing','bearing_mode','ring_roller_bearing','fit','seat_allowance','shaft_allowance','shoulder'].includes(key)) return ['assembly','Bearings & fits'];
  if (key.startsWith('eccentric_')) return ['assembly','Eccentric shaft construction'];
  if (assemblyKeys.has(key) || key.startsWith('print_')) return ['assembly', doc.family === 'cycloidal' ? 'Ring carrier & flanges' : 'Housing & flanges'];
  if (spec.advanced || key === 'center_extra') return ['dimensions','Advanced · profile & clearances'];
  if (shaftKeys.has(key)) return ['dimensions','Shafts & bores'];
  if (outputKeys.has(key)) return ['dimensions','Output connection'];
  return ['dimensions','Main geometry'];
}
function optionDisabled(spec, value) {
  const options = doc.draft.options;
  if (doc.stages && /^(input|output)_shaft_profile$/.test(spec.key)) return value!=='standard';
  if (spec.shaft_connection_unavailable) return value !== 'standard';
  const ioDefault = schema.options.find(f => f.key === 'io_scheme')?.default;
  const alternative = ['planetary','cycloidal'].includes(doc.family) && (options.io_scheme !== ioDefault || doc.family === 'planetary' && ['two_stage','two_stage_double'].includes(options.variant) && options.io_scheme2 !== ioDefault);
  if (spec.key === 'bearing_mode') return value !== 'manual' && (!schema.bearing_supported || alternative) || value === 'gear' && ['parallel','internal'].includes(doc.family);
  if (spec.key === 'hardware_mode') return value !== 'none' && (!schema.hardware_supported || alternative);
  return false;
}
function changeOption(key, value) {
  const values = {[key]:value};
  if (isMixed() && /^kind[1-4]$/.test(key) && mixedKind(key.at(-1)) !== value) values['body'+key.at(-1)] = 'standard';
  if (doc.family === 'parallel' && key === 'variant' && isParallelMultistage(value)) {
    values.bearing_mode = 'manual'; values.hardware_mode = 'none';
  }
  if (doc.family === 'double' && key === 'variant') values.double_style = value;
  if (doc.family === 'cycloidal' && key === 'eccentric_design' && value === 'fdm_bolted') {
    // Match the desktop construction change in the same undo step.
    values.bearing_mode = 'manual';
    values.hardware_mode = 'none';
    if (!doc.draft.options.io_scheme?.startsWith('eccentric_')) values.io_scheme = 'eccentric_output_ring';
  }
  if (doc.family === 'harmonic') {
    if (key === 'harmonic_output') values.io_scheme = value === 'circular' ? 'wave_circular_flex' : 'wave_flex_circular';
    if (key === 'io_scheme') values.harmonic_output = value.split('_')[1] === 'circular' ? 'circular' : 'flex';
  }
  doc.editOptions(values);
}
function applyEccentricPreset(proposal) {
  if (busy || schemaPending || !proposal?.available) return;
  doc.checkpoint();
  const numbers=clone(doc.entries);
  for (const [key,value] of Object.entries(proposal.parameters)) {
    if (typeof value === 'number') numbers[key]={text:automaticText(value),exact:value,typed:false};
    else doc.draft.options[key]=value;
  }
  doc.ensure(schema);Object.assign(doc.entries,numbers);doc.changed();
}
// One help surface avoids stacked popovers. The anchor and pane share a
// short pointer-leave grace, so crossing their gap never dismisses the guide.
const helpBindings = new WeakMap(), helpTriggers = new WeakMap();
let dismissedHelpAnchor = null, helpDisplaySerial = 0, helpActivation = 'pointer';
let helpPane = null, helpAnchor = null, helpSpec = null, helpOpenTimer, helpCloseTimer;
function closeParameterHelp({dismiss=false} = {}) {
  ++helpDisplaySerial;
  if (dismiss) dismissedHelpAnchor = helpAnchor;
  clearTimeout(helpOpenTimer); clearTimeout(helpCloseTimer);
  if (helpAnchor) helpBindings.get(helpAnchor)?.trigger.setAttribute('aria-expanded','false');
  if (helpPane) { helpPane.hidden = true; helpPane.classList.remove('expanded'); }
  helpAnchor = null; helpSpec = null; helpActivation = 'pointer';
}
function scheduleHelpClose(reason = 'pointer') {
  // Bounds changes can synthesize pointerleave while a keyboard/touch guide
  // still owns focus. Explicit guides end through focus departure or dismissal.
  clearTimeout(helpOpenTimer);
  if (reason === 'pointer' && helpAnchor && helpActivation !== 'pointer') return;
  clearTimeout(helpCloseTimer);
  helpCloseTimer = setTimeout(closeParameterHelp,220);
}
function keepParameterHelp() { clearTimeout(helpCloseTimer); }
function placeParameterHelp() {
  if (!helpPane || helpPane.hidden || !helpAnchor?.isConnected) { if (helpAnchor && !helpAnchor.isConnected) closeParameterHelp(); return; }
  const margin = 8, anchor = helpAnchor.getBoundingClientRect(), width = document.documentElement.clientWidth, height = window.innerHeight;
  const panel = helpPane.getBoundingClientRect(), sidebar = helpAnchor.closest?.('.parameter-panel')?.getBoundingClientRect();
  let x = (sidebar?.right ?? anchor.right)+10, y = anchor.top;
  helpPane.style.maxHeight = '';
  if (x+panel.width > width-margin) {
    x = anchor.left;
    const below = height-anchor.bottom-10-margin, above = anchor.top-10-margin;
    if(below >= Math.min(180,above)){
      y = anchor.bottom+10;
      helpPane.style.maxHeight = `${Math.max(0,below)}px`;
    }else{
      const available = Math.max(0,above);
      helpPane.style.maxHeight = `${available}px`;
      y = anchor.top-10-Math.min(available,helpPane.getBoundingClientRect().height);
    }
  }
  helpPane.style.left = `${Math.max(margin,Math.min(x,width-panel.width-margin))}px`;
  helpPane.style.top = `${Math.max(margin,Math.min(y,height-helpPane.getBoundingClientRect().height-margin))}px`;
}
function showParameterHelp(anchor,{keyboard=false,activation=keyboard ? 'keyboard' : 'pointer'} = {}) {
  const binding = helpBindings.get(anchor); if (!binding) return;
  clearTimeout(helpOpenTimer); clearTimeout(helpCloseTimer);
  if (helpAnchor !== anchor) closeParameterHelp();
  if (!helpPane) {
    helpPane = node('aside',null,'parameter-help-pane'); helpPane.id = 'parameter-help-pane';
    helpPane.setAttribute('role','region'); helpPane.setAttribute('aria-label','Parameter guide');
    helpPane.addEventListener('pointerenter',keepParameterHelp); helpPane.addEventListener('pointerleave',event => { if (event.pointerType !== 'touch') scheduleHelpClose(); });
    helpPane.addEventListener('focusin',keepParameterHelp);
    helpPane.addEventListener('focusout',event => { if (!helpPane.contains(event.relatedTarget) && !helpAnchor?.contains(event.relatedTarget)) scheduleHelpClose('focus'); });
    document.body.append(helpPane);
  }
  helpAnchor = anchor; helpSpec = binding.spec; helpActivation = activation;
  binding.trigger.setAttribute('aria-expanded','true'); helpPane.hidden = false; helpPane.replaceChildren();
  const heading = node('header'), title = node('strong',helpSpec.help.title), close = node('button','×','flat');
  close.setAttribute('aria-label','Close parameter guide'); close.addEventListener('click',() => { closeParameterHelp({dismiss:true}); if (keyboard) (binding.focusTarget ?? binding.trigger).focus(); }); heading.append(title,close);
  const body = node('div',null,'parameter-help-body');
  for (const [label,text] of [['Meaning',helpSpec.help.meaning],['Effect',helpSpec.help.effect]]) if (text) { body.append(node('h3',label),node('p',text)); }
  const displayedSpec = helpSpec, displayedSerial = ++helpDisplaySerial;
  if (helpSpec.help.diagram_url) appendHelpDiagram(body,helpSpec.help.diagram_url,helpSpec.help);
  else if (helpSpec.help.diagram_context) {
    loadHelpIllustrations().then(asset => {
      if (helpDisplaySerial !== displayedSerial || helpAnchor !== anchor || helpSpec !== displayedSpec || helpPane.hidden) return;
      const digest = asset.entries[displayedSpec.help.diagram_context], url = asset.images[digest];
      if (url) {
        const numberedDigest=asset.numbered_entries?.[displayedSpec.help.diagram_context];
        appendHelpDiagram(body,url,displayedSpec.help,{url:asset.numbered_images?.[numberedDigest],labels:asset.annotations?.[numberedDigest]??[]});
      }
    }).catch(() => { if (helpDisplaySerial === displayedSerial && helpAnchor === anchor && helpSpec === displayedSpec) body.append(node('p','Illustration unavailable. Close and reopen this guide to retry.','muted')); });
  }
  helpPane.append(heading,body); placeParameterHelp();
  if (keyboard) close.focus({preventScroll:true});
}
let helpIllustrationsPromise;
function loadHelpIllustrations() {
  if (!helpIllustrationsPromise) helpIllustrationsPromise = fetch('./help-illustrations.json').then(response => {
    if (!response.ok) throw Error('Illustrations could not be loaded.'); return response.json();
  }).then(asset => { if (asset.format !== 'ratiolab-help-illustrations/1') throw Error('Unsupported illustration asset.'); return asset; }).catch(error => { helpIllustrationsPromise = null; throw error; });
  return helpIllustrationsPromise;
}
function updateDiagramLanguage(figure) {
  const data=figure.localizedDiagram;if(!data)return;
  const localized=document.documentElement.lang!=='en'&&!!data.numbered;
  figure.querySelector('img').src=localized?data.numbered:data.original;
  data.legend.hidden=!localized;
}
document.addEventListener('ratiolab-language-change',()=>{ for(const figure of helpPane?.querySelectorAll('figure')??[])updateDiagramLanguage(figure); });
function appendHelpDiagram(body,url,help,localized=null) {
  const figure = node('figure'), image = node('img'); image.src = url; image.alt = help.dimension ?? help.title;
  image.addEventListener('load',placeParameterHelp); figure.append(image,node('figcaption','Schematic illustration · not exact model geometry','muted')); body.append(figure);
  if (localized?.url) {
    const legend=node('ol',null,'diagram-legend');
    for(const label of localized.labels)legend.append(node('li',label));
    figure.append(legend);figure.localizedDiagram={original:url,numbered:localized.url,legend};updateDiagramLanguage(figure);
  }
  const expand = node('button','Expand diagram'); expand.setAttribute('aria-expanded','false');
  expand.addEventListener('click',() => { const expanded = helpPane.classList.toggle('expanded'); expand.textContent = expanded ? 'Compact diagram' : 'Expand diagram'; expand.setAttribute('aria-expanded',String(expanded)); placeParameterHelp(); }); body.append(expand); placeParameterHelp();
}
function bindParameterHelp(anchor,spec,trigger,{clickToOpen=false} = {}) {
  // makeField and the section heading promote the small icon's binding to
  // the whole row. Abort the old binding instead of stacking listeners.
  const previous = helpTriggers.get(trigger); previous?.controller.abort();
  if (previous) helpBindings.delete(previous.anchor);
  const controller = new AbortController(), options = {signal:controller.signal};
  helpTriggers.set(trigger,{anchor,controller}); helpBindings.set(anchor,{spec,trigger,focusTarget:trigger});
  if (anchor === trigger && trigger.tabIndex < 0) trigger.tabIndex = 0;
  trigger.setAttribute('aria-keyshortcuts','F1');
  trigger.setAttribute('aria-controls','parameter-help-pane'); trigger.setAttribute('aria-expanded','false');
  anchor.addEventListener('pointerenter',event => { if (!preferences.hover_help || event.pointerType === 'touch' || helpAnchor && helpActivation !== 'pointer') return; keepParameterHelp(); clearTimeout(helpOpenTimer); helpOpenTimer = setTimeout(() => { if (preferences.hover_help && dismissedHelpAnchor !== anchor) showParameterHelp(anchor); },250); },options);
  anchor.addEventListener('pointerleave',event => { if (dismissedHelpAnchor === anchor) dismissedHelpAnchor = null; if (event.pointerType !== 'touch') scheduleHelpClose(); },options);
  if (clickToOpen) trigger.addEventListener('click',event => { event.preventDefault(); helpAnchor === anchor && !helpPane?.hidden ? closeParameterHelp({dismiss:true}) : showParameterHelp(anchor,{keyboard:event.detail === 0,activation:event.pointerType === 'touch' ? 'touch' : event.detail === 0 ? 'keyboard' : 'pointer'}); },options);
  anchor.addEventListener('keydown',event => { if (event.key === 'F1') { event.preventDefault(); event.stopPropagation(); helpBindings.get(anchor).focusTarget = anchor.contains(document.activeElement) ? document.activeElement : trigger; showParameterHelp(anchor,{keyboard:true}); } },options);
  anchor.addEventListener('focusout',event => { if (!anchor.contains(event.relatedTarget) && !helpPane?.contains(event.relatedTarget)) scheduleHelpClose('focus'); },options);
}
let overlayPlacementFrame = 0;
function resetOverlayPlacement(copy) {
  for (const property of ['position','left','right','top','bottom','width']) copy.style.removeProperty(property);
}
function placeFloatingOverlays() {
  overlayPlacementFrame = 0;
  placeParameterHelp();
  const margin = 8, width = document.documentElement.clientWidth, height = window.innerHeight;
  for (const copy of document.querySelectorAll('.popover[open]>.popover-body')) {
    // Measure the normal anchor first so a menu keeps its usual placement
    // whenever it fits, including after scrolling or changing text size.
    resetOverlayPlacement(copy);
    const rect = copy.getBoundingClientRect();
    const x = Math.max(margin,Math.min(rect.left,width-margin-rect.width))-rect.left;
    const y = Math.max(margin,Math.min(rect.top,height-margin-rect.height))-rect.top;
    // Move the actual box: a transform can retain its original scroll overflow.
    if (x) { copy.style.left = `${copy.offsetLeft+x}px`; copy.style.right = 'auto'; copy.style.width = `${rect.width}px`; }
    if (y) { copy.style.top = `${copy.offsetTop+y}px`; copy.style.bottom = 'auto'; }
  }
}
function scheduleOverlayPlacement() {
  if (!overlayPlacementFrame) overlayPlacementFrame = requestAnimationFrame(placeFloatingOverlays);
}
function toothStepControl(spec, caption) {
  const key = doc.family+':'+spec.key, range = spec.maximum-spec.minimum;
  const fallback = spec.step ?? 1, stored = preferences.tooth_tip_steps[key];
  let increment = stored > 0 && stored <= range ? stored : fallback;
  const label = node('label',null,'tooth-step'), input = node('input');
  input.type = 'text'; input.inputMode = 'decimal'; input.value = String(increment);
  input.setAttribute('aria-label',caption+' · Step size');
  label.append(node('span','Step size'),input);
  function update(commit) {
    const parsed = numberValue({text:input.value,typed:true},{type:'number',minimum:0,maximum:range});
    const valid = parsed.value > 0;
    input.setAttribute('aria-invalid',String(!valid));
    input.title = valid ? 'Step size' : 'Enter a finite step greater than zero and no larger than the field range.';
    if (!valid) return;
    increment = parsed.value;
    if (commit && preferences.tooth_tip_steps[key] !== increment) changePreference('tooth_tip_steps',{...preferences.tooth_tip_steps,[key]:increment});
  }
  input.addEventListener('input',()=>update(false));
  input.addEventListener('change',()=>update(true));
  input.addEventListener('keydown',event=>{if(event.key==='Enter'){event.preventDefault();update(true);}});
  return {label, increment:()=>increment};
}
function closeToothDetail(animate=true) {
  if (!toothFocus && !viewer?.toothDetail && !viewer?.toothAnimation) return;
  toothFocus = null; ++toothRequest; viewer.leaveToothDetail(true,animate);
  $('tooth-detail-controls').hidden = true;
}
function focusTooth(target) {
  if (!design || !doc.stages && design.family !== doc.family || $('pick-mode').value === 'measure') return;
  const key = target.member ?? target.name;
  if (toothFocus?.identity === doc.identity && toothFocus.key === key) return;
  toothFocus = {...target,key,identity:doc.identity,family:doc.family,reset:true};
  refreshToothDetail();
}
async function refreshToothDetail() {
  const focus = toothFocus;
  if (!focus) return;
  if (focus.identity !== doc.identity || focus.family !== doc.family) { closeToothDetail(); return; }
  if (!currentValid()) return;
  const token = currentToken(), source = design, serial = ++toothRequest;
  const index = focus.field ? null : source.parts.find(part=>part.name===focus.name && part.tooth_view)?.index;
  if (!focus.field && index == null) { closeToothDetail(); return; }
  const visible = source.parts.filter(part=>viewer.isVisible(part)).map(part=>part.index);
  setPlaying(false);
  try {
    const detail = await engine.request('tooth_view',{design_id:source.design_id,visible_indices:visible,...(focus.field ? {field:focus.field,stage:doc.active} : {index})});
    if (serial !== toothRequest || toothFocus !== focus || !isCurrent(token) || source !== design) return;
    viewer.showToothDetail(detail,focus.reset);
    focus.reset = false;
    $('reset-tooth-camera').hidden = !focus.field;
    $('tooth-detail-controls').hidden = false;
  } catch (error) {
    if (serial !== toothRequest || toothFocus !== focus || !isCurrent(token)) return;
    closeToothDetail();
    if (error.name !== 'AbortError') status(error.message,'warning');
  }
}
function stepLabel(delta,message) {
  return delta < 0 ? `Decrease ${message}` : `Increase ${message}`;
}
function makeField(spec, {top = false} = {}) {
  const key = spec.key, linked = linkedFields().has(key), row = node('div',null,'field'); row.dataset.field = key;
  const heading = node('div',null,'field-top'); const labelText = top ? (spec.option_key ? spec.label : key === 'variant' ? ['internal','bevel','rack','face'].includes(doc.family) ? 'Tooth type' : 'Construction' : key === 'configuration' ? 'Configuration' : labels[key] ?? displayKey(key)) : spec.label ?? labels[key] ?? displayKey(key);
  const unitMatch = labelText.match(/\[([^\]]+)\]/), caption = ({pinion:'Pinion teeth',wheel:'Wheel teeth',module:'Module',width:'Face width'}[key]) ?? labelText.replace(/\s*\[[^\]]+\]/,'').split(' (')[0];
  const suffix = unitMatch ? ' · '+unitMatch[1] : '';
  const label = node('label',caption+suffix); label.htmlFor = `parameter-${key}`; heading.append(label); row.append(heading);
  if (key === 'input_b_rpm' || key === 'output_difference_rpm') {
    row.classList.add('io-speed');
    label.textContent = key === 'input_b_rpm' ? 'Input B · rpm' : 'B−A · rpm';
    label.title = labelText;
  }
  if (spec.tooth_tip_group) {
    // The ribbon already identifies the member. Keep its full name on the
    // accessible input, step controls and tooltip, as in the desktop editor.
    const short = key.endsWith('semitopping_angle_deg') ? 'Semitopping angle'
      : key.endsWith('semitopping_mm') ? 'Semitopping height' : 'Topping removal';
    label.replaceChildren(node('span',caption+suffix,'full-tip'),node('span',short+suffix,'short-tip'));
  }
  let input;
  if (spec.type === 'choice') {
    input = node('select');
    for (const choice of spec.choices) {
      let title = choice.label;
      if (key === 'ratio_mode' && doc.draft.options.configuration === 'classic') title = title.replace('output','spider').replace('Relative spin','Spider spin');
      const option = node('option',title); option.value = choice.value; option.disabled = optionDisabled(spec,choice.value); input.append(option);
    }
    input.value = spec.option_key ? spec.value : doc.draft.options[key] ?? spec.default;
    input.addEventListener('change',() => changeOption(spec.option_key ?? key,input.value));
  } else if (spec.type === 'boolean') {
    input = node('input'); input.type = 'checkbox'; input.checked = doc.draft.options[key];
  if (key === 'hardware_bolts' && ['parallel','internal'].includes(doc.family)) { input.disabled = true; input.title = 'Automatic assembly bolts are unavailable for this fixed-axis construction.'; }
    input.addEventListener('change',() => changeOption(key,input.checked));
  } else {
    input = node('input'); input.type = 'text'; input.inputMode = spec.type === 'integer' ? 'numeric' : 'decimal'; input.autocomplete = 'off'; input.spellcheck = false;
    const local=design?.analysis.stage_parameters?.[doc.active]?.values ?? design?.values;
    input.value = linked && validToken && isCurrent(validToken) && Object.hasOwn(local,key) ? automaticText(local[key]) : doc.entries[key]?.text ?? ''; input.readOnly = linked;
    input.setAttribute('aria-invalid',String(!!errors[key]));
    input.title = `${caption}${spec.minimum != null ? ' · minimum '+spec.minimum : ''}${spec.maximum != null ? ', maximum '+spec.maximum : ''}`;
    input.addEventListener('input',() => { editModelNumber(key,input.value); applyFieldErrors(); });
    const step = spec.tooth_tip_group ? toothStepControl(spec,caption) : null;
    if (step && !linked) input.addEventListener('focus',()=>{
      if (!restoringFieldFocus) focusTooth({field:key,member:spec.tooth_tip_member});
    });
    if (!linked) input.addEventListener('blur',() => {if (!restoringFieldFocus) commitEmptyField(spec,input);});
    const stepBy=delta=>{
      if (input.disabled || input.readOnly || busy || schemaPending) return;
      const parsed = numberValue(key==='input_rpm'?doc.rpmEntry:doc.entries[key],spec);
      if (parsed.error || parsed.omitted) { input.focus(); return; }
      const value = Math.max(spec.minimum ?? -Infinity,Math.min(spec.maximum ?? Infinity,parsed.value+delta*(step?.increment() ?? spec.step ?? 1)));
      doc.checkpoint(`${doc.family}:${key}:step`);
      if(doc.stages)doc.state.pending=true;
      doc.setNumberEntry(key,{text:step ? String(value) : automaticText(value),exact:value,typed:false});
      doc.changed();
      rememberManualField(key);
    };
    input.addEventListener('keydown',event => {
      if (step && ['ArrowUp','ArrowDown'].includes(event.key)) {
        event.preventDefault();stepBy(event.key==='ArrowUp'?1:-1);return;
      }
      if (event.key !== 'Enter') return;
      event.preventDefault();
      if (linked || !commitEmptyField(spec,input)) scheduleGeneration(0);
    });
    const wrap = node('div',null,'field-input'), spin = node('div',null,'numeric-control'); spin.append(input);
    if (!linked) for (const delta of [1,-1]) {
      const button = node('button',delta < 0 ? '−' : '+'); button.type = 'button';
      button.setAttribute('aria-label',stepLabel(delta,caption)); button.disabled = busy || schemaPending;
      button.addEventListener('click',() => stepBy(delta)); spin.append(button);
    }
    wrap.append(spin); row.append(wrap);
    if (step) { row.classList.add('tooth-tip-field'); row.append(step.label); }
    if (linked) {
      const note = node('div',null,'linked-note'); note.append(node('span',linkedDescription(key)+' '));
      const source = node('button','Change source…','text-button'); source.addEventListener('click',() => {
        const sourceKey = key === 'output_teeth' ? 'ratio_mode' : ['seat_allowance','shaft_allowance'].includes(key) ? 'fit' : doc.family === 'cycloidal' && doc.draft.options.eccentric_design === 'fdm_bolted' ? 'eccentric_design' : 'bearing_mode';
        switchTab(sourceKey === 'ratio_mode' ? 'dimensions' : 'assembly'); $(`parameter-${sourceKey}`)?.focus();
      }); note.append(source); row.append(note);
    }
  }
  input.id = `parameter-${key}`; input.dataset.key = key; input.setAttribute('aria-label',labelText);
  if (spec.help) bindParameterHelp(row,spec,input);
  if (spec.type === 'choice') row.append(input);
  if (spec.type === 'boolean') heading.append(input);
  const feedbackRow = node('div',null,'field-error'), feedback = node('span');
  const correction = node('button','Fix','field-limit-action'); correction.type = 'button';
  feedback.id = `error-${key}`; feedbackRow.append(feedback,correction); row.append(feedbackRow);
  input.setAttribute('aria-describedby',feedback.id);
  correction.setAttribute('aria-describedby',feedback.id);
  if (key.startsWith('hardware_') && key !== 'hardware_mode' && doc.draft.options.hardware_mode === 'none') input.disabled = true;
  if (['bearing','fit','shoulder','seat_allowance','shaft_allowance'].includes(key) && doc.draft.options.bearing_mode === 'manual') input.disabled = true;
  if (key === 'double_style' && !['double','two_stage_double','three_stage_double','double_helical'].includes(doc.draft.options.variant) && doc.family !== 'double') { input.disabled = true; input.title = 'Select a double helical construction to use this option.'; }
  if (key === 'double_style' && doc.family === 'double') { input.disabled = true; input.value = doc.draft.options.variant; input.title = 'Defined by the construction selected above.'; }
  if (key === 'io_scheme2' && !['two_stage','two_stage_double'].includes(doc.draft.options.variant)) { input.disabled = true; input.title = 'Available for a two-stage construction.'; }
  if (key === 'ring_roller_bearing' && doc.draft.options.io_scheme?.split('_')[1] === 'ring') input.disabled = true;
  if (spec.bushing_option && spec.unavailable_reason) {
    input.disabled = true;
    input.title = spec.unavailable_reason;
  }
  if (busy || schemaPending) input.disabled = true;
  const field = {spec,input,feedback,correction,row};
  fields.set(key,field); renderFieldFeedback(key,field); return row;
}
function mixedButton(text,title,action) {
  const button = node('button',text);
  button.type = 'button'; button.title = title; button.setAttribute('aria-label',title);
  button.disabled = busy || schemaPending;
  button.addEventListener('click',()=>{ if (isMixed() && !busy && !schemaPending) action(); });
  return button;
}
function setMixedNumber(key,value) {
  if (!isMixed() || busy || schemaPending || numberValue(doc.entries[key],{}).value === value) return;
  doc.barrier(); editModelNumber(key,String(value)); doc.barrier();
}
function showWheelGuide(stage,n,distance) {
  if (!(distance>0) || !Number.isFinite(stage.z_mm) || stage.kind!=='parallel') return;
  const handle = $('mixed-handle'), guide = $('mixed-guide'), hint = handle.querySelector('span');
  const orbit = $('mixed-orbit'), preview = $('mixed-preview'), radius = $('mixed-radius');
  const bindings = new AbortController(), {signal} = bindings;
  const key = 'angle'+n, angle = numberValue(doc.entries[key],{}).value;
  const pitchRadius = numberValue(doc.entries['wheel'+n],{}).value*numberValue(doc.entries['module'+n],{}).value/2;
  const origin = [...stage.origin_xy,stage.z_mm];
  const field = fields.get(key).input, original = field.value;
  let drag = null;
  function cancel() {
    const pointer = drag?.id;
    drag = null;
    if (pointer != null) {
      field.value = original;
      if (handle.hasPointerCapture(pointer)) handle.releasePointerCapture(pointer);
    }
  }
  function close() {
    cancel(); bindings.abort(); viewer.wheelGuide = null;
    guide.setAttribute('hidden',''); handle.hidden = true;
  }
  function draw(width,height) {
    if (!currentValid() || viewer.lost || viewer.section || viewer.explosion || viewer.hidden.size ||
        viewer.toothDetail || $('pick-mode').value==='measure') {
      cancel(); guide.setAttribute('hidden',''); handle.hidden = true; return;
    }
    const project = point=>viewer.projectPoint(point,width,height);
    const [x,y] = project(origin);
    const theta = (drag?.angle ?? angle)*Math.PI/180;
    const [wx,wy] = project([origin[0]+distance*Math.cos(theta),origin[1]+distance*Math.sin(theta),stage.z_mm]);
    const edge = Math.abs(Math.cos(viewer.pitch))<.22;
    handle.hidden = !drag && (wx<0 || wx>width || wy<0 || wy>height);
    handle.style.left = `${wx}px`; handle.style.top = `${wy}px`;
    handle.title = edge ? 'Open top view (+Z) to drag' : 'Drag around the pinion · Arrow keys adjust the angle';
    const show = !edge && !handle.hidden && (drag || handle.matches(':hover,:focus-visible'));
    hint.hidden = !drag;
    if (drag) hint.textContent = `${drag.angle}° · Esc to cancel`;
    guide.toggleAttribute('hidden',!show);
    if (!show) return;
    // Both circles are in the stage plane, projected through the same
    // orthographic basis as the mesh. Only the handle receives pointer input.
    const [ux,uy] = project([origin[0]+1,origin[1],origin[2]]);
    const [vx,vy] = project([origin[0],origin[1]+1,origin[2]]);
    const matrix = (cx,cy)=>`matrix(${ux-x} ${uy-y} ${vx-x} ${vy-y} ${cx} ${cy})`;
    orbit.setAttribute('transform',matrix(x,y)); orbit.setAttribute('r',distance);
    radius.setAttribute('d',`M${x} ${y}L${wx} ${wy}`);
    preview.setAttribute('transform',matrix(wx,wy)); preview.setAttribute('r',pitchRadius);
    preview.toggleAttribute('hidden',!drag);
  }
  function redraw() {
    const rect = viewer.canvas.getBoundingClientRect();
    draw(rect.width,rect.height);
  }
  function move(event) {
    if (!drag || drag.id!==event.pointerId) return;
    const rect = viewer.canvas.getBoundingClientRect();
    const point = [event.clientX-rect.left-drag.dx,event.clientY-rect.top-drag.dy];
    const next = viewer.wheelAngle(origin,point,rect.width,rect.height,distance);
    if (next == null || (!drag.moved && Math.hypot(event.clientX-drag.x,event.clientY-drag.y)<2)) return;
    drag.moved = true; drag.angle = Number(next.toFixed(1))%360;
    field.value = String(drag.angle); redraw();
    return drag?.angle;
  }
  handle.addEventListener('pointerdown',event=>{
    if (event.button!==0 || drag || !currentValid() || Math.abs(Math.cos(viewer.pitch))<.22) return;
    event.preventDefault();
    const rect = viewer.canvas.getBoundingClientRect();
    const x = event.clientX, y = event.clientY;
    drag = {id:event.pointerId,angle,x,y,dx:x-rect.left-parseFloat(handle.style.left),dy:y-rect.top-parseFloat(handle.style.top)};
    handle.setPointerCapture(event.pointerId); redraw();
  },{signal});
  handle.addEventListener('pointermove',move,{signal});
  handle.addEventListener('pointerup',event=>{
    if (!drag || event.pointerId!==drag.id) return;
    const next = move(event);
    cancel(); redraw();
    if (next!=null && currentValid()) setMixedNumber(key,next);
  },{signal});
  for (const name of ['pointercancel','lostpointercapture']) handle.addEventListener(name,event=>{
    if (drag?.id===event.pointerId) { cancel(); redraw(); }
  },{signal});
  for (const name of ['pointerenter','pointerleave','focus','blur']) handle.addEventListener(name,redraw,{signal});
  document.addEventListener('keydown',event=>{
    if (!drag || event.key!=='Escape') return;
    event.preventDefault(); event.stopImmediatePropagation(); cancel(); redraw();
  },{signal,capture:true});
  handle.addEventListener('click',event=>{
    if (!drag && (!event.detail || Math.abs(Math.cos(viewer.pitch))<.22)) selectView('top');
  },{signal});
  handle.addEventListener('keydown',event=>{
    const delta = {ArrowUp:1,ArrowRight:1,ArrowDown:-1,ArrowLeft:-1}[event.key];
    if (!delta || drag) return;
    event.preventDefault(); event.stopPropagation();
    setMixedNumber(key,(angle+delta*(event.shiftKey?15:1)+360)%360);
  },{signal});
  events.addEventListener('pickmode',redraw,{signal});
  viewer.wheelGuide = {draw,close,redraw};
  redraw();
}
function renderMixed(container) {
  if (!schema.fields.some(f=>f.key==='stage_count')) return;
  if (mixedIdentity !== doc.identity) { mixedIdentity = doc.identity; mixedStage = 3; }
  const count = doc.stageCount, n = mixedStage = Math.min(mixedStage,count);
  const results = currentValid() ? design.analysis?.kinematics?.stage_results : null;
  const result = results?.[n-1], kind = mixedKind(n), parallel = kind === 'parallel';
  const group = node('div',null,'field-group mixed-editor');
  const header = node('div',null,'mixed-head');
  const path = node('div',null,'mixed-path');
  path.setAttribute('role','group'); path.setAttribute('aria-label','Stages in drive order · output RPM');
  const speed = rpm => Number.isFinite(rpm) ? String(Number(rpm.toPrecision(6))) : '—';
  header.append(node('span','Power path'),node('output',`${speed(results?.[0]?.input_rpm)} rpm in`));
  for (const delta of [-1,1]) {
    const add = delta > 0;
    const button = mixedButton(add ? '+' : '−',add ? 'Add stage' : 'Remove last stage',()=>{
      mixedStage = add ? count+1 : Math.min(n,count-1);
      setMixedNumber('stage_count',count+delta);
    });
    button.id = add ? 'add-stage' : 'remove-last';
    button.disabled ||= add ? count === 4 : count === 1;
    header.append(button);
  }
  for (let i=1;i<=count;i++) {
    const name = mixedKind(i)==='parallel' ? 'Parallel' : 'Planetary';
    const rpm = speed(results?.[i-1]?.output_rpm);
    const button = mixedButton(null,`Stage ${i} · ${name} · ${rpm} rpm`,()=>{
      mixedStage = i; renderFields();
      $('parameters').querySelector(`[data-stage="${i}"]`)?.focus({preventScroll:true});
    });
    button.dataset.stage = String(i);
    if (Object.keys(errors).some(key=>key.endsWith(String(i)))) button.dataset.error = 'true';
    button.setAttribute('aria-pressed',String(i===n));
    button.append(node('span','0'+i),node('span',name),node('output',rpm));
    path.append(button);
  }
  group.append(header,path); container.append(group);
  const specs = new Map([...schema.fields,...schema.options].map(s=>[s.key,s]));
  const field = (key,label) => {
    const spec = specs.get(key);
    if (!spec) return null;
    const entry = {...spec,label};
    if (key==='body'+n) entry.choices = mixedBodyChoices(spec.choices,kind);
    return makeField(entry);
  };
  const pair = (...rows) => {
    const wrapper = node('div',null,'parameter-pair');
    wrapper.append(...rows.filter(Boolean)); group.append(wrapper);
  };
  if (tab === 'assembly') {
    group.append(field('body'+n,`Stage ${n} · ${parallel?'Wheel':'Carrier'}`));
    if (n>1) group.append(field('link'+n,'Incoming connection'));
    return;
  }
  group.append(field('kind'+n,`Stage ${n} · Type`));
  if (parallel) pair(field('pinion'+n,'Pinion teeth'),field('wheel'+n,'Wheel teeth'));
  else pair(field('sun'+n,'Sun teeth'),field('planet'+n,'Planet teeth'));
  pair(field('module'+n,'Module [mm]'),parallel ? field('angle'+n,'Angle [°]') : field('planets'+n,'Planets'));
  if (parallel) {
    const controls = node('div',null,'mixed-directions');
    const top = mixedButton('+Z','Top view (+Z)',()=>selectView('top'));
    controls.append(top);
    for (const [i,arrow] of ['→','↑','←','↓'].entries()) {
      const degrees = 90*i;
      const button = mixedButton(`${arrow} ${degrees}°`,`${['Right','Up','Left','Down'][i]} (${degrees}°)`,()=>setMixedNumber('angle'+n,degrees));
      button.dataset.position = String(degrees);
      button.setAttribute('aria-pressed',String(numberValue(doc.entries['angle'+n],{}).value%360===degrees));
      controls.append(button);
    }
    const distance = node('div',null,'derived-row');
    const d = result && Math.hypot(...result.output_xy.map((x,i)=>x-result.origin_xy[i]));
    distance.append(node('span','Center distance'),node('output',Number.isFinite(d) ? `${automaticText(d)} mm` : '—'));
    group.append(controls,distance);
    if (result && viewer && !viewer.lost) showWheelGuide(result,n,d);
  }
  if (n>1) group.append(field('spacing'+n,'Stage spacing [mm]'));
  group.append(node('div','All stages','mixed-shared'));
  pair(field('width','Face width [mm]'),field('bore','Bore [mm]'));
}
function renderFields() {
  if (!schema || !doc.draft) return;
  viewer?.wheelGuide?.close();
  if (!isMixed()) mixedIdentity = null;
  closeParameterHelp();
  const container = $('parameters'), top = $('variant-fields'), scroll = container.scrollTop, focused = document.activeElement?.dataset.key;
  const motionDetails = $('motion-preview-options'), motionSummary = $('motion-summary');
  const selection = document.activeElement?.selectionStart, selectionEnd = document.activeElement?.selectionEnd;
  fields = new Map();
  restoringFieldFocus = true;
  try { container.replaceChildren(); top.replaceChildren(); } finally { restoringFieldFocus = false; }
  for (const spec of schema.parallel_selectors ?? schema.options.filter(f => f.key === 'variant')) top.append(makeField(spec,{top:true}));
  if (schema.parallel_selector_notice) top.append(node('div',schema.parallel_selector_notice,'linked-note'));
  const groups = new Map();
  function disclosure(group,title,open) {
    const section = node('details'), target = node('div',null,'field-group');
    const groupKey = `${tab}:${group}`;
    section.open = parameterGroupOpen.get(groupKey) ?? open;
    section.addEventListener('toggle',() => parameterGroupOpen.set(groupKey,section.open));
    section.append(node('summary',title),target);
    return {section,target};
  }
  if (tab === 'motion' && doc.family === 'rack') {
    const {section,target} = disclosure('Drive connections','Drive · input and output',true);
    const rack = node('div',null,'drive-connections');
    rack.classList.add('fixed-drive');
    appendMember(rack,'input','Input','Pinion');
    appendMember(rack,'output','Output','Rack');
    appendMember(rack,'travel','Remaining travel',currentValid() ? remainingRackTravel(rackPosition()) : '—').id = 'rack-remaining';
    target.append(rack);
    groups.set('Drive connections',target);
    container.append(section);
  }
  const dimensionSections = new Map();
  const advancedGeometry = 'Advanced · profile & clearances';
  const secondaryGeometry = ['Output connection','Shafts & bores'];
  let remaining = null;
  function remainingParameters() {
    if (!remaining) { remaining = node('details',null,'all-model-parameters geometry-disclosure'); remaining.open = remainingParametersOpen; remaining.addEventListener('toggle',() => { remainingParametersOpen = remaining.open; }); remaining.append(node('summary','All model parameters')); const body = node('div',null,'remaining-parameter-fields'); remaining.append(body); container.append(remaining); }
    return remaining.children[1];
  }
  const connectionOptions = schema.options.filter(f => f.shaft_connection_port);
  const specs = [...connectionOptions.flatMap(option => [option, ...schema.fields.filter(f => f.shaft_connection_port === option.shaft_connection_port)]),
    ...schema.fields.filter(f => !f.shaft_connection_port), ...schema.options.filter(f => f.key !== 'variant' && !f.shaft_connection_port)];
  const multistage = doc.family === 'parallel' && isParallelMultistage(doc.draft.options.variant);
  const wolfrom = doc.stages ? design?.stage_schemas?.[doc.active]?.wolfrom : design?.analysis.wolfrom;
  const stageOrder = [1,2,3].flatMap(s => ['pinion','wheel','module','width','helix','gap','pressure','backlash','profile_shift','center_extra'].map(k => s === 1 ? k : k+s));
  const order = ['configuration','ratio_mode','double_style',...(doc.family === 'face' ? ['pinion','wheel','module','width','offset','helix','radial_setting','gap'] : doc.family === 'rack' ? ['pinion','rack_teeth','module','width','helix','gap','base'] : doc.family === 'hypoid' ? ['pinion','wheel','module','offset','width','spiral_angle'] : doc.family === 'bevel' ? ['pinion','wheel','module','width','spiral_angle','trace_radius','spiral_hand'] : multistage ? stageOrder : mainOrder)];
  specs.sort((a,b) => { const ia = order.indexOf(a.key), ib = order.indexOf(b.key); return (ia < 0 ? 100 : ia)-(ib < 0 ? 100 : ib); });
  if (isMixed() && tab !== 'motion') renderMixed(container);
  for (const spec of specs) {
    if (isMixed() && !['input_torque','efficiency'].includes(spec.key)) continue;
    if (doc.family === 'cycloidal' && ['hardware_bolts','hardware_screw'].includes(spec.key)) continue;
    if (spec.key === 'input_rpm' || spec.key === 'harmonic_output' || spec.key === 'io_scheme2' && !['two_stage','two_stage_double'].includes(doc.draft.options.variant) || spec.key === 'double_style' && (doc.family === 'double' || !['double','two_stage_double','three_stage_double','double_helical'].includes(doc.draft.options.variant)) || spec.inactive || spec.key.startsWith('print_') && doc.draft.options.eccentric_design !== 'fdm_bolted') continue;
    const [page, group] = classify(spec); if (page !== tab) continue;
    if (page === 'dimensions' && ['configuration','ratio_mode','double_style'].includes(spec.key)) {
      container.append(makeField(spec));
      continue;
    }
    if (!groups.has(group)) {
      let section, target;
      const advanced = group === advancedGeometry;
      const toothTips = group.endsWith('· tooth tips');
      if (advanced || toothTips || secondaryGeometry.includes(group) || ['Nominal operating loads','Drive connections','Bearings & fits','Standard hardware','Housing & flanges','Ring carrier & flanges','Eccentric shaft construction','Shaft layout','Stage 1','Stage 2','Stage 3'].includes(group)) {
        const title = advanced ? 'Advanced tooth geometry' : group === 'Drive connections' ? 'Drive · input and output' : group;
        const open = !toothTips && !['Nominal operating loads','Standard hardware','Eccentric shaft construction'].includes(group);
        ({section,target} = disclosure(group,title,open));
        if (page === 'dimensions') section.className = advanced ? 'geometry-disclosure' : 'geometry-section';
        if (advanced) {
          section.open = advancedOpen;
          section.addEventListener('toggle',() => { advancedOpen = section.open; });
        }
      } else { section = target = node('div',null,'field-group'); if (group === 'Main geometry') section.className += ' primary-geometry'; else target.append(node('h3',group)); }
      groups.set(group,target);
      if (group === 'Eccentric shaft construction' && doc.family === 'cycloidal' && doc.draft.options.eccentric_design !== 'fdm_bolted') {
        const proposals=schema.eccentric_interface_presets ?? [];
        const select=node('select');select.setAttribute('aria-label','DIN keyway preset');
        for (const proposal of proposals) {
          const option=node('option',proposal.label+(proposal.available?'':' · does not fit'));
          option.value=proposal.id;select.append(option);
        }
        const initial=proposals.find(p=>p.available && p.shaft_diameter_mm===Number(doc.entries.input_shaft?.text)) ?? proposals.find(p=>p.available) ?? proposals[0];
        if(initial)select.value=initial.id;
        const apply=node('button','Apply DIN keyway preset'),reason=node('p',null,'subtle');apply.type='button';
        const update=()=>{const p=proposals.find(p=>p.id===select.value);apply.disabled=busy||schemaPending||!p?.available;reason.textContent=p?.reason??'';};
        select.addEventListener('change',update);apply.addEventListener('click',()=>applyEccentricPreset(proposals.find(p=>p.id===select.value)));
        select.disabled=busy||schemaPending;update();target.append(select,apply,reason);
      }
      if (page === 'dimensions') dimensionSections.set(group,section);
      else container.append(section);
    }
    if (spec.key === 'io_scheme' || spec.key === 'io_scheme2') {
      groups.get(group).append(makeDriveConnections(spec));
    }
    else if (!(doc.draft.options.bearing_mode === 'manual' && ['bearing','fit','shoulder','seat_allowance','shaft_allowance'].includes(spec.key)) && !(doc.draft.options.hardware_mode === 'none' && spec.key.startsWith('hardware_') && spec.key !== 'hardware_mode')) groups.get(group).append(makeField(spec));
    if (spec.key === 'planets' || spec.key === 'pins') {
      const derived = node('div',null,'derived-row');
      const local=design?.analysis.stage_parameters?.[doc.active]?.values ?? design?.values;
      const value = design && validToken && isCurrent(validToken) ? spec.key === 'planets' ? doc.family === 'wolfrom' ? wolfrom?.fixed_ring_teeth : local.sun+2*local.planet : local.pins-1 : null;
      derived.append(node('span',spec.key === 'planets' ? doc.family === 'wolfrom' ? 'First ring teeth · fixed · derived' : 'Ring teeth · derived' : 'Disc lobes · derived'),node('output',value == null ? '—' : String(value)));
      derived.title = 'Calculated from the current tooth counts; edit the source geometry above.'; groups.get(group).append(derived);
    }
    if (doc.family === 'wolfrom' && spec.key === 'module') {
      const derived = node('div',null,'derived-row');
      const value = validToken && isCurrent(validToken) ? wolfrom?.module2_mm : null;
      derived.append(node('span','Second layer module · derived [mm]'),node('output',value == null ? '—' : String(Number(value.toFixed(12)))));
      derived.title = `m2 = m1 × (S + P1) / (Ro − P2)${value == null ? '' : ` = ${value} mm`}. Derived from the accepted design; only the first layer module is editable.`;
      groups.get(group).append(derived);
    }
  }
  // Each adjacent pair shares caption/input/message tracks. Wrapped labels
  // cannot offset one input at larger text scales; whole-width derived rows
  // retain their original position between pairs and keep their own space.
  if (multistage && tab === 'assembly') {
    container.prepend(node('p','Centre-line turns change the top-view layout; shaft axes stay parallel. Multistage supports use manual dimensions; automatic bearing seats and hardware cover single-stage pairs only.','subtle'));
  }
  if (tab === 'dimensions') {
    for (const [group,section] of dimensionSections) {
      if (group !== advancedGeometry && !secondaryGeometry.includes(group)) container.append(section);
    }
    if (dimensionSections.has(advancedGeometry)) container.append(dimensionSections.get(advancedGeometry));
    for (const group of secondaryGeometry) {
      if (dimensionSections.has(group)) remainingParameters().append(dimensionSections.get(group));
    }
    // Use the same named pairs as GTK. Other fields keep the full row.
    for (const [left,right] of [['pinion','wheel'],['sun','planet'],['sun2','planet2'],['module','width']]) {
      const first = fields.get(left)?.row;
      const second = fields.get(right)?.row;
      if (!first || !second || first.parentElement !== second.parentElement) continue;
      const pair = node('div',null,'parameter-pair');
      first.before(pair);
      pair.append(first,second);
    }
  }
  if (!container.children.length) container.append(node('p','No additional parameters for this model.','empty-state'));
  if (tab === 'motion') {
    const drive = groups.get('Drive connections');
    if (drive) container.prepend(drive.parentElement);
    if (doc.family === 'differential' && drive) {
      const classic = doc.draft.options.configuration === 'classic';
      drive.parentElement.querySelector('summary').title = classic ? 'Carrier input and two side outputs' : 'Two independent inputs';
      appendMotionDemos(drive);
    }
  }
  // Wolfrom already provides model-specific motion details.
  const memberDetails = container.querySelector('.motion-notes');
  motionDetails.hidden = tab !== 'motion' || !!memberDetails;
  (memberDetails ?? motionDetails).append(motionSummary);
  container.append(motionDetails);
  if (focused && fields.has(focused)) {
    const input = fields.get(focused).input;
    restoringFieldFocus = true;
    try { input.focus({preventScroll:true}); } finally { restoringFieldFocus = false; }
    if (input.type === 'text' && selection != null) input.setSelectionRange(selection,selectionEnd);
  }
  container.scrollTop = scroll; syncMotionControl(); updateModelChip();
}
function applyFieldErrors() {
  if (!schema || !doc.draft) return;
  const parsed = modelValues(); errors = {...errors,...parsed.errors};
  for (const [key, field] of fields) renderFieldFeedback(key,field);
  if (isMixed()) for (const button of $('parameters').querySelectorAll('[data-stage]')) {
    button.dataset.error = String(Object.keys(errors).some(key=>key.endsWith(button.dataset.stage)));
  }
}

function renderFieldFeedback(key,{spec,input,feedback,correction}) {
  const local = ['integer','number'].includes(spec.type) && !input.readOnly ? numberValue(key==='input_rpm'?doc.rpmEntry:doc.entries[key],spec) : {};
  const message = local.error || errors[key] || '';
  input.setAttribute('aria-invalid',String(!!message));
  const result = fieldFix?.key === key && isCurrent(fieldFix.token) ? fieldFix.message : '';
  feedback.textContent = result && message ? message+'\n'+result : message;
  feedback.parentElement.hidden = !message;
  const numeric = !doc.stages && ['integer','number'].includes(spec.type) && numberValue(doc.entries[key],{type:'number'}).value != null;
  const eligible = local.correction != null || correctionFields.has(key) || (spec.type === 'integer' && local.error);
  correction.hidden = !message || !numeric || !eligible || input.disabled || input.readOnly;
  correction.disabled = !!fieldFix?.pending;
  correction.title = 'Find a compatible value for this field.';
  const token = currentToken();
  correction.onclick = correction.hidden ? null : () => fixField(key, token);
}
function switchTab(name) {
  tab = name;
  for (const button of document.querySelectorAll('[data-tab]')) { const active = button.dataset.tab === name; button.setAttribute('aria-selected',String(active)); button.tabIndex = active ? 0 : -1; }
  $('parameters').setAttribute('aria-labelledby',`tab-${name}`); renderFields(); $('parameters').scrollTop = 0;
}
function chooseInspection(name) {
  if (name === 'results') return showDocuments('report');
  if (name === 'notes') return showNotes();
  if (activeTool !== name) events.dispatchEvent(new CustomEvent('toolswitch',{detail:{key:name}}));
  inspection = name; activeTool = name; revealDock('inspection',name === 'components' ? 'Components & measurements' : 'Analysis tools');
  renderInspection();
}
function setPickMode(mode) {
  const select = $('pick-mode');
  if (select.value === mode) return;
  select.value = mode;
  select.dispatchEvent(new Event('change',{bubbles:true}));
}
function catalogImage(key) {
  return `./model-catalog/${key}-matte.png`;
}
function modelLabel(family = familyDefinition()) {
  const variant = schema?.options.find(field => field.key === 'variant')?.choices.find(choice => choice.value === doc.draft.options.variant)?.label;
  return (family?.label ?? doc.family)+(variant ? ' / '+variant : '');
}
function updateModelChip() {
  const family = familyDefinition(); if (!family) return;
  const model = schema?.family===family.key ? {...family, options:schema.options} : family;
  $('model-catalog-summary').textContent=selectionSummary(model,doc.draft.options);
  $('model-catalog-image').src = catalogImage(family.key);
  $('family-variant-chip').textContent = modelLabel(family);
  $('preview-family').textContent = family.label;
}
function updateFamilyHeader() {
  $('model-catalog-caption').textContent = familyDefinition()?.label ?? 'Model catalog';
  const family = familyDefinition(); $('family').value = doc.family; $('family-description').textContent = family.description; $('family').title = family.description; $('model-title').textContent = family.label; updateModelChip();
}
function schemaParameters() {
  const parameters=doc.activeOptions();let incomplete=false;
  if (isMixed()) parameters.stage_count=doc.stageCount;
  if(doc.family==='cycloidal')for(const field of schema.fields){
    const parsed=numberValue(doc.entries[field.key],field);
    if(parsed.error)incomplete=true;
    else if(!parsed.omitted)parameters[field.key]=parsed.value;
  }
  return {parameters,incomplete};
}
async function refreshSchema() {
  const serial = ++schemaSerial, token = currentToken(), family = doc.family;
  schemaPending = true; updateActions();
  try {
    const request=schemaParameters();
    const result = await engine.request('schema',{family,parameters:request.parameters,placed:!!doc.stages});
    if(request.incomplete && result.eccentric_interface_presets)result.eccentric_interface_presets=result.eccentric_interface_presets.map(p=>({...p,available:false,reason:'Complete the current dimensions before applying a preset.'}));
    if (serial !== schemaSerial || !isCurrent(token)) return false;
    schema = result;
    if(doc.stages)Object.assign(schema.fields.find(f=>f.key==='input_rpm'),{minimum:-100000,maximum:100000});
    doc.ensure(schema); schemaPending = false; renderFields(); return true;
  } catch (error) {
    if (serial === schemaSerial && isCurrent(token) && error.name !== 'AbortError') { schemaPending = false; setPreviewError(error.message); handleFatal(error); updateActions(); }
    return false;
  }
}
let minimumJob = null, minimumContext = null;
let manualField = null;
let correctionFields = new Set(), fieldFix = null;
function clearFieldCorrection() {
  manualField = null;
  correctionFields.clear();
  fieldFix = null;
}
function rememberManualField(key) {
  clearFieldCorrection();
  manualField = {key,token:currentToken()};
}
function editModelNumber(key,text) {
  doc.editNumber(key,text);
  rememberManualField(key);
}
async function fixField(key, token) {
  if (!isCurrent(token) || fieldFix?.pending || busy || schemaPending || linkedFields().has(key)) return;
  const text = doc.entries[key].text;
  const parsed = modelValues();
  const job = fieldFix = {key,token,pending:true,message:'Checking compatible values…'};
  const repaint = () => { applyFieldErrors(); syncMotionControl(); };
  if (Object.keys(parsed.errors).some(k => k !== key)) {
    job.pending = false;
    job.message = 'Check the other invalid fields first.';
    repaint(); return;
  }
  repaint();
  try {
    const previous = design?.family === doc.family ? design.values[key] : null;
    const {value} = await engine.request('field_correction',{family:doc.family,key,text,parameters:parsed.values,
      previous,quality:doc.state.quality || {}});
    if (fieldFix !== job || !isCurrent(token)) return;
    if (busy || schemaPending) { job.message = ''; return; }
    if (value == null) {
      job.message = 'No compatible value found for this field.';
      return;
    }
    const input = key === 'input_rpm' ? $('motion-rpm') : fields.get(key)?.input;
    if (input) input.value = value;
    doc.barrier(); editModelNumber(key,value); doc.barrier();
    input?.focus();
    if (speedKeys.has(key)) scheduleGeneration(0);
  } catch (error) {
    if (fieldFix === job && isCurrent(token)) {
      job.message = 'Calculation failed.';
      handleFatal(error);
    }
  } finally {
    if (fieldFix === job && isCurrent(token)) {
      job.pending = false;
      repaint();
    }
  }
}
const committedEmptyFields = new Set();
const currentMinimumContext = () => JSON.stringify([doc.identity,doc.family,doc.draft?.options]);
function commitEmptyField(spec,input) {
  if (input.value.trim() || spec.optional || input.readOnly || !design || design.family !== doc.family) return false;
  const context = currentMinimumContext();
  if (minimumContext !== context) { committedEmptyFields.clear(); minimumContext = context; }
  committedEmptyFields.add(spec.key);
  startMinimumSearch();
  return true;
}
function startMinimumSearch() {
  if (!committedEmptyFields.size || minimumContext !== currentMinimumContext() ||
      !design || design.family !== doc.family || !schema || schemaPending || busy || startup) return false;
  if (minimumJob) return true;
  if (analysisActive) return false;
  const parsed = modelValues(), keys = Object.keys(parsed.errors);
  if (!keys.length || keys.some(key => !committedEmptyFields.has(key) || doc.entries[key]?.text.trim() ||
      !Number.isFinite(design.values[key]))) return false;
  const parameters = {...design.values,...parsed.values};
  if (!parsed.values._decimal_inputs) delete parameters._decimal_inputs;
  const job = minimumJob = {token:currentToken(),family:doc.family};
  analysisActive = true; clearTimeout(generationTimer); setPlaying(false); updateActions();
  status('Searching for the minimum compatible value…','warning');
  engine.request('minimum_fields',{family:job.family,parameters,keys,quality:doc.state.quality || {}}).then(result => {
    if (minimumJob !== job || !isCurrent(job.token)) return;
    minimumJob = null; analysisActive = false;
    for (const key of keys) committedEmptyFields.delete(key);
    doc.resolveEmptyFields(result.values);
  }).catch(error => {
    if (minimumJob !== job || !isCurrent(job.token)) return;
    minimumJob = null; analysisActive = false;
    if (error.name !== 'AbortError') status(error.message,'error');
    updateActions();
  });
  return true;
}
function scheduleGeneration(delay = 300) {
  clearTimeout(generationTimer); if (!catalog || startup || busy) return;
  generationTimer = setTimeout(() => generateCurrent(),delay);
}
let stageVisibility = null;
function syncModelVisibility(reset) {
  const defaultSupports = doc.family === 'differential' || isMixed();
  if (multipleStages()) {
    // Interstage links are supports. Apply the default once per entry, even
    // when the active family stays the same, then respect the viewer toggle.
    if (stageVisibility?.identity !== doc.identity) {
      stageVisibility = {identity:doc.identity, before:stageVisibility?.before ?? viewer.supports};
      viewer.supports = true;
    }
  } else if (stageVisibility) {
    viewer.supports = stageVisibility.identity === doc.identity && !defaultSupports
      ? stageVisibility.before : defaultSupports;
    stageVisibility = null;
  } else if (reset) viewer.supports = defaultSupports;
  $('show-supports').checked = viewer.supports;
  if (reset) viewer.housing = $('show-housing').checked = false;
}
async function generateCurrent(prepared=null,fit=false) {
  if (!schema || busy || startup || schemaPending) return;
  if (rateEditing && rateSource === design) return commitRates();
  const token = currentToken(), family = doc.family, parsed = modelValues();
  errors = parsed.errors; applyFieldErrors();
  if (Object.keys(errors).length) {
    const field = Object.keys(errors)[0];
    const message = `${fields.get(field)?.spec.label ?? displayKey(field)}: ${errors[field]} Export is blocked.`;
    setPreviewError(message); updateActions(); return;
  }
  generationRunning = true; updateActions(); status('Generating geometry…','warning');
  const serial = ++operationSerial;
  try {
    // Wolfrom rejection retains the accepted worker source; document tokens
    // keep the rejected draft stale while its source snapshot remains usable.
    if (!doc.stages && family !== 'wolfrom' && !(family === 'parallel' && isParallelMultistage(doc.draft.options.variant))) sourceParameters = null;
    const options={quality:doc.state.quality || {},component_sheets:doc.state.component_sheets || {}};
    if (!prepared && doc.stages && doc.state.pending && doc.state.component_sheets) {
      await stageSource(options,doc.stages.map((_,i)=>i));
      if (serial !== operationSerial || !isCurrent(token)) return;
    }
    const result = prepared ?? await (doc.stages ? engine.request('stage_generate',{...options,stages:doc.stageValues(parsed.values)}) :
      engine.request('generate',{...options,family,parameters:parsed.values}));
    if (serial !== operationSerial || !isCurrent(token)) return;
    generationRunning = false; fatal = false; rateEditing = false; rateSource = null; nominalFrame = null;
    if(result.stages)doc.syncStages(result);else doc.normalize(result.values,schema);
    const wasMixed = design?.family === 'planetary' && design.values.variant === 'mixed';
    syncModelVisibility(lastFamily !== family || wasMixed !== isMixed());
    viewer.setStageView?.(0,true,false,false);
    viewer.setDesign(result); design = result; lastFamily = family; rememberSourceParameters();
    stageControls();if(result.stages)stageView(fit || !prepared);
    validToken = token; phase = result.display_frame?.phase ?? 0; syncPhaseControl();
    $('stage-message').hidden = true; $('stale-banner').hidden = true;
    setPreviewError();
    $('model-meta').textContent = `${result.triangle_count.toLocaleString()} triangles · preview mesh · mm`;
    $('motion-summary').textContent = result.motion.message;
    renderFields(); renderMetrics(); renderInspection(); updateActions();
    if (initialClean) { initialClean = false; doc.markSaved(); } else saveRecovery();
    status('✓ Geometry generated');
    events.dispatchEvent(new CustomEvent('design',{detail:{design:result,token:clone(token)}}));
    if (result.nominal_frame) nominalFrame = result.nominal_frame;
    else if (await requestPose(0)) nominalFrame = clone(viewer.frame);
  } catch (error) {
    if (serial !== operationSerial || !isCurrent(token) || error.name === 'AbortError') return;
    generationRunning = false; validToken = null; setPlaying(false);
    const message = (error.kind === 'internal' ? 'Calculation failed.\n' : '')+error.message+'\nExport is blocked.';
    setPreviewError(message);
    const known = new Set([...schema.fields,...schema.options].map(f => f.key));
    for (const key of error.fields || []) if (known.has(key)) errors[key] = error.fieldMessages?.[key] || error.message;
    if (error.kind !== 'internal') {
      const involved = error.fields || [];
      correctionFields = new Set(Object.keys(error.corrections || {}));
      if (manualField && isCurrent(manualField.token) && (!involved.length || involved.includes(manualField.key))) {
        correctionFields.add(manualField.key);
        errors[manualField.key] ||= error.message;
      }
      if (!correctionFields.size) correctionFields = new Set(involved);
    }
    applyFieldErrors();
    $('stale-banner').hidden = !design; handleFatal(error); updateActions();
  }
}
function handleFatal(error) {
  if (!engine?.failure) return;
  fatal = true; validToken = null; setPlaying(false); stageMessage('The calculation engine stopped',error.message,{retry:true}); updateActions();
}
async function onDocumentChange(event) {
  if (manualField && !isCurrent(manualField.token)) clearFieldCorrection();
  if (speedSliderPreview && !isCurrent(speedSliderPreview.token)) {
    speedSliderPreview = null; speedSliderActive = false; speedSliderKeyActive = false;
  }
  if (event?.sheetOnly && design && !analysisActive && validToken?.identity===doc.identity && validToken.revision===previousRevision) {
    validToken = currentToken(); previousRevision = doc.revision;
    renderInspection(); updateActions(); saveRecovery();
    return;
  }
  updateActions(); saveRecovery();
  if (doc.revision === previousRevision || startup) return;
  previousRevision = doc.revision; initialClean = false;
  if (!analysisActive && !rateEditing && isQualityEdit()) { qualityCompletion=applyQuality();await qualityCompletion;return; }
  if (!analysisActive && isSpeedEdit()) {
    clearTimeout(generationTimer); validToken = null; rateEditing = true; rateSource = design; ++operationSerial;
    if (isMixed()) renderFields();
    events.dispatchEvent(new CustomEvent('invalidate',{detail:{token:currentToken()}}));
    errors = modelValues().errors; applyFieldErrors();
    const incomplete = Object.keys(errors).length > 0;
    setPreviewError(incomplete ? 'Complete the input speed. Export is blocked.' : '');
    if (!incomplete) status('Input speed edited · press Enter or leave the field to apply.','warning');
    updateActions();
    if (document.activeElement !== $('motion-rpm')) scheduleGeneration();
    return;
  }
  invalidate();
  const family = familyDefinition(); if (!family) return;
  schema = family; if(!doc.stages)doc.ensure(schema); updateFamilyHeader();stageControls();
  // Schema replies carry the same identity/revision guard as geometry replies.
  // A later keystroke starts its own schema request, so a stale schema cannot
  // replace labels, defaults, context drafts or edit text.
  const refreshed = await refreshSchema(); if (refreshed && !startMinimumSearch()) scheduleGeneration();
}

async function requestPose(nextPhase) {
  if (!motionAvailable() || ratePending || posePending || viewer?.captureBusy) return false;
  const limits = design.motion.phase_limits;
  const stopped = limits && (nextPhase < limits[0] || nextPhase > limits[1]);
  if (limits) nextPhase = Math.max(limits[0],Math.min(limits[1],nextPhase));
  const token = currentToken(), current = design; posePending = true;
  let finishPose; const completion = poseCompletion = new Promise(resolve => { finishPose = resolve; });
  try {
    const result = await engine.request('pose',{design_id:current.design_id,phases:[nextPhase]});
    if (!isCurrent(token) || design !== current || !motionAvailable() || busy || viewer.captureBusy) return false;
    viewer.applyFrame(result.frames[0]); phase = nextPhase; syncPhaseControl();
    if (stopped) { setPlaying(false); status('End of rack working stroke. Reverse input speed or return to the initial pose.'); }
    return true;
  } catch (error) {
    if (isCurrent(token) && design === current && error.name !== 'AbortError') { setPlaying(false); status('Motion stopped: '+error.message,'error'); handleFatal(error); }
    return false;
  } finally { if (poseCompletion === completion) posePending = false; finishPose(); }
}
function paintTrack(slider) {
  if (!viewer?.workspacePlane || slider.dataset.playing === 'true') return;
  const span = slider.max-slider.min;
  const fraction = span ? (slider.valueAsNumber-slider.min)/span : 0;
  const radius = slider === $('rpm-slider') ? 10 : 8;
  slider.style.setProperty('--filled',`calc(${100*fraction}% + ${radius*(1-2*fraction)}px)`);
}

function syncPhaseStripes() {
  // Retiming the same animation preserves its current position at RPM edits.
  const rpm = Math.abs(design?.values.input_rpm ?? 0);
  $('phase-range').dataset.stationary = String(rpm === 0);
  for (const animation of $('phase-range').getAnimations()) {
    if (animation.animationName === 'motion-phase-stripes') {
      const rate = rpm ? (7+63*rpm/(rpm+75))/35 : 0;
      if (animation.playbackRate !== rate) animation.updatePlaybackRate(rate);
    }
  }
}
function rackPosition() {
  return viewer?.frame?.parts?.find(part => part.index === 1)?.matrix?.[12] ?? 0;
}
function remainingRackTravel(position) {
  const [low,high] = design.analysis.rack.travel_limits_mm;
  return `−X   ${Math.max(0,position-low).toFixed(3)} mm\n+X   ${Math.max(0,high-position).toFixed(3)} mm`;
}
function syncPhaseControl() {
  const degrees=phase*180/Math.PI;
  const rack = design?.family === 'rack' ? rackPosition() : 0;
  if (design?.family === 'rack' && tab === 'motion') {
    const remaining = $('rack-remaining');
    if (remaining) remaining.textContent = remainingRackTravel(rack);
  }
  const text=design?.family==='rack'?`Rack travel · ${rack>=0?'+':''}${rack.toFixed(3)} mm`:`Reference phase · ${(((degrees%360)+360)%360).toFixed(1)}°`;
  if($('motion-phase').textContent!==text)$('motion-phase').textContent=text;
  const travelLimits = design?.analysis?.rack?.travel_limits_mm;
  const travel = travelLimits ? Math.max(...travelLimits.map(Math.abs)) : Math.abs(rack);
  const reserves = design?.family === 'rack'
    ? [`Rack travel · +${travel.toFixed(3)} mm`,`Rack travel · -${travel.toFixed(3)} mm`]
    : ['Reference phase · 359.9°','Reference phase · 359.9°'];
  for (const [index,sample] of reserves.entries()) {
    const label = $('phase-measure-'+index);
    if (label.dataset.sample !== sample) {label.dataset.sample=sample;label.textContent=sample;}
  }
  const limits = design?.motion.phase_limits;
  $('phase-range').step = limits ? 'any' : '0.1';
  $('phase-range').min=String(limits?limits[0]*180/Math.PI:0);$('phase-range').max=String(limits?limits[1]*180/Math.PI:360);
  $('phase-range').setAttribute('aria-valuetext',text);
  if(scrubTarget===null)$('phase-range').value=String(limits||degrees>=0&&degrees<=360?degrees:((degrees%360)+360)%360);
  paintTrack($('phase-range'));
}
function scrubPreviewPhase() {
  closeToothDetail(false);
  setPlaying(false); scrubTarget = Number($('phase-range').value)*Math.PI/180;
  if (scrubCompletion) return scrubCompletion;
  const source = design, token = currentToken();
  scrubCompletion = (async () => {
    await poseCompletion;
    while (scrubTarget !== null && design === source && isCurrent(token) && motionAvailable() && !analysisActive) {
      const target = scrubTarget;
      if (!await requestPose(target) || target === scrubTarget) break;
    }
  })().finally(() => { scrubCompletion = null; scrubTarget = null; syncPhaseControl(); });
  return scrubCompletion;
}
function tick(time) {
  animationFrame = 0; if (!playing) return;
  if (!lastTick) lastTick = time;
  // Request canonical poses at the display cadence, with at most one RPC in
  // flight. A fixed 30 Hz gate skips alternate frames on a 60 Hz display.
  if (!ratePending && !posePending) {
    const elapsed = Math.min(.15,(time-lastTick)/1000); lastTick = time;
    const motion = design.motion;
    const moving = [...Object.values(motion.rates),...Object.values(motion.angular_rates),...motion.coordinates.map(c => c.rate)].flat(Infinity).some(rate => typeof rate === 'number' && rate !== 0);
    const rate = moving ? motion.phase_radians_per_second : 0;
    if (rate !== 0 && elapsed > 0) requestPose(phase+elapsed*rate);
  }
  animationFrame = requestAnimationFrame(tick);
}
// A raw RPM draft is a document edit, but it does not invalidate the displayed
// physical geometry. Only exports and analyses wait for its explicit commit.
function motionAvailable() {
  return !!design && !fatal && !busy && !generationRunning && !schemaPending &&
    (currentValid() || rateEditing && rateSource === design);
}
function rememberSourceParameters() {
  // The editable schema may retain dormant variant choices (for example
  // parallel/spur's double_style) which canonical generation intentionally omits.
  // Retain the exact normalized document snapshot that generated this source;
  // never treat an arbitrary absent canonical key as safe to ignore.
  sourceParameters = {epoch:engine.epoch,identity:doc.identity,family:doc.family,active:doc.active,stages:JSON.stringify(doc.stages),values:clone(modelValues().values),quality:clone(doc.state.quality || {})};
}
function sameStageSource() {
  return !doc.state.pending && sourceParameters?.active===doc.active && sourceParameters.epoch===engine.epoch && sourceParameters.stages===JSON.stringify(doc.stages);
}
function isQualityEdit() {
  return sameStageSource() && design && !busy && !schemaPending && !generationRunning && sourceParameters?.identity===doc.identity && sourceParameters.family===doc.family &&
    JSON.stringify(sourceParameters.values)===JSON.stringify(modelValues().values) &&
    (JSON.stringify(sourceParameters.quality || {})!==JSON.stringify(doc.state.quality || {}) || !validToken);
}
async function applyQuality() {
  const token=currentToken(), source=design, wasPlaying=playing;
  clearTimeout(generationTimer);setPlaying(false);validToken=null;generationRunning=true;
  setPreviewError();
  const serial=++operationSerial;updateActions();status('Preparing surface detail…','warning');
  events.dispatchEvent(new CustomEvent('invalidate',{detail:{token}}));
  const frame=viewer.frame, selected=[...viewer.selected], hidden=[...viewer.hidden], currentPhase=phase;
  try {
    const result=await engine.request('quality',{design_id:source.design_id,quality:doc.state.quality || {}});
    if (!isCurrent(token) || serial!==operationSerial) return;
    if (result.buffers_retained) { design={...source,...result,buffers:source.buffers};viewer.design=design; }
    else {
      viewer.setDesign(result,{fit:false});
      design=result;
      viewer.hidden=new Set(hidden);
      viewer.updateFraming();
      if(frame)viewer.applyFrame(frame);
    }
    generationRunning=false;validToken=token;rememberSourceParameters();phase=currentPhase;
    // Returning from an invalid draft can reuse this accepted source. Refresh
    // its field diagnostics as well as its representation and document token.
    errors={};applyFieldErrors();
    renderFields();renderMetrics();renderInspection();updateActions();saveRecovery();
    $('model-meta').textContent=`${design.triangle_count.toLocaleString()} triangles · preview mesh · mm`;
    $('stale-banner').hidden=true;
    events.dispatchEvent(new CustomEvent('design',{detail:{design,token,representation:true}}));
    viewer.setSelection(selected);setPlaying(wasPlaying);status('Surface detail updated · nominal construction retained');
  } catch(error) {
    if (!isCurrent(token) || serial!==operationSerial) return;
    generationRunning=false;validToken=null;$('stale-banner').hidden=false;
    const message = error.message+' Previous preview retained; export is blocked.';
    setPreviewError(message); updateActions();
  }
}
async function qualityDialog() {
  settingsUI?.open('precision');
}

function isSpeedEdit() {
  if(!sameStageSource())return false;
  if (JSON.stringify(sourceParameters?.quality || {})!==JSON.stringify(doc.state.quality || {})) return false;
  if (!design || !schema || schemaPending || generationRunning || busy || fatal || design.family !== (doc.stages?'stage_chain':doc.family) ||
      sourceParameters?.identity !== doc.identity || sourceParameters.family !== doc.family) return false;
  const parsed = modelValues();
  if (Object.keys(parsed.errors).some(key => !speedKeys.has(key))) return false;
  const geometricSources = values => Object.fromEntries(Object.entries(values._decimal_inputs || {}).filter(([key])=>!speedKeys.has(key)));
  if (JSON.stringify(geometricSources(parsed.values))!==JSON.stringify(geometricSources(sourceParameters.values))) return false;
  const keys = new Set([...Object.keys(parsed.values),...Object.keys(sourceParameters.values)].filter(key=>key!=='_decimal_inputs'));
  return [...keys].every(key => speedKeys.has(key) || Object.hasOwn(parsed.values,key) &&
    Object.hasOwn(sourceParameters.values,key) && parsed.values[key] === sourceParameters.values[key]);
}
let reverseAtZero = null;
function reversedRPM(value) {
  return value < 0 || (value === 0 && reverseAtZero === doc.identity);
}
function reverseInput() {
  const spec = schema?.fields.find(f => f.key === 'input_rpm');
  if (!spec || busy || schemaPending || speedSliderActive) return;
  const entry = doc.rpmEntry, {value} = numberValue(entry,spec);
  if (value == null) return;
  if (value === 0) {
    reverseAtZero = reversedRPM(value) ? null : doc.identity;
    syncMotionControl();
    return;
  }
  const source = entry.typed ? entry.text : typeof entry.source==='string' ? entry.source : String(value);
  const text = source.trim();
  doc.barrier();
  editSpeed(-value, text.startsWith('-') ? text.slice(1) : '-' + text.replace(/^\+/,''));
  doc.barrier();
}
function stepInput(delta) {
  const spec = schema?.fields.find(f => f.key === 'input_rpm');
  if (!spec) return;
  const {value} = numberValue(doc.rpmEntry,spec);
  if (value != null) editSpeed(Math.max(0,Math.abs(value)+delta)*(reversedRPM(value) ? -1 : 1));
}
function syncMotionControl() {
  const spec = schema?.fields.find(f => f.key === 'input_rpm');
  const input = $('motion-rpm'); input.disabled = !spec || busy || schemaPending;
  input.dataset.preview = String(!!speedSliderPreview);
  for (const id of ['rpm-minus','rpm-plus','rpm-slider','rpm-direction']) $(id).disabled = input.disabled;
  if (!spec || !doc.draft) { $('error-input_rpm').parentElement.hidden = true; return; }
  input.value = speedSliderPreview ? String(speedSliderPreview.value) : doc.rpmEntry?.text ?? '';
  // A family edit can arrive before its async schema: include the actual
  // help content so an old spec cannot be cached under the new family.
  const helpKey = JSON.stringify([doc.family,doc.draft.options.configuration ?? '',spec.help ?? null]);
  if (input.dataset.helpKey !== helpKey) {
    if (spec.help) bindParameterHelp(input.closest('.input-controls'),spec,input);
    input.dataset.helpKey = helpKey;
  }
  const parsed = numberValue(doc.rpmEntry,spec), error = parsed.error;
  input.setAttribute('aria-describedby','error-input_rpm');
  renderFieldFeedback('input_rpm',{spec,input,feedback:$('error-input_rpm'),correction:$('rpm-correction')});
  const value = parsed.value ?? design?.values.input_rpm ?? spec.default;
  const slider = $('rpm-slider');
  slider.min = 0; slider.max = 1000;
  if (value) reverseAtZero = value < 0 ? doc.identity : null;
  $('rpm-direction').setAttribute('aria-pressed',String(reversedRPM(value)));
  // Several positions on the continuous track can round to the same RPM.
  // Keep the released position through worker replies, but not a new edit.
  if (!speedSliderActive) {
    const keepPosition = releasedSpeed && isCurrent(releasedSpeed.token) && releasedSpeed.rpm === value;
    slider.value = keepPosition ? releasedSpeed.position : Math.min(Math.abs(value),1000);
  }
  paintTrack(slider);
  slider.setAttribute('aria-valuetext',`${speedSliderPreview?.value ?? value} rpm`);
  $('motion-rpm').title = doc.stages ? 'Signed input RPM at the first stage, about its local input axis.' : doc.family === 'wolfrom' ? 'Signed sun input speed. Positive rotation is counterclockwise viewed from +Z toward the XY plane.' : spec.label;
  $('motion-caption').textContent = doc.stages ? 'Global input speed' : doc.family === 'wolfrom' ? 'Sun input speed' : doc.family === 'differential' ? doc.draft.options.configuration === 'classic' ? 'Carrier input speed' : 'Input A speed' : doc.family === 'planetary' && ['two_stage','two_stage_double'].includes(doc.draft.options.variant) ? 'Input speed · stage 1' : 'Input speed';
}
function previewSpeed(value) {
  const spec = schema?.fields.find(f => f.key === 'input_rpm');
  if (!spec || busy || schemaPending) return;
  if (!speedSliderActive) closeParameterHelp({dismiss:true});
  speedSliderActive = true;
  speedSliderPreview = {value:Math.max(spec.minimum ?? 0,Math.min(spec.maximum ?? 100000,value)),token:currentToken(),source:design};
  // This is presentation only: document/history/worker keep the applied RPM.
  $('motion-rpm').dataset.preview = 'true';
  $('motion-rpm').value = String(speedSliderPreview.value);
  paintTrack($('rpm-slider'));
  $('rpm-slider').setAttribute('aria-valuetext',`${speedSliderPreview.value} rpm`);
}
function cancelSpeedPreview() {
  speedSliderPreview = null; speedSliderActive = false; speedSliderKeyActive = false;
  syncMotionControl();
}
function commitSpeedPreview() {
  const pending = speedSliderPreview;
  speedSliderPreview = null; speedSliderKeyActive = false;
  if (pending && isCurrent(pending.token) && design === pending.source && !busy && !schemaPending) {
    const position = $('rpm-slider').value;
    doc.barrier(); editSpeed(pending.value); doc.barrier();
    releasedSpeed = {position,rpm:pending.value,token:currentToken()};
  }
  speedSliderActive = false;
  syncMotionControl();
}
function editSpeed(value, exactText) {
  const spec = schema?.fields.find(f => f.key === 'input_rpm'); if (!spec || busy) return;
  const text = exactText ?? String(Math.max(spec.minimum ?? 0,Math.min(spec.maximum ?? 100000,value)));
  if (doc.rpmEntry?.text !== text) doc.editNumber('input_rpm',text);
  if (!rateEditing) return;
  sliderRateQueued = true;
  clearTimeout(generationTimer); commitRates();
}
function commitRates() {
  // Blur and a document command can confirm the same edit in one event turn.
  if (rateCompletion) return rateCompletion;
  sliderRateQueued = false;
  const completion = performRateCommit();
  rateCompletion = completion.finally(() => {
    rateCompletion = null;
    // Keep only the most recent slider edit while the worker is busy. The
    // returned promise also drains it before Save/Export can confirm a source.
    if (sliderRateQueued && rateEditing && rateSource === design && !busy && !fatal) return commitRates();
  });
  return rateCompletion;
}
async function performRateCommit() {
  clearTimeout(generationTimer);
  if (!rateEditing || ratePending || rateSource !== design || busy) return false;
  const parsed = modelValues(); errors = parsed.errors; applyFieldErrors(); syncMotionControl();
  if (Object.keys(errors).length) {
    const message = 'Complete the input speed. Export is blocked.';
    setPreviewError(message); updateActions(); return false;
  }
  const source = design, token = currentToken();
  // Drain the single outstanding pose before choosing the exact displayed
  // phase. No frame is advanced while the rates request is in flight.
  ratePending = true; updateActions();
  try {
    await poseCompletion;
    // The parsed values belong to this exact revision, including while a pose
    // drains. A later keystroke must never be normalized from an earlier patch.
    if (!isCurrent(token) || !rateEditing || rateSource !== source || design !== source) return false;
    const patch = {};
    for (const key of speedKeys) if (Object.hasOwn(parsed.values,key)) patch[key] = parsed.values[key];
    const sources = Object.fromEntries(Object.entries(parsed.values._decimal_inputs ?? {}).filter(([key]) => Object.hasOwn(patch,key)));
    const payload = {design_id:source.design_id,rpm_patch:patch,phase};
    if (Object.keys(sources).length) payload.rpm_sources = sources;
    const result = await engine.request('rates',payload);
    if (rateSource !== source || design !== source) return false;
    // Retain packed CPU buffers, GPU resources, selection and the exact current
    // matrix/deformation frame. The canonical plan now continues from that pose.
    const {ports,buffers,...metadata} = result; Object.assign(source,metadata);
    for (const {index,port} of ports) source.parts[index].port = port;
    viewer.design = source;
    $('motion-summary').textContent = source.motion.message;
    // Resume from this commit time: resetting to zero would discard another
    // display frame after every live slider edit.
    ratePending = false; lastTick = playing ? performance.now() : 0;
    if (isCurrent(token)) {
      if(result.stages)doc.syncStages(result);else doc.normalize(result.values,schema);
      rememberSourceParameters(); validToken = token; rateEditing = false; rateSource = null;
      $('stale-banner').hidden = true; setPreviewError(); renderFields(); status('Geometry generated'); saveRecovery();
      events.dispatchEvent(new CustomEvent('design',{detail:{design:source,token:currentToken()}}));
    } else if (!sliderRateQueued && document.activeElement !== $('motion-rpm')) scheduleGeneration(0);
    renderMetrics(); renderInspection(); updateActions(); return true;
  } catch (error) {
    if (design === source && rateSource === source && error.name !== 'AbortError') {
      const message = error.message+' Export is blocked.';
      setPreviewError(message); handleFatal(error);
    }
    return false;
  } finally { ratePending = false; updateActions(); }
}
async function resetMotion() {
  if (!currentValid()) return false;
  const source = design, token = currentToken(); setPlaying(false); busy = true; ++operationSerial;
  events.dispatchEvent(new CustomEvent('invalidate',{detail:{token}})); updateActions();
  try {
    const result = await engine.request('motion_reset',{design_id:source.design_id});
    if (!isCurrent(token) || source !== design) return false;
    const {buffers,...metadata} = result; Object.assign(source,metadata); viewer.design = source; phase = 0;
    const pose = await engine.request('pose',{design_id:source.design_id,phases:[0]});
    if (!isCurrent(token) || source !== design) return false;
    viewer.applyFrame(pose.frames[0]); nominalFrame = clone(pose.frames[0]); syncPhaseControl();
    status('Initial pose'); return true;
  } catch (error) { if (error.name !== 'AbortError') { status(error.message,'error'); handleFatal(error); } return false; }
  finally {
    busy = false; updateActions();
    if (source === design && isCurrent(token)) events.dispatchEvent(new CustomEvent('design',{detail:{design,token:currentToken()}}));
  }
}
function appendMotionDemos(container) {
  const classic = doc.draft.options.configuration === 'classic', row = node('div',null,'motion-demos');
  const choices = classic ? [['Equal',12,0],['A held',12,24],['Counterrotate',0,24]] : [['Tilt',12,12],['Spin',12,-12],['Combined',12,0]];
  for (const [title,a,b] of choices) {
    const button = node('button',title); button.disabled = !currentValid();
    button.addEventListener('click',() => {
      doc.checkpoint();
      for (const [key,value] of [['input_rpm',a],[classic ? 'output_difference_rpm' : 'input_b_rpm',b]]) doc.entries[key] = {text:String(value),exact:value,typed:false};
      doc.changed(); commitRates();
    }); row.append(button);
  }
  container.append(row);
}
function appendMember(body,role,title,member) {
  const row = node('div',null,'io-role io-'+role), value = node('strong',member);
  row.append(node('span',title),value);
  body.append(row);
  return value;
}
function makeDriveConnections(spec) {
  const body = node('div',null,'drive-connections');
  const active = doc.draft.options[spec.key] ?? spec.default;
  const stage = doc.stages && currentValid() && design.analysis.kinematics.stage_results[doc.active];
  if (doc.family === 'wolfrom') {
    body.classList.add('fixed-drive');
    appendMember(body,'fixed','Fixed member','First ring');
    appendMember(body,'input','Input','Sun');
    appendMember(body,'output','Output','Second ring · exposed annulus');
    const details = node('details',null,'motion-notes');
    details.append(node('summary','Motion details'),
      node('p','The common carrier is free. Both planet rims are rigidly joined.','subtle'),
      node('p',doc.stages?'Signs about local shaft axes':'Positive rotation is counterclockwise viewed from +Z toward the XY plane. Physical backdrivability is not established.','subtle'));
    const result = !doc.stages && currentValid() && design.analysis.kinematics.stage_results[0];
    if (result) {
      const q = result.rates_rpm;
      details.append(node('p',`Ratio ${signed(result.signed_ratio,4)} : 1 · sun ${automaticText(q.sun)} rpm · carrier ${automaticText(q.carrier)} rpm · compound spin ${automaticText(q.planet)} rpm · output ring ${automaticText(q.output)} rpm · fixed first ring ${automaticText(q.ring)} rpm`,'subtle'));
    }
    body.append(details);
  } else if (doc.family === 'worm') {
    body.classList.add('fixed-drive');
    appendMember(body,'input','Input','Worm');
    appendMember(body,'output','Output','Wheel');
  } else if (spec.choices.some(choice => choice.value === 'forward')) {
    const members = spec.choices.find(choice => choice.value === 'forward').label.split(' → ');
    body.classList.add('direct-drive');
    const group = node('div',null,'io-role');
    group.classList.add('io-input');
    const cards = node('div',null,'drive-member-cards');
    cards.setAttribute('role','radiogroup');
    cards.setAttribute('aria-label','Input');
    for (const [index,member] of members.entries()) {
      const value = index ? 'reverse' : 'forward';
      const card = node('label',null,'drive-member-card'), radio = node('input');
      radio.type = 'radio'; radio.name = spec.key; radio.value = value;
      radio.checked = value === active; radio.disabled = busy || schemaPending;
      radio.addEventListener('change',() => { if (radio.checked) changeOption(spec.key,value); });
      if (member.includes(' · ')) card.title = member;
      card.append(radio,node('span',member.split(' · ')[0]));
      cards.append(card);
    }
    group.append(node('span','Input'),cards);
    body.append(group);
    const output = members[active === 'forward' ? 1 : 0];
    const value = appendMember(body,'output','Output',output.split(' · ')[0]);
    if (output.includes(' · ')) value.title = output;
    if (doc.stages && ['bevel','face','hypoid'].includes(doc.family))
      body.append(node('p','Positive rotation: pinion about local +X, wheel about local +Z.','subtle'));
    if (doc.family === 'parallel' && isParallelMultistage(doc.draft.options.variant) && currentValid()) {
      const rates = design.analysis.kinematics.shaft_rates_rpm;
      body.append(node('p',rates.map((r,i) => `Shaft ${i+1}: ${automaticText(r)} rpm`).join(' · '),'subtle'));
    }
  } else {
    body.classList.add('multi-member-drive');
    const names = new Map();
    for (const choice of spec.choices) {
      const members = choice.value.split('_'), captions = choice.label.split(/ → | · /);
      if (captions.length === 3) members.forEach((member,i) => names.set(member,i === 2 ? captions[i].replace(/ fixed$/,'') : captions[i]));
    }
    const [source,target,fixed] = active.split('_');
    const printed = doc.family === 'cycloidal' && doc.draft.options.eccentric_design === 'fdm_bolted';
    const routes = spec.choices.map(c => c.value.split('_')).filter(([driver]) => !printed || driver === 'eccentric');
    const two = doc.family === 'planetary' && ['two_stage','two_stage_double'].includes(doc.draft.options.variant);
    if (two) body.append(node('h3',spec.key === 'io_scheme2' ? 'Stage 2' : 'Stage 1'));
    for (const [role,title,current] of [['fixed','Fixed member',fixed],['input','Input',source]]) {
      const values = new Set(role === 'fixed' ? routes.map(r => r[2]) : routes.filter(r => r[2] === fixed).map(r => r[0]));
      if (values.size === 1) {
        appendMember(body,role,title,names.get(current) ?? displayKey(current));
        continue;
      }
      const row = node('label',null,'io-role io-'+role), select = node('select');
      row.append(node('span',title),select);
      select.id = `motion-${spec.key}-${role}`;
      select.setAttribute('aria-label',two ? (spec.key === 'io_scheme2' ? 'Stage 2' : 'Stage 1')+' '+title : title);
      for (const value of values) {
        const option = node('option',names.get(value) ?? displayKey(value));
        option.value = value; select.append(option);
      }
      select.value = current; select.disabled = busy || schemaPending;
      select.addEventListener('change',() => {
        const held = role === 'fixed' ? select.value : fixed;
        const driver = role === 'input' ? select.value : held === source ? fixed : source;
        const next = routes.find(([input,,locked]) => locked === held && input === driver);
        if (next) changeOption(spec.key,next.join('_'));
      });
      body.append(row);
    }
    appendMember(body,'output','Output',names.get(target) ?? displayKey(target));
    if (two && currentValid()) {
      const result = design.analysis.kinematics.stage_results[spec.key === 'io_scheme2' ? 1 : 0];
      body.append(node('p',`Ratio ${signed(result.signed_ratio,4)} : 1 · output ${automaticText(result.rates_rpm[result.output])} rpm`,'drive-stage-result'));
    }
  }
  if (stage) {
    body.append(node('p',`Input: ${signed(stage.input_rpm,6)} rpm\nOutput: ${signed(stage.output_rpm,6)} rpm`,'drive-stage-result'));
  }
  if (spec.choices.length > 1 && active !== spec.default) {
    const reset = node('button','Reset arrangement','flat drive-reset');
    reset.disabled = busy || schemaPending;
    reset.addEventListener('click',() => changeOption(spec.key,spec.default));
    body.append(reset);
  }
  if (spec.help) bindParameterHelp(body,spec,body.querySelector('input,select,button') ?? body);
  return body;
}
function selectView(name) {
  closeToothDetail(false);
  viewer.setView(name);
}
function fitModel() { closeToothDetail(false); viewer.fitCurrent(); }
let dockMode = null, dockOrigin = 'open-tools-panel', workspaceScroll = null;
function setToolExpanded(expanded) {
  if (expanded && dockMode !== 'inspection') return;
  const dock = $('tool-dock');
  if (expanded === dock.classList.contains('expanded')) return;
  const workspace = dock.closest('.workspace');
  const scrollers = [$('parameters'),dock.closest('.model-workspace')];
  if (expanded) workspaceScroll = scrollers.map(element => element.scrollTop);
  dock.classList.toggle('expanded',expanded);
  workspace.classList.toggle('tool-expanded',expanded);
  const button = $('expand-tool-dock');
  const label = expanded ? 'Restore workspace' : 'Expand tool';
  button.setAttribute('aria-pressed',String(expanded));
  button.setAttribute('aria-label',label);
  button.textContent = label;
  if (!expanded && workspaceScroll) {
    scrollers.forEach((element,index) => { element.scrollTop = workspaceScroll[index]; });
    workspaceScroll = null;
  }
}
function revealDock(mode,title) {
  if (mode !== 'inspection') setToolExpanded(false);
  dockMode = mode; $('tool-dock').hidden = false; $('tool-panel-title').textContent = title; $('tool-panel-category').textContent = mode === 'view' ? 'Display' : 'Tools';
  $('tools-menu-extension').hidden = mode !== 'tools'; $('view-panel').hidden = mode !== 'view'; $('inspection-panel').hidden = mode !== 'inspection';
  $('tools-back').hidden = mode !== 'inspection';
  $('expand-tool-dock').hidden = mode !== 'inspection';
  $('open-view-panel').setAttribute('aria-expanded',String(mode === 'view'));
  $('open-tools-panel').setAttribute('aria-expanded',String(mode !== 'view'));
  $('find-combinations').setAttribute('aria-expanded',String(mode === 'inspection' && activeTool === 'search'));
}
function closeDisplayMenu() {
  const restoreFocus=$('view-panel').contains(document.activeElement);
  $('view-panel').hidden=true;$('open-view-panel').setAttribute('aria-expanded','false');
  if(restoreFocus)$('open-view-panel').focus({preventScroll:true});
}
function syncDisplayControls() {
  for (const [id,key] of [['show-supports','supports'],['show-housing','housing'],['section-view','section']]) {
    $(id).checked = viewer[key];
  }
  const value = viewer.explosion.toFixed(2);
  $('explosion').value = value;
  $('explosion').setAttribute('aria-valuetext',value);
  $('explosion-value').value = value;
}
function openPreviewPanel(mode) {
  if (mode==='view') {
    const show=$('view-panel').hidden;
    closeToolDock();$('view-panel').hidden=!show;$('open-view-panel').setAttribute('aria-expanded',String(show));
    return;
  }
  closeDisplayMenu();
  if (!$('tool-dock').hidden && dockMode === mode) { closeToolDock(); return; }
  if (!$('tool-dock').hidden && dockMode === 'inspection') events.dispatchEvent(new Event('toolclose'));
  dockOrigin='open-tools-panel';revealDock(mode,'Tools');
}
function closeToolDock() {
  closeDisplayMenu();
  if ($('tool-dock').hidden) return;
  setToolExpanded(false);
  $('tool-dock').hidden = true; dockMode = null;
  $('open-view-panel').setAttribute('aria-expanded','false'); $('open-tools-panel').setAttribute('aria-expanded','false');
  $('find-combinations').setAttribute('aria-expanded','false');
  $(dockOrigin).focus({preventScroll:true}); events.dispatchEvent(new Event('toolclose'));
}
function setDockPanel(key,body,{title = key, origin = 'open-tools-panel'} = {}) {
  closeToothDetail(false);
  if (activeTool !== key) events.dispatchEvent(new CustomEvent('toolswitch',{detail:{key}}));
  activeTool = key; inspection = key; dockOrigin = origin; revealDock('inspection',title);
  $('inspection-panel').replaceChildren(body); $('inspection-panel').setAttribute('aria-label',title);
  return $('inspection-panel');
}
function openTool(key) {
  if (key === 'search' && $('find-combinations').disabled) return;
  dockOrigin = 'open-tools-panel';
  closeParameterHelp();
  if (key === 'components') return chooseInspection('components');
  toolControllers.get(key)?.open({quick:key==='search'});
}
function registerTool(key,{label = key,open,inMenu = true}) {
  if (typeof open !== 'function') throw Error('A tool requires an open callback.');
  toolControllers.set(key,{open});
  if (!inMenu) return;
  let button = $('tools-menu-extension').querySelector(`[data-tool="${key}"]`);
  if (!button) { button = node('button',label); button.dataset.tool = key; button.addEventListener('click',() => openTool(key)); $('tools-menu-extension').append(button); }
  const caption = button.querySelector('.tool-label'); if (caption) caption.textContent = label; else button.textContent = label; button.disabled = false;
  for (const tab of $('tool-dock-tabs').querySelectorAll('[data-tool]')) if (tab.dataset.tool === key) tab.disabled = false;
}
async function showDocuments(kind) {
  if (!currentValid()) return;
  const token = currentToken(), source = design, id = source.design_id;
  try {
    const method = kind === 'bom' ? 'bom_view' : 'documents';
    if (kind !== 'bom') events.dispatchEvent(new CustomEvent('querybegin',{detail:{method}}));
    const result = await engine.request(method,{design_id:id});
    if (!currentValid() || !isCurrent(token) || design !== source) return;
    let answer;
    if (kind === 'bom') {
      const panel = buildBomPanel(result,source,preferences,viewPalette(preferences.theme,preferences.theme_customizations));
      try {
        answer = await dialog('Bill of materials',panel.body,[
          {label:'Full report',value:'report'}, {label:'Close',value:null},
          {label:'Download…',value:'download',primary:true},
        ],{className:'bom-dialog',onOpen:panel.start});
      } finally {
        panel.dispose();
      }
      if (answer === 'report' && currentValid() && isCurrent(token) && design === source) {
        events.dispatchEvent(new CustomEvent('querybegin',{detail:{method:'documents'}}));
        const report = await engine.request('documents',{design_id:id});
        if (!currentValid() || !isCurrent(token) || design !== source) return;
        answer = await dialog('Bill of materials',node('pre',report.data.bom_text,'document-text'),
          [{label:'Close',value:null},{label:'Download…',value:'download',primary:true}]);
      }
    } else {
      answer = await dialog('Calculation report',node('pre',result.data.report_text,'document-text'),
        [{label:'Close',value:null},{label:'Download…',value:'download',primary:true}]);
    }
    if (answer && currentValid() && isCurrent(token) && design.design_id === id) runExport(kind);
  } catch (error) { if (isCurrent(token) && error.name !== 'AbortError') { status(error.message,'error'); handleFatal(error); } }
}
function showNotes() {
  if (!design) return;
  const body = node('div');
  if (!currentValid()) body.append(node('p','These notes describe the last valid preview.','note-warning'));
  appendMessages(body,'Construction warnings',design.warnings,true); appendMessages(body,'Requirements',design.requirements,true);
  appendMessages(body,'Model notes',design.notes); appendMessages(body,'Accuracy & limits',design.limitations);
  return dialog('Model notes',body);
}
async function cancelOperations() {
  if (cancellation) return cancellation;
  analysisActive = false;
  minimumJob = null; committedEmptyFields.clear();
  clearTimeout(generationTimer); ++schemaSerial; ++operationSerial; setPlaying(false);
  generationRunning = false; rateEditing = false; rateSource = null; ratePending = false; schemaPending = false; busy = false;
  validToken = null; fatal = false; posePending = false;
  sourceParameters = null; engine.cancel('The active operation was cancelled.');
  $('stale-banner').hidden = !design; status('Operation cancelled · restoring the current source…','warning'); updateActions();
  events.dispatchEvent(new CustomEvent('invalidate',{detail:{token:currentToken()}}));
  // Regenerate the existing drafts with no document edit/history transaction.
  // Invalid drafts remain invalid; cancellation cannot silently accept them.
  const token = currentToken(), serial = operationSerial;
  cancellation = (async () => {
    try {
      await engine.ready;
      if (!isCurrent(token) || serial !== operationSerial) return;
      // Cancellation during a family/schema edit must rebuild that schema first.
      if (await refreshSchema()) await generateCurrent();
    } catch (error) { if (isCurrent(token) && serial === operationSerial) handleFatal(error); }
    finally { cancellation = null; }
  })();
  return cancellation;
}

function renderMetrics() {
  const cards = $('metric-cards'); cards.replaceChildren();
  const warnings = design?.warnings ?? [];
  $('warning-bar').hidden = !warnings.length;
  const warning = warnings.length ? 'Geometry warning: '+warnings[0]+' See the calculation report.' : '';
  if ($('warning-text').textContent !== warning) $('warning-text').textContent = warning;
  if (!design) return;
  const child=design.stages && !assembly && design.analysis.stage_parameters[doc.active];
  const row=child && design.analysis.kinematics.stage_results[doc.active];
  const {family,values:v}=child || design;
  const a=child ? {...child.summary,signed_ratio:row.signed_ratio,input:{rpm:row.input_rpm},output:{rpm:row.output_rpm}} : design.analysis;
  let items;
  // Presentation mirrors result_controls.items; all values come from the engine.
  if (family === 'differential') {
    const q = a.kinematics.rates_rpm;
    items = v.configuration === 'classic' ? [
      ['Carrier input',signed(q.carrier,3),'rpm',`Prescribed B−A: ${signed(v.output_difference_rpm)} rpm`],
      ['Side output A',signed(q.side_a,3),'rpm','About world +X'],['Side output B',signed(q.side_b,3),'rpm','About world +X']
    ] : [['Carrier tilt',signed(q.carrier,3),'rpm','About the common input axis'],['Output spin',signed(q.output_spin,3),'rpm','Relative to the moving carrier'],['Input speeds A / B',`${signed(q.input_a)} / ${signed(q.input_b)}`,'rpm','Both signs measured about world +X']];
  } else if (family === 'rack') {
    items = [['Travel per revolution',automaticText(a.rack.travel_per_revolution_mm),'mm/rev','Pinion rotation → rack translation'],['Linear speed',signed(a.linear_output.velocity_mm_s,6),'mm/s','Along world +X'],['Working stroke',`±${automaticText(a.rack.travel_limits_mm[1])}`,'mm','Preview stops at the travel limit']];
  } else if (a.signed_ratio == null) {
    items = [['Pitch diameter',(2*a.gear.pitch_radius).toFixed(3),'mm','Reference pitch circle'],['Tooth count',String(v.teeth),'',`Normal module ${automaticText(v.module)} mm`],['Face width',automaticText(v.width),'mm','Axial gear width']];
  } else {
    const [ratioValue, ratioUnit] = ratioParts(a.signed_ratio);
    items = [['Effective ratio',ratioValue,ratioUnit,a.signed_ratio > 0 ? 'Same rotation direction' : 'Opposite rotation direction'],['Output speed',a.output.rpm.toFixed(2),'rpm',`At ${automaticText(a.input.rpm)} rpm input`]];
    const housing = (child ? child.summary.metrics : design.metrics).join(' · ').match(/housing (?:diameter |Ø )([0-9.]+) mm/i);
    if(design.stages){
      const rpm=a.output.rpm;
      items[0]=[child?'Local ratio':'Total ratio',ratioValue,ratioUnit,'Signs about local shaft axes'];
      const speed=!rpm||Math.abs(rpm)>=.005&&Math.abs(rpm)<1e7 ? rpm.toFixed(2) : rpm.toExponential(2);
      items[1]=[child?'Local output speed':'Total output speed',(rpm>=0?'+':'')+speed,'rpm',`At ${signed(a.input.rpm,6)} rpm input`];
    }
    if(family==='stage_chain'){
      items.push(['Stages',String(design.stages.length),'','From input to output']);
    } else if (family === 'bevel') {
      if(!child)items[0][3] = 'Signs about pinion +X and wheel +Z';
      items.push(['Pitch cone angles',`${a.bevel_pair.pinion_pitch_angle_deg.toFixed(3)} / ${a.bevel_pair.wheel_pitch_angle_deg.toFixed(3)}`,'°','Shaft angle 90°']);
    }
    else if (family === 'face') {
      if(!child)items[0][3] = 'Signs about pinion +X and face wheel +Z';
      items.push(v.offset ? ['Shaft offset',`${v.offset > 0 ? '+' : ''}${automaticText(v.offset)}`,'mm',child?'90° shaft directions · offset along local Y':'Skew axes · directions 90°'] : ['Tooth-band width',automaticText(v.width),'mm','Along pinion shaft · shaft angle 90°']);
    }
    else if (family === 'hypoid') {
      if(!child)items[0][3] = 'Signs about offset pinion +X and wheel +Z';
      items.push(['Shaft offset',signed(v.offset),'mm',child?'90° shaft directions · offset along local Y':'90° shaft directions · offset along world Y']);
    }
    else if (family === 'planetary' && v.variant === 'mixed') items.push(['Stages',String(v.stage_count),'','From input to output']);
    else if (family === 'cycloidal') items.push(['Ring carrier diameter',a.ring_rollers.carrier_diameter_mm.toFixed(3),'mm','']);
    else if (housing) items.push(['Housing diameter',housing[1],'mm','Nominal housing envelope']);
    else if (a.parallel_train) items.push(['Stage distances',a.meshes.map(q => automaticText(q.center_distance_mm)).join(' / '),'mm',a.meshes.map((q,i) => `Stage ${i+1}`).join(' / ')]);
    else if (a.center_distance_mm != null || a.meshes?.[0]?.center_distance_mm != null) items.push(['Centre distance',(a.center_distance_mm ?? a.meshes[0].center_distance_mm).toFixed(3),'mm','Axis spacing']);
    else if(child && v.cup_length==null)items.push(v.module!=null ? ['Module',automaticText(v.module),'mm',''] : ['Components',String(design.analysis.stage_chain.stages[doc.active].part_indices.length),'','']);
    else items.push(['Flexible body length',automaticText(v.cup_length),'mm','Prescribed flexible-body geometry']);
  }
  for (const [title,value,unit,detail] of items) {
    const card = node('div'), line = node('div',null,'result-value'); line.append(node('strong',value));
    if (unit) line.append(node('span',unit,'result-unit'));
    card.append(node('span',title,'result-title'),line,node('span',detail,'result-detail')); cards.append(card);
  }
}
function signed(value, precision = null) {
  return (value >= 0 ? '+' : '')+(precision ? Number(value.toPrecision(precision)).toString() : String(value));
}
function analysisTree(value, depth = 0) {
  const root = node('div',null,'analysis-tree');
  if (value == null || typeof value !== 'object') { root.textContent = typeof value === 'number' ? automaticText(value) : String(value ?? '—'); return root; }
  for (const [key,item] of Object.entries(value)) {
    if (item != null && typeof item === 'object') {
      const details = node('details'); details.append(node('summary',displayKey(key)));
      let expanded = false;
      details.addEventListener('toggle',() => { if (details.open && !expanded) { expanded = true; details.append(analysisTree(item,depth+1)); } });
      root.append(details);
    }
    else {
      const row = node('div',null,'analysis-row');
      const text = typeof item === 'number' ? automaticText(item) : String(item ?? '—');
      if (key === 'signed_ratio' && typeof item === 'number') {
        row.append(node('span','Ratio (input/output):'),node('span',`${ratioParts(item, 10).join('')} (i = ${item})`));
      } else {
        row.append(node('span',displayKey(key)),node('span',text));
      }
      root.append(row);
    }
  }
  return root;
}
function appendMessages(target, title, values, warning = false) {
  if (!values?.length) return;
  const section = node('div',null,'notes-group'); section.append(node('h3',title));
  for (const value of values) {
    if (typeof value === 'string') section.append(node('p',value,warning ? 'note-warning' : ''));
    else section.append(analysisTree(value));
  }
  target.append(section);
}
function componentInspector(panel) {
  const existing = panel.querySelector('.component-inspector');
  if (existing) return existing;
  const root = node('div',null,'component-inspector'), tabs = node('div',null,'component-tabs'), body = node('div');
  tabs.setAttribute('role','tablist'); tabs.setAttribute('aria-label','Components & measurements');
  body.id = 'component-inspector-body'; body.setAttribute('role','tabpanel');
  for (const [mode,title] of [['select','Parts'],['measure','Measure']]) {
    const button = node('button',title);
    button.type = 'button'; button.id = 'component-tab-'+mode;
    button.setAttribute('role','tab'); button.setAttribute('aria-controls',body.id);
    button.addEventListener('click',() => {
      if (mode === 'measure' || $('pick-mode').value === 'measure') setPickMode(mode);
    });
    tabs.append(button);
  }
  tabs.addEventListener('keydown',event => {
    if (!['ArrowLeft','ArrowRight','Home','End'].includes(event.key)) return;
    event.preventDefault();
    const target = event.key === 'Home' ? tabs.firstChild : event.key === 'End' ? tabs.lastChild :
      (document.activeElement === tabs.firstChild ? tabs.lastChild : tabs.firstChild);
    target.click();
    target.focus({preventScroll:true});
  });
  root.append(tabs,body); panel.replaceChildren(root);
  return root;
}
function renderComponentParts(body,detailsOpen) {
  const actions = node('div',null,'component-actions'), all = node('button','Select all','text-button'), clear = node('button','Clear selection','text-button');
  all.id = 'select-all-components'; clear.id = 'clear-component-selection';
  all.addEventListener('click',() => { viewer.setSelection(design.parts.map(p => p.index)); renderInspection(); });
  clear.addEventListener('click',() => { viewer.setSelection([]); renderInspection(); });
  actions.append(all,clear,node('span',`${viewer.selected.size} selected`)); body.append(actions);
  const list = node('div',null,'component-list');
  const head = node('div',null,'component-row header');
  head.append(node('span','SEL'),node('span','VIEW'),node('span','COMPONENT'),node('span','ROLE')); list.append(head);
  for (const part of design.parts) {
    const row = node('div',null,'component-row'+(viewer.selected.has(part.index) ? ' selected' : ''));
    const checkbox = node('input'); checkbox.type = 'checkbox'; checkbox.id = 'select-component-'+part.index;
    checkbox.checked = viewer.selected.has(part.index); checkbox.setAttribute('aria-label',`Select component ${part.name}`);
    checkbox.addEventListener('change',() => {
      const selection = new Set(viewer.selected);
      if (checkbox.checked) selection.add(part.index); else selection.delete(part.index);
      viewer.setSelection(selection); renderInspection();
    });
    const visible = !viewer.hidden.has(part.index), eye = node('button',visible ? '◉' : '○','visibility');
    eye.id = 'show-component-'+part.index;
    eye.setAttribute('aria-pressed',String(visible));
    eye.setAttribute('aria-label',visible ? `Hide component ${part.name}` : `Show component ${part.name}`);
    eye.title = viewer.isVisible(part) ? 'Visible' : 'Hidden by component or support/housing filter';
    eye.addEventListener('click',() => { viewer.setVisibility(part.index,!visible); renderInspection(); refreshToothDetail(); });
    const name = node('span',String(part.index+1).padStart(3,'0')+' · '+(part.title ?? part.name.replaceAll('_',' ')),'component-name');
    name.title = part.name; name.dataset.noI18nTitle = '';
    row.append(checkbox,eye,name,node('span',displayKey(part.role),'component-role')); list.append(row);
  }
  body.append(list);
  const indices = selectedIndices();
  const details = node('details',null,'component-details'); details.open = detailsOpen;
  details.append(node('summary','Component details · nominal bounds in mm'));
  const descriptions = node('ul');
  const xyz = values => values.map(value => Number(value.toFixed(6))).join(', ');
  for (const index of indices) {
    const part = design.parts[index], {minimum,maximum} = part.bounds_mm;
    const description = node('li');
    const limits = node('dl');
    for (const [label,point] of [['Minimum',minimum],['Maximum',maximum]]) {
      limits.append(node('dt',label),node('dd',xyz(point)+' mm'));
    }
    const identifier = node('div',part.name); identifier.dataset.noI18n = '';
    description.append(node('strong',part.title ?? part.name),identifier,node('div',displayKey(part.role)),
      limits,node('div',xyz(maximum.map((value,i) => value-minimum[i]))+' mm'));
    if (part.bom_code) description.append(node('div','BOM · '+part.bom_code));
    descriptions.append(description);
  }
  details.append(indices.length ? descriptions : node('p','No current selection')); body.append(details);
  const exports = node('div',null,'component-exports');
  exports.id = 'component-exports';
  exports.append(node('p',indices.length === 1
    ? 'Export 1 selected component · nominal pose · includes hidden selections'
    : `Export ${indices.length} selected components · nominal pose · includes hidden selections`));
  const formats = node('div',null,'tool-actions');
  for (const [format,title] of [['step','STEP'],['stl','STL'],['profiles','DXF / SVG'],['package','Package']]) {
    const button = node('button',title);
    button.type = 'button'; button.id = 'export-selected-'+format;
    button.disabled = !indices.length || !currentValid();
    button.addEventListener('click',() => exportDialog({initialFormat:format,initialScope:'selected'}));
    formats.append(button);
  }
  const sheet = node('button','PDF sheets…');
  sheet.type = 'button'; sheet.id = 'export-component-sheets';
  sheet.disabled = indices.length !== 1 || !currentValid();
  sheet.addEventListener('click',async()=>{
    try {
      const {openComponentSheet}=await import('./component-sheets.js');
      await openComponentSheet(globalThis.ratiolab,indices[0]);
    } catch (error) { status(error.message,'error'); }
  });
  formats.append(sheet);
  exports.append(formats); body.append(exports);
}
function renderInspection() {
  const panel = $('inspection-panel');
  const total = design?.parts.length ?? 0, purchases = design?.purchase_count ?? 0;
  const count = $('component-count');
  count.textContent = total === 1 ? '1 component' : `${total} components`;
  if (purchases) count.append(document.createTextNode(` · ${purchases} to purchase`));
  if (activeTool !== 'components' && activeTool !== 'tools') return;
  if (inspection === 'components' && design) {
    const root = componentInspector(panel), body = root.lastChild;
    const measuring = $('pick-mode').value === 'measure', tabId = 'component-tab-'+(measuring ? 'measure' : 'select');
    for (const button of root.firstChild.children) {
      const selected = button.id === tabId;
      button.setAttribute('aria-selected',String(selected)); button.tabIndex = selected ? 0 : -1;
    }
    const panelScroll = body.getAttribute('aria-labelledby') === tabId ? panel.scrollTop : 0;
    body.setAttribute('aria-labelledby',tabId);
    const focused = body.contains(document.activeElement) ? document.activeElement.id : '';
    const detailsOpen = body.querySelector('.component-details')?.open ?? false;
    const listScroll = body.querySelector('.component-list')?.scrollTop ?? 0;
    body.replaceChildren();
    if (!measuring) {
      renderComponentParts(body,detailsOpen);
      body.querySelector('.component-list').scrollTop = listScroll;
    }
    events.dispatchEvent(new CustomEvent('components',{detail:{panel:body,measuring}}));
    panel.scrollTop = panelScroll;
    if (focused) $(focused)?.focus({preventScroll:true});
    return;
  }
  panel.replaceChildren();
  if (inspection === 'tools') {
    const content = node('div',null,'results-list');
    const extension = node('div'); extension.id = 'analysis-tools-extension'; content.append(extension); panel.append(content); events.dispatchEvent(new Event('tools')); return;
  }
  if (!design) { panel.append(node('p','Generate a design to inspect its components and calculations.','empty-state')); return; }
  if (inspection === 'results') {
    const content = node('div',null,'results-list');
    if (!currentValid()) content.append(node('p','These calculations describe the last valid preview.','note-warning'));
    content.append(node('h3','Canonical calculation results'));
    const list = node('ul');
    for (const metric of design.metrics) {
      const ratio = design.analysis.signed_ratio;
      const text = ratio != null && metric.startsWith('Input/output ratio ')
        ? `Ratio (input/output): ${ratioParts(ratio, 10).join('')}` : metric;
      list.append(node('li',text));
    }
    content.append(list);
    const details = node('details'); details.append(node('summary','Detailed calculation data'),analysisTree(design.analysis)); content.append(details);
    const button = node('button','Download calculation report'); button.dataset.exportKind = 'report'; button.disabled = !currentValid(); button.addEventListener('click',() => runExport('report')); content.append(button); panel.append(content);
  } else {
    const content = node('div',null,'results-list');
    appendMessages(content,'Construction warnings',design.warnings,true); appendMessages(content,'Requirements',design.requirements,true); appendMessages(content,'Model notes',design.notes); appendMessages(content,'Accuracy & limits',design.limitations);
    panel.append(content);
  }
}

// One application dialog owns focus and the modal action lifecycle. No native
// confirm() boxes, implicit document replacement or automatic recovery import.
function dialog(title, body, actions = [{label:'Close',value:null}], {dismiss = true, className = '', onOpen = null} = {}) {
  const modal = $('app-dialog'); if (modal.open) modal.finish?.(null);
  if (className) modal.classList.add(className);
  $('dialog-title').textContent = title; $('dialog-body').replaceChildren(typeof body === 'string' ? node('p',body) : body); $('dialog-actions').replaceChildren();
  return new Promise(resolve => {
    let done = false;
    const finish = value => { if (done) return; done = true; modal.removeEventListener('cancel',cancel); modal.finish = null; if (modal.open) modal.close(); if (className) modal.classList.remove(className); resolve(value); };
    const cancel = event => { event.preventDefault(); if (dismiss) finish(null); };
    for (const action of actions) { const button = node('button',action.label,action.primary ? 'primary' : ''); button.disabled = !!action.disabled; button.addEventListener('click',() => finish(action.value)); $('dialog-actions').append(button); }
    $('dialog-close').onclick = () => { if (dismiss) finish(null); }; $('dialog-close').hidden = !dismiss;
    // Only finish() closes this dialog. Listening to the asynchronous native
    // close event would let a previous dialog's queued event close its successor.
    modal.finish = finish; modal.addEventListener('cancel',cancel); modal.showModal();
    onOpen?.();
  });
}
function applyPreferences() {
  entrance?.finish();
  document.documentElement.style.setProperty('--text-scale',String(preferences.text_scale));
  document.documentElement.classList.toggle('enlarged-text',preferences.text_scale > 1);
  document.documentElement.dataset.theme = preferences.theme;
  document.documentElement.dataset.preset = preferences.theme_customizations.active[preferences.theme];
  applyAnimations();
  viewer.workspacePlane = true;
  paintTrack($('phase-range'));
  paintTrack($('rpm-slider'));
  const colors=themePalette(preferences.theme,preferences.theme_customizations),view=viewPalette(preferences.theme,preferences.theme_customizations);
  viewer.finishMatrix = finishMatrix(colors,view);
  const rows = viewer.finishMatrix.flatMap(row=>[...row,0,0]);
  $('catalog-matrix').setAttribute('values',[...rows,0,0,0,1,0].join(' '));
  document.documentElement.style.setProperty('--selected-ink',accentInk(colors.accent,colors.selected));
  document.documentElement.style.setProperty('--major-grid-ink',lightView(view)?'black':'white');
  for(const [key,value]of Object.entries(colors))document.documentElement.style.setProperty('--rl-'+key.replaceAll('_','-'),value);
  for(const [name,key]of Object.entries({background:'window',entry:'input',text:'text',muted:'muted',line:'line',accent:'accent',error:'error',button:'surface','button-hover':'hover'}))document.documentElement.style.setProperty('--'+name,colors[key]);
  for(const[key,value]of Object.entries(view))document.documentElement.style.setProperty('--view-'+key,`rgb(${value.map(x=>x*255).join(' ')})`);
  document.documentElement.style.setProperty('--preview',`rgb(${view.background.map(x=>x*255).join(' ')})`);
  for (const input of document.querySelectorAll('input[name="language"]')) input.checked = input.value === preferences.language;
  if (languageUI) languageUI.setLanguage(preferences.language);
  viewer.zoomSpeed = preferences.zoom_speed;
  viewer.rotationSpeed = preferences.rotation_speed;
  viewer.invertZoom = preferences.invert_zoom;
  viewer.mouseNavigation=preferences.mouse_navigation;viewer.gridColor=hexColor(view.grid);viewer.selectionColor=view.selection;viewer.managedShortcuts=true;viewer.render();
  const hint=document.querySelector('.preview-hint');if(hint)hint.textContent=MOUSE_SUMMARIES[preferences.mouse_navigation];
  $('model-canvas').setAttribute('aria-label','Model preview');
  $('model-canvas').setAttribute('aria-description',MOUSE_SUMMARIES[preferences.mouse_navigation]+' · '+COMMAND_LABELS['view-fit']+' · '+shortcutLabel(preferences.keyboard_shortcuts.bindings['view-fit']));
  $('pan-view').title='Pan · drag with the left button when enabled';
  for(const element of document.querySelectorAll('[data-keyshortcut]'))element.textContent=shortcutLabel(preferences.keyboard_shortcuts.bindings[element.dataset.keyshortcut]??[]);
  for(const [id,command]of [['new-document','new'],['open-document','open'],['save-document','save'],['save-as-document','save-as'],['undo','undo'],['redo','redo'],['export-document','export'],['open-settings','settings']])$(id).title=(id==='open-settings'?'Settings':COMMAND_LABELS[command])+' · '+shortcutLabel(preferences.keyboard_shortcuts.bindings[command]);
  if (!preferences.hover_help) { clearTimeout(helpOpenTimer); if (helpActivation === 'pointer') closeParameterHelp(); }
  scheduleOverlayPlacement();
}
function initSettings() {
  settingsUI=new SettingsPanel({preferences,languages:LANGUAGES,change:changePreference,
    translate:()=>languageUI?.setLanguage(preferences.language),download:downloadBlob,quality:()=>doc.state.quality||{},
    async bounds(quality){
      if(!currentValid())throw Error('Wait for a valid current model.');
      const source=design,token=currentToken(),result=await engine.request('precision_bounds',{design_id:source.design_id,quality});
      if(design!==source||!isCurrent(token))throw new DOMException('The document changed.','AbortError');return result.rows;
    },
    async applyQuality(value){
      if(!design||busy||generationRunning||schemaPending||fatal||rateEditing)throw Error('Wait for a valid current model.');
      if(JSON.stringify(doc.state.quality||{})===JSON.stringify(value)&&currentValid())return;
      doc.setQuality(value);const token=currentToken();await qualityCompletion;
      if(!isCurrent(token))throw new DOMException('The document changed.','AbortError');
      if(!currentValid())throw Error(previewError || $('status-text').textContent);
    }});
  shortcuts=new ShortcutController({preferences,blocked:()=>$('stage-manager').open||$('model-catalog').open||$('app-dialog').open||settingsUI.modal.open||viewer.captureBusy,
    viewport:target=>target===$('model-canvas'),changed:()=>changePreference('keyboard_shortcuts',preferences.keyboard_shortcuts),
    run:command=>{
      if(command==='view-fit'){fitModel();return;}
      if(command.startsWith('view-')){selectView(command==='view-iso'?'isometric':command.slice(5));return;}
      const id={new:'new-document',open:'open-document',save:'save-document','save-as':'save-as-document',undo:'undo',redo:'redo',export:'export-document',settings:'open-settings'}[command];if(id&&!$(id).disabled)$(id).click();
    }});
  settingsUI.api.shortcuts=shortcuts;
  // A model may finish loading while the modal is already open.
  events.addEventListener('design',()=>{if(settingsUI.modal.open&&settingsUI.page==='precision')settingsUI.scheduleBounds();});
  $('open-settings').addEventListener('click',()=>settingsUI.open());
  const fileMenu=document.querySelector('.project-menu'),summary=fileMenu.querySelector('summary');
  summary.setAttribute('aria-haspopup','menu');
  fileMenu.addEventListener('toggle',()=>summary.setAttribute('aria-expanded',String(fileMenu.open)));
  fileMenu.addEventListener('keydown',event=>{
    const items=[...fileMenu.querySelectorAll('[role=menuitem]')].filter(item=>!item.hidden&&!item.disabled);
    if(event.key==='Escape'){event.preventDefault();event.stopPropagation();fileMenu.open=false;summary.focus();}
    else if(['ArrowDown','ArrowUp','Home','End'].includes(event.key)&&items.length){
      event.preventDefault();fileMenu.open=true;
      const index=items.indexOf(document.activeElement),next=event.key==='Home'?0:event.key==='End'?items.length-1:index<0?(event.key==='ArrowUp'?items.length-1:0):(index+(event.key==='ArrowUp'?-1:1)+items.length)%items.length;
      items[next].focus();
    }
  });
}
function changePreference(key, value) {
  preferences[key] = value;
  applyPreferences();
  $('preference-error').hidden = savePreferences(preferences);
  $('settings-error').hidden=$('preference-error').hidden;
}
function installParameterDivider() {
  const divider = $('parameter-divider'), workspace = divider.parentElement;
  if (!workspace) return;
  let width, drag = null;
  const maximum = () => Math.max(230,Math.min(580,Math.floor(workspace.clientWidth*.48)));
  const show = value => {
    const limit = maximum();
    width = Math.max(230,Math.min(limit,Math.round(value)));
    workspace.style.setProperty('--parameter-width',width+'px');
    divider.setAttribute('aria-valuenow',String(width)); divider.setAttribute('aria-valuemax',String(limit));
  };
  const save = () => {
    preferences.parameter_width=width;
    $('preference-error').hidden=savePreferences(preferences);
  };
  show(preferences.parameter_width);
  new ResizeObserver(()=>show(drag ? width : preferences.parameter_width)).observe(workspace);
  divider.addEventListener('pointerdown',event=>{
    if (event.button!==0) return;
    event.preventDefault(); divider.focus({preventScroll:true});
    drag={id:event.pointerId,x:event.clientX,width}; divider.setPointerCapture(event.pointerId);
  });
  divider.addEventListener('pointermove',event=>{if(drag?.id===event.pointerId)show(drag.width+event.clientX-drag.x);});
  divider.addEventListener('pointerup',event=>{if(drag?.id===event.pointerId){drag=null;save();}});
  divider.addEventListener('lostpointercapture',()=>{if(drag){drag=null;show(preferences.parameter_width);}});
  divider.addEventListener('keydown',event=>{
    const bounds={ArrowLeft:width-12,ArrowRight:width+12,Home:230,End:maximum()};
    if (!Object.hasOwn(bounds,event.key)) return;
    event.preventDefault(); show(bounds[event.key]); save();
  });
}
async function protectChanges() {
  if (!doc.dirty) return true;
  const token = currentToken(), source = design;
  const choice = await dialog('Keep your current design?', 'This design has unsaved changes. Save a project file before replacing it, or discard these changes.',[{label:'Cancel',value:'cancel'},{label:'Discard changes',value:'discard'},{label:'Save project',value:'save',primary:true,disabled:!documentActionReady()}]);
  if (!isCurrent(token) || source !== design || busy || actionConfirmation) return false;
  if (choice === 'save') return await saveProject();
  return choice === 'discard';
}
function recentProject(result) {
  const source=result.stages?{format:CHAIN_FORMAT,stages:clone(result.stages)}:
    {format:catalog.project_format,family:result.family,parameters:clone(result.values)};
  if(doc.state.component_sheets)source.component_sheets=clone(doc.state.component_sheets);
  if(Object.keys(result.quality??{}).length)source.quality=clone(result.quality);
  return source;
}
function projectCheck(project) {
  if(project?.format===CHAIN_FORMAT && Array.isArray(project.stages) && !Object.hasOwn(project,'selected_export'))return;
  if (!project || project.format !== 'solidcraft-riduttori/1' || Object.hasOwn(project,'selected_export') || !catalog.families.some(f => f.key === project.family) || !project.parameters || typeof project.parameters !== 'object' || Array.isArray(project.parameters)) throw Error('Choose a complete RatioLab project JSON file. Selected-export snapshots cannot replace a complete project.');
}
async function openProject(project, name, raw=null) {
  if (!catalog || busy || actionConfirmation) return false;
  try { projectCheck(project); } catch (error) { await dialog('Project could not be opened',error.message); return false; }
  if (!await protectChanges()) return false;
  const retained = {design,validToken,sourceParameters,rateEditing,rateSource,playing};
  const transactional = !!doc.stages || project.format===CHAIN_FORMAT || project.family === 'wolfrom' || design?.family === 'wolfrom';
  const token = currentToken(); clearTimeout(generationTimer); invalidate('Opening project…'); busy = true; renderFields(); updateActions();
  const serial = ++operationSerial;
  try {
    if (!transactional) sourceParameters = null;
    const result = await engine.request('import_project',project.format===CHAIN_FORMAT && raw!==null ? raw : {project});
    if (!isCurrent(token) || serial !== operationSerial) return false;
    const nextSchema = result.stages ? stageSchema(result,0) : await engine.request('schema',{family:result.family,parameters:result.values});
    if (!isCurrent(token) || serial !== operationSerial) return false;
    startup = true; schema = nextSchema;assembly=false;
    if(result.stages){doc.name=name;doc.acceptStages(result,result.stage_schemas,0,[],{opening:true});}
    else doc.replace(result.family,schema,result.values,name,{quality:result.quality,component_sheets:result.component_sheets});
    openedDocumentIdentity = doc.identity;
    previousRevision = doc.revision; initialClean = false; startup = false;
    rateEditing = false; rateSource = null; nominalFrame = null; syncModelVisibility(true);
    viewer.setStageView?.(0,true,false,false);
    viewer.setDesign(result,{fit:true}); design = result;stageControls();if(result.stages)stageView(true); lastFamily = result.family; phase = 0; validToken = currentToken(); rememberSourceParameters();
    busy = false; schemaPending = false; updateFamilyHeader(); renderFields(); renderMetrics(); renderInspection(); updateActions();
    $('stage-message').hidden = true; $('stale-banner').hidden = true; $('motion-summary').textContent = result.motion.message;
    updateNoticeCounter();
    $('model-meta').textContent = `${result.triangle_count.toLocaleString()} triangles · preview mesh · mm`;
    doc.markSaved(); storage.remember(name,recentProject(result));
    // A filename can itself contain the exact text of an import notice.
    const filename = node('span',name), line = $('status-text');
    filename.dataset.noI18n = '';
    status('Opened');
    line.append(' ',filename);
    if (result.migrated_worm_drive) line.append(' · Worm input restored');
    if (result.ignored_parameters?.length) line.append(` · ignored ${result.ignored_parameters.length} obsolete or unknown settings`);
    events.dispatchEvent(new CustomEvent('design',{detail:{design,token:currentToken()}}));
    if (await requestPose(0)) nominalFrame = clone(viewer.frame);
    return true;
  } catch (error) {
    if (serial !== operationSerial || !isCurrent(token)) return false;
    busy = false; schemaPending = false; handleFatal(error);
    let keptSource = false;
    if (transactional && retained.design && retained.sourceParameters?.epoch===engine.epoch && !fatal && error.name !== 'AbortError') {
      // Verify that the worker retained this exact source lease. A successful
      // import followed by a schema/transport failure must use the rebuild path.
      try {
        await engine.request('project',{design_id:retained.design.design_id});
        keptSource = isCurrent(token) && design === retained.design;
      } catch {}
      if (keptSource) {
        validToken = retained.validToken; sourceParameters = retained.sourceParameters;
        rateEditing = retained.rateEditing; rateSource = retained.rateSource;
        $('stale-banner').hidden = currentValid(); setPlaying(retained.playing);
        status('Project could not be opened. Your document has been kept.','error');
      }
    }
    renderFields(); updateActions();
    if (error.name !== 'AbortError') await dialog('Project could not be opened',`${error.message} Your document has been kept.`);
    // Other families invalidate the old worker source before import validation.
    if (!keptSource && isCurrent(token) && !fatal) scheduleGeneration(0); return false;
  }
}
async function newDocument() {
  if (!catalog || busy || actionConfirmation || !await protectChanges()) return;
  clearTimeout(generationTimer); invalidate('Starting a new design…');
  startup = true; schema = catalog.families.find(f => f.key === 'parallel'); doc.replace(schema.key,schema); previousRevision = doc.revision; initialClean = true; startup = false;
  viewer.clear(); design = null; phase = 0; schemaPending = false; stageControls();updateFamilyHeader(); renderFields(); renderInspection(); renderMetrics(); if (!recovery) storage.clearRecovery();
  if (await refreshSchema()) scheduleGeneration(0);
}
function documentActionReady() {
  if (analysisActive || actionConfirmation || busy || fatal || generationRunning || schemaPending) return false;
  if (currentValid()) return true;
  return !!design && rateEditing && rateSource === design && !!schema && !Object.keys(modelValues().errors).length;
}
function documentSnapshotMatches({token,current,operation}) {
  return isCurrent(token) && design === current && operationSerial === operation && !!validToken && isCurrent(validToken) &&
    !rateEditing && !ratePending && !generationRunning && !schemaPending && !fatal && !analysisActive;
}
async function confirmDocumentAction() {
  if (analysisActive || actionConfirmation || busy || fatal || generationRunning || schemaPending || !design) return null;
  if (speedSliderPreview) commitSpeedPreview();
  const snapshot = {token:currentToken(),current:design,operation:operationSerial};
  actionConfirmation = true; updateActions();
  try {
    if (rateEditing || ratePending) await commitRates();
    return documentSnapshotMatches(snapshot) ? snapshot : null;
  } finally { actionConfirmation = false; updateActions(); }
}
async function saveProject({saveAs = false} = {}) {
  const snapshot = await confirmDocumentAction(); if (!snapshot || busy || !documentSnapshotMatches(snapshot)) return false;
  const {token,current} = snapshot;
  busy = true; renderFields(); updateActions();
  try {
    const result = await engine.request('export',{design_id:current.design_id,kind:'project',component_sheets:doc.state.component_sheets || {}});
    if (!documentSnapshotMatches(snapshot)) return false;
    let name = hasDefaultDocumentName() ? `${doc.family}.config.json` : doc.name.endsWith('.json') ? doc.name : doc.name+'.config.json';
    if (saveAs) {
      const body = node('label',null,'dialog-field'), input = node('input'); input.type = 'text'; input.value = name; body.append(node('span','Project filename'),input);
      if (await dialog('Save project as',body,[{label:'Cancel',value:null},{label:'Save',value:'save',primary:true}]) !== 'save' || !documentSnapshotMatches(snapshot)) return false;
      name = input.value.trim(); if (!name) return false; if (!name.endsWith('.json')) name += '.config.json';
    }
    downloadBlob(new Blob([result.buffers[result.buffer]],{type:result.mime}),name);
    const project = recentProject(current);
    doc.markSaved(name); storage.remember(name,project); status('Project download prepared · keep the file to reopen it later.'); return true;
  } catch (error) { if (isCurrent(token) && error.name !== 'AbortError') { status(error.message,'error'); handleFatal(error); } return false; }
  finally { busy = false; renderFields(); updateActions(); }
}
let lastExport = null;
async function exportDialog({initialFormat = 'step',initialScope = 'all'} = {}) {
  const snapshot = await confirmDocumentAction(); if (!snapshot || busy || !documentSnapshotMatches(snapshot)) return;
  const body = node('div'), group = node('label',null,'dialog-field'), format = node('select');
  format.id = 'export-format'; format.setAttribute('aria-label','Export format'); group.htmlFor = format.id; group.append(node('span','Export format'),format);
  for (const [key,label] of [['step','STEP · CAD solids + metadata'],['stl','STL · printable meshes + metadata'],['profiles','SVG + DXF · planar profiles'],['bom','Component list · CSV + JSON'],['report','Calculation report · TXT + JSON'],['package','Complete package · all formats + preview'],['project','Project · editable RatioLab JSON']]) { const option = node('option',label); option.value = key; format.append(option); }
  format.value = initialFormat; body.append(group);
  const phaseOptions = node('label',null,'dialog-field'), phaseMarks = node('select');
  phaseMarks.id = 'export-phase-markers';
  phaseMarks.title = 'Cut shallow recesses into suitable STEP faces.';
  phaseOptions.htmlFor = phaseMarks.id;
  phaseOptions.append(node('span','Engrave phase markers'),phaseMarks);
  for (const [value,label] of [['none','None'],['dimples','Dimples'],['lines','Lines'],['both','Dimples and lines']]) {
    const option = node('option',label);
    option.value = value;
    phaseMarks.append(option);
  }
  body.append(phaseOptions);
  const selection = selectedIndices(), scopeGroup = node('label',null,'dialog-field'), scope = node('select');
  scope.id = 'export-scope'; scope.setAttribute('aria-label','Export scope'); scopeGroup.htmlFor = scope.id; scopeGroup.append(node('span','Export scope'),scope);
  for (const [key,title] of [['all','Complete assembly'],['selected','Selected components']]) { const option=node('option',title);option.value=key;scope.append(option); }
  scope.value=initialScope; body.append(scopeGroup);
  const count=node('p'), names=node('details'), nameList=node('pre',null,'document-text');
  const emptySelection=node('p','Select current components in Tools → Components.');
  nameList.dataset.noI18n='';
  names.append(node('summary','Components'),nameList,emptySelection);body.append(count,names);
  const note=node('p','Nominal assembly coordinates · visibility does not change scope.','export-scope');body.append(note);
  const quality=node('p'), detail=node('button','Surface detail…');detail.type='button';
  detail.addEventListener('click',()=>{$('app-dialog').finish?.(null);qualityDialog();});body.append(quality,detail);
  const formatNote=node('p',null,'dialog-warning');body.append(formatNote);
  body.append(node('p','Browser download · the browser chooses the destination.'));
  const update=()=>{
    const project=format.value==='project'; scope.disabled=project;
    phaseOptions.hidden = format.value !== 'step';
    if(project)scope.value='all';
    const subset=scope.value==='selected', parts=design.parts.filter(p=>!subset||selection.includes(p.index));
    if (design.parts.length === 1) {
      count.textContent = subset ? `${parts.length} selected / 1 component` : '1 component · complete assembly';
    } else {
      count.textContent = subset ? `${parts.length} selected / ${design.parts.length} components` : `All ${parts.length} components · complete assembly`;
    }
    nameList.textContent=parts.map(p=>`${String(p.index+1).padStart(3,'0')} · ${p.name}`).join('\n');
    nameList.hidden=!parts.length;
    emptySelection.hidden=!!parts.length;
    names.open=subset;
    const geometric=['step','stl','profiles','package'].includes(format.value), threshold=doc.state.quality?.export_mm;
    quality.hidden=detail.hidden=!geometric;
    quality.textContent=(threshold?`Export interpolation: ${threshold} mm`:'Export interpolation: component defaults')+'\nProcedural surfaces; existing profiles and meshes retain their sampling.';
    formatNote.textContent=project?'The project format always saves the complete source configuration.':format.value==='profiles'?'Planar contours · deformed/helical parts are sections.':format.value==='package'&&subset?'Source project and calculations remain complete.':format.value==='step'||format.value==='stl'?'Sampled geometry · independent of preview detail.':'';
    formatNote.hidden=!formatNote.textContent;
    const confirm=$('dialog-actions').children[1];if(confirm)confirm.disabled=subset&&!parts.length;
  };
  scope.addEventListener('change',update);format.addEventListener('change',update);
  const choicePromise=dialog('Export your design',body,[{label:'Cancel',value:null},{label:'Download export',value:'export',primary:true}]);update();
  const choice=await choicePromise;
  if (choice && documentSnapshotMatches(snapshot) && !busy) {
    if(scope.value==='selected'&&JSON.stringify(selection)!==JSON.stringify(selectedIndices())) { status('The selected components changed. Select current components before exporting.','error');return; }
    await runExport(format.value,scope.value==='selected'?selection:null,format.value==='step'?phaseMarks.value:'none');
  }
}
async function runExport(kind, indices = null, phaseMarks = 'none') {
  if(kind==='project'&&indices!==null) { status('The project format always saves the complete source configuration.','error');return false; }
  if(indices!==null&&(!Array.isArray(indices)||!indices.length||indices.some(i=>!Number.isInteger(i)||!design?.parts.some(p=>p.index===i)))) { status('Select at least one current component.','error');return false; }
  const source=design;
  if (kind === 'project') return saveProject();
  const snapshot = await confirmDocumentAction(); if (!snapshot || busy || !documentSnapshotMatches(snapshot)) return false;
  if(indices!==null&&source!==snapshot.current) { status('The selected components changed. Select current components before exporting.','error');return false; }
  const {token,current} = snapshot; busy = true; setPlaying(false); updateActions(); renderFields();
  const preparing = {
    step:'Preparing STEP export…', stl:'Preparing STL export…', profiles:'Preparing SVG + DXF export…',
    bom:'Preparing component list export…', report:'Preparing calculation report export…',
    package:'Preparing complete package export…',
  };
  status(preparing[kind],'warning');
  try {
    const payload = {design_id:current.design_id,kind,component_sheets:doc.state.component_sheets || {}};
    if (indices!==null) payload.indices = indices;
    if (phaseMarks !== 'none') payload.phase_marks = phaseMarks;
    if (kind === 'package') {
      // Rates can add phase offsets. Preserve the generation-time construction
      // frame rather than mistaking the updated plan's phase zero for nominal.
      if (!nominalFrame) throw Error('Wait for the initial model frame before capturing a package.');
      payload.preview_png = await viewer.captureNominal(nominalFrame,indices ?? current.parts.map(p=>p.index));
      if (!documentSnapshotMatches(snapshot)) return false;
    }
    const result = await engine.request('export',payload);
    if (!documentSnapshotMatches(snapshot)) return false;
    downloadBlob(new Blob([result.buffers[result.buffer]],{type:result.mime}),result.name);
    lastExport={name:result.name,files:result.files??[],components:current.parts.filter(p=>indices===null||indices.includes(p.index)).map(p=>`${p.index+1} · ${p.name}`)};
    $('last-export').hidden=false;
    status(indices === null ? 'Download prepared · complete design'
      : indices.length === 1 ? 'Download prepared · 1 selected component'
      : `Download prepared · ${indices.length} selected components`);
    const file = node('span',` · ${result.name} · ${(result.bytes/1024).toFixed(1)} KiB`);
    file.dataset.noI18n = '';
    $('status-text').append(file);
    return true;
  } catch (error) { if (isCurrent(token) && error.name !== 'AbortError') { status(error.message,'error'); handleFatal(error); } return false; }
  finally { busy = false; renderFields(); updateActions(); renderInspection(); }
}
function showLastExport() {
  if(!lastExport)return;
  const body=node('div');body.append(node('p','Download prepared · check your browser downloads.'));
  const files=node('pre',[lastExport.name,...lastExport.files].join('\n'),'document-text');files.dataset.noI18n='';body.append(files,node('h3','Components'));
  const components=node('pre',lastExport.components.join('\n'),'document-text');components.dataset.noI18n='';body.append(components);
  dialog('Last export',body,[{label:'Close',value:null}]);
}
async function recentDialog() {
  const items = recent(), body = node('div');
  if (!items.length) body.append(node('p','Saved and opened projects will appear here. This list is stored in this browser.'));
  for (const [i,item] of items.entries()) {
    const row = node('div',null,'recent-row'), info = node('div'); info.dataset.noI18n = ''; info.append(node('strong',item.name),node('p',new Date(item.time).toLocaleString()));
    const button = node('button','Open'); button.addEventListener('click',() => $('app-dialog').finish?.(i)); row.append(info,button); body.append(row);
  }
  const index = await dialog('Recent projects',body);
  if (typeof index === 'number' && items[index]) await openProject(items[index].project,items[index].name);
}
async function recoverDocument() {
  if (!recovery || !catalog || busy) return;
  const body = node('div'), info = node('p',`${recovery.name} · ${new Date(recovery.time).toLocaleString()}`);
  if (recovery.name !== 'Untitled design') info.dataset.noI18n = '';
  body.append(info,node('p','Restore the unsaved parameter drafts from this browser. Invalid or incomplete entries remain available for correction.'));
  const choice = await dialog('Recover an unsaved design',body,[{label:'Cancel',value:null},{label:'Discard recovery',value:'dismiss'},{label:'Restore draft',value:'recover',primary:true}]);
  if (choice === 'dismiss') {
    recovery = null; storage.clearRecovery(); saveRecovery(); updateActions(); return;
  }
  if (choice !== 'recover') return;
  if (!initialClean && !await protectChanges()) return;
  const savedRecovery = recovery;
  try {
    const state=savedRecovery.state;
    const family = catalog.families.find(f => f.key === (state.stages?.[state.cursor]?.family ?? state.family)); if (!family) throw Error('The recovery uses an unsupported model.');
    clearTimeout(generationTimer); invalidate('Restoring parameter drafts…'); startup = true; schema = family;
    doc.replace(family.key,schema,{},savedRecovery.name,{recovery:savedRecovery}); previousRevision = doc.revision; initialClean = false; startup = false;
    recovery = null; assembly=false;stageControls();updateActions(); updateFamilyHeader();
    if (await refreshSchema()) { renderFields(); scheduleGeneration(0); }
  } catch (error) { startup = false; status('Recovery could not be restored: '+error.message,'error'); }
}
// Site links carry only a known preset and its input speed. Keep all geometry
// and project validation in the same import path used for files on disk.
async function linkedProject() {
  const query = new URLSearchParams(globalThis.location?.search);
  const model = query.get('model'), example = query.get('example');
  const rpm = query.get('rpm') ?? '60';
  const guide = !model && ['planetary', 'cycloidal'].includes(example);
  if (!guide && (example || !/^(?:planetary-(?:18|24|30|36)-(?:18|24|30|36)|cycloidal|worm|parallel|harmonic)$/.test(model)
      || !/^\d{1,3}$/.test(rpm) || Number(rpm) > 120)) return null;
  const path = guide ? `examples/${example}-browser-guide.config.json` : `assets/${model}.json`;
  const response = await fetch(new URL('../' + path, import.meta.url), {
    mode:'same-origin', redirect:'error', signal:AbortSignal.timeout(12000),
  });
  if (!response.ok) throw Error(`Unable to load the selected project (${response.status}).`);
  const data = await response.json();
  if (guide && data.family === example) return {project:data, name:path.slice('examples/'.length)};
  const meta = data.metadata;
  if (!guide && meta?.id === model && meta.family === model.split('-')[0]) {
    const project = {format:'solidcraft-riduttori/1',family:meta.family,
      parameters:{...meta.parameters,input_rpm:Number(rpm)}};
    return {project,name:`${model}-${Number(rpm)}rpm.config.json`};
  }
  throw Error('This link does not match the requested project.');
}

async function boot({retry = false} = {}) {
  startup = true; fatal = false; validToken = null; setPlaying(false); updateActions();
  setPreviewError();
  if (retry) { sourceParameters = null; engine.cancel('Restart requested'); }
  stageMessage('Preparing your workspace','Loading the local calculation engine…',{loading:true});
  try {
    let launch = null;
    if (!retry) {
      try { launch = await linkedProject(); }
      catch (error) { await dialog('Project could not be opened',error.message); }
    }
    await engine.ready; catalog = await engine.request('catalog');
    $('family').replaceChildren(); for (const family of catalog.families) { const option = node('option',family.label); option.value = family.key; $('family').append(option); }
    if (!catalog.families.some(f => f.key === doc.family)) throw Error('The current model is missing from the catalog.');
    schema = familyDefinition(); doc.ensure(schema); startup = false; previousRevision = doc.revision; updateFamilyHeader();
    if (await refreshSchema()) {
      if (launch) {
        if (recovery) await recoverDocument();
        if (!initialClean) return;
        // The freshly populated default fields normally acquire their clean
        // baseline on first generation. A site link replaces that first run.
        doc.markSaved();
        if (await openProject(launch.project,launch.name)) return;
      }
      renderFields(); updateActions(); scheduleGeneration(0);
      if (recovery && !launch) await recoverDocument();
    }
  } catch (error) { startup = false; fatal = true; stageMessage('RatioLab could not start',error.message,{retry:true}); updateActions(); }
}

// A stage selection is a projection of the current document, not a revision.
let assembly=false;
const multipleStages=()=>doc.stages?.length>1;
const stageCaption=()=>`Stage ${doc.active+1} of ${doc.stages.length}`;
const currentRows=()=>doc.stages ?? [{family:doc.family,parameters:modelValues().values,angle:0}];
function stageSchema(result,index) {
  const form=clone(result.stage_schemas[index]);
  const speed=form.fields.find(f=>f.key==='input_rpm');
  if(speed)Object.assign(speed,{minimum:-100000,maximum:100000});
  return form;
}
function stageControls() {
  const multiple=multipleStages();
  if(!multiple){assembly=false;$('stage-manager').close();}
  $('stage-toggle').hidden=!multiple;
  if(!assembly){$('stage-handle').hidden=$('stage-live').hidden=true;$('stage-orbit').setAttribute('hidden','');}
  if(multiple && $('stage-manager').open)syncManager(currentValid());
}
const incrementError='Enter an increment greater than 0° and at most 360°.';
function syncManager(valid) {
  if(!multipleStages())return;
  const analysis=valid && design.analysis;
  const totals=valid ? [ratioParts(analysis.signed_ratio).join(''),signed(analysis.input.rpm,6)+' rpm',signed(analysis.output.rpm,6)+' rpm'] : ['—','—','—'];
  $('stage-totals').replaceChildren(...['Total ratio','Input speed','Output speed'].map((title,i)=>{
    const item=node('div');item.append(node('span',title),node('strong',totals[i]));return item;
  }));
  $('stage-numbers').replaceChildren(...doc.stages.map((row,index)=>{
    const button=node('button'), image=node('img');image.alt='';image.src=catalogImage(row.family);
    const ratio=valid ? ratioParts(analysis.kinematics.stage_results[index].signed_ratio).join('') : '—';
    button.append(node('span',`Stage ${index+1}`),image,node('span',catalog.families.find(f=>f.key===row.family).label),node('strong',ratio));
    button.setAttribute('aria-pressed',String(index===doc.active));button.disabled=!valid;
    button.onclick=()=>{selectStage(index,assembly);$('stage-numbers').children[index]?.focus({preventScroll:true});};
    return button;
  }));
  for(const id of ['stage-replace','stage-arrange','stage-angle','stage-apply','stage-detail','stage-assembly'])$(id).disabled=!valid;
  $('stage-add').disabled=!valid||doc.stages.length>=catalog.max_stages;
  $('stage-remove').disabled=busy||generationRunning||schemaPending||ratePending||analysisActive;
  $('stage-previous').disabled=!valid||!doc.active;
  $('stage-next').disabled=!valid||doc.active===doc.stages.length-1;
  const input=$('stage-angle'),source=JSON.stringify([doc.active,doc.stages[doc.active].angle]);
  if(!$('stage-manager').open || source!==input.dataset.source){
    input.dataset.source=source;
    input.value=doc.stages[doc.active].angle;
    input.removeAttribute('aria-invalid');
    input.setCustomValidity('');
  }
  $('stage-hint').textContent=!valid?'Correct the current model before editing stages.':
    input.validationMessage || ($('stage-increment').hasAttribute('aria-invalid')?incrementError:'');
}
function stageView(fit=false) {
  viewer.setStageView(doc.active,assembly,$('stage-previous').checked,$('stage-next').checked);
  if(fit){viewer.updateFraming();viewer.zoom=1;viewer.panOffset=[0,0,0];}
  viewer.render();
}
function selectStage(index,overview) {
  if(!multipleStages()||!currentValid()||analysisActive||viewer.captureBusy)return;
  closeToothDetail(false);viewer.selected.clear();viewer.setMeasurementPoints([]);
  const fit=!(overview && assembly);
  doc.selectStage(index);assembly=overview;schema=stageSchema(design,index);
  ++operationSerial;clearFieldCorrection();
  updateFamilyHeader();renderFields();stageControls();stageView(fit);
  rememberSourceParameters();renderMetrics();renderInspection();updateActions();saveRecovery();
}
function installStageControls() {
  const manager=$('stage-manager'),input=$('stage-angle'),handle=$('stage-handle'),orbit=$('stage-orbit');
  const increment=$('stage-increment'),snap=$('stage-snap'),live=$('stage-live');
  function openManager(angle=false){
    if(!multipleStages()||viewer.captureBusy||drag)return;
    increment.removeAttribute('aria-invalid');
    syncManager(currentValid()&&!analysisActive);
    increment.value=preferences.stage_increment;snap.checked=preferences.stage_snap;
    manager.showModal();manager.querySelector('.stage-content').scrollTop=0;
    if(angle){input.focus();input.select();}
  }
  $('stage-toggle').onclick=()=>openManager();
  $('stage-close').onclick=()=>manager.close();
  $('stage-remove').onclick=()=>composer.remove();
  for(const [id,overview] of [['stage-detail',false],['stage-assembly',true]])$(id).onclick=()=>{
    if(currentValid()){selectStage(doc.active,overview);manager.close();}
  };
  for(const id of ['stage-previous','stage-next'])$(id).onchange=()=>stageView();
  function setIncrement(text){
    const step=stageIncrement(text);
    if(!step){increment.setAttribute('aria-invalid','true');$('stage-hint').textContent=incrementError;return;}
    increment.removeAttribute('aria-invalid');
    increment.value=step;$('stage-hint').textContent=input.validationMessage;
    changePreference('stage_increment',step);
  }
  snap.onchange=()=>changePreference('stage_snap',snap.checked);
  for(const step of [1,5,10,15,30,45,90]){
    const button=node('button',step+'°');button.onclick=()=>setIncrement(step);$('stage-presets').append(button);
  }
  $('stage-set').onclick=()=>setIncrement(increment.value);
  increment.onkeydown=e=>{if(e.key==='Enter')setIncrement(increment.value);};
  $('stage-apply').onclick=()=>applyAngle(input.value);
  input.onkeydown=e=>{if(e.key==='Enter')applyAngle(input.value);};
  viewer.addEventListener('surfaceclick',e=>{
    if(!assembly||!currentValid()||e.detail.add||$('pick-mode').value==='measure'||!$('tool-dock').hidden||viewer.toothDetail)return;
    const index=viewer.pickComponent(e.detail.clientX,e.detail.clientY);
    if(index>=0){e.stopImmediatePropagation();selectStage(design.analysis.stage_chain.part_to_stage[index],false);}
  });
  let drag=null,plane=null,previewErrorShown=false;
  const currentDrag=session=>drag===session && currentValid() && isCurrent(session.token) &&
    assembly && !analysisActive && session.index===doc.active && session.design===design &&
    session.designId===design.design_id && session.epoch===engine.epoch;
  function cancel(){
    if(!drag)return;
    drag=null;live.hidden=true;viewer.stagePreview=null;viewer.render();
  }
  // One solve in flight and one replaceable target. Never apply a result to
  // another drag, document revision, worker lease or assembly selection.
  async function solve(session){
    session.running=true;
    while(currentDrag(session) && session.pending){
      const request=session.pending;
      session.pending=null;
      let packet;
      try{
        packet=await engine.request('stage_preview',{design_id:session.designId,
          index:session.index,angle:request.placement.text});
        if(!currentDrag(session) || session.pending)continue;
        if(!Array.isArray(packet?.matrices) || packet.matrices.length!==design.parts.length ||
           !packet.matrices.every(m=>Array.isArray(m) && m.length===16 && m.every(Number.isFinite)) ||
           !Array.isArray(packet.stretches) || !packet.stretches.every(s=>Number.isInteger(s.index) &&
             design.parts[s.index] && s.span>0 && Number.isFinite(s.span) && Number.isFinite(s.delta) &&
             [s.origin,s.direction].every(v=>Array.isArray(v) && v.length===3 && v.every(Number.isFinite))))
          throw Error('3D preview unavailable');
      }catch(error){
        if(!currentDrag(session) || session.pending)continue;
        viewer.stagePreview=null;
        session.placement=null;session.snapped=false;
        previewErrorShown=true;status(error.message,'error');viewer.render();
        continue;
      }
      if(previewErrorShown){status('Geometry generated');previewErrorShown=false;}
      session.placement=request.placement;session.snapped=request.snapped;
      viewer.stagePreview=packet;
      viewer.render();
    }
    session.running=false;
    if(drag===session && !currentDrag(session))cancel();
  }
  viewer.drawStageHandle=(width,height)=>{
    if(drag && !currentDrag(drag))cancel();
    if(!assembly && !drag)return;
    const row=assembly && currentValid() && !analysisActive && !viewer.section && !viewer.explosion && !viewer.hidden.size &&
      !viewer.toothDetail && $('pick-mode').value!=='measure' && design.analysis.stage_chain?.stages[doc.active];
    plane=row && viewer.stageOrbit(row,width,height);
    handle.hidden=!plane;orbit.toggleAttribute('hidden',!plane);
    if(!plane){live.hidden=true;cancel();return;}
    const {a,b,c,d}=plane,delta=(drag?.placement?.delta??0)*Math.PI/180;
    let {x,y}=plane;
    // Display the translated orbit, but resolve pointer deltas on the original
    // plane so a change in link lengths cannot feed back into the drag angle.
    if(viewer.stagePreview){
      const m=viewer.stagePreview.matrices[row.part_indices[0]],p=plane.origin;
      [x,y]=viewer.projectPoint(p.map((_,i)=>m[i]*p[0]+m[4+i]*p[1]+m[8+i]*p[2]+m[12+i]),width,height);
    }
    orbit.firstElementChild.setAttribute('transform',`matrix(${a} ${b} ${c} ${d} ${x} ${y})`);
    const point=t=>[a*Math.cos(t)+c*Math.sin(t),b*Math.cos(t)+d*Math.sin(t)];
    const [dx,dy]=point(delta),hx=x+dx,hy=y+dy;
    handle.style.left=`${hx}px`;handle.style.top=`${hy}px`;
    const step=preferences.stage_increment, original=design.stage_angles[doc.active];
    const ticks=preferences.stage_snap ? stagePlacement(original,drag?.offset??0,step).ticks : [];
    $('stage-ticks').setAttribute('d',ticks.map(mark=>{
      const [u,v]=point(mark*Math.PI/180),k=6/Math.max(1,Math.hypot(u,v));
      return `M${x+u} ${y+v}l${k*u} ${k*v}`;
    }).join(''));
    const mark=$('stage-mark');mark.toggleAttribute('hidden',!drag?.snapped);
    mark.setAttribute('cx',hx);mark.setAttribute('cy',hy);
    live.hidden=!drag?.placement;
    if(!live.hidden){
      live.textContent=drag.placement.text+'°';
      live.style.left=`${Math.max(0,Math.min(width-live.offsetWidth,hx+18))}px`;
      live.style.top=`${Math.max(0,Math.min(height-live.offsetHeight,hy-34))}px`;
    }
  };
  handle.onpointerdown=e=>{
    if(!plane||drag||e.button!==0||!currentValid())return;
    e.preventDefault();handle.focus({preventScroll:true});handle.setPointerCapture(e.pointerId);
    const rect=viewer.canvas.getBoundingClientRect();
    setPlaying(false);
    drag={id:e.pointerId,offset:0,token:currentToken(),original:design.stage_angles[doc.active],
      index:doc.active,design,designId:design.design_id,epoch:engine.epoch,
      dx:plane.x+plane.a+rect.left-e.clientX,dy:plane.y+plane.b+rect.top-e.clientY};
  };
  handle.onpointermove=e=>{
    if(!drag||drag.id!==e.pointerId||!plane)return;
    const rect=viewer.canvas.getBoundingClientRect(),x=e.clientX-rect.left+drag.dx,y=e.clientY-rect.top+drag.dy;
    if(Math.hypot(x-plane.x,y-plane.y)<1)return;
    const raw=plane.delta(x,y)*180/Math.PI;
    drag.offset=Number((raw+360*Math.round((drag.offset-raw)/360)).toFixed(10));
    const snapped=preferences.stage_snap&&!e.shiftKey;
    const placement=stagePlacement(drag.original,drag.offset,snapped?preferences.stage_increment:0);
    if(drag.target===placement.text && drag.targetSnapped===snapped)return;
    drag.target=placement.text;drag.targetSnapped=snapped;
    drag.pending={placement,snapped};
    if(!drag.running)solve(drag);
  };
  handle.onpointerup=async e=>{
    if(!drag||drag.id!==e.pointerId)return;
    if(!currentDrag(drag)||!drag.placement){cancel();return;}
    // Detach the pointer (including lost capture and outstanding solves)
    // but keep the last displayed geometry until setStageView replaces it.
    const {placement}=drag,packet=viewer.stagePreview;
    drag=null;live.hidden=true;
    const release=()=>{
      if(viewer.stagePreview===packet){viewer.stagePreview=null;viewer.render();}
    };
    events.addEventListener('invalidate',release);
    try{await applyAngle(placement.text,release);}
    finally{events.removeEventListener('invalidate',release);release();}
  };
  handle.onlostpointercapture=handle.onpointercancel=cancel;
  handle.onkeydown=e=>{if(e.key==='Escape')cancel();else if(e.key==='Enter'||e.key===' '){e.preventDefault();openManager(true);}};
}
function angleError(message){
  const input=$('stage-angle');
  input.setCustomValidity(message);input.setAttribute('aria-invalid','true');
  $('stage-hint').textContent=message;
  input.focus();
}
function applyAngle(text,release){
  if(!currentValid()||!multipleStages())return;
  const angle=text.trim().replace(',','.'),row=doc.stages[doc.active];
  if(angle.length>512 || decimalIdentity(angle)===null){angleError('Enter a decimal angle.');return;}
  $('stage-angle').setCustomValidity('');
  $('stage-angle').removeAttribute('aria-invalid');
  $('stage-hint').textContent=$('stage-increment').hasAttribute('aria-invalid')?incrementError:'';
  if(decimalIdentity(angle)===decimalIdentity(row.angle))return;
  return commitStages([{operation:'replace',index:doc.active,stage:{...row,angle}}],doc.active,{placement:true,release});
}
async function stageSource(options,mapping) {
  // Never borrow a previous document's preview (or a redo of another
  // construction). The accepted rows survive undo, recovery and invalid text.
  if(design && sourceParameters?.identity===doc.identity && sourceParameters.epoch===engine.epoch &&
     JSON.stringify(design.stages)===JSON.stringify(doc.stages)) {
    Object.assign(options,{design_id:design.design_id,stage_remap:mapping});
  } else if(doc.state.component_sheets){
    const source=await engine.request(doc.stages?'stage_generate':'generate',doc.stages ?
      {...options,stages:doc.stages} : {...options,family:doc.family,parameters:modelValues().values});
    Object.assign(options,{design_id:source.design_id,stage_remap:mapping});
  }
}
async function commitStages(steps,active,{placement=false,reset=false,release}={}) {
  if(!steps.length||busy||analysisActive||generationRunning||schemaPending||ratePending)return;
  if(!currentValid()&&!reset&&steps[0].operation!=='remove')return;
  // Removing/resetting a bad local construction must not discard a failed
  // global speed edit, including an incomplete entry restored from recovery.
  const parsed=doc.stages && modelValues();
  if(parsed && (rateEditing || parsed.errors.input_rpm)){
    setPreviewError('Complete the input speed. Export is blocked.');
    $('motion-rpm').focus();return;
  }
  const token=currentToken(),serial=operationSerial,epoch=engine.epoch;
  const current=()=>isCurrent(token)&&serial===operationSerial&&epoch===engine.epoch;
  clearTimeout(generationTimer);busy=true;setPlaying(false);updateActions();$('parameters').inert=true;
  let stages=parsed ? doc.stageValues(parsed.values,{includeDraft:false}) : currentRows();
  let mapping=stages.map((_,i)=>i),changed=reset;
  try {
    for(const step of steps){
      const edit=await engine.request('stage_edit',{stages,...step});
      if(!current())return;
      stages=edit.stages;changed||=edit.changed;
      mapping=mapping.map(i=>i==null?null:edit.old_to_new[i]);
    }
    if(!changed)return;
    const options={quality:doc.state.quality||{},component_sheets:doc.state.component_sheets||{}};
    await stageSource(options,mapping);
    if(!current())return;
    if(placement)options.phase=phase;
    const first=stages[0],ordinary=stages.length===1 && decimalIdentity(first.angle)==='0' && (first.parameters.input_rpm??0)>=0;
    const nextSchema=ordinary && await engine.request('schema',{family:first.family,parameters:first.parameters});
    if(!current())return;
    const result=ordinary ? await engine.request('generate',{...options,family:first.family,parameters:first.parameters}) :
      await engine.request('stage_generate',{...options,stages});
    if(!current())return;
    const schemas=ordinary?[nextSchema]:result.stage_schemas;
    closeToothDetail(false);assembly=assembly && steps[0].operation==='replace';
    startup=true;
    if(release)events.removeEventListener('invalidate',release);
    doc.acceptStages(result,schemas,active,mapping,{replace:!placement&&steps[0].operation==='replace'?active:-1});
    previousRevision=doc.revision;initialClean=false;startup=false;busy=false;
    schema=ordinary?nextSchema:stageSchema(result,active);
    rateEditing=false;rateSource=null;errors={};clearFieldCorrection();
    events.dispatchEvent(new CustomEvent('invalidate',{detail:{token:currentToken()}}));
    updateFamilyHeader();await generateCurrent(result,!placement);
  }catch(error){
    release?.();
    if(current()){
      handleFatal(error);
      if(error.name!=='AbortError'){
        if(placement && $('stage-manager').open && !fatal)angleError(error.message);
        else await dialog('Arrange stages',error.message);
      }
    }
  }finally{
    startup=false;busy=false;$('parameters').inert=false;updateActions();
    if(placement && $('stage-manager').open && $('stage-angle').hasAttribute('aria-invalid'))$('stage-angle').focus();
  }
}
const composer={
  context:()=>({multiple:multipleStages(),caption:multipleStages()?`${stageCaption()} · ${familyDefinition().label}`:'',ready:currentValid()&&!analysisActive}),
  async check(candidate){
    let eligible=false;
    try{
      await engine.request('stage_check',{stages:[candidate]});eligible=true;
      if(!currentValid()||analysisActive)return {eligible,reason:'Correct the current model before adding a stage.'};
      if(currentRows().length>=catalog.max_stages)return {eligible,reason:'A transmission supports at most four stages.'};
      await engine.request('stage_check',{stages:currentRows()});return {eligible};
    }catch(error){return {eligible,reason:error.message};}
  },
  remove:()=>commitStages([{operation:'remove',index:doc.active}],Math.min(doc.active,doc.stages.length-2)),
  async arrange(show,addition){
    const rows=currentRows(),ids=rows.map((_,i)=>i),token=currentToken();
    const plan=await show({rows:addition?[...rows,addition]:rows,adding:!!addition,active:addition?rows.length:doc.active,
      dropStage,dialog,catalogImage,label:key=>catalog.families.find(f=>f.key===key).label});
    if(!plan||!isCurrent(token))return;
    const steps=[];
    for(const [target,id] of plan.order.entries()){
      const source=ids.indexOf(id);if(source===target)continue;
      if(source<0)steps.push({operation:'insert',index:target,stage:addition});
      else{steps.push({operation:'move',source,target});ids.splice(source,1);}
      ids.splice(target,0,id);
    }
    await commitStages(steps,plan.active);
  }
};

function installModelCatalog(choiceMenus) {
  $('stage-arrange').onclick=()=>picker.arrange();
  for(const action of ['add','replace'])$('stage-'+action).onclick=()=>picker.open(action);
  const picker=initModelCatalog({composer,getCatalog:()=>catalog,catalogImage,onClose:()=>choiceMenus.close(),
    getSelection:family=>doc.stages ? family===doc.family ? doc.draft.options : {} : doc.state.families[family]?.options,
    onApply:(family,selected,eligible)=>{
      const options=Object.fromEntries(Object.entries(selected).filter(([key])=>['variant','configuration','double_style'].includes(key)));
      if(family.key==='double')options.double_style=options.variant;
      if (doc.stages && (multipleStages() || eligible && family.key===doc.family)) {
        const row=doc.stages[doc.active],same=row.family===family.key;
        const parameters=same?clone(row.parameters):{};
        for(const [key,value] of Object.entries(options))if(!same||doc.draft.options[key]!==value)parameters[key]=value;
        return commitStages([{operation:'replace',index:doc.active,stage:{family:family.key,parameters,angle:row.angle}}],doc.active);
      }
      doc.selectModel(family.key,family,options,entries=>{
        if(family.key==='face'&&options.variant==='double_helical'&&options.double_style==='separated'&&Number(entries.gap?.text??0)<=0){
          const gap=Math.max(Number(entries.module?.text.replace(',','.')??2),4);
          entries.gap={text:automaticText(gap),exact:gap,typed:false};
        }
      });
    }});
}
function setup() {
  try { viewer = new ModelViewer($('model-canvas'),{frameExplosion:true,measurementOverlay:$('viewport-measurements')}); }
  catch (error) { stageMessage('3D preview unavailable',error.message); return; }
  applyPreferences();
  prepareEntrance();
  initSettings();
  installParameterDivider();
  viewer.addEventListener('context',({detail}) => {
    if (detail.lost) { closeToothDetail(false); setPlaying(false); stageMessage('Graphics context lost','The browser will try to restore the preview.'); }
    else { $('stage-message').hidden = !!design; status('Graphics context restored.'); }
    updateActions();
  });
  viewer.addEventListener('error',({detail}) => { setPlaying(false); stageMessage('Preview unavailable',detail.message); });
  viewer.addEventListener('camera',({detail}) => {
    if(detail?.fitOnly)return;
    const name = detail?.view;
    $('view-label').textContent = name ? name.toUpperCase() : 'CUSTOM VIEW';
    for (const [id,key] of [['isometric-view','isometric'],['top-view','top'],['front-view','front']]) $(id).setAttribute('aria-pressed',String(key === name));
  });
  engine = new EngineClient({onProgress: event => {
    if (['runtime','engine'].includes(event.stage)) { if (!$('stage-message').hidden) $('loading-detail').textContent = event.detail || (event.stage === 'runtime' ? 'Loading the local calculation engine…' : 'Preparing geometry modules…'); }
    // Pose RPCs produce operation events too; never replace useful document
    // status thirty times per second with worker plumbing.
  }});
  doc.addEventListener('change',onDocumentChange);
  installStageControls();
  installModelCatalog(initChoiceMenus());
  $('family').addEventListener('change' ,() => !doc.stages && doc.selectFamily($('family').value,catalog.families.find(f => f.key === $('family').value)));
  for (const b of document.querySelectorAll('[data-tab]')) b.addEventListener('click',() => switchTab(b.dataset.tab));
  for (const b of document.querySelectorAll('[data-inspection]')) b.addEventListener('click',() => chooseInspection(b.dataset.inspection));
  for (const list of document.querySelectorAll('[role=tablist]')) list.addEventListener('keydown',event => {
    if (!['ArrowLeft','ArrowRight','Home','End'].includes(event.key)) return;
    const tabs = [...list.querySelectorAll('[role=tab]')], active = tabs.indexOf(document.activeElement); if (active < 0) return;
    event.preventDefault(); const i = event.key === 'Home' ? 0 : event.key === 'End' ? tabs.length-1 : (active+(event.key === 'ArrowRight' ? 1 : -1)+tabs.length)%tabs.length;
    tabs[i].click(); tabs[i].focus();
  });
  $('new-document').addEventListener('click',newDocument); $('open-document').addEventListener('click',() => { if (!busy && catalog) $('project-file').click(); });
  $('project-file').addEventListener('change',async () => {
    const file = $('project-file').files[0]; $('project-file').value = ''; if (!file) return;
    if (file.size > 1048576) { await dialog('Project could not be opened','Project JSON is limited to 1 MiB.'); return; }
    const token = currentToken();
    try { const raw=await file.text(),project=JSON.parse(raw); if (isCurrent(token)) await openProject(project,file.name,raw); }
    catch (error) { if (isCurrent(token)) await dialog('Project could not be opened',error.message); }
  });
  $('save-document').addEventListener('click',() => saveProject()); $('save-as-document').addEventListener('click',() => saveProject({saveAs:true})); $('export-document').addEventListener('click',exportDialog); $('last-export').addEventListener('click',showLastExport); $('recent-documents').addEventListener('click',recentDialog);
  $('undo').addEventListener('click',() => { if (!busy) doc.undo(); }); $('redo').addEventListener('click',() => { if (!busy) doc.redo(); });
  $('reset-family').addEventListener('click',async () => {
    if (await dialog('Reset this model?','Restore this model’s default dimensions and construction. Other model drafts are kept. You can Undo this change.',[{label:'Cancel',value:null},{label:'Reset model',value:'reset',primary:true}]) !== 'reset') return;
    if(doc.stages){
      await commitStages([{operation:'replace',index:doc.active,stage:{family:doc.family,parameters:{},angle:doc.stages[doc.active].angle}}],doc.active,{reset:true});
      return;
    }
    doc.checkpoint(); delete doc.state.families[doc.family]; schema = familyDefinition(); doc.ensure(schema); doc.changed();
    resetRevision=doc.revision;updateActions();
  });
  $('undo-reset').addEventListener('click',()=>{if(resetRevision===doc.revision&&!busy){resetRevision=null;doc.undo();}});
  $('retry-engine').addEventListener('click',() => boot({retry:true}));
  $('cancel-generation').addEventListener('click',cancelOperations);
  $('recover-document').addEventListener('click',recoverDocument);
  $('fit-view').addEventListener('click',() => viewer.fit());
  for (const [id,key] of [['show-supports','supports'],['show-housing','housing'],['section-view','section']]) $(id).addEventListener('change',() => { viewer[key] = $(id).checked; if (key !== 'section') { viewer.updateFraming(); refreshToothDetail(); } viewer.render(); renderInspection(); });
  const phaseDimples = $('phase-dimples'), phaseLines = $('phase-lines');
  for (const toggle of [phaseDimples,phaseLines]) toggle.addEventListener('change',() => {
    viewer.phaseMarks = ['none','dimples','lines','both'][Number(phaseDimples.checked)+2*Number(phaseLines.checked)];
    viewer.render();
    events.dispatchEvent(new Event('phasemarkerschange'));
  });
  $('explosion').addEventListener('input',changeExplosion);
  $('play-motion').addEventListener('click',() => setPlaying(!playing)); $('reset-motion').addEventListener('click',resetMotion);
  $('phase-range').addEventListener('input',scrubPreviewPhase); $('motion-io').addEventListener('click',() => switchTab('motion'));
  $('motion-rpm').addEventListener('input',() => editModelNumber('input_rpm',$('motion-rpm').value));
  $('motion-rpm').addEventListener('keydown',event => { if (event.key === 'Enter') { event.preventDefault(); commitRates(); } });
  $('motion-rpm').addEventListener('blur',() => { if (rateEditing) commitRates(); });
  const slider = $('rpm-slider');
  const previewPosition = () => previewSpeed(Math.round(slider.valueAsNumber) * (reverseAtZero===doc.identity ? -1 : 1));
  slider.addEventListener('input',previewPosition);
  slider.addEventListener('change',() => { if (!speedSliderKeyActive) commitSpeedPreview(); });
  slider.addEventListener('blur',commitSpeedPreview);
  slider.addEventListener('pointercancel',cancelSpeedPreview);
  const steps = {ArrowLeft:-1,ArrowDown:-1,ArrowRight:1,ArrowUp:1,PageDown:-100,PageUp:100,Home:-Infinity,End:Infinity};
  slider.addEventListener('keydown',event => {
    if (event.key === 'Escape') { event.preventDefault(); cancelSpeedPreview(); return; }
    if (!Object.hasOwn(steps,event.key)) return;
    event.preventDefault();
    const next = Math.max(Number(slider.min),Math.min(Number(slider.max),slider.valueAsNumber+steps[event.key]));
    if (next === slider.valueAsNumber) return;
    speedSliderKeyActive = true;
    slider.value = next;
    previewPosition();
  });
  slider.addEventListener('keyup',event => {
    if (speedSliderKeyActive && Object.hasOwn(steps,event.key)) commitSpeedPreview();
  });
  $('rpm-direction').addEventListener('click',reverseInput);
  for (const [id,delta] of [['rpm-minus',-1],['rpm-plus',1]]) $(id).addEventListener('click',() => stepInput(delta));
  $('front-view').addEventListener('click',() => selectView('front'));
  for (const [id,name] of [['isometric-view','isometric'],['top-view','top']]) $(id).addEventListener('click',() => selectView(name));
  for (const [code,name] of Object.entries(LANGUAGES)) {
    const label = node('label'), input = document.createElement('input');
    input.type = 'radio'; input.name = 'language'; input.value = code; input.setAttribute('aria-label',name);
    input.checked = preferences.language === code;
    input.addEventListener('change',() => { if (input.checked) changePreference('language',code); });
    label.lang = code; label.append(input,document.createTextNode(' '+name));
    $('language-options').append(label);
  }
  initLanguage(() => preferences.language).then(ui => {
    languageUI = ui;
    document.addEventListener('ratiolab-language-change',updateDocumentHeading);
    updateDocumentHeading();
  }).catch(error => {
    $('language-menu').hidden = true; status(error.message,'error');
  });
  $('close-tool-dock').addEventListener('click',closeToolDock);
  $('close-tooth-detail').addEventListener('click',()=>{closeToothDetail();$('model-canvas').focus({preventScroll:true});});
  $('reset-tooth-camera').addEventListener('click',()=>viewer.resetToothCamera());
  events.addEventListener('design',refreshToothDetail);
  events.addEventListener('design',()=>{
    if (activeTool==='search' && dockMode==='inspection' && design?.tool_capabilities?.search?.available===false) closeToolDock();
  });
  $('cube-home').addEventListener('click',()=>{closeToothDetail(false);viewer.fit();});
  $('cube-fit').addEventListener('click',fitModel);
  $('pan-view').addEventListener('click',()=>{
    viewer.panMode=!viewer.panMode;$('pan-view').setAttribute('aria-pressed',String(viewer.panMode));
    $('model-canvas').classList.toggle('pan-active',viewer.panMode);
  });
  document.addEventListener('pointerdown',event=>{
    if (!$('view-panel').hidden && !$('view-panel').contains(event.target) && !$('open-view-panel').contains(event.target) && !event.target.closest?.('.choice-popup')) closeDisplayMenu();
  });
  $('open-view-panel').addEventListener('click',() => openPreviewPanel('view'));
  $('close-display').addEventListener('click',closeDisplayMenu);
  $('open-tools-panel').addEventListener('click',() => openPreviewPanel('tools'));
  $('find-combinations').addEventListener('click',() => openTool('search'));
  $('tools-back').addEventListener('click',() => openPreviewPanel('tools'));
  $('expand-tool-dock').addEventListener('click',() => setToolExpanded(!$('tool-dock').classList.contains('expanded')));
  const overview = {help:{title:'Model & dimensions',meaning:'Choose a generator family and construction, then set the dimensions of the mechanism. The preview uses the current valid design.',effect:'Dimensions contains geometry and advanced profile controls. Motion configures inputs, outputs and operating rates. Assembly contains connections, bearings, fits and hardware. Linked dimensions show Change source; invalid edits stay visible until corrected.'}};
  const catalogOpener = $('model-catalog-open');
  bindParameterHelp(catalogOpener,overview,catalogOpener,{clickToOpen:false});
  catalogOpener.setAttribute('aria-keyshortcuts','F1');
  $('tool-bom').addEventListener('click',() => showDocuments('bom'));
  $('tool-report').addEventListener('click',() => showDocuments('report'));
  $('tool-notes').addEventListener('click',showNotes);
  for (const button of document.querySelectorAll('[data-tool]')) button.addEventListener('click',() => openTool(button.dataset.tool));
  $('pick-mode').addEventListener('change',() => {
    const mode = $('pick-mode').value;
    if (mode === 'measure') closeToothDetail(false);
    if (mode === 'measure' && (activeTool !== 'components' || dockMode !== 'inspection')) openTool('components');
    events.dispatchEvent(new CustomEvent('pickmode',{detail:{mode}}));
  });
  $('warning-details').addEventListener('click',showNotes);
  for (const [id, kind] of [['notice-count', 'warning'], ['error-count', 'error']]) {
    $(id).addEventListener('click', () => {
      openNotice = openNotice === kind ? '' : kind;
      updateNoticeCounter();
    });
  }
  for (const close of document.querySelectorAll('[data-close-notices]')) close.addEventListener('click', () => {
    const badge = $(openNotice === 'error' ? 'error-count' : 'notice-count');
    openNotice = '';
    updateNoticeCounter();
    badge.focus();
  });
  document.addEventListener('pointerdown',event => { if (helpAnchor && !helpAnchor.contains(event.target) && !helpPane?.contains(event.target)) closeParameterHelp(); });
  document.addEventListener('click',event => { for (const menu of document.querySelectorAll('.popover[open]')) if (!menu.contains(event.target) || event.target.closest('button') && !event.target.closest('.motion-palette')) menu.open = false; });
  document.addEventListener('toggle',event => {
    if (!event.target.open) {
      const copy = event.target.querySelector(':scope>.popover-body');
      if (copy) resetOverlayPlacement(copy);
    }
    scheduleOverlayPlacement();
  },true);
  document.addEventListener('scroll',scheduleOverlayPlacement,true);
  window.addEventListener('resize',scheduleOverlayPlacement);
  document.addEventListener('keydown',event => { if (event.key === 'Escape' && !$('app-dialog').open && !$('settings-dialog').open) { if (helpAnchor) { const binding = helpBindings.get(helpAnchor), trigger = binding?.focusTarget ?? binding?.trigger; const focused = helpPane?.contains(document.activeElement); closeParameterHelp({dismiss:true}); if (focused) trigger?.focus({preventScroll:true}); return; } closeToolDock(); for (const menu of document.querySelectorAll('.popover[open]')) menu.open = false; } });
  document.addEventListener('visibilitychange',() => { if (document.hidden) setPlaying(false); });
  window.addEventListener('beforeunload',event => { saveRecovery(); if (doc.dirty) { event.preventDefault(); event.returnValue = ''; } });
  window.addEventListener('pagehide',() => { saveRecovery(); setPlaying(false); });
  // Global project/view bindings are owned by the same configurable controller.
  // W3 extension boundary. Callers must retain the snapshot token and recheck
  // matches() after every await. No analysis result may outlive invalidation.
  const api = {
    events, engine, viewer, document:doc,
    snapshot() { return currentValid() ? {token:{...currentToken(),operation:operationSerial,designId:design.design_id},design,phase,parameters:clone(design.values),family:design.family,modelLabel:modelLabel(),indices:selectedIndices()} : null; },
    matches(token) { return currentValid() && isCurrent(token) && (token.operation == null || token.operation === operationSerial) && (token.designId == null || token.designId === design.design_id); },
    async request(method,payload = {}) { const snapshot = this.snapshot(); if (!snapshot) throw Error('Wait for a valid current model.'); if (['documents','metrology','search','search_quick','interference','backlash'].includes(method)) events.dispatchEvent(new CustomEvent('querybegin',{detail:{method}})); const result = await engine.request(method,{design_id:snapshot.design.design_id,...payload}); if (!this.matches(snapshot.token)) throw new DOMException('The document changed.','AbortError'); return result; },
    applyParameters(values) {
      if(doc.stages)throw Error('Choose a standalone model.');
      if (!currentValid()) throw Error('Wait for a valid current model.');
      const definitions = new Map([...schema.fields,...schema.options].map(f => [f.key,f]));
      for (const [key,value] of Object.entries(values)) {
        if (key==='_decimal_inputs') continue;
        const field = definitions.get(key); if (!field) throw Error('Unknown parameter: '+key);
        if (field.type === 'choice' && !field.choices.some(c => c.value === value) || field.type === 'boolean' && typeof value !== 'boolean' || ['number','integer'].includes(field.type) && (typeof value !== 'number' || !Number.isFinite(value))) throw Error('Invalid parameter value: '+key);
      }
      doc.checkpoint();
      const numbers = clone(doc.entries);
      for (const [key,value] of Object.entries(values)) {
        if (key==='_decimal_inputs') continue;
        const field = definitions.get(key);
        if (['choice','boolean'].includes(field.type)) doc.draft.options[key] = value;
        else numbers[key] = {text:automaticText(value),exact:value,typed:false,...(values._decimal_inputs?.[key]===undefined?{}:{source:clone(values._decimal_inputs[key])})};
      }
      // ensure() selects or creates the context after option changes; preserve
      // this explicit transaction's numeric proposal in that target context.
      doc.ensure(schema); Object.assign(doc.entries,numbers);
      doc.changed();
    },
    applySearchProposal(answer) {
      if(doc.stages)throw Error('Choose a standalone model.');
      if (!currentValid()) throw Error('Wait for a valid current model.');
      doc.applyProposal(answer.schema, answer.values);
    },
    requestPose, setPlaying, syncDisplayControls, showDialog:dialog, downloadBlob, cancelOperations, reportStatus:status,
    get language() { return preferences.language; },
    async pauseForAnalysis() { setPlaying(false); await poseCompletion; },
    setAnalysisActive(value) { analysisActive = !!value; if (value) setPlaying(false); updateActions(); },
    restoreInspection(frame,savedPhase,selection) { setPlaying(false); viewer.applyFrame(frame); phase = savedPhase; syncPhaseControl(); viewer.setSelection(selection); renderInspection(); },
    openTool, closeToolDock, setDockPanel, registerTool,
    setPickMode, focusTooth, refreshToothDetail,
    get pickMode() { return $('pick-mode').value; },
    get nominalFrame() { return nominalFrame ? clone(nominalFrame) : null; },
    get playing() { return playing; },
    get toolsMenu() { return $('tools-menu-extension'); },
    get dock() { return $('tool-dock'); },
    refreshInspection:renderInspection, chooseInspection,
    get schema() { return schema; }, get catalog() { return catalog; },
  };
  if (/\/app\/(?:index\.html)?$/.test(globalThis.location?.pathname ?? '')) {
    document.querySelector('.desktop-download').href = '../#download';
  }
  globalThis.ratiolab = api; initTools(api); boot();
}
setup();
