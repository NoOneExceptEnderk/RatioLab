// SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
// SPDX-License-Identifier: GPL-3.0-only
/** Browser document data only: no generated mesh, worker state or rounded values. */
export const clone = value => structuredClone(value);
export const automaticText = value => {
  if (value == null) return '';
  if (!Number.isFinite(value)) return String(value);
  const text = value.toFixed(6);
  return Number(text) === 0 && value !== 0 ? value.toExponential(6).replace(/\.?0+e/, 'e') : String(Number(text));
};
export const SOURCE_KEY = '_decimal_inputs';
export function isParallelMultistage(variant) { return /^(two|three)_stage(?:_(helical|double))?$/.test(variant); }
// Resolve dependencies within the edit, before the asynchronous schema request.
function reconcileConstruction(family, options) {
  const preset = options.construction_preset;
  if ((family === 'parallel' && isParallelMultistage(options.variant) && preset === 'double_hub') ||
      (family === 'differential' && options.carrier_style === 'split' && ['cage','windowed'].includes(preset)) ||
      (family === 'cycloidal' && options.bearing_mode === 'shaft' && preset === 'two_sided_pin_support')) {
    options.construction_preset = 'standard';
  }
}
export const automatic = (value, source) => ({text: automaticText(value), exact: value, typed: false, ...(source === undefined ? {} : {source})});
export const decimalIdentity = text => {
  let value=String(text).trim().replace(',', '.').toLowerCase();
  const match=value.match(/^([+-]?)(\d+(?:\.\d*)?|\.\d+)(?:e([+-]?\d+))?$/);
  if (!match) return null;
  const exponent=Number(match[3] || 0); if (!Number.isSafeInteger(exponent) || Math.abs(exponent)>4096) return null;
  const mantissa=match[2], dot=mantissa.indexOf('.');
  let digits=mantissa.replace('.','').replace(/^0+/,''), power=exponent-(dot<0?0:mantissa.length-dot-1);
  if (!digits) return '0';
  while (digits.endsWith('0')) { digits=digits.slice(0,-1); ++power; }
  return (match[1]==='-'?'-':'')+digits+'e'+power;
};
// Reduce whole turns before converting an authored angle to the renderer's
// floating point coordinates. Large, exact angles can exceed Number precision.
export function stageDegrees(value) {
  const identity=decimalIdentity(value);
  if (!identity || identity==='0') return 0;
  const [digits,power]=identity.split('e'),scale=BigInt(power);
  if (scale>=0n) return Number(BigInt(digits)*10n**scale%360n);
  const unit=10n**(-scale);
  return Number(`${BigInt(digits)%(360n*unit)}e${power}`);
}
// Use a common decimal scale for placement: neither long authored turns nor
// decimal half steps should be rounded to binary before choosing a grid mark.
function scaledDegrees(...values) {
  const parts=values.map(value=>decimalIdentity(value).split('e'));
  const places=Math.max(0,...parts.map(([,power=0])=>-power));
  return [places,...parts.map(([digits,power=0])=>BigInt(digits)*10n**BigInt(places+Number(power)))];
}
export function stageIncrement(text) {
  const value=Number(String(text).trim().replace(',','.'));
  if (!decimalIdentity(text) || !(value>0 && value<=360)) return null;
  const [,step,limit]=scaledDegrees(text,360);
  return step<=limit ? value : null;
}
export function stagePlacement(original,offset,increment) {
  const [places,start,move,step,turn]=scaledDegrees(original,offset,increment,360);
  let angle=start+move;
  const ticks=[], degrees=n=>Number(`${n}e-${places}`);
  if(step) {
    angle=(angle+(angle<0n?-1n:1n)*(step/2n))/step*step;
    const minimum=turn/72n, spacing=(minimum+step-1n)/step*step;
    const low=angle-turn/2n;
    const first=(low+(low>0n?spacing-1n:0n))/spacing*spacing;
    for(let mark=first;mark<low+turn;mark+=spacing)ticks.push(degrees(mark-start));
  }
  function format(n){
    const digits=String(n<0n?-n:n).padStart(places+1,'0');
    const magnitude=places ? `${digits.slice(0,-places)}.${digits.slice(-places)}`.replace(/\.?0+$/,'') : digits;
    return (n<0n?'-':'')+magnitude;
  }
  // Keep the original absolute snap grid even when the expanded decimal
  // cannot fit the project's 512-character limit.
  let text=format(angle);
  if(text.length>512)text=format(angle%turn);
  // A tiny authored fraction can survive modulo. Only in this case use
  // the pointer's ten decimal places instead of expanding the fraction.
  if(text.length>512)text=String(Number(degrees(angle%turn).toFixed(10)));
  return {text,delta:degrees(angle-start),ticks};
}
export function numberValue(entry, spec) {
  if (!entry) return {error: 'Enter a value.'};
  const text = entry.text.trim();
  if (spec.optional && !text) return {omitted: true};
  if (!/^[+-]?(?:\d+(?:[.,]\d+)?|[.,]\d+)(?:e[+-]?\d+)?$/i.test(text)) return {error: 'Enter a complete number.'};
  const value = !entry.typed && entry.exact != null ? entry.exact : Number(text.replace(',', '.'));
  if (!Number.isFinite(value)) return {error: 'Enter a finite number.'};
  if (spec.type === 'integer' && !Number.isInteger(value)) return {error: 'Enter a whole number.'};
  if (spec.minimum != null && value < spec.minimum) return {error: `Too small. Minimum: ${spec.minimum}.`, correction: String(spec.minimum)};
  if (spec.maximum != null && value > spec.maximum) return {error: `Too large. Maximum: ${spec.maximum}.`, correction: String(spec.maximum)};
  return {value};
}

const id = () => globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random()}`;
const contextKey = options => options.variant === 'mixed' ? 'mixed' : ['variant', 'double_style', 'configuration', 'ratio_mode',
  'bearing_mode', 'fit', 'eccentric_design', 'hardware_mode'].map(key => options[key] ?? '').join('|');
const numeric = schema => [...schema.fields, ...schema.options.filter(f => f.type === 'number' || f.type === 'integer')];
export const CHAIN_FORMAT = 'ratiolab-stage-chain/1';
export function dropStage(order, source, gap) {
  const next = order.slice();
  const [item] = next.splice(source,1);
  next.splice(gap > source ? gap-1 : gap,0,item);
  return next;
}
const fingerprint = ({cursor,...state}) => JSON.stringify(state);
const stageLoads = ['input_torque','efficiency'];

// Each variant keeps its own dimensions. A load edit is shared by every
// editor, including the contexts restored by a subsequent variant switch.
function setStageLoad(editors,key,entry) {
  for (const editor of editors) {
    for (const [context,fields] of Object.entries(editor.contexts)) {
      if (context!=='mixed') fields[key]=entry;
    }
  }
}
function sheetsOnly(before,after) {
  const {component_sheets:oldSheets,...oldGeometry}=before;
  const {component_sheets:newSheets,...newGeometry}=after;
  return JSON.stringify(oldGeometry)===JSON.stringify(newGeometry) && JSON.stringify(oldSheets)!==JSON.stringify(newSheets);
}

function migrateDraft(state) {
  // Old recoveries could show different loads on each stage. The first
  // editor supplied the calculation, even when a later stage was selected.
  const first=state?.editors?.[0];
  if (state?.stages && first) {
    const fields=first.contexts[contextKey(first.options)];
    for (const key of stageLoads) {
      if (fields?.[key]) setStageLoad(state.editors,key,fields[key]);
    }
  }
  const worm = state?.families?.worm;
  if (!worm) return state;
  if (worm.options.io_scheme === 'reverse') worm.options.io_scheme = 'forward';
  delete worm.options.worm_static_friction;
  for (const entries of Object.values(worm.contexts)) delete entries.worm_static_friction;
  return state;
}

export class BrowserDocument extends EventTarget {
  constructor() {
    super();
    this.identity = id(); this.revision = 0; this.name = 'Untitled design';
    this.state = {family: 'parallel', families: {}};
    this.past = []; this.future = []; this.saved = fingerprint(this.state); this.coalesce = null;
  }
  get stages() { return this.state.stages; }
  get active() { return this.state.cursor ?? 0; }
  get family() { return this.stages?.[this.active].family ?? this.state.family; }
  get rpmEntry() { return this.state.rpm ?? this.entries?.input_rpm; }
  selectStage(index) {
    if (!this.stages?.[index]) return;
    this.barrier();
    this.state.cursor = index;
  }
  // The accepted source rows never contain display text. A separate editor
  // per instance holds incomplete fields and dormant variant contexts.
  acceptStages(result, schemas, cursor, remap = [], {opening=false, replace=-1} = {}) {
    const old = this.state;
    const rows = result.stages ?? [{family:result.family,parameters:result.values}];
    const editors = rows.map(({family,parameters},i)=>{
      const source = remap.indexOf(i);
      if (source >= 0 && i !== replace) {
        const draft = old.editors ? old.editors[source] : this.draft;
        if (draft) return clone(draft);
      }
      const temp = new BrowserDocument();
      temp.replace(family,schemas[i],parameters);
      return temp.draft;
    });
    const input = rows[0].parameters;
    const rpm = automatic(input.input_rpm ?? schemas[0].defaults.input_rpm,input[SOURCE_KEY]?.input_rpm);
    if(typeof rpm.source==='string')rpm.text=rpm.source;
    for (const key of stageLoads) {
      const value = input[key] ?? schemas[0].defaults[key];
      if (value == null) continue;
      const entry = automatic(value,input[SOURCE_KEY]?.[key]);
      if (typeof entry.source==='string') entry.text=entry.source;
      setStageLoad(editors,key,entry);
    }
    const state = {family:rows[0].family,families:opening ? {} : old.families};
    if (result.stages) Object.assign(state,{stages:clone(rows),editors,cursor,rpm});
    else {
      state.families = {...state.families,[result.family]:editors[0]};
      editors[0].contexts[contextKey(editors[0].options)].input_rpm = rpm;
    }
    for (const key of ['quality','component_sheets']) if (Object.keys(result[key] ?? {}).length) state[key]=clone(result[key]);
    if (opening) {
      this.identity=id(); ++this.revision; this.past=[]; this.future=[]; this.barrier();
      this.saved=fingerprint(state);
    } else this.checkpoint();
    this.state=state;
    this.changed();
  }
  stageValues(values, {includeDraft=true}={}) {
    const rows=clone(this.stages);
    for (const [key,value] of Object.entries(values)) {
      if (key===SOURCE_KEY) continue;
      const speed=key==='input_rpm';
      if (speed ? !this.state.rpm.typed : !includeDraft || !this.state.pending) continue;
      const target=rows[speed || stageLoads.includes(key) ? 0 : this.active].parameters;
      target[key]=value;
      const source=values[SOURCE_KEY]?.[key];
      if (source != null) (target[SOURCE_KEY] ??= {})[key]=source;
      else if (target[SOURCE_KEY]) {
        delete target[SOURCE_KEY][key];
        if (!Object.keys(target[SOURCE_KEY]).length) delete target[SOURCE_KEY];
      }
    }
    return rows;
  }
  syncStages(result) {
    this.state.stages=clone(result.stages);
    delete this.state.pending;
    if (result.component_sheets) this.state.component_sheets=clone(result.component_sheets);
  }
  get dirty() { return fingerprint(this.state) !== this.saved; }
  token() { return {identity: this.identity, revision: this.revision}; }
  matches(token) { return token.identity === this.identity && token.revision === this.revision; }
  barrier() { this.coalesce = null; }
  get draft() { return this.state.editors?.[this.active] ?? this.state.families[this.family]; }
  get entries() { return this.draft.contexts[contextKey(this.draft.options)]; }
  get mixed() { return this.family === 'planetary' && this.draft?.options.variant === 'mixed'; }
  get stageCount() {
    const count = Number(this.entries?.stage_count?.text);
    return Number.isInteger(count) && count >= 1 && count <= 4 ? count : 3;
  }
  activeOptions() {
    const options = {...this.draft.options};
    if (this.family !== 'planetary') return options;
    for (const key of Object.keys(options)) {
      if (key === 'variant') continue;
      const stage = key.match(/^(kind|link|body)([1-4])$/);
      if (this.mixed ? !stage || +stage[2] > this.stageCount || key === 'link1' : !!stage) delete options[key];
    }
    return options;
  }
  activeField(key) {
    if (!this.mixed) return true;
    const match = key.match(/^(module|sun|planet|planets|pinion|wheel|angle|spacing)([1-4])$/);
    if (!match) return ['stage_count','input_rpm','input_torque','efficiency','width','bore'].includes(key);
    const [,field,index] = match;
    if (+index > this.stageCount || key === 'spacing1') return false;
    const parallel = this.draft.options['kind'+index] === 'parallel';
    return !(parallel ? ['sun','planet','planets'] : ['pinion','wheel','angle']).includes(field);
  }
  checkpoint(key = null) {
    const now = performance.now();
    if (!key || this.coalesce?.key !== key || now - this.coalesce.time > 700) {
      this.past.push(clone(this.state)); if (this.past.length > 200) this.past.shift();
    }
    this.coalesce = key ? {key, time: now} : null;
    this.future = []; ++this.revision;
  }
  changed(sheetOnly = false) {
    const event = new Event('change');
    event.sheetOnly = sheetOnly;
    this.dispatchEvent(event);
  }
  ensure(schema, initial = {}) {
    let draft = this.draft;
    if (!draft) {
      draft = this.state.families[this.family] = {options: {}, contexts: {}};
      for (const f of schema.options) if (f.type !== 'number' && f.type !== 'integer') draft.options[f.key] = initial[f.key] ?? f.default;
    }
    // The catalog supplies the family's normal schema while the variant
    // schema is in flight. Never seed the example with those dimensions.
    if (this.mixed && !schema.fields.some(f=>f.key==='stage_count')) {
      draft.contexts.mixed ??= {};
      return draft;
    }
    if (this.family === 'planetary') {
      for (const f of schema.options) if (f.type === 'choice' || f.type === 'boolean') {
        draft.options[f.key] ??= initial[f.key] ?? f.default;
      }
    }
    reconcileConstruction(this.family, draft.options);
    const key = contextKey(draft.options);
    const entries = draft.contexts[key] ??= {};
    for (const f of numeric(schema)) {
      if (!Object.hasOwn(entries, f.key)) entries[f.key] = automatic(initial[f.key] ?? schema.defaults[f.key] ?? f.default, initial[SOURCE_KEY]?.[f.key]);
    }
    return draft;
  }
  selectModel(family, schema, options = {}, prepareEntries = () => {}) {
    if (this.stages?.length>1) return;
    if (!this.stages && family === this.family && Object.entries(options).every(([key,value])=>this.draft.options[key]===value)) return;
    this.checkpoint();
    if(this.stages) {
      const {families,quality,component_sheets}=this.state;
      this.state={family,families:{...families,[this.family]:this.draft},quality,component_sheets};
    }
    this.state.family = family; this.ensure(schema);
    this.switchOptions(options);
    prepareEntries(this.entries);
    this.changed();
  }
  selectFamily(family, schema) {
    this.checkpoint(); this.state.family = family; this.ensure(schema); this.changed();
  }
  applyProposal(schema, values) {
    const previous = clone(this.entries);
    const options = {};
    if (this.family === 'planetary') {
      for (const [key,value] of Object.entries(this.draft.options)) {
        if (/^(kind|link|body)[1-4]$/.test(key)) options[key] = value;
      }
    }
    for (const f of schema.options) if (f.type !== 'number' && f.type !== 'integer') {
      options[f.key] = values[f.key] ?? f.default;
    }
    const entries = {};
    for (const f of numeric(schema)) {
      if (!Object.hasOwn(values, f.key)) continue;
      const old = previous[f.key], parsed = numberValue(old, f);
      const source = values[SOURCE_KEY]?.[f.key];
      const oldSource = old?.typed && parsed.value === values[f.key]
        && decimalIdentity(old.text) !== decimalIdentity(String(parsed.value))
        ? old.text.trim().replace(',', '.') : old?.source;
      entries[f.key] = parsed.value === values[f.key] && JSON.stringify(oldSource) === JSON.stringify(source)
        ? old : automatic(values[f.key], source);
    }
    this.checkpoint();
    this.draft.options = options;
    this.draft.contexts[contextKey(options)] = entries;
    this.ensure(schema, values);
    this.changed();
  }
  setNumberEntry(key, entry) {
    if (this.stages && stageLoads.includes(key)) setStageLoad(this.state.editors,key,entry);
    else this.entries[key]=entry;
  }
  editNumber(key, text) {
    this.checkpoint(`${this.family}:${contextKey(this.draft.options)}:${key}`);
    if (this.stages && key==='input_rpm') {
      this.state.rpm={text,typed:true}; this.changed(); return;
    }
    if (this.stages) this.state.pending=true;
    this.setNumberEntry(key,{text,typed:true}); this.changed();
  }
  resolveEmptyFields(values) {
    for (const [key,text] of Object.entries(values)) this.setNumberEntry(key,{text,typed:true});
    ++this.revision;
    this.barrier();
    this.changed();
  }
  editOption(key, value) {
    this.editOptions({[key]: value});
  }
  editOptions(values) {
    this.checkpoint();
    if (this.stages) this.state.pending=true;
    this.switchOptions(values);
    this.changed();
  }
  switchOptions(values) {
    // Only ordinary variants share first-visit defaults, never mixed stages.
    const previous = this.mixed ? null : this.entries;
    Object.assign(this.draft.options, values);
    reconcileConstruction(this.family, this.draft.options);
    this.draft.contexts[contextKey(this.draft.options)] ??= this.mixed || !previous ? {} : clone(previous);
  }
  values(schema, linked = new Set()) {
    const values = this.activeOptions(), errors = {}, sources = {};
    for (const f of numeric(schema)) {
      if (f.inactive || !this.activeField(f.key)) continue;
      const global = this.stages && f.key==='input_rpm';
      const entry = global ? this.rpmEntry : this.entries[f.key];
      const result = numberValue(entry, global ? {...f,minimum:-100000,maximum:100000} : f);
      if (result.error && !linked.has(f.key)) errors[f.key] = result.error;
      else if (!result.omitted && !result.error) {
        values[f.key] = result.value;
        if (!entry.typed && entry.source !== undefined) sources[f.key]=clone(entry.source);
        else if (entry.typed && decimalIdentity(entry.text)!==decimalIdentity(String(result.value))) sources[f.key]=entry.text.trim().replace(',', '.');
      }
    }
    if (Object.keys(sources).length) values[SOURCE_KEY]=sources;
    return {values, errors};
  }
  normalize(values, schema) {
    // Called only for a matching successful generation. Equal typed values keep
    // all entered digits; only canonical linked/derived changes become automatic.
    for (const f of numeric(schema)) {
      if (!this.activeField(f.key)) continue;
      if (!Object.hasOwn(values, f.key)) continue;
      const old = this.entries[f.key], parsed = numberValue(old, f);
      if (parsed.error && old?.typed) continue;
      const source=values[SOURCE_KEY]?.[f.key];
      if (parsed.value !== values[f.key] || !old?.typed && JSON.stringify(old?.source)!==JSON.stringify(source)) {
        this.entries[f.key] = automatic(values[f.key],source);
      }
    }
  }
  undo() {
    if (!this.past.length) return false;
    const before = this.state;
    this.future.push(clone(before)); this.state = this.past.pop();
    ++this.revision; this.coalesce = null; this.changed(sheetsOnly(before,this.state)); return true;
  }
  redo() {
    if (!this.future.length) return false;
    const before = this.state;
    this.past.push(clone(before)); this.state = this.future.pop();
    ++this.revision; this.coalesce = null; this.changed(sheetsOnly(before,this.state)); return true;
  }
  replace(family, schema, values = {}, name = 'Untitled design', {recovery, quality, component_sheets} = {}) {
    this.identity = id(); ++this.revision; this.name = name;
    this.state = recovery ? migrateDraft(clone(recovery.state)) : {family, families: {}};
    if (!recovery && quality && Object.keys(quality).length) this.state.quality=clone(quality);
    if (!recovery && component_sheets && Object.keys(component_sheets).length) this.state.component_sheets=clone(component_sheets);
    if (!this.stages) this.ensure(schema, values);
    this.past = recovery?.undo ? [migrateDraft(clone(recovery.undo))] : []; this.future = []; this.coalesce = null;
    this.saved = recovery ? recovery.saved : fingerprint(this.state);
    if (recovery) {
      try { this.saved = fingerprint(migrateDraft(JSON.parse(this.saved))); }
      catch { /* An invalid saved fingerprint leaves the recovered draft dirty. */ }
    }
    this.changed();
  }
  setQuality(value) {
    if (!value || typeof value !== 'object' || Array.isArray(value) || Object.entries(value).some(([key,v]) => !['preview_mm','export_mm'].includes(key) || typeof v !== 'number' || !Number.isFinite(v) || v <= 0)) throw Error('Surface thresholds must be positive finite numbers in mm.');
    if (JSON.stringify(value)===JSON.stringify(this.state.quality || {})) return false;
    this.checkpoint();
    if (Object.keys(value).length) this.state.quality=clone(value); else delete this.state.quality;
    this.changed();return true;
  }
  setComponentSheets(value) {
    if (JSON.stringify(value)===JSON.stringify(this.state.component_sheets || {})) return false;
    this.checkpoint(); this.state.component_sheets=clone(value);
    this.changed(true);return true;
  }
  markSaved(name = this.name) { this.barrier(); this.name = name; this.saved = fingerprint(this.state); this.changed(); }
  recovery() { return {format: 'ratiolab-browser-recovery/1', name: this.name, state: clone(this.state), undo:clone(this.past.at(-1)), saved: this.saved, time: Date.now()}; }
}

const RECOVERY = 'ratiolab.web.recovery.v1', RECENT = 'ratiolab.web.recent.v1';
export const storage = {
  readRecovery() { try { const r = JSON.parse(localStorage.getItem(RECOVERY)); return r?.format === 'ratiolab-browser-recovery/1' && r.state?.family && r.state?.families && typeof r.saved === 'string' ? r : null; } catch { return null; } },
  writeRecovery(document) { try { if (document.dirty) localStorage.setItem(RECOVERY, JSON.stringify(document.recovery())); else localStorage.removeItem(RECOVERY); return true; } catch { return false; } },
  clearRecovery() { try { localStorage.removeItem(RECOVERY); } catch {} },
  recent() { try { const r = JSON.parse(localStorage.getItem(RECENT)); return Array.isArray(r) ? r.slice(0, 8).filter(x => ['solidcraft-riduttori/1',CHAIN_FORMAT].includes(x.project?.format)) : []; } catch { return []; } },
  remember(name, project) { try { const recent = this.recent().filter(x => x.name !== name); recent.unshift({name, project, time: Date.now()}); localStorage.setItem(RECENT, JSON.stringify(recent.slice(0, 8))); } catch {} },
};

export function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob), a = document.createElement('a');
  a.href = url; a.download = filename; a.hidden = true; document.body.append(a); a.click(); a.remove();
  // Browser download managers may read the object asynchronously.
  setTimeout(() => URL.revokeObjectURL(url), 60000);
}
