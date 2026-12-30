// SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
// SPDX-License-Identifier: GPL-3.0-only
// node --experimental-vm-modules tests/webapp_mixed.mjs
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import {fileURLToPath} from 'node:url';
import {webModules} from './webapp_modules.mjs';

const root=fileURLToPath(new URL('../',import.meta.url));
const {load,resolve}=webModules(root);
const {BrowserDocument}=(await load('./document.js')).namespace;
const planetary={key:'planetary',fields:['input_rpm','width','bore'].map(key=>({key,type:'number'})),
  defaults:{input_rpm:1500,width:14,bore:12},options:[
    {key:'variant',type:'choice',default:'standard',choices:[{value:'standard'},{value:'mixed'}]},
    {key:'construction_preset',type:'choice',default:'standard'},
    {key:'bearing_mode',type:'choice',default:'shaft'},
  ]};
const example={...planetary,fields:[...planetary.fields,{key:'stage_count',type:'integer'}],
  defaults:{input_rpm:3000,width:10,bore:6,stage_count:3},
  options:[planetary.options[0],{key:'kind3',type:'choice',default:'parallel'},{key:'kind4',type:'choice',default:'planetary'}]};
const project=new BrowserDocument();
project.replace('planetary',planetary,{construction_preset:'cage'});
// Mixed is a persisted schema. It is no longer an entry in the model picker.
project.selectModel(planetary.key,planetary,{variant:'mixed'});
project.ensure(example);
assert.deepEqual(project.values(example).values,{...example.defaults,variant:'mixed',kind3:'parallel'});
project.editNumber('width','11.75');
project.editOption('kind3','planetary');
project.selectModel('planetary',planetary,{variant:'standard'});
project.ensure(planetary);
assert.deepEqual(project.values(planetary).values,{...planetary.defaults,variant:'standard',construction_preset:'cage',bearing_mode:'shaft'});
project.editOption('variant','mixed');project.ensure(example);
assert.equal(project.values(example).values.width,11.75);
assert.equal(project.values(example).values.kind3,'planetary');
project.undo();
assert.equal(project.values(planetary).values.input_rpm,1500);
project.redo();
assert.equal(project.values(example).values.input_rpm,3000);
const train={...example,options:[...example.options,...['body3','link3'].map(key=>({key,type:'choice',default:'standard'}))]};
for(const catalog of [true,false]){
  const d=new BrowserDocument();
  const select=variant=>catalog?d.selectModel('planetary',planetary,{variant}):d.editOptions({variant});
  d.replace('planetary',planetary);
  select('mixed');d.ensure(train);
  d.editOptions({kind3:'planetary',body3:'split_cage',link3:'shaft'});
  d.editNumber('width','-');
  select('two_stage');d.ensure(planetary);
  assert.deepEqual(d.values(planetary).values,{...planetary.defaults,variant:'two_stage',construction_preset:'standard',bearing_mode:'shaft'});
  d.editNumber('width','13,000');
  select('third');d.ensure(planetary);
  assert.equal(d.entries.width.text,'13,000');
  d.applyProposal(planetary,{...planetary.defaults,variant:'standard'});
  assert.ok(!('kind3' in d.activeOptions()));
  d.undo();assert.equal(d.entries.width.text,'13,000');
  d.redo();select('mixed');d.ensure(train);
  assert.equal(d.entries.width.text,'-');
  assert.deepEqual(d.activeOptions(),{variant:'mixed',kind3:'planetary',body3:'split_cage',link3:'shaft'});
  d.replace('planetary',planetary);select('mixed');d.ensure(train);
  assert.equal(d.entries.width.text,'10');
  assert.equal(d.activeOptions().body3,'standard');
}
for(const [family,key,initial,restricted,blocked,allowed] of [
  ['differential','carrier_style','open','split',['cage','windowed'],'standard'],
  ['cycloidal','bearing_mode','manual','shaft',['two_sided_pin_support'],'lobed'],
]){
  const schema={...planetary,key:family,options:[planetary.options[1],{key,type:'choice',default:initial}]};
  for(const preset of [...blocked,allowed]){
    const d=new BrowserDocument();
    d.replace(family,schema,{construction_preset:preset});
    const before=structuredClone(d.state);
    d.editOption(key,restricted);
    const expected=blocked.includes(preset)?'standard':preset;
    assert.equal(d.activeOptions().construction_preset,expected);
    assert.equal(d.values(schema).values.construction_preset,expected);
    assert.equal(d.past.length,1);
    d.undo();assert.deepEqual(d.state,before);
    d.redo();assert.equal(d.draft.options.construction_preset,expected);
    d.editOption('construction_preset',blocked[0]); // stale control during schema refresh
    assert.equal(d.activeOptions().construction_preset,'standard');
    d.editOption(key,initial);
    d.editOption('construction_preset',preset);
    assert.equal(d.activeOptions().construction_preset,preset);
  }
}
const parallel={...planetary,key:'parallel'};
for(const variant of ['two_stage','three_stage','two_stage_helical','three_stage_helical','two_stage_double','three_stage_double','helical']){
  for(const catalog of [true,false]){
    const d=new BrowserDocument();
    d.replace('parallel',parallel,{variant:'spur',construction_preset:'double_hub'});
    if(catalog)d.selectModel('parallel',parallel,{variant});
    else d.editOption('variant',variant);
    const expected=variant==='helical'?'double_hub':'standard';
    assert.equal(d.draft.options.construction_preset,expected,variant);
    assert.equal(d.past.length,1);
    d.undo();
    assert.equal(d.draft.options.variant,'spur');
    assert.equal(d.draft.options.construction_preset,'double_hub');
    d.redo();
    assert.equal(d.draft.options.construction_preset,expected);
  }
}
const {ModelViewer}= (await load('./viewer.js')).namespace;
const view=Object.assign(Object.create(ModelViewer.prototype),{
  yaw:0.72,pitch:-1.1,roll:-0.35,panOffset:[8,-42,6],center:[12,20,45],radius:130,explodedRadius:190,zoom:1.75,explosion:0,
});
const origin=[-19,54,51];
assert.equal(typeof view.wheelAngle,'function','the handle must invert the viewer projection');
for (const pitch of [0,-1.1,-2.5,-Math.PI]) {
  view.pitch=pitch;
  for (const degrees of [0,45,90,120,180,270,359]) {
    const theta=degrees*Math.PI/180;
    const point=view.projectPoint([origin[0]+54*Math.cos(theta),origin[1]+54*Math.sin(theta),51],850,490);
    const actual=view.wheelAngle(origin,point,850,490,54);
    assert.ok(Math.abs((actual-degrees+540)%360-180)<1e-6);
  }
}
assert.equal(view.wheelAngle(origin,view.projectPoint(origin,850,490),850,490,54),null);
view.pitch=-Math.PI/2;
assert.equal(view.wheelAngle(origin,[110,90],850,490,54),null);

class Element extends EventTarget {
  constructor(){super();this.children=[];this.dataset={};this.style={};}
  setAttribute(name,value){this[name]=String(value);}
  toggleAttribute(name,value){this[name]=value;}
  append(...children){for(const c of children){this.children.push(c);c.parentElement=this;}}
  replaceChildren(...children){this.children=[];this.append(...children);}
  showModal(){this.open=true;}
  close(){this.open=false;}
  focus(){}
  click(){if(!this.disabled)this.dispatchEvent(new Event('click'));}
  setPointerCapture(id){this.pointer=id;}
  hasPointerCapture(id){return this.pointer===id;}
  releasePointerCapture(){this.pointer=null;}
  matches(){return false;}
  getAnimations(){return [];}
  querySelector(){return this.children[0];}
}
const elements=new Map();
const el=id=>{if(!elements.has(id))elements.set(id,new Element());return elements.get(id);};
globalThis.document=Object.assign(new EventTarget(),{title:'RatioLab',body:new Element(),createElement:()=>new Element(),getElementById:el});
const source=fs.readFileSync(root+'webapp/app.js','utf8').replace(/setup\(\);\s*$/,`
  export {doc,changeOption,modelValues,classify,mixedBodyChoices,renderMixed,syncModelVisibility,setPlaying,playing};
  export function slide(){changeExplosion();}
  export function accept(result,page){design=result;validToken=doc.token();tab=page;}
  export function attach(v){viewer=v;}
  export function catalogTest(family){catalog={families:[family]};installModelCatalog({close(){}});}
  export function open(s,v){schema=s;doc.replace('planetary',s,v);}
`);
const app=new vm.SourceTextModule(source);
await app.link(resolve);await app.evaluate();
const {doc,open,changeOption,modelValues,classify,mixedBodyChoices}=app.namespace;
const all=n=>[n,...n.children.flatMap(all)];
open(example,{variant:'mixed',width:22,bore:8});
const singleStage={...planetary,options:[{key:'variant',type:'choice',default:'spur',label:'Tooth type',
  choices:['spur','helical','double'].map(value=>({value,label:value}))}]};
app.namespace.catalogTest(singleStage);
el('model-catalog-open').click();
const picker=all(document.body).find(e=>e.dataset.catalogOption==='tooth_type');
assert.deepEqual(picker.children.map(o=>o.value),['spur','helical','double']);
assert.equal(picker.value,'spur');
assert.equal(doc.draft.options.variant,'mixed');
all(document.body).find(e=>e.textContent==='Use model').click();
assert.equal(doc.draft.options.variant,'spur');
assert.ok(doc.undo());
assert.equal(doc.draft.options.variant,'mixed');
assert.equal(doc.values(example).values.width,22);
const fields=Object.entries({stage_count:3,angle3:10,wheel3:54,sun3:18,wheel4:54,plate:8,input_torque:4,efficiency:90}).map(([key,value])=>({key,type:'number',default:value}));
const options=Object.entries({variant:'mixed',kind3:'parallel',body3:'standard'}).map(([key,value])=>({key,type:'choice',default:value}));
const schema={fields,options,defaults:{}};
open(schema,{angle3:72.358,body3:'hub'});
assert.equal(modelValues().values.angle3,72.358);
const choices=['standard','hub','split_cage','spoked','skeleton'].map(value=>({value}));
assert.deepEqual(mixedBodyChoices(choices,'parallel').map(c=>c.value),['standard','hub','spoked']);
assert.deepEqual(mixedBodyChoices(choices,'planetary').map(c=>c.value),['standard','split_cage','skeleton']);
doc.editNumber('wheel4','-');
doc.editNumber('sun3','');
doc.draft.options.io_scheme='unused';
assert.deepEqual(modelValues().errors,{});
assert.ok(!('io_scheme' in modelValues().values));
assert.ok(!('plate' in modelValues().values));
assert.equal(modelValues().values.input_torque,4);
assert.equal(modelValues().values.efficiency,90);
changeOption('kind3','planetary');
assert.equal(doc.draft.options.body3,'standard');
assert.ok(modelValues().errors.sun3);
doc.undo();
assert.equal(doc.draft.options.body3,'hub');
assert.equal(doc.draft.options.kind3,'parallel');
assert.equal(modelValues().values.angle3,72.358);
assert.equal(classify({key:'construction_preset'})[0],'assembly');
const stage_results=[900,270,-90].map((output_rpm,i)=>({input_rpm:[3000,900,270][i],output_rpm,
  kind:i===2?'parallel':'planetary',origin_xy:[0,0],output_xy:[0,i===2?54:0],z_mm:i*29}));
schema.fields.push(...['width','bore','pinion3','module3','spacing3','sun4','planet4','planets4','module4','spacing4'].map(key=>({key,type:'number',default:10})));
schema.options.push({key:'link3',type:'choice',default:'standard'},{key:'kind4',type:'choice',default:'planetary'});
for(const spec of schema.options)spec.choices=choices;
open(schema,{angle3:90});
function editor(page){
  app.namespace.accept({analysis:{kinematics:{stage_results}}},page);
  const panel=new Element();
  app.namespace.renderMixed(panel);
  return all(panel);
}
const dimensions=editor('dimensions');
assert.equal(dimensions.find(n=>n.dataset.stage==='3')['aria-pressed'],'true');
assert.ok(dimensions.some(n=>n.textContent==='-90'));
assert.ok(dimensions.some(n=>n.textContent==='54 mm'));
assert.ok(!dimensions.some(n=>n.dataset.field==='sun3'));
assert.ok(editor('assembly').some(n=>n.dataset.field==='body3'));
dimensions.find(n=>n.dataset.position==='180').click();
assert.equal(modelValues().values.angle3,180);
doc.undo();
assert.equal(modelValues().values.angle3,90);
dimensions.find(n=>n.id==='add-stage').click();
assert.equal(modelValues().values.stage_count,4);
assert.ok(editor('dimensions').find(n=>n.id==='add-stage').disabled);
open(schema,{angle3:90});
doc.entries.wheel3={text:'54,0',typed:true};
const handle=el('mixed-handle');
handle.append(new Element());
view.pitch=0;view.yaw=0;view.roll=0;
view.canvas={getBoundingClientRect:()=>({width:850,height:490,left:12,top:39})};
app.namespace.attach(view);
view.hidden=new Set();
app.namespace.syncModelVisibility(true);
assert.ok(view.isVisible({index:0,role:'support'}));
assert.ok(view.isVisible({index:1,role:'gear'}));
editor('dimensions');
const [x,y]=view.projectPoint([0,54,58],850,490);
const [tx,ty]=view.projectPoint([-54,0,58],850,490);
const pointer=(type,x,y)=>handle.dispatchEvent(Object.assign(new Event(type),{pointerId:5,button:0,clientX:x+15,clientY:y+42}));
assert.equal(parseFloat(handle.style.left),x);
view.explosion=.75;
view.wheelGuide.redraw();
assert.ok(handle.hidden);
view.explosion=0;view.hidden.add(0);
view.wheelGuide.redraw();
assert.ok(handle.hidden);
view.hidden.clear();view.wheelGuide.redraw();
assert.ok(!handle.hidden);
pointer('pointerdown',x,y);pointer('pointermove',tx,ty);
assert.equal(el('mixed-preview').r,'270');
assert.ok(Math.abs(parseFloat(handle.style.left)-tx)<1e-6);
assert.equal(doc.past.length,0);
document.dispatchEvent(Object.assign(new Event('keydown'),{key:'Escape'}));
pointer('pointerup',tx,ty);
assert.equal(doc.past.length,0);
assert.equal(parseFloat(handle.style.left),x);
for(const [type,point] of [['pointercancel',[tx,ty]],['lostpointercapture',[tx,ty]],['pointerup',[x,y]],['pointerup',view.projectPoint([0,0,58],850,490)]]){
  pointer('pointerdown',x,y);pointer('pointermove',tx,ty);pointer(type,...point);
  assert.equal(doc.past.length,0,type);
  assert.equal(parseFloat(handle.style.left),x);
}
pointer('pointerdown',x,y);pointer('pointermove',tx,ty);pointer('pointerup',tx,ty);
assert.equal(doc.past.length,1);
assert.equal(modelValues().values.angle3,180);
view.wheelGuide?.close();
assert.ok(handle.hidden);
open(planetary,{variant:'standard'});
app.namespace.syncModelVisibility(true);
assert.ok(!view.isVisible({index:0,role:'support'}));
globalThis.requestAnimationFrame=()=>1;
globalThis.cancelAnimationFrame=()=>{};
const matrix=[0,1,0,0,-1,0,0,0,0,0,1,0,10,5,0,1];
view.meshes=[{part:{index:0,role:'gear',explosion_offset_mm:[0,0,20]},matrix}];
Object.assign(view.canvas,{width:850,height:490});
for(const variant of ['mixed','standard']){
  open(variant==='mixed'?schema:planetary,{variant});
  view.design={family:'planetary',values:{variant},motion:{supported:true}};
  app.namespace.accept(view.design,'motion');
  view.explosion=.5;
  app.namespace.setPlaying(true);
  assert.equal(view.explosion,variant==='mixed'?.5:0);
  el('explosion').value='.75';app.namespace.slide();
  assert.equal(app.namespace.playing,variant==='mixed');
  const {payload}=view.pickState(410,240);
  assert.equal(payload.animated,variant==='mixed');
  assert.equal(payload.matrices[0].matrix[12],variant==='mixed'?10:0);
  assert.deepEqual(payload.explosion_offsets[0].offset,[0,0,15]);
  app.namespace.setPlaying(false);
}
console.log('Mixed stage projection, schema, body selection, reload and history passed.');
