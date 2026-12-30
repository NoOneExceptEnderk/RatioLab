// SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
// SPDX-License-Identifier: GPL-3.0-only
// Exercise the actual app scheduler with delayed canonical worker responses.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import test from 'node:test';
import vm from 'node:vm';
import {webModules} from './webapp_modules.mjs';
import {fileURLToPath} from 'node:url';
const root=fileURLToPath(new URL('../',import.meta.url));
class Custom extends Event {constructor(type,{detail}={}){super(type);this.detail=detail;}}
globalThis.CustomEvent=Custom;
class Element extends EventTarget {
  constructor(id){super();this.id=id;this.value='';this.dataset={};this.style={setProperty(key,value){this[key]=value;}};this.disabled=false;this.hidden=false;this.className='';this.parentElement={};this.children=[];this.attributes={};}
  get nodeType(){return 1;}
  get childNodes(){return this.children;}
  get title(){return this.getAttribute('title');}
  set title(value){this.setAttribute('title',value);}
  append(...nodes){for(const node of nodes){node.parentElement=this;this.children.push(node);}}
  setAttribute(key,value){this.attributes[key]=String(value);}
  getAttribute(key){return this.attributes[key]??null;}
  matches(selector){return selector.split(',').includes('#'+this.id)||('noI18n' in this.dataset&&selector.includes('[data-no-i18n]'));}
  closest(selector){return this.matches(selector)?this:null;}
  getAnimations(){return [];}
  querySelectorAll(){return [];}
}
const nodes=new Map();const el=id=>{if(!nodes.has(id))nodes.set(id,new Element(id));return nodes.get(id);};
globalThis.document=Object.assign(new EventTarget(),{getElementById:el,createElement:()=>new Element(),
  createTextNode:data=>({nodeType:3,data}),querySelectorAll:()=>[],body:new Element(),documentElement:{},activeElement:null});
globalThis.localStorage={getItem:()=>null};
let nextFrame=0;globalThis.requestAnimationFrame=()=>++nextFrame;globalThis.cancelAnimationFrame=()=>{};
const {modules,load,resolve}=webModules(root);
for(const name of ['document','preferences','settings','controls','themes'])await load('./'+name+'.js');
const stub=values=>new vm.SyntheticModule(Object.keys(values),function(){for(const [key,value] of Object.entries(values))this.setExport(key,value);});
const languageURL=new URL('../webapp/ui-language.js',import.meta.url);
Object.assign(modules,{
  './engine-client.js':stub({EngineClient:class{}}),'./viewer.js':stub({ModelViewer:class extends EventTarget{}}),
  './tools.js':stub({initTools(){}}),'./model-catalog.js':stub({initModelCatalog(){},selectionSummary(){return '';}}),
  './choice-menu.js':stub({initChoiceMenus(){}}),
  './ui-language.js':new vm.SourceTextModule(fs.readFileSync(languageURL,'utf8'),{initializeImportMeta(meta){meta.url=languageURL.href;}})
});
let source=fs.readFileSync(root+'webapp/app.js','utf8').replace(/setup\(\);\s*$/,'');
source+=`\nrenderFields=()=>{};renderMetrics=()=>{};renderInspection=()=>{};applyFieldErrors=()=>{};
export {tick,editSpeed,commitRates,scrubPreviewPhase,doc,syncMotionControl,previewSpeed,commitSpeedPreview,cancelSpeedPreview,reverseInput,stepInput};
export function initialize(transport){
 startup=true;schema={fields:[{key:'input_rpm',label:'Input speed',default:60,minimum:-100000,maximum:100000},{key:'width',default:10}],options:[]};
 doc.replace('parallel',schema,{input_rpm:60,width:10,_decimal_inputs:{width:'10.00000000000000001'}});previousRevision=doc.revision;
 engine=transport;fatal=false;busy=false;generationRunning=false;schemaPending=false;analysisActive=false;
 clearTimeout(generationTimer);rateEditing=false;ratePending=false;rateCompletion=null;sliderRateQueued=false;speedSliderActive=false;speedSliderPreview=null;speedSliderKeyActive=false;
 poseCompletion=Promise.resolve();posePending=false;scrubTarget=null;scrubCompletion=null;
 design={family:'parallel',design_id:1,values:{input_rpm:60},motion:{supported:true,phase_radians_per_second:2*Math.PI,rates:{0:1},angular_rates:{},coordinates:[]},parts:[]};
 viewer={design,frames:[],render(){},applyFrame(frame){this.frames.push(frame);this.frame=frame;}};
 phase=0;lastTick=0;playing=true;validToken=doc.token();rememberSourceParameters();startup=false;
}
doc.addEventListener('change',onDocumentChange);
export function state(){return {phase,design,posePending,ratePending,rateEditing,viewer};}
export function slider(active){speedSliderActive=active;}
export function startControls(transport) {
  initSettings=()=>{};boot=()=>{};applyPreferences=()=>{};setup();initialize(transport);
  schema.family='parallel';
  schema.options=[{key:'variant',choices:[{value:'spur',label:'Spur teeth'},{value:'helical',label:'Helical teeth'}]}];
  catalog={families:[{key:'parallel',label:'Parallel shaft reducer'}]};
  schema.fields.push({key:'pinion',type:'integer'});
  doc.draft.options.variant='spur';design.values.variant='spur';design.analysis={};
  doc.ensure(schema,{input_rpm:60,pinion:20,width:10});
  viewer.selected=new Set();viewer.hidden=new Set([1]);viewer.isVisible=part=>!viewer.hidden.has(part.index);
  design.parts=[{index:0,name:'S1_Pinion',role:'gear'},{index:1,name:'Gear',role:'gear'}];
  syncMotionControl();syncPhaseControl();
}
export {languageUI,syncPhaseControl,makeField,renderComponentParts};
`;
const app=new vm.SourceTextModule(source);await app.link(resolve);await app.evaluate();const a=app.namespace;
const settle=()=>new Promise(resolve=>setImmediate(resolve));
const gates=[];let canonical={input_rpm:60};let designId=1;
const engine={request(method,payload){return new Promise(resolve=>gates.push({method,payload,resolve}));}};
function release(){const g=gates.shift();assert.ok(g);if(g.method==='pose')g.resolve({frames:[{phase:g.payload.phases[0],parts:[]}]});else{canonical={...canonical,...g.payload.rpm_patch};g.resolve({design_id:++designId,values:{...canonical},ports:[],buffers:[],motion:{supported:true,phase_radians_per_second:2*Math.PI,rates:{0:1},angular_rates:{},coordinates:[]}});}return g;}
a.initialize(engine);
assert.doesNotMatch(fs.readFileSync(root+'webapp/index.html','utf8'), /id="playback-speed"/);
assert.doesNotMatch(source,/playback-speed/);
// A 60 Hz display must no longer skip every alternate frame. No backlog when
// the worker takes longer than a frame, and no independent interpolated pose.
a.tick(100);assert.equal(gates.length,0);
a.tick(100+1000/60);assert.equal(gates.length,1);assert.equal(a.state().posePending,true);
a.tick(100+2000/60);assert.equal(gates.length,1);release();await settle();
a.tick(150);assert.equal(gates.length,1);release();await settle();
// 60 rpm advances exactly 0.05 turns in 50 ms, including the deferred frame.
assert.ok(Math.abs(a.state().phase-0.05*2*Math.PI)<1e-10);
assert.equal(a.state().viewer.frames.length,2);
// Rapid input retains the pointer position, accepts new revisions while a rate
// request is pending, and commits only the last queued value without geometry.
a.initialize(engine);a.slider(true);el('rpm-slider').value='2.345';
a.editSpeed(12);await settle();assert.equal(gates[0].method,'rates');
assert.ok(!Object.hasOwn(gates[0].payload,'rpm_sources'));
a.editSpeed(30);a.editSpeed(45);assert.equal(el('rpm-slider').disabled,false);assert.equal(el('rpm-slider').value,'2.345');
const draining=a.commitRates();release();await settle();assert.equal(gates.length,1);assert.equal(gates[0].payload.rpm_patch.input_rpm,45);
release();await draining;assert.equal(a.state().design.values.input_rpm,45);assert.equal(a.state().rateEditing,false);assert.equal(gates.length,0);
a.tick(performance.now()+1000/60);assert.equal(gates.length,1);release();await settle();
// A delayed phase reply must never overwrite the newest scrub target.
a.initialize(engine);el('phase-range').value=String(.5*180/Math.PI);const scrub=a.scrubPreviewPhase();await settle();
el('phase-range').value=String(1.5*180/Math.PI);a.scrubPreviewPhase();release();await settle();assert.equal(gates.length,1);assert.equal(gates[0].payload.phases[0],1.5);
el('phase-range').value=String(2.5*180/Math.PI);a.scrubPreviewPhase();release();await settle();assert.equal(gates[0].payload.phases[0],2.5);
release();await scrub;assert.equal(a.state().phase,2.5);assert.equal(gates.length,0);
// Returning a typed draft to the same RPM through the slider still confirms it.
a.initialize(engine);a.doc.editNumber('input_rpm','60');assert.equal(a.state().rateEditing,true);
a.editSpeed(60);const confirm=a.commitRates();await settle();assert.equal(gates[0].method,'rates');release();await confirm;
assert.equal(a.state().rateEditing,false);
// Dragging is presentation only until release, including on a moving model.
a.initialize(engine);el('rpm-slider').value='2.345';
const revision=a.doc.revision,history=a.doc.past.length;
for(const value of [12,30,45])a.previewSpeed(value);
assert.equal(el('motion-rpm').value,'45');assert.equal(a.doc.revision,revision);
assert.equal(a.state().design.values.input_rpm,60);assert.equal(gates.length,0);
a.syncMotionControl();assert.equal(el('motion-rpm').value,'45');
a.commitSpeedPreview();const released=a.commitRates();await settle();
assert.equal(gates.length,1);assert.equal(gates[0].payload.rpm_patch.input_rpm,45);
release();await released;assert.equal(a.doc.revision,revision+1);assert.equal(a.doc.past.length,history+1);
a.previewSpeed(-15);a.commitSpeedPreview();const secondDrag=a.commitRates();await settle();release();await secondDrag;
assert.equal(a.doc.past.length,history+2);
a.previewSpeed(100);a.cancelSpeedPreview();assert.equal(el('motion-rpm').value,'-15');assert.equal(a.doc.revision,revision+2);assert.equal(gates.length,0);
// The desktop thumb stays where it was released even when several distinct
// positions map to zero RPM. A subsequent numeric edit regains control.
a.initialize(engine);
const thumb=el('rpm-slider');
thumb.value='0.24';a.previewSpeed(0);a.commitSpeedPreview();
const atZero=a.commitRates();await settle();release();await atZero;
assert.equal(a.state().design.values.input_rpm,0);
assert.equal(Number(thumb.value),0.24);
const zeroRevision=a.doc.revision;
thumb.value='0.32';a.previewSpeed(0);a.commitSpeedPreview();a.syncMotionControl();
assert.equal(Number(thumb.value),0.32);
assert.equal(a.doc.revision,zeroRevision);assert.equal(gates.length,0);
a.doc.editNumber('input_rpm','-0,5');
const retyped=a.commitRates();await settle();release();await retyped;
assert.equal(Number(thumb.value),0.5);
assert.equal(Number(thumb.min),0);assert.equal(Number(thumb.max),1000);
a.initialize(engine);
a.doc.editNumber('input_rpm','-45,1234567890123456789');
const precise=a.commitRates();await settle();
assert.equal(gates[0].method,'rates');
assert.deepEqual(gates[0].payload.rpm_patch,{input_rpm:-45.1234567890123456789});
assert.deepEqual(gates[0].payload.rpm_sources,{input_rpm:'-45.1234567890123456789'});
release();await precise;
a.reverseInput();const opposite=a.commitRates();await settle();
assert.equal(gates[0].payload.rpm_sources.input_rpm,'45.1234567890123456789');
release();await opposite;
a.editSpeed(2500);const fast=a.commitRates();await settle();release();await fast;
assert.equal(Number(thumb.value),1000);assert.equal(el('motion-rpm').value,'2500');
a.reverseInput();const back=a.commitRates();await settle();release();await back;
assert.equal(a.state().design.values.input_rpm,-2500);assert.equal(Number(thumb.value),1000);
a.editSpeed(0);const rest=a.commitRates();await settle();release();await rest;
const restingRevision=a.doc.revision;
a.reverseInput();assert.equal(a.doc.revision,restingRevision);
a.stepInput(1);const step=a.commitRates();await settle();release();await step;
assert.equal(a.state().design.values.input_rpm,1);

// Keep the app's public snapshot, parameter buttons and phase updates live while
// the asynchronous catalog loads. Include false friends for opaque data.
globalThis.window=new EventTarget();
el('parameter-divider').parentElement=null;
let deliver;
globalThis.MutationObserver=class {
  constructor(callback){this.callback=callback;}
  observe(root,{attributeFilter}){
    deliver=(target,key)=>{if(attributeFilter.includes(key))this.callback([{type:'attributes',target,attributeName:key}]);};
  }
};
globalThis.fetch=async()=>({ok:true,json:async()=>({translations:{en:{},it:{
  'Reference phase · {arg0}°':'Fase · {arg0}°','Rack travel · {arg0} mm':'Corsa · {arg0} mm',
  '60 rpm':'altered rpm','37':'altered value','Pinion teeth':'Denti pignone','Gear':'Ingranaggio',
  'Increase {message0}':'Aumenta {message0}','Decrease {message0}':'Riduci {message0}',
  'Select component {arg0}':'Seleziona componente {arg0}','Hide component {arg0}':'Nascondi componente {arg0}',
  'Show component {arg0}':'Mostra componente {arg0}'
}}})});
const phaseRange=el('phase-range'),rpm=el('rpm-slider'),explosion=el('explosion'),parts=new Element();
explosion.setAttribute('aria-valuetext','37');
a.startControls(engine);
const parameter=a.makeField({key:'pinion',type:'integer',label:'Input pinion teeth'});
a.renderComponentParts(parts,false);
document.body.append(phaseRange,rpm,explosion,parameter,parts);
await settle();
const aria=node=>node.getAttribute('aria-label');
const descendants=node=>[node,...node.children.flatMap(descendants)];
const partNames=()=>descendants(parts).filter(n=>/^(select|show)-component-\d+$/.test(n.id)).map(aria);
const stepNames=()=>descendants(parameter).filter(n=>['+','−'].includes(n.textContent)).map(aria);
const beforeControls=structuredClone(a.doc.state);
await test('tool snapshot ignores the translated model chip',()=>{
  el('family-variant-chip').textContent='Riduttore ad assi paralleli / Denti dritti';
  assert.equal(globalThis.ratiolab.snapshot().modelLabel,'Parallel shaft reducer / Spur teeth');
});
await test('phase and rack changes localize only the phase slider value text',()=>{
  const value=node=>node.getAttribute('aria-valuetext');
  a.languageUI.setLanguage('it');
  assert.deepEqual([value(phaseRange),value(rpm),value(explosion)],['Fase · 0.0°','60 rpm','37']);
  const {design,viewer}=a.state();
  design.family='rack';viewer.frame={parts:[{index:1,matrix:{12:-12.125}}]};
  a.syncPhaseControl();deliver(phaseRange,'aria-valuetext');
  assert.equal(value(phaseRange),'Corsa · -12.125 mm');
  a.languageUI.setLanguage('en');
  assert.equal(value(phaseRange),'Rack travel · -12.125 mm');
  assert.equal(phaseRange.value,'0');
});
await test('parameter names localize inside actions and component identifiers stay opaque',()=>{
  a.languageUI.setLanguage('it');
  assert.deepEqual(stepNames(),['Aumenta Denti pignone','Riduci Denti pignone']);
  assert.deepEqual(partNames(),['Seleziona componente S1_Pinion','Nascondi componente S1_Pinion',
    'Seleziona componente Gear','Mostra componente Gear']);
  a.languageUI.setLanguage('en');
  assert.deepEqual(stepNames(),['Increase Pinion teeth','Decrease Pinion teeth']);
  assert.deepEqual(partNames(),['Select component S1_Pinion','Hide component S1_Pinion','Select component Gear','Show component Gear']);
  assert.deepEqual(a.doc.state,beforeControls);
});
await test('component tooltips retain identifiers that are also catalog words',()=>{
  a.languageUI.setLanguage('it');
  assert.deepEqual(descendants(parts).filter(n=>n.className==='component-name').map(n=>n.title),['S1_Pinion','Gear']);
});
console.log('Motion cadence, bounded rate queue and latest scrub checks passed.');
