// SPDX-License-Identifier: GPL-3.0-only
import {viewer} from './viewer.js';

const $ = selector => document.querySelector(selector);
const canvas = $('canvas'), stage = $('#viewer'), bench = $('.bench');
const sun = $('#sun'), planet = $('#planet'), rpm = $('#rpm');
const buttons = [...document.querySelectorAll('[data-model]')];
const reduced = matchMedia('(prefers-reduced-motion: reduce)');
let unit, current, request, projectURL, selected;
let playing = !reduced.matches, expanded = false, apart = true, flat = false;
const number = value => String(+value.toFixed(2)).replace('-', '−');
const info = {
  cycloidal: {
    fields:['Disc lobes',15,'Ring rollers',16], dimension:['Roller circle','Ø 80 mm'],
    detail:'An eccentric drives a 15-lobe disc inside 16 fixed rollers. The output turns in reverse.',
  },
  parallel: {
    fields:['Pinion teeth',20,'Wheel teeth',60], dimension:['Helix angle','20°'],
    detail:'The 20-tooth pinion drives a 60-tooth wheel. The web app opens the reference pair without the preview bearings.',
  },
  worm: {
    fields:['Worm starts',1,'Wheel teeth',30], dimension:['Worm length','24 mm'],
    detail:'Each turn of this single-start ZA worm advances the wheel by one tooth. The axes are perpendicular.',
  },
  harmonic: {
    fields:['Cup teeth',60,'Spline teeth',62], dimension:['Cup wall','1 mm'],
    detail:'The wave generator flexes a 60-tooth cup against a 62-tooth circular spline. The cup turns in reverse.',
  },
};

const overlay=$('#parts'), note=$('#part-note'), lines=$('#parts svg');
const narrow=matchMedia('(max-width: 950px)');
let markers=[],inspected;
function dock(){
  if(expanded)$('#spec').before(note);
  else (narrow.matches?$('#note-dock'):$('.frame')).append(note);
  unit?.resize();
}
function inspect(chosen,restore=false){
  if(restore)inspected?.button.focus({preventScroll:true});
  inspected=chosen;
  for(const marker of markers){
    marker.button.setAttribute('aria-expanded',String(marker===chosen));
    marker.line.classList.toggle('picked',marker===chosen);
  }
  note.hidden=!chosen;
  if(chosen){
    note.querySelector('b').textContent=chosen.button.getAttribute('aria-label');
    note.querySelector('p').textContent=chosen.text;
    note.scrollIntoView({block:'nearest',behavior:reduced.matches?'instant':'smooth'});
  }
  unit?.highlight(chosen?.button.dataset.part);
}
function svg(tag,parent){
  const el=document.createElementNS(lines.namespaceURI,tag);
  parent.append(el);
  return el;
}
const guides=svg('path',$('.construction'));
function annotate(groups){
  inspect(null);
  overlay.hidden=true;
  lines.replaceChildren();
  overlay.replaceChildren(lines);
  markers=groups.map(({id,title,text},i)=>{
    const button=document.createElement('button');
    button.dataset.part=id;
    button.textContent=String(i+1).padStart(2,'0');
    button.setAttribute('aria-label',`${button.textContent} · ${title}`);
    button.setAttribute('aria-expanded','false');
    button.setAttribute('aria-controls','part-note');
    overlay.append(button);
    const line=svg('g',lines),path=svg('path',line),tip=svg('circle',line);
    tip.setAttribute('r','3');
    const marker={button,text,line,path,tip};
    button.onclick=()=>inspect(inspected===marker?null:marker);
    return marker;
  });
}
// Fit the labels around their projected anchors. Reserve space for the
// dimension, note and the other buttons even on a narrow or rotated view.
function placeLabel(x,y,w,h,used,card){
  const clamp=(a,b,t)=>Math.min(b,Math.max(a,t));
  const fit=(x,y)=>[clamp(20,w-20,x),clamp(x<107?60:20,h-20,y)];
  const clear=([x,y])=>(!card||x<card.x||y<card.y)&&
    used.every(([u,v])=>Math.hypot(u-x,v-y)>=40);
  const start=fit(x,y);
  if(clear(start))return start;
  for(let r=40;r<Math.max(w,h);r+=24){
    for(let i=0;i<16;i++){
      const t=i*Math.PI/8;
      const next=fit(start[0]+r*Math.cos(t),start[1]+r*Math.sin(t));
      if(clear(next))return next;
    }
  }
  return start;
}
function drawLabels(view){
  if(!view||flat||stage.classList.contains('static')||!markers.length){
    overlay.hidden=true;
    guides.removeAttribute('d');
    return;
  }
  const {w,h,labels,axes}=view;
  const card=inspected&&!expanded&&!narrow.matches?
    {x:w-note.offsetWidth-23,y:h-note.offsetHeight-23}:null;
  const used=[],scale=Math.min(w,1.58*h);
  const signature=axes.map(([a,b])=>`M${a}L${b}`).join('');
  if(guides.getAttribute('d')!==signature)guides.setAttribute('d',signature);
  overlay.hidden=false;
  labels.forEach(({base,hit:[x,y],leader:[dx,dy]},i)=>{
    const {button,path,tip}=markers[i];
    const pos=placeLabel(base[0]+dx*scale,base[1]+dy*scale,w,h,used,card);
    used.push(pos);
    const [u,v]=pos,ax=u-x,ay=v-y;
    const d=Math.min(Math.abs(ax),Math.abs(ay));
    const bend=Math.abs(ax)>Math.abs(ay)?[x+Math.sign(ax)*d,v]:[x,v-Math.sign(ay)*d];
    const route=`M${x},${y}L${bend} ${u},${v}`;
    if(path.getAttribute('d')===route)return;
    path.setAttribute('d',route);
    tip.setAttribute('cx',x);tip.setAttribute('cy',y);
    button.style.transform=`translate(${u}px,${v}px) translate(-50%,-50%)`;
  });
}
note.querySelector('button').onclick=()=>inspect(null,true);
narrow.addEventListener('change',dock);
dock();

function updateLinks(){
  const value = Number(rpm.value);
  for (const link of document.querySelectorAll('[data-launch]')) {
    link.href = `app/?model=${selected}&rpm=${value}`;
  }
  if (current?.metadata.id !== selected) {
    $('#save').removeAttribute('href');
    $('#save').setAttribute('aria-disabled','true');
    return;
  }
  const {id,family,parameters} = current.metadata;
  const project = {format:'solidcraft-riduttori/1',family,parameters:{...parameters,input_rpm:value}};
  if (projectURL) URL.revokeObjectURL(projectURL);
  projectURL = URL.createObjectURL(new Blob([JSON.stringify(project,null,2)+'\n'],{type:'application/json'}));
  $('#save').href = projectURL;
  $('#save').download = `${id}-${value}rpm.config.json`;
  $('#save').removeAttribute('aria-disabled');
}
function updateSpeed(){
  const value = Number(rpm.value);
  $('#input-speed').textContent = `${value} rpm`;
  rpm.setAttribute('aria-valuetext', `${value} rpm`);
  rpm.style.setProperty('--level', `${100*value/Number(rpm.max)}%`);
  if (current) $('#output-speed').textContent = `${number(value/current.metadata.signedRatio)} rpm`;
  unit?.speed(value);
  updateLinks();
}

function control(selector,enabled,label,icon){
  const button = $(selector);
  button.setAttribute('aria-pressed',String(enabled));
  button.setAttribute('aria-label',label);
  button.dataset.hint = label;
  if (icon) window.setIcon(button.firstElementChild,icon);
}
function showMotion(assembled,running){
  $('#play').disabled=!assembled;
  const hint=assembled?(running?'Pause motion':'Play motion'):(apart?'Assemble to play':'Assembling…');
  control('#play',running,hint,running?'pause':'play');
}
function play(enabled){
  playing = enabled;
  unit?.motion(enabled && !flat && !stage.classList.contains('static'));
}
function explode(enabled){
  inspect(null);
  apart = enabled;
  unit?.explode(enabled);
  stage.classList.toggle('exploded',enabled);
  $('#assemble').setAttribute('aria-pressed',String(!enabled));
  $('#explode').setAttribute('aria-pressed',String(enabled));
}
function pan(enabled){
  unit?.pan(enabled);
  $('#pan').setAttribute('aria-pressed',String(enabled));
  stage.classList.toggle('panning',enabled);
  $('.orbit span').textContent=enabled?'Drag to move':'Drag to rotate';
  window.setIcon($('.orbit i'),enabled?'pan':'orbit');
}
function expand(enabled){
  expanded = enabled;
  stage.classList.toggle('large',enabled);
  document.documentElement.classList.toggle('locked',enabled);
  $('.viewer-title').hidden = !enabled;
  $(enabled?'#expanded-bench':'#settings').append(bench);
  control('#expand',enabled,enabled?'Close viewer':'Expand viewer',enabled?'close':'expand');
  for (const el of document.querySelectorAll('header,.intro,.rail,main>section:not(.opening),footer,.skip')) el.inert = enabled;
  (enabled && !flat ? canvas : $('#expand')).focus({preventScroll:true});
  dock();
}

function drawProfile(){
  const {metadata:{parameters:p},profiles} = current;
  const ring = p.sun+2*p.planet, radius = p.module*ring/2;
  const r = Math.max(...current.bounds.max.slice(0,2));
  const svg = $('#plan');
  svg.replaceChildren();
  svg.setAttribute('viewBox',`${-1.23*r} ${-1.04*r} ${2.46*r} ${2.37*r}`);
  function add(tag,attrs){
    const node = document.createElementNS(svg.namespaceURI,tag);
    for (const [k,v] of Object.entries(attrs)) node.setAttribute(k,v);
    svg.append(node);
    return node;
  }
  profiles.forEach((d,i)=>add('path',{d,'fill-rule':'evenodd',class:i===0?'sun':''}));
  add('circle',{r:radius,'stroke-dasharray':'1.4 1'});
  const y = r*1.12;
  add('path',{class:'witness',d:`M${-radius} 0V${y+r*.035} M${radius} 0V${y+r*.035} M${-radius} ${y}H${radius}`});
  for (const side of [-1,1]) {
    add('path',{class:'arrowhead',d:`M${side*radius} ${y}l${-side*r*.065} ${r*.022}v${-r*.044}Z`});
  }
  add('text',{'font-size':r*.084,y:r*1.265,'text-anchor':'middle'}).textContent=`Ring pitch Ø ${2*radius} mm`;
}
function profile(enabled){
  flat = enabled && !!current.profiles;
  if(flat)inspect(null);
  stage.classList.toggle('flat',flat);
  $('#plan').toggleAttribute('hidden',!flat);
  if (flat) drawProfile();
  $('#drawing').hidden = !current.profiles;
  control('#drawing',flat,flat?'Show 3D assembly':'Show 2D profiles',flat?'box':'draft');
  play(playing);
  if (!flat) unit?.resize();
}

function commit(data,groups,exploded=apart,keepProfile=flat){
  const rendered=!!groups;
  current = data;
  const {id,family,title,parameters:p,signedRatio} = data.metadata;
  const editable = family==='planetary', ring = p.sun+2*p.planet;
  const ratio = `${number(Math.abs(signedRatio))}:1`;
  const spec = editable ? {
    dimension:['Ring pitch',`Ø ${p.module*ring} mm`],
    detail:`${p.sun}-tooth sun · Three ${p.planet}-tooth planets · ${ring}-tooth fixed ring. Carrier reduction: 1 + ${ring} / ${p.sun} = ${ratio}.`,
  } : info[family];
  if (editable) {sun.value = p.sun; planet.value = p.planet;}
  bench.querySelectorAll('.count').forEach(el=>el.hidden=!editable);
  bench.querySelectorAll('.fixed-spec').forEach((el,i)=>{
    el.hidden = editable;
    if (!editable) {
      el.firstElementChild.textContent = spec.fields[2*i];
      el.lastElementChild.textContent = spec.fields[2*i+1];
    }
  });
  $('#measure-label').textContent = spec.dimension[0];
  $('#measure').textContent = spec.dimension[1];
  $('.viewer-title h2').textContent = title;
  $('#spec').textContent = spec.detail;
  $('#ratio').textContent = ratio;
  bench.setAttribute('aria-label',title+' parameters');
  for (const button of buttons) {
    const chosen = button.dataset.model===family;
    button.setAttribute('aria-pressed',String(chosen));
    if (chosen) button.querySelector('small').textContent = ratio;
  }
  canvas.setAttribute('aria-label',title);
  if (!rendered && !editable) {
    $('.poster').alt=`Exploded view of ${title}`;
    $('.poster').src=`assets/${family}.webp`;
  }
  if (!rendered && expanded) expand(false);
  stage.classList.toggle('static',!rendered);
  $('.controls').hidden = !rendered;
  bench.hidden = false;
  updateSpeed();
  annotate(groups||[]);
  pan(false);
  explode(exploded);
  profile((keepProfile || !rendered) && editable);
  stage.dataset.current = id;
  $('#view-status').textContent = rendered ? '' : 'Static preview · 3D unavailable';
}

async function choose(family,{fromLibrary=false}={}){
  const exploded=fromLibrary||apart;
  const id = family==='planetary' ? `planetary-${sun.value}-${planet.value}` : family;
  request?.abort();
  request = new AbortController();
  const {signal} = request;
  selected = id;
  updateLinks();
  for (const button of buttons) button.classList.toggle('pending',button.dataset.model===family);
  stage.setAttribute('aria-busy','true');
  const hint = setTimeout(()=>{if (!signal.aborted) $('#view-status').textContent='Loading model…';},300);
  try {
    const response = await fetch(new URL(`./${id}.json`,import.meta.url),{signal});
    if (!response.ok) throw Error(`Missing model: ${id}`);
    const data = await response.json();
    if (data.metadata.id!==id || data.metadata.family!==family) throw Error('Wrong model');
    let groups;
    if (unit) {
      try {
        groups = await unit.select(id,data,signal,exploded);
      } catch (error) {
        if (!signal.aborted) console.warn('Using the static view:',error);
      }
    }
    if (!signal.aborted) commit(data,groups,exploded,!fromLibrary&&flat);
  } catch (error) {
    if (signal.aborted) return;
    if (current?.profiles) {
      sun.value = current.metadata.parameters.sun;
      planet.value = current.metadata.parameters.planet;
    }
    selected = current?.metadata.id ?? 'cycloidal';
    updateLinks();
    $('#view-status').textContent = 'Could not load this model. Select it to retry.';
  } finally {
    clearTimeout(hint);
    if (!signal.aborted) {
      stage.setAttribute('aria-busy','false');
      buttons.forEach(button=>button.classList.remove('pending'));
    }
  }
}

$('#ticks').setAttribute('d',Array.from({length:180},(_,i)=>{
  const a=i*Math.PI/90, c=Math.cos(a), s=Math.sin(a), n=i%5?3:8;
  return `M${c*257} ${s*257}l${c*n} ${s*n}`;
}).join(''));
buttons.forEach((button,i)=>{
  button.onclick = ()=>{
    const top=$('.frame').getBoundingClientRect().top;
    if(top<0)window.scrollBy({top:top-16,behavior:reduced.matches?'instant':'smooth'});
    choose(button.dataset.model,{fromLibrary:true});
  };
  button.onkeydown = event=>{
    const step = {ArrowLeft:-1,ArrowRight:1}[event.key];
    if (!step) return;
    event.preventDefault();
    const next = buttons[(i+step+buttons.length)%buttons.length];
    next.focus();next.click();
  };
});
sun.onchange = planet.onchange = ()=>choose('planetary');
rpm.oninput = updateSpeed;
$('.rail').hidden = false;
try { unit = viewer(canvas,$('#axes'),drawLabels,showMotion); }
catch (error) { console.warn('3D preview unavailable:',error); }
$('#play').onclick = ()=>play(!playing);
$('#assemble').onclick = ()=>explode(false);
$('#explode').onclick = ()=>explode(true);
$('#pan').onclick = ()=>pan(!stage.classList.contains('panning'));
$('#drawing').onclick = ()=>profile(!flat);
$('#expand').onclick = ()=>expand(!expanded);
$('#reset').onclick = ()=>{inspect(null);pan(false);unit.reset();};
canvas.addEventListener('pointerdown',()=>{if(inspected)inspect(null);});
canvas.ondblclick = ()=>{if (current && unit) expand(!expanded);};
document.addEventListener('keydown',e=>{
  if(e.key!=='Escape')return;
  if(inspected)inspect(null,true);
  else if(expanded)expand(false);
  else if(stage.classList.contains('panning'))pan(false);
});
reduced.addEventListener('change',()=>play(!reduced.matches));
canvas.addEventListener('webglcontextlost',()=>{
  if (current) commit(current,false);
});
canvas.addEventListener('webglcontextrestored',()=>{
  if (current) choose(current.metadata.family);
});
choose('cycloidal');
