// SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
// SPDX-License-Identifier: GPL-3.0-only
// Inspect the SVG emitted by the viewer without starting WebGL.
import assert from 'node:assert/strict';
import {getEventListeners} from 'node:events';
import test from 'node:test';
import {fileURLToPath} from 'node:url';
import {webModules} from './webapp_modules.mjs';

const {load}=webModules(fileURLToPath(new URL('../',import.meta.url)));
const {ModelViewer,viewOrientation}=(await load('./viewer.js')).namespace;
const {translate}=(await load('./ui-language.js')).namespace;
function element(tag) {
  return Object.assign(new EventTarget(),{
    tag,children:[],dataset:{},style:{setProperty(){}},
    setAttribute(k,v){this[k]=v;},removeAttribute(k){delete this[k];},
    append(...nodes){this.children.push(...nodes);},
    prepend(...nodes){this.children.unshift(...nodes);},
    insertBefore(node,ref){this.children.splice(this.children.indexOf(ref),0,node);},
    replaceChildren(...nodes){this.children=tag==='svg'?nodes[0].children:nodes;},
    click(){if(!this.disabled)this.dispatchEvent(new Event('click'));},
    focus(){document.activeElement=this;},
    getBoundingClientRect(){return {width:320,height:240};},
    getContext(){
      return new Proxy({
        createProgram:()=>({}),createShader:()=>({}),createBuffer:()=>({}),
        getProgramParameter:()=>true,getShaderParameter:()=>true,NO_ERROR:0,getError:()=>0
      },{get:(gl,key)=>gl[key]??(()=>{})});
    }
  });
}
const cube=element('svg');
globalThis.document=Object.assign(new EventTarget(),{
  createDocumentFragment:element,createElementNS:(_,tag)=>element(tag),createElement:element,
  getElementById:id=>id==='viewport-cube'?cube:null
});
globalThis.ResizeObserver=class {
  targets=new Set();
  constructor(callback){this.callback=callback;}
  observe(target){
    this.targets.add(target);
    target.resize=(width,height)=>this.callback([{target,contentRect:{width,height}}]);
  }
  unobserve(target){this.targets.delete(target);delete target.resize;}
  disconnect(){for(const target of this.targets)this.unobserve(target);}
};
const viewer=new ModelViewer(element('canvas'));
function draw(direction) {
  Object.assign(viewer,viewOrientation(direction));
  viewer.renderCube();
  return {
    labels:cube.children.filter(n=>n.tag==='text').map(n=>n.textContent),
    titles:cube.children.filter(n=>n.tag==='polygon').map(n=>n.children[0].textContent)
  };
}

// Keep the Back command distinct from the rear face, including shared targets.
const catalog={translations:{it:{Back:'Indietro','Back face':'Retro','Right face':'Destra','Top face':'Alto'}}};
const rear=draw([0,1,0]);
const localized=rear.titles.map(title=>translate(title,'it',catalog));
assert.equal(localized[4],'Retro');
assert.ok(localized.includes('Destra / Retro'));
assert.ok(localized.includes('Destra / Retro / Alto'));
assert.ok(localized.every(title=>!title.includes('Indietro')));

const targets=new Set();
for (const [direction,face] of [
  [[0,-1,0],'Front'],[[0,1,0],'Back'],[[1,0,0],'Right'],
  [[-1,0,0],'Left'],[[0,0,1],'Top'],[[0,0,-1],'Bottom']
]) {
  const {labels,titles}=draw(direction);
  assert.deepEqual(labels,[face.toUpperCase()]);
  assert.equal(titles.length,9);
  assert.equal(titles[4],face+' face');
  for (const title of titles) {
    assert.ok(title.split(' / ').includes(face+' face'),title);
    targets.add(title);
  }
}
assert.equal(targets.size,26);

// Edge tiles cannot occlude the ends of long words. Even a near-edge-on
// face with too little room for a label retains all nine hover targets.
assert.deepEqual(draw([1,1,1]).labels.sort(),['BACK','RIGHT','TOP']);
assert.ok(cube.children.slice(-3).every(n=>n.tag==='text'));
const grazing=draw([.05,-1,.05]);
assert.deepEqual(grazing.labels,['FRONT']);
assert.equal(grazing.titles.length,27);

// Changing language resizes the same SVG text. At 45 degrees the left
// face is 41.83 px wide. Fit the longer caption, then restore the short one.
draw([-1,-1,0]);
const left=cube.children.find(n=>n.textContent==='LEFT');
left.resize(19,13);
const original=left.transform;
left.textContent='IZQUIERDA';
document.dispatchEvent(new Event('ratiolab-language-change'));
left.resize(48,13);
const angle=Number(left.transform.match(/rotate\(([^)]+)\)/)[1])*Math.PI/180;
const scale=Number(left.transform.match(/scale\(([^)]+)\)/)[1]);
assert.ok(scale>=.8);
assert.ok(scale*(48*Math.abs(Math.cos(angle))+13*Math.abs(Math.sin(angle)))<41.84);
left.textContent='LEFT';
document.dispatchEvent(new Event('ratiolab-language-change'));
left.resize(19,13);
assert.equal(left.transform,original);

// Run both real proposal controllers with a small triangle in place of the
// worker's mesh. The preview has its own canvas, but the cube is global.
const {initTools}=(await load('./tools.js')).namespace;
const events=new EventTarget(),registry=new Map();
const snapshot={token:{identity:1},family:'parallel',parameters:{variant:'spur'},design:{analysis:{signed_ratio:-3}}};
const {panels}=initTools({
  viewer,events,engine:new EventTarget(),snapshot:()=>snapshot,matches:token=>token.identity===1,
  registerTool:(key,controller)=>registry.set(key,controller),setDockPanel(){},pauseForAnalysis(){},setAnalysisActive(){},
  async request(method){
    if(method==='search_schema')return {supported:true,variables:[],quick:{
      variants:[{value:'spur',teeth:'spur',label:'Spur'}],teeth:{spur:'Spur'}}};
    if(method==='search_quick')return {query_id:'q',data:{quick:true,complete:true,visited:1,total:1,
      settings:{tolerance_percent:1},proposals:[{ratio:-3,error_percent:0,values:{variant:'spur'},changes:{wheel:63}}]}};
    if(method!=='backlash'&&method!=='search_preview')throw Error(method);
    const part={index:0,role:'gear',color:[1,1,1],bounds_mm:{minimum:[0,0,0],maximum:[1,1,0]},
      mesh:{vertex_count:3,positions:0,normals:1}};
    return {query_id:'q',data:{applicable:true},candidate:{motion:{},parts:[part]},
      buffers:[new Float32Array([0,0,0,1,0,0,0,1,0]).buffer,new Float32Array(9).buffer]};
  }
});
for(const key of ['backlash','search'])await test(`${key} preview leaves the main cube responsive to language changes`,async()=>{
  viewer.setView('back');
  viewer.fit();
  const nodes=[...cube.children],right=nodes.find(n=>n.textContent==='RIGHT');
  right.resize(27,13);
  const english=right.transform;
  const listeners=()=>[getEventListeners(cube,'keydown').length,
    getEventListeners(document,'ratiolab-language-change').length];
  const initial=listeners();
  const panel=panels.get(key);
  await registry.get(key).open({quick:true});
  try{
    panel.run.click();
    await new Promise(resolve=>setImmediate(resolve));
    const canvas=panel.preview.children.at(-1);
    assert.equal(canvas?.tag,'canvas',canvas?.textContent??panel.summary.textContent);
    assert.ok(nodes.every((n,i)=>n===cube.children[i]),'opening the preview replaced the cube');
    assert.deepEqual(listeners(),initial);
    canvas.dispatchEvent(Object.assign(new Event('keydown'),{key:'ArrowRight'}));
    assert.ok(nodes.every((n,i)=>n===cube.children[i]),'orbiting the preview replaced the cube');
  }finally{
    events.dispatchEvent(new Event('toolclose'));
  }
  assert.equal(panel.preview.children.length,0);
  assert.deepEqual(listeners(),initial);
  const label=cube.children.find(n=>n.textContent==='RIGHT');
  assert.ok(label===right,'closing the preview replaced the cube');
  label.textContent='DERECHA';
  document.dispatchEvent(new Event('ratiolab-language-change'));
  assert.equal(typeof label.resize,'function','the displayed label was not remeasured');
  label.resize(41,13);
  assert.notEqual(label.transform,english);
});
