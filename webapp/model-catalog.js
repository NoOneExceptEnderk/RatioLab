// SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
// SPDX-License-Identifier: GPL-3.0-only
const node = (tag,text,cls) => {const n=document.createElement(tag);if(text!=null)n.textContent=text;if(cls)n.className=cls;return n;};
export function selectionSummary(family, options={}) {
  const variant=family.options.find(o=>o.key==='variant');
  const value=options.variant??variant?.default??'';
  const parts=[];
  if(family.key==='parallel') {
    const count=value.startsWith('three_stage')?3:value.startsWith('two_stage')?2:1;
    parts.push(`${count} ${count===1?'stage':'stages'}`,value.endsWith('helical')?'Helical':value.endsWith('double')?'Double helical':'Spur');
  } else if(variant) parts.push(variant.choices.find(c=>c.value===value)?.label??'Standard');
  for(const key of ['configuration','double_style']) {
    if(key==='double_style'&&(family.key==='double'||!['double','two_stage_double','three_stage_double','double_helical'].includes(value)))continue;
    const spec=family.options.find(o=>o.key===key);
    if(spec)parts.push(spec.choices.find(c=>c.value===(options[key]??spec.default))?.label);
  }
  return parts.filter(Boolean).join(' · ')||'Standard';
}
export function variantControls(family, value) {
  const variant=family.options.find(option=>option.key==='variant');
  if (!variant) return [];
  if (family.key==='parallel' || family.key==='planetary') {
    // A saved train can seed the choice of teeth, never the number of stages.
    const teeth=value.endsWith('helical')?'helical':value.endsWith('double')?'double':'spur';
    return [{...variant,key:'tooth_type',value:teeth,option_key:'variant'}];
  }
  return [{...variant,value,option_key:'variant'}];
}

export function initModelCatalog({getCatalog,catalogImage,getSelection,onApply,onClose=()=>{},composer}) {
  const opener=document.getElementById('model-catalog-open');
  const dialog=node('dialog',null,'model-catalog');dialog.id='model-catalog';
  dialog.setAttribute('aria-labelledby','catalog-title');
  const header=node('header'),title=node('h2','Model catalog');title.id='catalog-title';header.append(title);
  const close=node('button','×','catalog-close');close.setAttribute('aria-label','Close');close.addEventListener('click',()=>dialog.close());header.append(close);dialog.append(header);
  const add=node('button','Add stage'),manage=node('div',null,'stage-management');
  const context=node('span'),arrange=node('button','Arrange stages'),remove=node('button','Remove stage');
  manage.append(context,arrange,remove);dialog.append(manage);
  const search=node('input');search.type='search';search.placeholder='Search models…';search.setAttribute('aria-label','Search models');dialog.append(search);
  const body=node('div',null,'catalog-body'),grid=node('div',null,'catalog-grid'),detail=node('section',null,'catalog-detail');
  grid.setAttribute('aria-label','Models');body.append(grid,detail);dialog.append(body);
  const empty=node('p','No matching models.','catalog-empty');grid.append(empty);
  const footer=node('footer'),hint=node('span','Choose a model, then its variants.');footer.append(hint);
  const cancel=node('button','Cancel');cancel.addEventListener('click',()=>dialog.close());footer.append(cancel);
  const apply=node('button','Use model','primary');footer.append(add,apply);dialog.append(footer);document.body.append(dialog);
  hint.setAttribute('role','status');
  let intent,selected,options={},cards=new Map(),serial=0;
  const candidate=()=>({family:selected.key,angle:0,parameters:Object.fromEntries(
    Object.entries(options).filter(([key])=>['variant','double_style','configuration'].includes(key)))});
  async function checkActions() {
    const request=++serial, {multiple,caption,ready}=composer.context();
    manage.hidden=!multiple||!!intent;add.hidden=intent==='replace';apply.hidden=intent==='add';context.textContent=caption;arrange.disabled=!ready;
    apply.textContent=multiple?'Replace stage':'Use model';
    apply.disabled=multiple;add.disabled=true;
    const {reason,eligible}=await composer.check(candidate());
    if(request!==serial)return;
    hint.textContent=(intent==='replace'&&eligible ? '' : reason)||'Choose a model, then its variants.';
    add.disabled=!!reason;apply.disabled=multiple && (!eligible || !ready);
  }
  add.onclick=()=>{dialog.close();composer.arrange(arrangeStages,candidate());};
  arrange.onclick=()=>{dialog.close();composer.arrange(arrangeStages);};
  remove.onclick=()=>{dialog.close();composer.remove();};
  const image=key=>{const frame=node('div',null,'catalog-image'),img=node('img');img.src=catalogImage(key);img.alt='';img.width=480;img.height=320;frame.append(img);return frame;};
  function renderDetail() {
    detail.replaceChildren(image(selected.key),node('h3',selected.label),node('p',selected.description,'muted'));
    const variant=selected.options.find(o=>o.key==='variant');
    const specs=variantControls(selected,options.variant??variant?.default??'');
    if(specs.length)options.variant=specs[0].value;
    specs.push(...selected.options.filter(o=>['configuration','double_style'].includes(o.key)&&!(o.key==='double_style'&&selected.key==='double')&&o.type==='choice'&&
      (o.key!=='double_style'||['double','double_helical'].includes(options.variant))).map(o=>({...o,value:options[o.key]??o.default})));
    for(const spec of specs) {
      const label=node('label',spec.label??'Variant'),select=node('select');select.setAttribute('aria-label',spec.label??'Variant');
      for(const choice of spec.choices){const option=node('option',choice.label);option.value=choice.value;select.append(option);}
      select.value=spec.value;
      select.dataset.catalogOption=spec.key;
      select.addEventListener('change',()=>{options[spec.option_key??spec.key]=select.value;renderDetail();queueMicrotask(()=>detail.querySelector('select[data-catalog-option="'+spec.key+'"]')?.nextElementSibling?.focus());});
      label.append(select);detail.append(label);
    }
    if(!specs.length)detail.append(node('p','Standard','muted'));
    for(const [key,card] of cards)card.setAttribute('aria-pressed',String(key===selected.key));
    checkActions();
  }
  function choose(family) {
    selected=family;
    const current=getSelection(family.key);
    options={...Object.fromEntries(family.options.filter(o=>o.type==='choice').map(o=>[o.key,o.default])),...current};
    renderDetail();
  }
  function filter() {
    const query=search.value.trim().toLocaleLowerCase();let count=0;
    for(const [key,card] of cards){
      const family=getCatalog().families.find(f=>f.key===key);
      const text=[card.textContent,family.label,key,family.description].join(' ');
      card.hidden=!text.toLocaleLowerCase().includes(query);
      if(!card.hidden)++count;
    }
    empty.hidden=!!count;
  }
  function open(action=null){
    intent=action;
    const catalog=getCatalog();if(!catalog)return;
    grid.replaceChildren(empty);cards=new Map();search.value='';
    for(const family of catalog.families){const card=node('button',null,'catalog-card');card.type='button';card.dataset.family=family.key;card.append(image(family.key),node('span',family.label));card.addEventListener('click',()=>choose(family));cards.set(family.key,card);grid.append(card);}
    choose(catalog.families.find(f=>f.key===document.getElementById('family').value)??catalog.families[0]);filter();dialog.showModal();search.focus();
  }
  opener.addEventListener('click',()=>open());
  dialog.addEventListener('close',onClose);
  search.addEventListener('keydown',event=>{
    if(event.key==='Escape'){event.preventDefault();dialog.close();}
  });
  search.addEventListener('input',filter);
  apply.addEventListener('click',()=>{onApply(selected,options,!add.disabled);dialog.close();});
  dialog.addEventListener('click',event=>{if(event.target===dialog){const r=dialog.getBoundingClientRect();if(event.clientX<r.left||event.clientX>r.right||event.clientY<r.top||event.clientY>r.bottom)dialog.close();}});
  return {dialog,open,arrange:()=>composer.arrange(arrangeStages)};
}

// Keep the source button mounted throughout native pointer capture. The
// preview uses CSS order; all hit thresholds belong to the initial layout.
async function arrangeStages({rows,adding,active,dropStage,dialog,catalogImage,label}) {
  const body=node('div'),flow=node('div',null,'stage-flow'),track=node('div',null,'stage-track');
  flow.append(node('strong','Input'),node('hr'),node('span','→'),node('strong','Output'));
  body.append(flow,track,node('p','Drag a stage or select it and click an arrow to place it.','muted'));
  let order=rows.map((_,i)=>i),selected=active,drag=null,placed=null;
  const gaps=Array.from({length:rows.length+1},(_,i)=>{
    const gap=node('button','›','stage-gap');gap.style.order=2*i;
    gap.onclick=()=>{order=dropStage(order,order.indexOf(selected),i);placed=selected;paint();};
    track.append(gap);return gap;
  });
  const cards=rows.map(({family},i)=>{
    const card=node('button',null,'stage-card'),img=node('img');
    img.alt='';img.src=catalogImage(family);img.draggable=false;
    card.append(node('span',adding&&i===rows.length-1?'New stage':`Stage ${i+1}`),img,node('span',label(family)));
    card.onclick=()=>{selected=i;paint();};
    card.onpointerdown=e=>{
      if(e.button!==0||drag)return;
      const rect=card.getBoundingClientRect();selected=i;
      const vertical=getComputedStyle(track).flexDirection==='column';
      const centers=order.map(id=>{const r=cards[id].getBoundingClientRect();return vertical?r.top+r.height/2:r.left+r.width/2;});
      drag={id:e.pointerId,x:e.clientX,y:e.clientY,left:rect.left,top:rect.top,vertical,centers,order,gap:null};
      card.setPointerCapture(e.pointerId);paint();
    };
    card.onpointermove=e=>{
      if(e.pointerId!==drag?.id || !card.hasPointerCapture(e.pointerId))return;
      const dx=e.clientX-drag.x,dy=e.clientY-drag.y;
      if(drag.gap===null && Math.hypot(dx,dy)<4)return;
      const gap=drag.centers.filter(x=>x<(drag.vertical?e.clientY:e.clientX)).length;
      card.classList.add('held');card.style.translate='';
      if(gap!==drag.gap){drag.gap=gap;order=dropStage(drag.order,drag.order.indexOf(i),gap);paint();}
      const rect=card.getBoundingClientRect();
      card.style.translate=`${drag.left+dx-rect.left}px ${drag.top+dy-rect.top}px`;
    };
    card.onpointerup=card.onlostpointercapture=card.onpointercancel=e=>{
      if(e.pointerId!==drag?.id)return;
      if(e.type!=='pointerup')order=drag.order;
      else if(drag.gap!==null)placed=i;
      drag=null;card.classList.remove('held');card.style.translate='';paint();
    };
    track.append(card);return card;
  });
  function paint(){
    cards.forEach((card,i)=>{card.style.order=2*order.indexOf(i)+1;card.setAttribute('aria-pressed',String(selected===i));});
    gaps.forEach((gap,i)=>{
      const source=order.indexOf(selected),hit=i===source;
      gap.title=`Move to position ${i+1-Number(i>source)}`;
      gap.setAttribute('aria-label',gap.title);
      gap.replaceChildren(node('span',hit?'▸':'›'));gap.classList.toggle('target',hit);
    });
  }
  paint();
  const ok=await dialog('Arrange stages',body,[{label:'Cancel',value:false},{label:adding?'Add stage':'Apply order',value:true,primary:true}],{className:'stage-arranger'});
  return ok ? {order,active:order.indexOf(adding?rows.length-1:placed??selected)} : null;
}
