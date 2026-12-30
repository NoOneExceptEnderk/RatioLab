// SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
// SPDX-License-Identifier: GPL-3.0-only
// Real controller/viewer modules under a small DOM/transport test double.
// This checks async ownership and buffer lifecycle, not browser/WebGL visuals.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import test from 'node:test';
import vm from 'node:vm';
import {webModules} from './webapp_modules.mjs';
import {fileURLToPath} from 'node:url';
const root=fileURLToPath(new URL('../',import.meta.url));
const graph=webModules(root);
const viewerModule=await graph.load('./viewer.js');
const toolsModule=await graph.load('./tools.js');
const {preciseNumber,axisGrid,gridCount,QueryState,initTools}=toolsModule.namespace;
const {cameraRay,ModelViewer,identityMatrix}=viewerModule.namespace;
const {ratioParts}=(await graph.load('./ratio-display.js')).namespace;
for (const [value,expected] of [
  [3,'+3:1'],[-3,'-3:1'],[1,'+1:1'],[-1,'-1:1'],
  [1/3,'+1:3'],[-1/3,'-1:3'],[1e-300,'+1:1e+300'],[Number.MIN_VALUE,'+4.941e-324:1']
]) {
  assert.equal(ratioParts(value).join(''),expected);
  assert.equal(ratioParts(value,4,{signed:false}).join(''),expected.slice(1));
}
assert.notEqual(ratioParts(1-Number.EPSILON/2).join(''),'+1:1');
assert.notEqual(ratioParts(1+Number.EPSILON).join(''),'+1:1');
for(const raw of ['','-','+','1e','1e-','NaN','Infinity','1,2,3','4x'])assert.throws(()=>preciseNumber(raw));
assert.equal(preciseNumber('31,1234567890123'),31.1234567890123);
assert.equal(preciseNumber('1.25e-3'),.00125);assert.throws(()=>preciseNumber('1.5','Count',true));
const draft={mode:'range',range:['60','62','2'],custom:'55,57'};
assert.equal(axisGrid(draft),'60:62:2');draft.mode='custom';assert.equal(axisGrid(draft),'55,57');draft.mode='range';assert.equal(axisGrid(draft),'60:62:2');
assert.throws(()=>axisGrid({mode:'range',range:['0','1000','1']}),/1000/);
assert.equal(axisGrid({mode:'locked'}),null);
assert.equal(gridCount({mode:'custom',custom:'18,20:24:2,20'}),4);
assert.equal(gridCount({mode:'range',range:['18','26','2']}),5);
assert.throws(()=>gridCount({mode:'custom',custom:'20,not-a-number'}));
let token={identity:'A',revision:1,operation:2,designId:3};
const matches=t=>JSON.stringify(t)===JSON.stringify(token),lease=new QueryState(matches);
const old=lease.begin('search','search',token);token.operation++;assert.equal(lease.finish(old,{query_id:'stale'}),false);
const run=lease.begin('search','search',token);assert.equal(lease.finish(run,{query_id:'fresh'}),true);assert.equal(lease.usable(),true);lease.invalidate();assert.equal(lease.usable(),false);

// Independently reproject points along each ray using the shader equations.
for(const [width,height]of [[900,400],[333,800],[720,720]])for(const yaw of [-1.71,0,.98])for(const pitch of [-2.2,0,.7])for(const [x,y]of [[-.9,.7],[0,0],[.85,-.6]]) {
  const state={width,height,yaw,pitch,center:[21,-8,3],radius:73,zoom:1.234};
  const ray=cameraRay(state,x,y);
  for(const distance of [0,73,513]) {
    const p=ray.ray_origin.map((v,i)=>v+distance*ray.ray_direction[i]-state.center[i]);
    const c=Math.cos(yaw),s=Math.sin(yaw),a=Math.cos(pitch),b=Math.sin(pitch),qx=c*p[0]-s*p[1],qy=s*p[0]+c*p[1];
    const camera=[qx,a*qy-b*p[2],b*qy+a*p[2]],scale=.86/state.radius*state.zoom,aspect=width/height;
    assert.ok(Math.abs(camera[0]*scale/Math.max(1,aspect)-x)<2e-14);
    assert.ok(Math.abs(camera[1]*scale*Math.min(1,aspect)-y)<2e-14);
    if(distance===0)assert.ok(Math.abs(-camera[2]/(state.radius*4)+1)<2e-14);
  }
}

class Custom extends Event{constructor(type,{detail}={}){super(type);this.detail=detail;}}
globalThis.CustomEvent=Custom;
const gls=[];
function graphics() {
  const log={uploads:[],deletes:0,uniforms:new Map()};
  const gl=new Proxy({
    NO_ERROR:0,COMPILE_STATUS:1,LINK_STATUS:2,getShaderParameter:()=>true,getProgramParameter:()=>true,getError:()=>0,
    createBuffer:()=>({}),createShader:()=>({}),createProgram:()=>({}),getAttribLocation:()=>0,
    getUniformLocation:(_program,name)=>name,
    uniform4f:(name,...values)=>log.uniforms.set(name,values),
    uniform4fv:(name,values)=>log.uniforms.set(name,values),
    bufferData:(_target,values)=>log.uploads.push([...values]),deleteBuffer:()=>log.deletes++,
  },{get:(o,k)=>k in o?o[k]:()=>{}});
  gls.push(log);
  return gl;
}
class Element extends EventTarget {
  constructor(tag){super();this.tagName=tag;this.children=[];this.dataset={};this.attributes={};this.disabled=false;this.hidden=false;this._value='';this.parent=null;this.width=640;this.height=480;}
  get nodeType(){return 1;}
  get parentElement(){return this.parent;}
  get childNodes(){return this.textNode?[this.textNode,...this.children]:this.children;}
  get textContent(){return (this.textNode?.data??'')+this.children.map(n=>n.textContent).join('');}
  set textContent(value){this.textNode={nodeType:3,parentElement:this,data:String(value)};this.children=[];}
  get labels(){return this.parent?.tagName==='label'?[this.parent]:[];}
  get selectedOptions(){return this.options.filter(option=>option.value===this.value);}
  get classList(){return {add:name=>this.className=name};}
  after(node){node.parent=this.parent;this.parent.children.splice(this.parent.children.indexOf(this)+1,0,node);}
  contains(node){return node===this||this.children.some(child=>child.contains(node));}
  matches(selector){
    if(selector==='button:not(:disabled)')return this.tagName==='button'&&!this.disabled;
    return selector===this.tagName||('noI18n' in this.dataset&&selector.includes('[data-no-i18n]'));
  }
  closest(selector){return this.matches(selector)?this:this.parent?.closest(selector)??null;}
  querySelector(selector){return this.querySelectorAll(selector)[0]??null;}
  querySelectorAll(selector){return this.children.flatMap(n=>[...(n.matches(selector)?[n]:[]),...n.querySelectorAll(selector)]);}
  get value(){if(this.tagName==='select' && !this.children.some(o=>String(o.value)===String(this._value)))return String(this.children[0]?.value??'');return this._value;}
  set value(v){this._value=String(v);}
  get options(){return this.children;}
  focus(){document.activeElement=this;this.dispatchEvent(new Event('focus'));}
  append(...nodes){for(const n of nodes){n.parent=this;this.children.push(n);}}
  prepend(...nodes){for(const n of nodes)n.parent=this;this.children.unshift(...nodes);}
  remove(){
    if(!this.parent)return;
    if(this.contains(document.activeElement))document.activeElement=document.body;
    this.parent.children.splice(this.parent.children.indexOf(this),1);this.parent=null;
  }
  replaceChildren(...nodes){
    // Removing a focused child loses focus even if the same node is reinserted.
    for(const child of [...this.children])child.remove();
    this.append(...nodes);
  }
  insertBefore(n,before){n.parent=this;this.children.splice(this.children.indexOf(before),0,n);}
  setAttribute(k,v){this.attributes[k]=String(v);}
  getAttribute(k){return this.attributes[k]??null;}
  removeAttribute(k){delete this.attributes[k];}
  getBoundingClientRect(){return {left:0,top:0,width:640,height:480};}
  getContext(){return this.gl??=graphics();}
  setPointerCapture(){}
  click(){if(!this.disabled)this.dispatchEvent(new Event('click'));}
}
const documentNodes=new Map(['show-supports','show-housing'].map(k=>[k,new Element('input')]));
let guideAccess=0;
globalThis.document={createElement:tag=>new Element(tag),getElementById:id=>{if(id==='viewport-grid'||id==='viewport-axes')guideAccess++;return documentNodes.get(id)||null;}};
globalThis.ResizeObserver=class{observe(){}disconnect(){}};
const events=new EventTarget(),engine=new EventTarget(),registry=new Map();
let valid=true,analysis=false,paused=0,cancelled=0,transaction=null,downloads=0,workerQuery=0,calls=[],pending=null,delayedApply=null,incompleteBacklash=false,applyError=null,supportedMetrology=false;
const rawEntries={module:{text:'2.0000000000000000',exact:2,typed:true},input_rpm:{text:'31.123456789012300',exact:31.1234567890123,typed:true}};
const originalRawEntries=structuredClone(rawEntries);
let pendingSearchPreview;
let snapshot={token:{identity:'doc',revision:1,operation:1,designId:7},phase:0,family:'parallel',parameters:{variant:'double',double_style:'joined',wheel:60,gap:0},design:{design_id:7,analysis:{signed_ratio:-3},parts:[{index:0,name:'Pinion'},{index:1,name:'Wheel'}]}};
let source={frame:{parts:[]},selected:new Set([1]),hidden:new Set([1]),supports:false,housing:false,section:true,explosion:.37,setSelection(indices){this.selected=new Set(indices);},applyFrame(frame){this.frame=frame;},addEventListener(){}};
const emit=(type,detail)=>events.dispatchEvent(new Custom(type,{detail}));
const schema={supported:true,quick:{radial:false, variants:[{value:'double',label:'Double helical',stages:1,teeth:'double',bearings:['manual'],ports:{}}],teeth:{double:'Double helical'},modes:{manual:'Manual'},bearings:{},profiles:{},port_labels:{}},variables:[
  {key:'wheel',label:'Wheel teeth',current:60,minimum:10,maximum:200,step:1,vary:true,initial_range:[56,64,1]},
  {key:'module',label:'Normal module [mm]',current:2,minimum:.1,maximum:10,step:.1,vary:false,size_parameter:true,initial_range:[1,2,.5]}
],settings:{target:3}};
const result=(method,data,text='Canonical report')=>({query_id:'q'+(++workerQuery),design_id:7,method,data,text,buffers:[]});
const searchResult=()=>result('search',{complete:false,partial:true,visited:1,total:2,reason:'candidate budget',proposals:[{ratio:-3.1,error_percent:3.333,xyz:[80,12,20],changes:{wheel:62}}]});
const api={events,engine,viewer:source,pickMode:'navigate',snapshot:()=>valid?structuredClone(snapshot):null,matches:t=>valid && JSON.stringify(t)===JSON.stringify(snapshot.token),registerTool:(key,c)=>registry.set(key,c),setDockPanel(){},setPlaying(){},async pauseForAnalysis(){paused++;},setAnalysisActive(v){analysis=v;},async requestPose(phase){snapshot.phase=phase;source.frame={parts:[],phase};return true;},restoreInspection(frame,phase,selection){source.frame=frame;snapshot.phase=phase;source.setSelection(selection);},refreshInspection(){},applyParameters(values){assert.equal(analysis,false);if(applyError)throw Error(applyError);for(const key of Object.keys(values))if(!['wheel','module','input_rpm','center_extra','variant','double_style'].includes(key))throw Error('Unknown parameter: '+key);for(const [key,value] of Object.entries(values))if(key in rawEntries)rawEntries[key]={text:String(value),exact:value,typed:false};transaction=values;snapshot.token.revision++;valid=false;emit('invalidate');},downloadBlob(){downloads++;},
  applySearchProposal(answer){transaction=answer.values;valid=false;emit('invalidate');},
  cancelOperations(){cancelled++;valid=false;emit('invalidate');if(pending){pending.reject(new DOMException('Cancelled','AbortError'));pending=null;}return new Promise(resolve=>setTimeout(()=>{snapshot.token.operation++;snapshot.token.designId++;snapshot.design.design_id++;valid=true;emit('design');resolve();},0));},
  async request(method,payload){calls.push({method,payload});if(['metrology','search','interference','backlash'].includes(method))emit('querybegin',{method});
    if(method==='search_schema')return structuredClone(schema);
    if(method==='search_quick')return result('search',{quick:true,complete:true,settings:{tolerance_percent:1},
      proposals:[{ratio:-5,error_percent:0,values:{variant:'double',wheel:100},size_text:'120 × 60 mm · 26 mm axial',changes:{wheel:[60,100]}}],visited:1,total:1});
    if(method==='search_preview'){
      if(pendingSearchPreview)return pendingSearchPreview.promise;
      throw Error('Preview unavailable in this fixture');
    }
    if(method==='search_apply'){if(delayedApply)return new Promise(resolve=>{delayedApply.resolve=resolve;});return {values:{wheel:62,gap:0,module:2,input_rpm:31.1234567890123,variant:'double',double_style:'joined'},changes:{wheel:62}};}
    if(method==='proposal_apply')return {center_extra:.30000000000000426};
    if(method==='query_export')return {name:'query.txt',mime:'text/plain',buffer:0,buffers:[new Uint8Array([65]).buffer]};
    if(pending)return pending.promise;
    if(method==='search')return searchResult();
    if(method==='metrology')return result(method,supportedMetrology?{part:'Pinion',result:{status:'ok',dimension_kind:'over gauges',dimension_mm:22.29409294937739,gauge_diameter_mm:1.7,contact_radius_mm:10}}:{status:'unsupported'},'Unsupported canonical theory');
    if(method==='interference')return result(method,{coverage_complete:false,completed_poses:1,planned_poses:2,completed_pairs:1,issues:['Limit reached'],rows:[{part_a:'Pinion',part_b:'Wheel',index_a:0,index_b:1,kind:'boundary',distance:.01,phase_degrees:30}]});
    if(method==='backlash'){const f=new Float32Array([123,0,0,0,1,0,0,0,1]);return {...result(method,{status:incompleteBacklash?'incomplete':'ready',reason:incompleteBacklash?'Pose limit':'Canonical check complete',applicable:!incompleteBacklash,proposal_id:'proposal',interference:{coverage_complete:!incompleteBacklash}}),candidate:{motion:{},parts:[{index:0,color:[1,1,1],role:'gear',bounds_mm:{minimum:[0,0,0],maximum:[123,1,1]},mesh:{positions:0,normals:1,vertex_count:3}}]},buffers:[f.buffer,new Float32Array(9).buffer]};}
    throw Error('Unexpected method '+method);
  }};
const displayStates = [], framingStates = [];
const viewOptions = () => [source.supports, source.housing, source.section, source.explosion];
api.syncDisplayControls = () => displayStates.push(viewOptions());
source.updateFraming = () => framingStates.push(viewOptions());
const tools=initTools(api),p=tools.panels;
const settle=async()=>{await new Promise(resolve=>setTimeout(resolve,5));};
const formEdit=panel=>panel.form.dispatchEvent(new Event('input'));
const defer=()=>{let resolve,reject;const promise=new Promise((yes,no)=>{resolve=yes;reject=no;});return {promise,resolve,reject};};

await registry.get('search').open();const search=p.get('search');
assert.equal(search.axes.get('wheel').mode,'range');
assert.match(search.scope.textContent,/9 finite candidates/);
search.axes.get('wheel').mode='range';search.axes.get('wheel').range=['60','62','2'];
search.run.click();await settle();assert.match(search.summary.textContent,/PARTIAL/);assert.match(search.summary.textContent,/1\/2/);assert.equal(search.apply.disabled,true);
search.rows.children[0].click();assert.equal(search.apply.disabled,false);search.downloads[0].click();await settle();assert.equal(downloads,1);
// A failed editor transaction preserves the valid query and selected proposal,
// reports the error, and permits retry rather than displaying success.
const retainedResult=tools.state.result,retainedRow=search.rows.children[0],retainedQueryId=search.summary.dataset.queryId;
applyError='Editor validation failed';search.apply.click();await settle();
assert.equal(transaction,null);assert.equal(tools.state.result,retainedResult);assert.equal(search.rows.children[0],retainedRow);assert.equal(search.selected,0);assert.equal(search.summary.dataset.queryId,retainedQueryId);assert.equal(search.summary.textContent,applyError);assert.equal(search.apply.disabled,false);assert.equal(search.downloads[0].disabled,false);assert.equal(tools.state.run,null);assert.equal(analysis,false);
applyError=null;search.apply.click();await settle();assert.deepEqual(transaction,{wheel:62});assert.deepEqual(rawEntries,originalRawEntries);assert.ok(calls.some(c=>c.method==='search_apply'&&c.payload.query_id));assert.equal(search.apply.disabled,true);assert.match(search.summary.textContent,/Proposal applied/);
valid=true;emit('design');await settle();
// Any raw form edit invalidates all query/download/apply capabilities at once.
search.run.click();await settle();search.rows.children[0].click();search.fields.target.input.value='-';formEdit(search);assert.equal(search.apply.disabled,true);assert.ok(search.downloads.every(b=>b.disabled));
const before=calls.length;search.run.click();await settle();assert.equal(calls.length,before);assert.match(search.summary.textContent,/complete number/);
search.fields.target.input.value='3,1234567890123';formEdit(search);search.run.click();await settle();assert.equal(calls.findLast(c=>c.method==='search').payload.settings.target,3.1234567890123);
// Range/Custom drafts survive switches and source refresh in the same context.
search.axes.get('wheel').custom='61,63';search.axes.get('wheel').mode='custom';formEdit(search);await registry.get('metrology').open();await registry.get('search').open();assert.deepEqual(search.axes.get('wheel').range,['60','62','2']);assert.equal(search.axes.get('wheel').custom,'61,63');
// Cancel hard-terminates, rebuilds current drafts and permits retry, with no Apply.
pending=defer();search.run.click();await settle();assert.equal(analysis,true);assert.equal(search.cancel.disabled,false);search.fields.x.input.value='999';formEdit(search);await settle();assert.equal(cancelled,1);assert.equal(analysis,false);assert.equal(search.apply.disabled,true);assert.equal(search.run.disabled,false);assert.equal(transaction.wheel,62);
search.run.click();await settle();assert.equal(search.downloads[0].disabled,false);
// Explicit cancellation stays visible during the worker restart and after recovery.
pending=defer();search.run.click();await settle();search.cancel.click();
assert.match(search.summary.textContent,/Cancelled/);await settle();
assert.equal(search.summary.textContent,'Operation cancelled.');assert.equal(search.apply.disabled,true);
// A subsequent model edit owns the status even if cancellation recovery finishes.
pending=defer();search.run.click();await settle();search.cancel.click();emit('invalidate');await settle();
assert.match(search.summary.textContent,/Model changed/);assert.equal(search.downloadActions.hidden,true);
// A result arriving after source invalidation cannot reinstall stale UI.
pending=defer();const late=pending;search.run.click();await settle();valid=false;emit('invalidate');late.resolve(searchResult());pending=null;await settle();assert.equal(tools.state.result,null);assert.equal(search.apply.disabled,true);assert.ok(search.downloads.every(b=>b.disabled));valid=true;emit('design');await settle();
// Revalidation returning after form edit cannot make a document transaction.
search.run.click();await settle();search.rows.children[0].click();delayedApply={};search.apply.click();await settle();const originalTransaction=transaction;formEdit(search);delayedApply.resolve({values:{wheel:999},changes:{wheel:999}});delayedApply=null;await settle();assert.equal(transaction,originalTransaction);
// Canonical unsupported metrology is shown and remains downloadable.
await registry.get('metrology').open();const metrology=p.get('metrology');assert.equal(metrology.fields.source_index.input.options.length,2);assert.equal(metrology.fields.source_index.input.value,'1');metrology.run.click();await settle();assert.match(metrology.summary.textContent,/Unsupported canonical theory/);assert.equal(metrology.downloads[0].disabled,false);
// The disabled default diameter must show its actual recommendation, never a
// leftover explicit value; both modes retain their independent drafts.
supportedMetrology=true;metrology.run.click();await settle();
assert.equal(metrology.fields.gauge_diameter.input.value,'1.7');
const gaugeMode=metrology.fields.gauge_mode.input;
gaugeMode.value='explicit';gaugeMode.dispatchEvent(new Event('change'));
assert.equal(metrology.fields.gauge_diameter.input.value,'3');
metrology.fields.gauge_diameter.input.value='2.75123456789';
gaugeMode.value='default';gaugeMode.dispatchEvent(new Event('change'));
assert.equal(metrology.fields.gauge_diameter.input.value,'1.7');
gaugeMode.value='explicit';gaugeMode.dispatchEvent(new Event('change'));
assert.equal(metrology.fields.gauge_diameter.input.value,'2.75123456789');
supportedMetrology=false;
// Starting a different query immediately revokes the previous query's downloads.
emit('querybegin',{method:'documents'});assert.ok(metrology.downloads.every(b=>b.disabled));
await registry.get('interference').open();const check=p.get('interference');check.run.click();await settle();assert.match(check.summary.textContent,/INCOMPLETE/);assert.equal(check.rows.children[1].dataset.sourcePair,'0,1');
const priorFrame=structuredClone(source.frame);check.rows.children[1].click();await settle();assert.equal(snapshot.phase,Math.PI/6);assert.deepEqual([...source.selected],[0,1]);assert.equal(source.section,false);assert.equal(source.explosion,0);assert.equal(source.supports,true);assert.equal(source.hidden.size,0);
assert.deepEqual(displayStates.at(-1), [true,true,false,0]);
assert.deepEqual(framingStates.at(-1), displayStates.at(-1));
check.rows.children.at(-1).click();assert.equal(snapshot.phase,0);assert.deepEqual(source.frame,priorFrame);assert.deepEqual([...source.selected],[1]);assert.deepEqual([...source.hidden],[1]);assert.equal(source.section,true);assert.equal(source.explosion,.37);
assert.deepEqual(displayStates.at(-1), [false,false,true,.37]);
assert.deepEqual(framingStates.at(-1), displayStates.at(-1));
// Candidate uses its own transferred channels, never replaces source, and frees
// every uploaded buffer on invalidation. Its render never touches global guides.
await registry.get('backlash').open();const backlash=p.get('backlash'),originalSource=api.viewer;backlash.run.click();await settle();assert.equal(backlash.apply.disabled,false);assert.equal(api.viewer,originalSource);assert.equal(guideAccess,0);const candidateGL=gls.at(-1);assert.equal(candidateGL.uploads[0][0],123);assert.equal(candidateGL.deletes,0);formEdit(backlash);assert.equal(candidateGL.deletes,2);assert.equal(backlash.preview.children.length,0);assert.equal(backlash.apply.disabled,true);
incompleteBacklash=true;backlash.run.click();await settle();assert.equal(backlash.apply.disabled,true);assert.match(backlash.summary.textContent,/INCOMPLETE/);assert.equal(backlash.downloads[0].disabled,false);formEdit(backlash);incompleteBacklash=false;
backlash.run.click();await settle();backlash.apply.click();await settle();assert.deepEqual(transaction,{center_extra:.30000000000000426});
assert.ok(paused>=8);assert.equal(analysis,false);

// Actual viewer pick payload follows rendered transforms, exploded placement,
// world section and explicit visible indices; camera/pose/visibility changes
// alter the key used to reject asynchronous stale samples.
const canvas=new Element('canvas'),viewer=new ModelViewer(canvas);viewer.guides=false;
const part=(index,role)=>({index,role,color:[1,1,1],explosion_offset_mm:[0,0,10+index],bounds_mm:{minimum:[0,0,0],maximum:[3,4,5]},mesh:{positions:index*2,normals:index*2+1,vertex_count:3}});
const buffers=Array.from({length:4},()=>new Float32Array([0,0,0,3,0,0,0,4,5]).buffer);
viewer.setDesign({motion:{},parts:[part(0,'gear'),part(1,'support')],buffers,explosion_minimum:.8});
assert.equal(registry.get('search').inMenu,false);
valid=true;emit('design');await settle();
await registry.get('search').open({quick:true});
assert.equal(search.quickForm.hidden,false);
assert.equal(search.form.hidden,true);
search.quick.fields.ratio.input.value='5:1';
search.quick.fields.x.input.value='125';
search.quickForm.dispatchEvent(new Event('input'));
search.run.click();await settle();
assert.deepEqual(calls.findLast(c=>c.method==='search_quick').payload,
  {ratio:'5:1',variants:['double'],limits:{x:125},construction:{},vary_dimensions:true});
assert.ok(calls.some(c=>c.method==='search_preview'));
assert.equal(search.selected,0);
assert.match(search.preview.children.at(-1).textContent,/Proposal preview unavailable/);
source.phaseMarks='both';
pendingSearchPreview=defer();
search.rows.children[0].click();
source.phaseMarks='lines';
emit('phasemarkerschange');
const markedPart={...part(0,'gear'),phase_markers:{origin:[0,0,0],dot:[1,0,0,1],axis:[0,1,0,.25],ends:[-1,1,0,0],plane:[0,0,1,.001]}};
pendingSearchPreview.resolve({candidate:{motion:{},parts:[markedPart]},buffers});
pendingSearchPreview=null;
await settle();
assert.equal(search.preview.children.at(-1).tagName,'canvas');
const proposalUniforms=gls.at(-1).uniforms;
function assertMarks(uniforms,dots,lines) {
  const enabled=uniforms.get('uMarkerPlane')[3]>0;
  assert.equal(enabled && uniforms.get('uMarkerDot')[3]>0,dots);
  assert.equal(enabled && uniforms.get('uMarkerDirection')[3]>0,lines);
}
assertMarks(proposalUniforms,false,true);
for(const [mode,dots,lines] of [['none',false,false],['dimples',true,false],['both',true,true],['lines',false,true]]) {
  source.phaseMarks=mode;
  emit('phasemarkerschange');
  assertMarks(proposalUniforms,dots,lines);
}
search.apply.click();await settle();
assert.equal(transaction.wheel,62);
valid=true;emit('design');await settle();
search.quick.fields.ratio.input.value='-1:4';
search.quick.fields.x.input.value='125.123456789';
search.quick.fields.y.input.value='';
search.compact.checked=false;
search.modeButton.click();await settle();
assert.equal(search.form.hidden,false);
assert.equal(search.quickForm.hidden,true);
assert.equal(search.fields.target.input.value,'0.25');
assert.equal(search.fields.direction.input.value,'opposite');
assert.equal(search.fields.x.input.value,'125.123456789');
assert.equal(search.fields.y.input.value,'∞');
search.fields.max_seconds.input.value='49';
search.fields.z.input.value='37.125';
search.modeButton.click();await settle();
search.quick.fields.x.input.value='126.001';
search.modeButton.click();await settle();
assert.equal(search.fields.x.input.value,'126.001');
assert.equal(search.fields.z.input.value,'37.125');
assert.equal(search.fields.max_seconds.input.value,'49');

const matrix=identityMatrix();matrix[12]=12.3456789012345;
viewer.applyFrame({parts:[{index:0,matrix},{index:1,matrix:identityMatrix()}]});viewer.section=true;
const posed=viewer.pickState(200,150);assert.deepEqual(posed.payload.matrices,[{index:0,matrix}]);assert.equal(posed.payload.animated,true);assert.deepEqual(posed.payload.explosion_offsets[0].offset,[0,0,0]);
viewer.explosion=.01;
const picked=viewer.pickState(200,150);assert.deepEqual(picked.payload.visible_indices,[0]);assert.deepEqual(picked.payload.matrices,[{index:0,matrix:identityMatrix()}]);assert.equal(picked.payload.section_y,viewer.center[1]);assert.equal(picked.payload.animated,false);assert.ok(Math.abs(picked.payload.explosion_offsets[0].offset[2]-8.02)<1e-12);
assert.ok(viewer.cameraRadius > viewer.radius);
viewer.design.explosion_gradual_views=[0,2];
assert.deepEqual(viewer.pickState(200,150).payload.explosion_offsets[0].offset,[0,0,.1]);
viewer.supports=true;
assert.ok(Math.abs(viewer.explosionOffset(viewer.design.parts[0])[2]-8.02)<1e-12);
viewer.supports=false;
viewer.housing=true;
assert.deepEqual(viewer.explosionOffset(viewer.design.parts[0]),[0,0,.1]);
viewer.housing=false;
viewer.yaw+=.1;assert.notEqual(viewer.pickState(200,150).key,picked.key);viewer.yaw-=.1;viewer.setVisibility(0,false);assert.deepEqual(viewer.pickState(200,150).payload.visible_indices,[]);viewer.dispose();

// Keep the same open tool and controls while changing language. None of the
// option values, drafts or model data may be derived from a translated caption.
snapshot.modelLabel='Parallel shaft reducer / Spur teeth';
schema.construction_fields=[{key:'io_scheme',label:'Input and output',value:'forward',
  choices:[['forward','Pinion → Wheel'],['reverse','Wheel → Pinion']]},
  {key:'shaft_bushing',label:'Output shaft bushings',value:'none',
    choices:[['none','Standard construction'],...Array.from({length:8},(_,i)=>['part'+i,'Bushing · '+i])]}];
await registry.get('search').open();
const io=search.quick.fields.io_scheme.input,ranking=search.fields.ranking.input;
const axis=search.axesBox.children.find(n=>n.className==='tool-axis');
const mode=axis.children.find(n=>n.tagName==='select'),custom=axis.children.find(n=>n.tagName==='input');
const limits=axis.children.find(n=>n.className==='tool-range').children.map(label=>label.children[0]);
mode.value='custom';mode.dispatchEvent(new Event('change'));
custom.value='53,60:64:2';custom.dispatchEvent(new Event('input'));
ranking.value='ratio';
const originalDraft=structuredClone(search.axes.get('wheel')),originalSnapshot=structuredClone(snapshot);
const languageURL=new URL('../webapp/ui-language.js',import.meta.url);
const lang=new vm.SourceTextModule(fs.readFileSync(languageURL,'utf8'),{initializeImportMeta(meta){meta.url=languageURL.href;}});
await lang.link(graph.resolve);await lang.evaluate();
const {initChoiceMenus}=(await graph.load('./choice-menu.js')).namespace;
globalThis.document=Object.assign(new EventTarget(),document,{body:new Element('body'),documentElement:{},hasFocus:()=>true});
globalThis.window=new EventTarget();
document.body.append(search.root);
// The control preset has a translatable name and technical option captions.
const preset=new Element('select'),presetOption=new Element('option');
preset.id='preset';preset.dataset.noI18n='';preset.setAttribute('aria-label','Control preset');
presetOption.value='native';presetOption.textContent='Pinion';preset.append(presetOption);document.body.append(preset);
const watchers=new Map();
globalThis.MutationObserver=class {
  constructor(callback){this.callback=callback;}
  observe(target){watchers.set(target,this.callback);}
  disconnect(){}
};
const ready=defer();
globalThis.fetch=async()=>({ok:true,json:()=>ready.promise});
const language=lang.namespace.initLanguage('it');
const choices=initChoiceMenus();
const button=select=>select.parent.children.find(n=>n.id===select.id+'-choice');
const list=select=>document.body.children.find(n=>n.id===button(select).getAttribute('aria-controls')).children[1];
const aria=n=>n.getAttribute('aria-label');
const choiceNames=()=>[button(io),list(io),button(ranking),list(ranking)].map(aria);
const english=['Input and output','Input and output','Compare results by','Compare results by'];
await test('choice names exclude the options and arrow before catalog delivery',()=>{
  assert.deepEqual(choiceNames(),english);
});
ready.resolve({translations:{en:{},it:{
  'Input and output':'Ingresso e uscita','Compare results by':'Ordina per','Closest ratio':'Rapporto più vicino',
  'Control preset':'Preset dei comandi',
  'Standard construction':'Costruzione standard','Bushing':'Boccola',
  'Pinion':'Pignone','Wheel':'Ruota','Wheel teeth':'Denti ruota','Parallel shaft reducer':'Riduttore','Spur teeth':'Denti dritti',
  'Ingresso e uscita':'wrong second translation','Pignone':'wrong second translation',
  '{message0} grid mode':'Modalità di griglia: {message0}','{message0} custom grid':'Griglia personalizzata: {message0}',
  '{message0} range: From':'Da: {message0}','{message0} range: To':'A: {message0}','{message0} range: Step':'Incremento: {message0}'
}}});
const ui=await language;
// Deliver native select and label changes, followed by the translator's visit
// to newly inserted presentation nodes (including already translated text).
function flushChoices(){
  for(const [target,callback] of watchers)if(target!==document.body)callback([{type:'characterData',target}]);
  watchers.get(document.body)([{type:'childList',addedNodes:[document.body]}]);
}
await test('late catalog and repeated language changes use the current label only once',()=>{
  flushChoices();
  assert.deepEqual(choiceNames(),['Ingresso e uscita','Ingresso e uscita','Ordina per','Ordina per']);
  assert.equal(button(io).children[0].textContent,'Pignone → Ruota');
  ui.setLanguage('en');flushChoices();
  assert.deepEqual(choiceNames(),english);
  assert.equal(button(io).children[0].textContent,'Pinion → Wheel');
  assert.deepEqual(io.options.map(o=>o.value),['forward','reverse']);
  assert.equal(io.value,'forward');assert.equal(ranking.value,'ratio');
});
await test('open search translates grid names in place and preserves the custom draft',()=>{
  ui.setLanguage('it');flushChoices();
  assert.equal(search.context.textContent.split('\n')[0],'Riduttore / Denti dritti');
  assert.deepEqual([mode,button(mode),custom,...limits].map(aria),['Modalità di griglia: Denti ruota',
    'Modalità di griglia: Denti ruota','Griglia personalizzata: Denti ruota','Da: Denti ruota','A: Denti ruota','Incremento: Denti ruota']);
  ui.setLanguage('en');flushChoices();
  assert.equal(search.context.textContent.split('\n')[0],'Parallel shaft reducer / Spur teeth');
  assert.deepEqual([mode,button(mode),custom,...limits].map(aria),['Wheel teeth grid mode','Wheel teeth grid mode',
    'Wheel teeth custom grid','Wheel teeth range: From','Wheel teeth range: To','Wheel teeth range: Step']);
  assert.ok(search.root.contains(custom));
  assert.equal(custom.value,'53,60:64:2');assert.equal(mode.value,'custom');
  assert.deepEqual(search.axes.get('wheel'),originalDraft);assert.deepEqual(snapshot,originalSnapshot);
});
await test('technical option captions stay literal while their control is named in the current language',()=>{
  ui.setLanguage('it');flushChoices();
  assert.deepEqual([aria(button(preset)),aria(list(preset)),button(preset).children[0].textContent],
    ['Preset dei comandi','Preset dei comandi','Pinion']);
  ui.setLanguage('en');flushChoices();
  assert.equal(aria(button(preset)),'Control preset');
  assert.equal(preset.value,'native');
});
const bushing=search.quick.fields.shaft_bushing.input,options=list(bushing),popup=options.parentElement;
const filter=popup.children[0],down=()=>popup.dispatchEvent(Object.assign(new Event('keydown'),{key:'ArrowDown'}));
Object.assign(globalThis,{innerWidth:1280,innerHeight:720});
let popupOpen=false;
Object.assign(popup,{style:{},showPopover(){popupOpen=true;},hidePopover(){popupOpen=false;}});
for(const query of ['construction','n']){
  await test(`filtered menu keeps keyboard focus when translating "${query}"`,()=>{
    button(bushing).click();
    filter.value=query;filter.dispatchEvent(new Event('input'));
    down();
    const row=options.children[0];
    assert.equal(options.children.length,query==='n'?9:1);
    assert.ok(document.activeElement===row);
    assert.equal(row.textContent,'Standard construction');
    try {
      ui.setLanguage('it');flushChoices();
      assert.deepEqual(options.children.map(n=>n.textContent),query==='n'?['Costruzione standard']:[]);
      const target=query==='n'?row:filter;
      assert.ok(document.activeElement===target,'focus follows the surviving option or returns to search');
      ui.setLanguage('en');flushChoices();
      assert.ok(document.activeElement===target);
      assert.equal(filter.value,query);
      assert.equal(bushing.value,'none');
      assert.equal(options.children.length,query==='n'?9:1);
      assert.equal(options.children[0].textContent,'Standard construction');
    } finally {
      choices.close();ui.setLanguage('en');flushChoices();
    }
  });
}
for(const [query,focus,staysOpen] of [['construction','row',false],['construction','filter',true],['n','row',true]]){
  await test(`background translation of "${query}" with focus on the ${focus} ${staysOpen?'keeps':'closes'} the menu`,()=>{
    const trigger=button(bushing),hasFocus=document.hasFocus,changes=[];
    const onChange=()=>changes.push(bushing.value);
    bushing.addEventListener('change',onChange);
    try {
      trigger.click();
      filter.value=query;filter.dispatchEvent(new Event('input'));
      if(focus==='row')down();
      const current=focus==='row'?options.children[0]:filter;
      assert.ok(document.activeElement===current);
      assert.ok(popupOpen);
      document.hasFocus=()=>false;
      ui.setLanguage('it');flushChoices();
      assert.equal(options.children.length,query==='n'?1:0);
      assert.ok(document.activeElement===(staysOpen?current:document.body),'no focus transfer in the inactive tab');
      assert.deepEqual([popupOpen,trigger.getAttribute('aria-expanded')],[staysOpen,String(staysOpen)]);
      assert.equal(filter.value,query);
      assert.equal(bushing.value,'none');
      assert.deepEqual(changes,[]);
    } finally {
      document.hasFocus=hasFocus;
      bushing.removeEventListener('change',onChange);
      choices.close();ui.setLanguage('en');flushChoices();
    }
  });
}
await test('a disabled focused choice yields to search without stealing focus from another field',()=>{
  button(bushing).click();down();
  assert.ok(document.activeElement===options.children[0]);
  bushing.options[0].disabled=true;flushChoices();
  assert.ok(document.activeElement===filter);
  down();
  assert.ok(document.activeElement===options.children[1]);
  custom.focus();ui.setLanguage('it');flushChoices();
  assert.ok(document.activeElement===custom);
  choices.close();ui.setLanguage('en');flushChoices();
  assert.ok(document.activeElement===custom);
});
for(const mutation of ['disabled','removed']){
  await test(`short menu closes before returning focus when its last choice is ${mutation}`,()=>{
    const trigger=button(preset),rows=list(preset),menu=rows.parentElement;
    let open=false,atFocus;
    Object.assign(menu,{style:{},showPopover(){open=true;},hidePopover(){open=false;}});
    const state=()=>[open,trigger.getAttribute('aria-expanded')];
    const onFocus=()=>{atFocus=state();};
    try {
      trigger.click();
      assert.deepEqual(state(),[true,'true']);
      assert.ok(document.activeElement===rows.children[0]);
      trigger.addEventListener('focus',onFocus);
      if(mutation==='disabled')presetOption.disabled=true;
      else presetOption.remove();
      flushChoices();
      assert.ok(document.activeElement===trigger);
      assert.deepEqual(atFocus,[false,'false']);
      assert.deepEqual(state(),[false,'false']);
      assert.equal(preset.value,mutation==='disabled'?'native':'');
      trigger.click();
      assert.deepEqual(state(),[false,'false'],'no popup until a choice is available again');
    } finally {
      trigger.removeEventListener('focus',onFocus);
      choices.close();presetOption.disabled=false;
      if(!presetOption.parentElement)preset.append(presetOption);
      flushChoices();
    }
  });
}
console.log('Tools state, cancellation, canonical Apply gates, candidate resources and inverse-camera checks passed.');
