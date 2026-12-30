// SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
// SPDX-License-Identifier: GPL-3.0-only
// Actual document and app actions with DOM/transport doubles; no browser claim.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import {webModules} from './webapp_modules.mjs';
import {fileURLToPath} from 'node:url';
const root=fileURLToPath(new URL('../',import.meta.url));
const fixture=JSON.parse(fs.readFileSync(0,'utf8'));
class Custom extends Event {constructor(type,{detail}={}){super(type);this.detail=detail;}}
globalThis.CustomEvent=Custom;
class Element extends EventTarget {
  constructor(tag='div'){super();this.tagName=tag.toUpperCase();this.type='text';this.childNodes=[];this.dataset={};this.attributes={};this.value='';this.style={setProperty(key,value){this[key]=value;}};this.hidden=false;this.disabled=false;this.open=false;}
  get nodeType(){return 1;}
  get children(){return this.childNodes.filter(node=>node.nodeType===1);}
  get firstChild(){return this.childNodes[0];}
  get lastChild(){return this.childNodes.at(-1);}
  contains(node){return this===node||this.children.some(child=>child.contains(node));}
  get textContent(){return this.childNodes.map(node=>node.nodeType===3?node.data:node.textContent).join('');}
  set textContent(value){this.replaceChildren();if(value!=null&&value!=='')this.append(String(value));}
  getAttribute(k){return this.attributes[k]??null;}
  matches(selector){return selector.split(',').includes('#'+this.id)||('noI18n' in this.dataset&&selector.includes('[data-no-i18n]'));}
  closest(selector){return this.matches(selector)?this:this.parentElement?.closest(selector)??null;}
  append(...nodes){
    for(const value of nodes){
      const node=typeof value==='string'?{nodeType:3,data:value}:value;
      node.parentElement=this;
      this.childNodes.push(node);
    }
  }
  replaceChildren(...nodes){for(const node of this.childNodes)node.parentElement=null;this.childNodes=[];this.append(...nodes);}
  setAttribute(k,v){this.attributes[k]=v;}
  getAnimations(){return [];}
  focus(){document.activeElement=this;}
  querySelector(selector){
    if(selector==='.component-inspector')return this.children.find(child=>child.className==='component-inspector')??null;
    return new Element();
  }
  querySelectorAll(){return [];}
  showModal(){this.open=true;}
  close(){this.open=false;}
  click(){if(!this.disabled)this.dispatchEvent(new Event('click'));}
}
const nodes=new Map();
const el=id=>{if(!nodes.has(id))nodes.set(id,Object.assign(new Element(),{id}));return nodes.get(id);};
const pageTitle=fs.readFileSync(root+'webapp/index.html','utf8').match(/<title>(.*?)<\/title>/)[1];
const makeDocument=()=>Object.assign(new EventTarget(),{title:pageTitle,getElementById:el,createElement:tag=>new Element(tag),querySelectorAll:()=>[],activeElement:el('motion-rpm')});
globalThis.document=makeDocument();
globalThis.requestAnimationFrame=()=>{throw Error('Document confirmation must not wait on animation frames');};
globalThis.cancelAnimationFrame=()=>{};
const localValues=new Map();
globalThis.localStorage={getItem:key=>localValues.get(key)??null,setItem:(key,value)=>localValues.set(key,String(value)),removeItem:key=>localValues.delete(key)};
const documentModule=new vm.SourceTextModule(fs.readFileSync(root+'webapp/document.js','utf8'));
await documentModule.link(()=>{throw Error('Unexpected document dependency');});await documentModule.evaluate();
const graph=webModules(root);
const preferencesModule=await graph.load('./preferences.js');
for(const name of ['settings','controls','themes'])await graph.load('./'+name+'.js');
const downloads=[];
let recoveryClears=0,recoveryWrites=0;
const exports={...documentModule.namespace,storage:{...documentModule.namespace.storage,writeRecovery:()=>{++recoveryWrites;return true;},clearRecovery(){++recoveryClears;}},downloadBlob:(blob,name)=>downloads.push({blob,name})};
const documentImport=new vm.SyntheticModule(Object.keys(exports),function(){for(const [k,v]of Object.entries(exports))this.setExport(k,v);});
const dependency=(name,value)=>new vm.SyntheticModule([name],function(){this.setExport(name,value);});
const dependencies={'./preferences.js':preferencesModule,'./document.js':documentImport,'./engine-client.js':dependency('EngineClient',class{}),'./viewer.js':dependency('ModelViewer',class extends EventTarget{render(){}}),'./tools.js':dependency('initTools',()=>{})};
const languageURL=new URL('../webapp/ui-language.js',import.meta.url);
const languageModule=new vm.SourceTextModule(fs.readFileSync(languageURL,'utf8'),{initializeImportMeta(meta){meta.url=languageURL.href;}});
await languageModule.link(()=>{}); await languageModule.evaluate();
dependencies['./ui-language.js']=languageModule;

dependencies['./model-catalog.js']=new vm.SyntheticModule(['initModelCatalog','selectionSummary'],function(){this.setExport('initModelCatalog',()=>{});this.setExport('selectionSummary',()=> '');});
dependencies['./choice-menu.js']=dependency('initChoiceMenus',()=>({close(){}}));

let source=fs.readFileSync(root+'webapp/app.js','utf8').replace(/setup\(\);\s*$/,'');
// Avoid renderer/startup work while retaining the actual document action,
// precision/normalization, lease checks, dialogs, and keyboard handlers.
source+=`\nexport const inspectComponents=renderInspection;
export {viewer};
renderFields=()=>{}; renderMetrics=()=>{}; renderInspection=()=>{}; updateFamilyHeader=()=>{}; syncMotionControl=()=>{};
export function startInterface(language){preferences.language=language;initSettings=()=>{};boot=()=>{};setup();}
export {doc,saveProject,runExport,exportDialog,newDocument,openProject,protectChanges,commitRates,currentValid,documentActionReady,previewSpeed,applyEccentricPreset,schemaParameters,recoverDocument,boot,generateCurrent};
export function initialize(testSchema,values,transport,testFamily='parallel') {
  startup=true; recovery=null; errors={};fields.clear();schema=structuredClone(testSchema); catalog={project_format:'solidcraft-riduttori/1',families:[{key:testFamily,...schema}]};
  doc.replace(testFamily,schema,values); engine=transport; fatal=false; busy=false; actionConfirmation=false; analysisActive=false;
  generationRunning=false; schemaPending=false; rateEditing=false; rateSource=null; ratePending=false; rateCompletion=null;
  speedSliderPreview=null; speedSliderActive=false; speedSliderKeyActive=false;
  poseCompletion=Promise.resolve(); phase=1.234; operationSerial=10; previousRevision=doc.revision;
  design={family:testFamily,design_id:7,values:structuredClone(values),motion:{supported:true},parts:[{index:0}],triangle_count:1,buffers:[new ArrayBuffer(12)]};
  viewer={design,selected:new Set([0]),hidden:new Set(),frame:{parts:[]},applyFrame(frame){this.frame=frame;},render(){},clear(){},setSelection(indices){this.selected=new Set(indices);},setDesign(next){this.design=next;},captureNominal:async()=>new Uint8Array([1])};
  nominalFrame={parts:[]}; playing=true; validToken=doc.token(); rememberSourceParameters(); scheduled=[]; startup=false;
}
doc.addEventListener('change',onDocumentChange);
export function testState(){return {design,phase,playing,ratePending,rateEditing,busy,actionConfirmation,operation:operationSerial};}
export function setPoseWait(promise){poseCompletion=promise;}
export function setRecovery(value){recovery=value;updateActions();}
export function pendingRecovery(){return recovery;}
export function setAnalysis(value){analysisActive=value;}
export function replaceSource(){design={...design};}
export {commitStages};
export function preparePair(){
  startup=true;
  const stages=[2,3].map(module=>({family:'parallel',angle:0,parameters:{...design.values,module}}));
  design={...design,family:'stage_chain',stages};
  doc.acceptStages({stages,component_sheets:{company:{name:'A'}}},[schema,schema],1);
  previousRevision=doc.revision;validToken=doc.token();rememberSourceParameters();startup=false;
}
export function observeNumericField(key){
  const field={input:document.createElement('input'),feedback:document.createElement('div'),correction:document.createElement('button'),spec:schema.fields.find(f=>f.key===key)};
  field.feedback.parentElement=document.createElement('div');
  fields.set(key,field);return field;
}
let scheduled=[]; export function scheduledGenerations(){return scheduled;}
refreshSchema=async()=>true; scheduleGeneration=delay=>scheduled.push(delay);
`;
async function loadApp(){
  const app=new vm.SourceTextModule(source);
  await app.link(path=>dependencies[path]??graph.resolve(path));await app.evaluate();
  return app.namespace;
}
let a=await loadApp();
const defer=()=>{let resolve,reject;const promise=new Promise((yes,no)=>{resolve=yes;reject=no;});return {promise,resolve,reject};};
const settle=()=>new Promise(resolve=>setImmediate(resolve));
let calls=[],rateGate=null,exportGate=null,qualityGate=null,generateGate=null,generateError=null,canonical;
const engine={failure:null,cancel(){},async request(method,payload){
  calls.push({method,payload:structuredClone(payload)});
  if(method==='catalog')return {project_format:'solidcraft-riduttori/1',families:[{...fixture.schema,key:'parallel'}]};
  if(method==='schema')return fixture.schema;
  if(method==='pose')return {frames:[{parts:[]}]};
  if(method==='generate'||method==='import_project'){
    const parameters=method==='generate'?payload.parameters:payload.project.parameters;
    if(method==='import_project'&&!(parameters.module>0))throw Error('Invalid canonical module');
    if(generateGate)await generateGate.promise;
    if(generateError)throw generateError;
    return {family:'parallel',design_id:99,values:parameters,triangle_count:1,parts:[],buffers:[],motion:{supported:false,message:'fixture'}};
  }
  if(method==='rates'){
    const values={...canonical,...payload.rpm_patch};
    if(rateGate)await rateGate.promise;
    canonical=values;return {design_id:payload.design_id,values,ports:[],buffers:[],motion:{supported:true}};
  }
  if(method==='export'){
    const project={format:'solidcraft-riduttori/1',family:'parallel',parameters:structuredClone(canonical)};
    if(exportGate)await exportGate.promise;
    const bytes=new TextEncoder().encode(JSON.stringify(project));
    return {buffer:0,buffers:[bytes],mime:'application/json',name:'export.json',bytes:bytes.length};
  }
  if(method==='quality'){if(qualityGate)await qualityGate.promise;return {design_id:payload.design_id+1,quality:payload.quality,buffers_retained:true,buffers:[]};}
  throw Error('Unexpected request '+method);
}};
function reset(){calls=[];downloads.length=0;localValues.clear();rateGate=exportGate=qualityGate=generateGate=generateError=null;canonical=structuredClone(fixture.values);el('app-dialog').close();a.initialize(fixture.schema,fixture.values,engine);}
function edit(text){a.doc.editNumber('input_rpm',text);}
function choose(label){const button=el('dialog-actions').children.find(b=>b.textContent===label);assert.ok(button,`Missing action ${label}`);assert.equal(button.disabled,false);button.click();}
async function downloaded(){assert.equal(downloads.length,1);return JSON.parse(await downloads[0].blob.text());}

// Complete exact text commits before project snapshot, with no mesh replacement,
// phase change, extra undo checkpoint or second blur-triggered rates request.
reset();const initial=a.testState().design,mesh=initial.buffers;edit('31,1234567890123');const history=a.doc.past.length;
assert.equal(a.documentActionReady(),true);const blur=a.commitRates();const save=a.saveProject();
assert.equal(await save,true);await blur;
assert.deepEqual(calls.map(c=>c.method),['rates','export']);assert.equal(calls[0].payload.phase,1.234);
assert.equal((await downloaded()).parameters.input_rpm,31.1234567890123);
assert.equal(a.doc.entries.input_rpm.text,'31,1234567890123');assert.equal(a.doc.past.length,history);
assert.equal(a.testState().design,initial);assert.equal(initial.buffers,mesh);assert.equal(a.doc.dirty,false);
assert.equal(a.testState().phase,1.234);assert.equal(a.testState().playing,true);

// Repairing an incomplete speed to its accepted value still commits the rate.
reset();edit('-');assert.equal(el('preview-error').hidden,false);
assert.equal(el('export-document').disabled,true);assert.equal(el('export-document').dataset.blocked,'true');
edit(String(fixture.values.input_rpm));assert.equal(await a.commitRates(),true);
assert.deepEqual(calls.map(c=>c.method),['rates']);
assert.equal(a.currentValid(),true);assert.equal(el('preview-error').hidden,true);
assert.equal(el('export-document').disabled,false);assert.equal(el('export-document').dataset.blocked,'false');

// Incomplete text stays visible and blocks every source download path.
reset();edit('-');const validRate=a.testState().design.values.input_rpm;
assert.equal(await a.saveProject(),false);assert.equal(await a.runExport('stl'),false);await a.exportDialog();
assert.equal(a.doc.entries.input_rpm.text,'-');assert.equal(a.testState().design.values.input_rpm,validRate);
assert.equal(a.testState().playing,true);assert.equal(a.testState().phase,1.234);
assert.equal(a.doc.dirty,true);assert.equal(downloads.length,0);assert.deepEqual(calls,[]);assert.equal(el('app-dialog').open,false);

// Export dialog itself confirms RPM, and selected geometry uses that snapshot.
reset();edit('45,1234567890123');const dialog=a.exportDialog();await settle();assert.equal(calls[0].method,'rates');
const body=el('dialog-body').children[0];const format=body.children[0].children[1];format.value='stl';const scope=body.children.flatMap(group=>group.children).find(field=>field.id==='export-scope');assert.equal(scope.value,'all');scope.value='selected';scope.dispatchEvent(new Event('change'));
choose('Download export');await dialog;assert.deepEqual(calls.map(c=>c.method),['rates','export']);
assert.deepEqual(calls[1].payload.indices,[0]);assert.equal((await downloaded()).parameters.input_rpm,45.1234567890123);

// Empty/stale subsets are never silently expanded to the whole model.
reset();assert.equal(await a.runExport('stl',[]),false);assert.deepEqual(calls,[]);
assert.equal(await a.runExport('step',[99]),false);assert.deepEqual(calls,[]);
assert.equal(await a.runExport('project',[0]),false);assert.deepEqual(calls,[]);
reset();const allDialog=a.exportDialog();await settle();choose('Download export');await allDialog;
assert.equal(Object.hasOwn(calls.at(-1).payload,'indices'),false);
reset();const staleDialog=a.exportDialog();await settle();
const staleScope=el('dialog-body').children[0].children.flatMap(group=>group.children).find(field=>field.id==='export-scope');staleScope.value='selected';staleScope.dispatchEvent(new Event('change'));
a.testState().design.parts=[];choose('Download export');await staleDialog;assert.equal(downloads.length,0);
reset();const cancelledDialog=a.exportDialog();await settle();choose('Cancel');await cancelledDialog;
assert.equal(downloads.length,0);assert.deepEqual(calls,[]);

// A second edit while the old pose drains cannot bless the earlier parsed rate
// under the new revision. A later explicit Save retries the retained text.
reset();edit('12');const pose=defer();a.setPoseWait(pose.promise);const pending=a.saveProject();await settle();edit('34,1234567890123');pose.resolve();
assert.equal(await pending,false);assert.deepEqual(calls,[]);assert.equal(downloads.length,0);
assert.equal(a.doc.entries.input_rpm.text,'34,1234567890123');assert.equal(a.testState().ratePending,false);
assert.equal(await a.saveProject(),true);assert.equal((await downloaded()).parameters.input_rpm,34.1234567890123);

// Edits during rates RPC cannot download or overwrite newer typed drafts.
reset();edit('12');rateGate=defer();const pendingRateSave=a.saveProject();await settle();edit('56,1234567890123');rateGate.resolve();
assert.equal(await pendingRateSave,false);assert.equal(downloads.length,0);assert.equal(a.doc.entries.input_rpm.text,'56,1234567890123');
rateGate=null;assert.equal(await a.saveProject(),true);assert.equal((await downloaded()).parameters.input_rpm,56.1234567890123);

// A stale export must not mark a newer document/revision or source as saved.
for(const mutate of [()=>edit('77'),()=>a.doc.replace('parallel',fixture.schema,fixture.values,'Another document'),()=>a.replaceSource()]){
  reset();edit('42');exportGate=defer();const save=a.saveProject();await settle();assert.equal(a.testState().busy,true);mutate();exportGate.resolve();
  assert.equal(await save,false);assert.equal(downloads.length,0);assert.equal(a.testState().busy,false);
}
reset();a.setAnalysis(true);assert.equal(await a.saveProject(),false);assert.equal(await a.runExport('stl'),false);assert.deepEqual(calls,[]);
reset();exportGate=defer();const firstSave=a.saveProject(),duplicateSave=a.saveProject();await settle();
assert.equal(await duplicateSave,false);assert.deepEqual(calls.map(c=>c.method),['export']);exportGate.resolve();assert.equal(await firstSave,true);assert.equal(downloads.length,1);
reset();edit('38');rateGate=defer();const analyzedSave=a.saveProject();await settle();a.setAnalysis(true);rateGate.resolve();assert.equal(await analyzedSave,false);assert.equal(downloads.length,0);

// New uses the same dirty Cancel/Discard/Save flow, including complete pending
// rates. Alt+N avoids the browser new-window binding; Save supports Ctrl/Cmd.
const controller=new graph.modules['./controls.js'].namespace.ShortcutController({preferences:structuredClone(preferencesModule.namespace.DEFAULTS),blocked:()=>el('app-dialog').open,viewport:()=>false,changed(){},run:command=>{if(command==='save')a.saveProject();else if(command==='save-as')a.saveProject({saveAs:true});else if(command==='undo')a.doc.undo();else if(command==='redo')a.doc.redo();else if(command==='new')a.newDocument();}});
function key(key,{shift=false,meta=false,target=new Element()}={}){let prevented=false;controller.keydown({key,altKey:key==='n',ctrlKey:key!=='n'&&!meta,metaKey:key!=='n'&&meta,shiftKey:shift,target,preventDefault(){prevented=true;},stopImmediatePropagation(){}});return prevented;}
reset();edit('23');const identity=a.doc.identity;assert.equal(key('n'),true);await settle();choose('Cancel');await settle();assert.equal(a.doc.identity,identity);assert.equal(a.doc.entries.input_rpm.text,'23');
assert.equal(key('n',{meta:true}),true);await settle();choose('Discard changes');await settle();assert.notEqual(a.doc.identity,identity);assert.equal(downloads.length,0);
reset();edit('24,1234567890123');const beforeSaveNew=a.doc.identity;key('n');await settle();choose('Save project');await settle();assert.notEqual(a.doc.identity,beforeSaveNew);assert.equal((await downloaded()).parameters.input_rpm,24.1234567890123);
reset();edit('25');key('s',{shift:true,meta:true});await settle();assert.equal(el('dialog-title').textContent,'Save project as');
el('dialog-body').children[0].children[1].value='Exact speed';choose('Save');await settle();assert.equal(downloads[0].name,'Exact speed.config.json');assert.equal((await downloaded()).parameters.input_rpm,25);
reset();edit('27');const cancelledSave=a.saveProject({saveAs:true});await settle();choose('Cancel');assert.equal(await cancelledSave,false);
assert.equal(downloads.length,0);assert.equal(a.doc.dirty,true);assert.equal(a.doc.entries.input_rpm.text,'27');
reset();edit('-');const blockedNew=a.newDocument();await settle();assert.equal(el('dialog-actions').children.find(b=>b.textContent==='Save project').disabled,true);choose('Cancel');await blockedNew;
reset();edit('26');const undoRevision=a.doc.revision;const input=new Element('input');assert.equal(key('z',{target:input}),false);assert.equal(a.doc.revision,undoRevision);
assert.equal(key('z'),true);assert.equal(a.doc.revision,undoRevision+1);
el('app-dialog').showModal();assert.equal(key('n'),false);assert.equal(key('s'),false);el('app-dialog').close();

// Failed Open preserves raw draft/history and requests retained-source recovery.
reset();edit('-');const beforeOpen={identity:a.doc.identity,state:structuredClone(a.doc.state),past:structuredClone(a.doc.past)};
const opening=a.openProject({format:'solidcraft-riduttori/1',family:'parallel',parameters:{module:-1}},'Bad.json');await settle();choose('Discard changes');await settle();
assert.equal(el('dialog-title').textContent,'Project could not be opened');choose('Close');assert.equal(await opening,false);
assert.equal(a.doc.identity,beforeOpen.identity);assert.deepEqual(a.doc.state,beforeOpen.state);assert.deepEqual(a.doc.past,beforeOpen.past);
assert.deepEqual(a.scheduledGenerations(),[0]);
// Explicit Save confirms a pending graphical slider value before choosing the
// export snapshot, even if the pointer has not been released yet.
reset();const previewRevision=a.doc.revision;a.previewSpeed(321);
assert.equal(a.doc.revision,previewRevision);assert.equal(a.testState().design.values.input_rpm,fixture.values.input_rpm);
assert.equal(await a.saveProject(),true);assert.equal((await downloaded()).parameters.input_rpm,321);
// An export-only quality edit retains source buffers for future context restore,
// selection and the exact phase. No mechanical generation/rates RPC is needed.
globalThis.requestAnimationFrame=()=>1;
reset();const qualitySource=a.testState().design,qualityBuffers=qualitySource.buffers;
const qualityRaw=structuredClone(a.doc.entries);
a.doc.setQuality({export_mm:.005});await settle();
assert.equal(a.currentValid(),true);assert.equal(a.testState().design.buffers,qualityBuffers);
assert.equal(a.testState().design.parts,qualitySource.parts);assert.equal(a.testState().phase,1.234);
assert.deepEqual(a.doc.entries,qualityRaw);assert.deepEqual(calls.map(c=>c.method),['quality']);
// Undo back to an accepted precise source reuses its representation. The old
// invalid-field diagnostic must clear; Redo to the incomplete draft must still
// block export and display that diagnostic again.
reset();const preciseValues={...fixture.values,_decimal_inputs:{module:'2.00000000000000000001'}};
a.initialize(fixture.schema,preciseValues,engine);
const preciseSource=a.testState().design,preciseEntries=structuredClone(a.doc.entries);
const moduleField=a.observeNumericField('module');
a.doc.editNumber('module','-');await settle();await a.generateCurrent();
assert.equal(moduleField.input.attributes['aria-invalid'],'true');
assert.equal(moduleField.feedback.parentElement.hidden,false);assert.equal(a.currentValid(),false);
assert(a.doc.undo());await settle();
assert.equal(a.currentValid(),true);assert.deepEqual(a.doc.entries,preciseEntries);
assert.equal(moduleField.input.attributes['aria-invalid'],'false');
assert.equal(moduleField.feedback.textContent,'');assert.equal(moduleField.feedback.parentElement.hidden,true);
assert.equal(a.doc.values(fixture.schema).values._decimal_inputs.module,'2.00000000000000000001');
assert.equal(a.testState().design.buffers,preciseSource.buffers);
assert.equal(a.testState().design.parts,preciseSource.parts);
assert.deepEqual(calls.map(c=>c.method),['quality']);
assert(a.doc.redo());await settle();await a.generateCurrent();
assert.equal(moduleField.input.attributes['aria-invalid'],'true');
assert.equal(moduleField.feedback.parentElement.hidden,false);assert.equal(a.currentValid(),false);
// A late quality reply cannot overwrite a newer mechanical edit.
reset();qualityGate=defer();const beforeQuality=a.testState().design;
a.doc.setQuality({export_mm:.005});await settle();a.doc.editNumber('module','3');qualityGate.resolve();await settle();
assert.equal(a.testState().design,beforeQuality);assert.equal(a.doc.entries.module.text,'3');assert.equal(a.currentValid(),false);
// A preset is an explicit one-step edit; unrelated precision and dimensions
// survive the construction-context switch, and unavailable proposals do nothing.
const presetSchema=structuredClone(fixture.schema);
presetSchema.fields.push(...['input_shaft','bore','width'].map(key=>({key,type:'number',default:10,minimum:0,maximum:100})));
presetSchema.options.push({key:'eccentric_design',type:'choice',default:'integral',choices:[{value:'integral'},{value:'keyed_shaft'}]});
a.initialize(presetSchema,{...fixture.values,input_shaft:4,bore:18,width:10},engine,'cycloidal');
a.doc.editNumber('width','10.1234567890123');
const prior=structuredClone(a.doc.state),presetPast=a.doc.past.length;
a.applyEccentricPreset({available:false,parameters:{eccentric_design:'keyed_shaft',input_shaft:12}});
assert.deepEqual(a.doc.state,prior);assert.equal(a.doc.past.length,presetPast);
a.applyEccentricPreset({available:true,parameters:{eccentric_design:'keyed_shaft',input_shaft:6}});
assert.equal(a.doc.draft.options.eccentric_design,'keyed_shaft');assert.equal(a.doc.entries.input_shaft.exact,6);
assert.equal(a.doc.entries.width.text,'10.1234567890123');assert.equal(a.doc.entries.bore.exact,18);
assert.equal(a.doc.past.length,presetPast+1);assert(a.doc.undo());assert.deepEqual(a.doc.state,prior);
assert.equal(a.schemaParameters().parameters.width,10.1234567890123);
assert.equal(a.schemaParameters().parameters.bore,18);assert.equal(a.schemaParameters().incomplete,false);
a.doc.editNumber('bore','-');assert.equal(a.schemaParameters().incomplete,true);
// Startup opens the actual modal. Deferring through Cancel, Escape or X keeps
// the source record, current document and the Project recovery action intact.
reset();edit('-');const draft=a.doc.recovery();draft.name='Deferred draft';
for(const close of ['Cancel','Escape','Close']) {
  reset();a.setRecovery(draft);const current=structuredClone(a.doc.state);
  const writes=recoveryWrites,clears=recoveryClears;
  const popup=close==='Cancel' ? a.boot() : a.recoverDocument();await settle();
  assert.equal(el('app-dialog').open,true);
  assert.equal(el('dialog-title').textContent,'Recover an unsaved design');
  if(close==='Cancel')choose('Cancel');
  else if(close==='Escape')el('app-dialog').dispatchEvent(new Event('cancel',{cancelable:true}));
  else el('dialog-close').onclick();
  await popup;assert.equal(el('app-dialog').open,false);
  assert.deepEqual(a.doc.state,current);assert.equal(a.pendingRecovery(),draft);
  assert.equal(el('recover-document').hidden,false);
  assert.equal(recoveryClears,clears);assert.equal(recoveryWrites,writes);
}
reset();a.setRecovery(draft);const restoring=a.recoverDocument();choose('Restore draft');await restoring;
assert.equal(a.doc.name,'Deferred draft');assert.equal(a.doc.entries.input_rpm.text,'-');
assert.equal(a.doc.dirty,true);assert.equal(a.pendingRecovery(),null);
assert.equal(el('recover-document').hidden,true);
reset();a.setRecovery(draft);const currentBeforeDismiss=structuredClone(a.doc.state),clears=recoveryClears;
const dismissing=a.recoverDocument();choose('Discard recovery');await dismissing;
assert.deepEqual(a.doc.state,currentBeforeDismiss);assert.equal(a.pendingRecovery(),null);
assert.equal(recoveryClears,clears+1);assert.equal(el('recover-document').hidden,true);
reset();await a.boot();assert.equal(el('app-dialog').open,false);
// Actual generation catch and EngineError preserve producer fields regardless
// of prose/language; clearing, undo and late-result ownership remain unchanged.
const client=await graph.load('./engine-client.js');
for(const message of ['unrelated words','eccentric bore: testo italiano','任意文字']) {
  reset();const source=a.testState().design;
  const first=a.observeNumericField('module'),second=a.observeNumericField('width'),other=a.observeNumericField('bore');
  generateError=new client.namespace.EngineError({code:'invalid_geometry',kind:'geometry',constraint:'test.rule',fields:['module','width'],message,remedy:'Change the dimensions.',limits:{}});
  a.doc.editNumber('module','3');await settle();await a.generateCurrent();
  assert.equal(a.testState().design,source);assert.equal(a.currentValid(),false);
  for(const field of [first,second]) {
    assert.equal(field.input.attributes['aria-invalid'],'true');
    assert.equal(field.feedback.textContent,message+'\nChange the dimensions.');
  }
  assert.equal(other.input.attributes['aria-invalid'],'false');
  assert(a.doc.undo());await settle();generateError=null;await a.generateCurrent();assert.equal(a.currentValid(),true);
  for(const field of [first,second])assert.equal(field.feedback.parentElement.hidden,true);
}
reset();const stale=a.observeNumericField('module');generateGate=defer();
generateError=new client.namespace.EngineError({code:'invalid_geometry',fields:['module'],message:'old error'});
a.doc.editNumber('module','3');await settle();const oldGeneration=a.generateCurrent();
a.doc.editNumber('module','4');generateGate.resolve();await oldGeneration;
assert.equal(stale.feedback.parentElement.hidden,true);assert.equal(a.doc.entries.module.text,'4');
reset();const unassigned=a.observeNumericField('bore');
generateError=new client.namespace.EngineError({code:'internal_error',kind:'internal',message:'bore: equally spaced eccentric'});
a.doc.editNumber('module','3');await settle();await a.generateCurrent();
assert.equal(unassigned.input.attributes['aria-invalid'],'false');
reset();const shortField=a.observeNumericField('module');
generateError=new client.namespace.EngineError({code:'invalid_geometry',fields:['module'],message:'Full technical message',remedy:'Long explanation',summary:'Short summary',field_messages:{module:'Too large. Maximum: 10.'}});
a.doc.editNumber('module','3');await settle();await a.generateCurrent();
assert.equal(shortField.feedback.textContent,'Too large. Maximum: 10.');
assert.equal(generateError.message,'Short summary');

// A terminated worker can reuse ID 7. A late reply must not publish the
// superseded edit, and its replacement must remap from accepted rows.
const requests=[],late=defer();
const transport={epoch:1,cancel(){++this.epoch;},async request(method,payload){
  requests.push({method,payload:structuredClone(payload)});
  if(requests.length===1)return late.promise;
  if(requests.length===2)return {design_id:8};
  throw new Error('Rejected candidate');
}};
a.initialize(fixture.schema,fixture.values,transport);a.preparePair();
a.doc.editNumber('module','4');await settle();const obsolete=a.generateCurrent();await settle();
a.doc.editNumber('module','5');await settle();await a.generateCurrent();
late.resolve({design_id:7,stages:requests[0].payload.stages,component_sheets:{company:{name:'obsolete'}}});
await obsolete;
assert.deepEqual(requests.map(r=>r.method),['stage_generate','stage_generate','stage_generate']);
assert.deepEqual(requests.map(r=>r.payload.design_id),[7,undefined,8]);
assert.deepEqual(requests.map(r=>r.payload.stages[1].parameters.module),[4,3,5]);
assert.deepEqual(requests[2].payload.stage_remap,[0,1]);
assert.equal(a.doc.entries.module.text,'5');
assert.equal(a.doc.state.component_sheets.company.name,'A');
assert.equal(a.currentValid(),false);
for(const operation of ['remove','replace']){
  reset();a.preparePair();edit('-');await a.commitRates();
  const before=structuredClone(a.doc.state);
  await a.commitStages([{operation,index:1}],0,{reset:operation==='replace'});
  assert.deepEqual(calls,[]);assert.deepEqual(a.doc.state,before);
  assert.equal(a.doc.rpmEntry.text,'-');
}
// An invalid local dimension does not invalidate a complete global speed.
reset();a.preparePair();a.doc.editNumber('module','-');await settle();
edit('-70.00000000000000001');await settle();
const attempt=a.commitStages([{operation:'remove',index:1}],0);
await settle();if(el('app-dialog').open)choose('Close');await attempt;
assert.equal(calls[0].method,'stage_edit');
assert.equal(calls[0].payload.stages[1].parameters.module,3);
assert.equal(calls[0].payload.stages[0].parameters._decimal_inputs?.input_rpm,'-70.00000000000000001');

// Use the real language menu, asynchronous catalog and document actions with
// just the relevant subtree of the page. A late catalog must see the latest edit.
const catalog=JSON.parse(fs.readFileSync(root+'src/ratiolab_resources/ui-translations.json','utf8'));
let mutations;
globalThis.MutationObserver=class{constructor(callback){mutations=callback;}observe(){}};
async function startWithPendingCatalog(language){
  nodes.clear();
  globalThis.window=new EventTarget();
  globalThis.document=Object.assign(makeDocument(),{body:new Element('body'),documentElement:Object.assign(new Element('html'),{classList:{toggle(){}}}),
    createTextNode:data=>({nodeType:3,data}),querySelector:()=>null});
  el('status-line').append(el('status-text'));
  document.body.append(el('document-name'),el('document-state'),el('status-line'),el('dialog-body'),el('dialog-actions'));
  const ready=defer(),events=[];
  document.addEventListener('ratiolab-language-change',event=>events.push(event.detail));
  globalThis.fetch=async url=>{
    assert.equal(url.href,new URL('./ui-translations.json',languageURL).href);
    await ready.promise;
    return {ok:true,json:async()=>catalog};
  };
  a=await loadApp();a.startInterface(language);reset();
  return async()=>{ready.resolve();await settle();return events;};
}
function heading(name,state,title){
  assert.deepEqual([el('document-name').textContent,el('document-state').textContent,document.title],
    [name,`${name} · ${state}`,title]);
}
function chooseLanguage(code){
  const radio=el('language-options').children.find(label=>label.lang===code).children[0];
  const snapshot=()=>[a.doc.token(),a.doc.state,a.doc.name,a.doc.saved,a.doc.past,a.doc.future,calls.length,a.scheduledGenerations(),recoveryWrites];
  const before=structuredClone(snapshot());
  radio.checked=true;radio.dispatchEvent(new Event('change'));
  assert.deepEqual(snapshot(),before);
}
function selectLanguage(code){
  chooseLanguage(code);
  assert.equal(document.documentElement.lang,code);
}
function statusMessage(){
  const line=el('status-text');
  mutations([{type:'childList',addedNodes:line.childNodes}]);
  return line.textContent;
}
const it=catalog.translations.it;
const loadNew=await startWithPendingCatalog('en');
heading('Untitled','not saved',pageTitle);
chooseLanguage('it');assert.deepEqual(await loadNew(),['it']);
heading('Senza titolo','non salvato',it[pageTitle]);
const loadSaved=await startWithPendingCatalog('it');
assert.equal(await a.saveProject(),true);
heading('parallel.config.json','saved','parallel.config.json · RatioLab');
assert.deepEqual(await loadSaved(),['it']);
heading('parallel.config.json','salvato','parallel.config.json · RatioLab');
const loadEdited=await startWithPendingCatalog('it');
edit('32,1234567890123');
heading('Untitled','unsaved changes','• '+pageTitle);
const languageEvents=await loadEdited();
heading('Senza titolo','modifiche non salvate','• '+it[pageTitle]);
assert.deepEqual(languageEvents,['it']);
assert.equal(a.doc.entries.input_rpm.text,'32,1234567890123');
assert.equal(await a.saveProject(),true);
heading('parallel.config.json','salvato','parallel.config.json · RatioLab');
const opened=await downloaded();
assert.deepEqual(opened,{format:'solidcraft-riduttori/1',family:'parallel',parameters:canonical});
const repeated='Gear · Opened File.json';
const literalNotices=repeated+' · Worm input restored · ignored 2 obsolete or unknown settings';
const migration=' · Worm input restored', ignored=' · ignored {arg0} obsolete or unknown settings';
for(const [code,messages] of Object.entries(catalog.translations)){
  for(const key of ['Opened',migration,ignored]){
    assert.ok(messages[key]&&(code==='en'||messages[key]!==key),`Missing ${code} translation: ${key}`);
  }
}
for(const name of ['Untitled','File','{arg0}.json','Stage 2 · Gear.json',`"Gear" $& '•' + <1>.json`,'Untitled design',repeated,literalNotices]){
  assert.equal(await a.openProject(opened,name),true);
  const title=name+' · RatioLab';
  for(const [code,messages] of Object.entries(catalog.translations)){
    selectLanguage(code);
    mutations(['document-name','document-state'].map(id=>({type:'characterData',target:el(id).childNodes[0]})));
    heading(name,messages.saved,title);
    assert.equal(el('status-text').textContent,`${messages.Opened} ${name}`,code);
  }
  edit('47');
  for(const [code,messages] of Object.entries(catalog.translations)){
    selectLanguage(code);heading(name,messages['unsaved changes'],'• '+title);
  }
  selectLanguage('en');heading(name,'unsaved changes','• '+title);
  assert.ok(a.doc.undo());await settle();
  heading(name,'saved',title);
  const saveNamed=a.saveProject({saveAs:true});await settle();
  assert.equal(el('dialog-body').children[0].children[1].value,name.endsWith('.json')?name:name+'.config.json');
  choose('Cancel');assert.equal(await saveNamed,false);
}

// Use the browser's real recent-project store and the actual menu handlers.
// The external name matches the internal default, but must survive both saves.
const recent=()=>documentModule.namespace.storage.recent();
async function checkSaved(name,rpm){
  const expected={format:'solidcraft-riduttori/1',family:'parallel',parameters:{...fixture.values,input_rpm:rpm}};
  assert.deepEqual(await downloaded(),expected);
  assert.equal(downloads[0].name,name);
  assert.equal(downloads[0].blob.type,'application/json');
  assert.equal(recent()[0].name,name);
  assert.deepEqual(recent()[0].project,expected);
  assert.equal(a.doc.name,name);
  assert.equal(a.doc.dirty,false);
  selectLanguage('it');
  heading(name,'salvato',name+' · RatioLab');
  const prepared='Project download prepared · keep the file to reopen it later.';
  assert.equal(statusMessage(),it[prepared]);
  selectLanguage('en');
  heading(name,'saved',name+' · RatioLab');
  assert.equal(statusMessage(),prepared);
  assert.deepEqual(recent()[0].project,expected);
}
assert.equal(await a.openProject(opened,'Gear'),true);
assert.equal(await a.openProject(opened,'Untitled design'),true);
selectLanguage('it');
downloads.length=0;
edit('49,1234567890123');
el('save-document').click();await settle();
await checkSaved('Untitled design.config.json',49.1234567890123);
downloads.length=0;
edit('51,1234567890123');
el('save-as-document').click();await settle();
const filename=el('dialog-body').children[0].children[1];
assert.equal(filename.value,'Untitled design.config.json');
filename.value=repeated;
selectLanguage('it');
assert.equal(filename.value,repeated);
choose(it.Save);await settle();
await checkSaved(repeated,51.1234567890123);
assert.deepEqual(recent().slice(0,4).map(item=>item.name),[repeated,'Untitled design.config.json','Untitled design','Gear']);

el('recent-documents').click();
const rows=el('dialog-body').children[0].children;
selectLanguage('it');
assert.equal(rows[3].children[0].children[0].textContent,'Gear');
assert.equal(rows[3].children[1].textContent,it.Open);
const previous=a.doc.identity;
rows[3].children[1].click();await settle();
assert.equal(el('app-dialog').open,false);
assert.notEqual(a.doc.identity,previous);
assert.equal(statusMessage(),it.Opened+' Gear');
heading('Gear','salvato','Gear · RatioLab');
assert.deepEqual(a.testState().design.values,opened.parameters);
assert.equal(a.doc.entries.input_rpm.exact,32.1234567890123);
selectLanguage('en');
assert.equal(statusMessage(),'Opened Gear');
heading('Gear','saved','Gear · RatioLab');
assert.equal(recent()[0].name,'Gear');
assert.deepEqual(recent()[0].project,opened);

await a.newDocument();
for(const [code,messages] of Object.entries(catalog.translations)){
  selectLanguage(code);heading(messages.Untitled,messages['not saved'],messages[pageTitle]);
}
selectLanguage('en');heading('Untitled','not saved',pageTitle);

// The legacy recovery format cannot distinguish the default from an external
// project named exactly 'Untitled design'. Preserve the original convention.
for(const [name,dialogName,display,title] of [
  ['Untitled design','Disegno senza titolo','Senza titolo',it[pageTitle]],
  ['Untitled','Untitled','Untitled','Untitled · RatioLab'],
  [repeated,repeated,repeated,repeated+' · RatioLab']
]){
  const load=await startWithPendingCatalog('en');
  const record={...structuredClone(draft),name},original=structuredClone(record);
  a.setRecovery(record);
  const review=a.recoverDocument();
  const info=el('dialog-body').children[0].children[0];
  const stamp=' · '+new Date(record.time).toLocaleString();
  assert.equal(info.textContent,name+stamp);
  chooseLanguage('it');assert.deepEqual(await load(),['it']);
  assert.equal(info.textContent,dialogName+stamp);
  selectLanguage('en');assert.equal(info.textContent,name+stamp);
  selectLanguage('it');choose(it['Restore draft']);await review;
  heading(display,'modifiche non salvate','• '+title);
  assert.equal(a.doc.name,name);
  assert.equal(a.doc.entries.input_rpm.text,'-');
  assert.equal(a.pendingRecovery(),null);
  selectLanguage('en');
  selectLanguage('it');heading(display,'modifiche non salvate','• '+title);
  assert.deepEqual(record,original);
  assert.deepEqual(a.doc.state,original.state);
}

// The same default name must be localized if the draft was already restored
// when the catalog arrived.
const loadRecovery=await startWithPendingCatalog('en');
a.setRecovery({...draft,name:'Untitled design'});
const restoreEarly=a.recoverDocument();
chooseLanguage('it');choose('Restore draft');await restoreEarly;
heading('Untitled','unsaved changes','• '+pageTitle);
assert.deepEqual(await loadRecovery(),['it']);
heading('Senza titolo','modifiche non salvate','• '+it[pageTitle]);
assert.equal(a.doc.entries.input_rpm.text,'-');

// This import and the literalNotices filename above produce identical English
// text. Only the worker's notices may change language.
const loadImport=await startWithPendingCatalog('en');
const legacy={format:'solidcraft-riduttori/1',family:'worm',parameters:{
  io_scheme:'reverse',input_rpm:123,worm_static_friction:.05,future_setting:true
}};
// Relevant fields from the worker's import_project response to this old file.
const restored={family:'worm',design_id:99,values:{io_scheme:'forward',input_rpm:123},
  migrated_worm_drive:true,ignored_parameters:['future_setting','worm_static_friction'],
  triangle_count:1,parts:[],buffers:[],motion:{supported:true,message:'fixture'}};
const wormSchema={fields:fixture.schema.fields.filter(field=>field.key==='input_rpm'),
  options:[{key:'io_scheme',type:'choice',default:'forward'}],defaults:{input_rpm:500}};
a.initialize(wormSchema,restored.values,{...engine,async request(method,payload){
  if(method==='import_project'){assert.deepEqual(payload.project,legacy);return structuredClone(restored);}
  if(method==='schema')return wormSchema;
  return engine.request(method,payload);
}},'worm');
assert.equal(await a.openProject(legacy,repeated),true);
assert.equal(el('status-text').textContent,'Opened '+literalNotices);
assert.equal(el('status-line').className,'status-line');
chooseLanguage('it');assert.deepEqual(await loadImport(),['it']);
assert.equal(a.doc.draft.options.io_scheme,'forward');
const italianNotices=it[migration]+it[ignored].replace('{arg0}','2');
assert.equal(statusMessage(),`${it.Opened} ${repeated}${italianNotices}`);
for(const [code,messages] of Object.entries(catalog.translations)){
  selectLanguage(code);
  const notices=messages[migration]+messages[ignored].replace('{arg0}','2');
  assert.equal(statusMessage(),`${messages.Opened} ${repeated}${notices}`,code);
  heading(repeated,messages.saved,repeated+' · RatioLab');
}
selectLanguage('it');
assert.equal(await a.openProject(legacy,literalNotices),true);
assert.equal(statusMessage(),`${it.Opened} ${literalNotices}${italianNotices}`);
edit('45');
selectLanguage('en');
assert.equal(el('status-line').className,'status-line warning');
assert.equal(statusMessage(),'Input speed edited · press Enter or leave the field to apply.');

// A single part can be selected or hidden independently of the purchase count.
// The empty-scope prompt is UI text; a real part name is always literal.
const loadExports=await startWithPendingCatalog('en');
await loadExports();
document.body.append(el('component-count'),el('inspection-panel'));
const part={index:0,name:'Wheel · Gear',role:'gear',bounds_mm:{minimum:[0,0,0],maximum:[2,2,2]}};
const oneSelected='Export 1 selected component · nominal pose · includes hidden selections';
const complete='1 component · complete assembly',subset='{arg0} selected / 1 component';
const prompt='Select current components in Tools → Components.';
const single=a.testState().design;
single.parts=[part];single.purchase_count=1;
a.viewer.hidden.add(0);a.viewer.isVisible=p=>!a.viewer.hidden.has(p.index);
a.inspectComponents();
const panel=el('inspection-panel').firstChild.lastChild;
const caption=()=>panel.children.find(n=>n.id==='component-exports').firstChild.textContent;
const selectedDialog=a.exportDialog({initialScope:'selected'});await settle();
const selectionForm=el('dialog-body').firstChild;
const summary=form=>form.children.find(n=>n.tagName==='P').textContent;
assert.deepEqual([el('component-count').textContent,caption(),summary(selectionForm)],
  ['1 component · 1 to purchase',oneSelected,'1 selected / 1 component']);
selectLanguage('it');
assert.equal(el('component-count').textContent,it['1 component']+it[' · {arg0} to purchase'].replace('{arg0}','1'));
assert.equal(caption(),it[oneSelected]);
assert.equal(summary(selectionForm),it[subset].replace('{arg0}','1'));
choose(it.Cancel);await selectedDialog;
assert.deepEqual([...a.viewer.selected],[0]);
a.viewer.setSelection([]);
const emptyDialog=a.exportDialog();await settle();
const form=el('dialog-body').firstChild;
const names=form.children.find(n=>n.tagName==='DETAILS');
const listed=()=>names.children.filter(n=>!n.hidden&&n.tagName!=='SUMMARY').map(n=>n.textContent);
const scopeField=form.children.flatMap(n=>n.children).find(n=>n.id==='export-scope');
for(const scope of ['all','selected','all','selected']){
  scopeField.value=scope;scopeField.dispatchEvent(new Event('change'));
  const empty=scope==='selected';
  for(const code of ['en','it','zh-CN','en']){
    selectLanguage(code);
    const messages=catalog.translations[code];
    assert.equal(summary(form),empty?messages[subset].replace('{arg0}','0'):messages[complete]);
    assert.deepEqual(listed(),[empty?messages[prompt]:'001 · Wheel · Gear']);
    assert.equal(names.open,empty);
    assert.equal(el('dialog-actions').children[1].disabled,empty);
  }
}
choose('Cancel');await emptyDialog;
assert.equal(a.doc.dirty,false);assert.deepEqual(downloads,[]);assert.deepEqual(calls,[]);
single.parts.push({...part,index:1,name:'Gear'});a.inspectComponents();
assert.equal(el('component-count').textContent,'2 components · 1 to purchase');
assert.equal(caption(),'Export 0 selected components · nominal pose · includes hidden selections');
a.viewer.setSelection([0,1]);a.inspectComponents();
assert.equal(caption(),'Export 2 selected components · nominal pose · includes hidden selections');

// Keep the worker's ID, payload, name and bytes independent of the two status
// messages, including when a language change lands during the export.
for(const [kind,label,indices,ready] of [
  ['step','Preparing STEP export…',null,'Download prepared · complete design'],
  ['stl','Preparing STL export…',[1],'Download prepared · 1 selected component'],
  ['profiles','Preparing SVG + DXF export…',[0,1],'Download prepared · {arg0} selected components'],
  ['bom','Preparing component list export…',null,'Download prepared · complete design'],
  ['report','Preparing calculation report export…',[1],'Download prepared · 1 selected component'],
  ['package','Preparing complete package export…',[0,1],'Download prepared · {arg0} selected components']
]){
  reset();
  const gate=defer(),name='Wheel · Gear · {arg0}.zip',bytes=new Uint8Array(1536);
  let request;
  a.initialize(fixture.schema,fixture.values,{async request(method,payload){
    request={method,payload};await gate.promise;
    return {name,mime:'application/zip',buffer:0,buffers:[bytes],bytes:bytes.length};
  }});
  a.testState().design.parts=[part,{...part,index:1,name:'Gear'}];
  a.viewer.setSelection(indices??[0]);
  const state=structuredClone(a.doc.state);
  const exporting=a.runExport(kind,indices);await settle();
  assert.equal(request.method,'export');assert.equal(request.payload.kind,kind);
  assert.deepEqual(request.payload.indices,indices??undefined);
  assert.equal(el('status-line').className,'status-line warning');
  assert.equal(statusMessage(),label);
  selectLanguage('it');assert.equal(statusMessage(),it[label]);
  gate.resolve();assert.equal(await exporting,true);
  assert.equal(downloads.length,1);assert.equal(downloads[0].name,name);
  assert.equal(downloads[0].blob.type,'application/zip');
  assert.deepEqual(new Uint8Array(await downloads[0].blob.arrayBuffer()),bytes);
  assert.equal(el('status-line').className,'status-line');
  for(const code of ['it','zh-CN','ta','en']){
    if(code!=='it')selectLanguage(code);
    const text=catalog.translations[code][ready].replace('{arg0}','2');
    assert.equal(statusMessage(),`${text} · ${name} · 1.5 KiB`);
  }
  assert.equal(await a.runExport(kind,[]),false);
  assert.equal(el('status-line').className,'status-line error');
  assert.equal(statusMessage(),'Select at least one current component.');
  assert.deepEqual(a.doc.state,state);assert.equal(a.doc.dirty,false);
  assert.deepEqual([...a.viewer.selected],indices??[0]);
}
console.log('document action checks passed');
