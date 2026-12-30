// SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
// SPDX-License-Identifier: GPL-3.0-only
// Preserve native select models/events while giving all choices a readable popup.
export function initChoiceMenus(root=document.body) {
  const bound=new WeakMap();let active=null,serial=0;
  const close=()=>{if(!active)return;active.popup.hidePopover();active.button.setAttribute('aria-expanded','false');active=null;};
  function enhance(select) {
    if(select.id==='family')return;
    const existing=bound.get(select);
    if(existing){
      // Tools retain their forms when switched out. Restore the corresponding
      // popup only while it is linked, or discover() would remove it again.
      const {button,popup}=existing;
      if(!popup.isConnected && button.isConnected && root.contains(button) && button.getAttribute('aria-controls')===popup.id)
        (select.closest('dialog')??document.body).append(popup);
      return;
    }
    // Keep a live reference to the caption alone. A wrapping label's full
    // text includes every option and, after enhancement, the button itself.
    const labels=Array.from(select.labels??[]),label=labels[0];
    const sourceLabel=label?.contains(select)
      ? [...label.childNodes].find(node=>!node.contains(select)&&node.textContent.trim())
      : label;
    const button=document.createElement('button');button.type='button';button.className='choice-select';button.setAttribute('aria-haspopup','listbox');button.setAttribute('aria-expanded','false');
    const caption=document.createElement('span'),arrow=document.createElement('span');arrow.textContent='⌄';arrow.setAttribute('aria-hidden','true');button.append(caption,arrow);
    const popup=document.createElement('div');popup.className='choice-popup';popup.id='choice-popup-'+(++serial);popup.setAttribute('popover','manual');button.setAttribute('aria-controls',popup.id);
    const search=document.createElement('input');search.type='search';search.placeholder='Search…';search.setAttribute('aria-label','Search');
    const list=document.createElement('div');list.setAttribute('role','listbox');popup.append(search,list);
    // Mirror translated captions without passing them through the catalog again.
    // A technical select (e.g. CAD presets) keeps even its aria-label in English;
    // translate that original label on the proxies while protecting the values.
    const technical='noI18n' in select.dataset && !!select.getAttribute('aria-label');
    if(technical)caption.dataset.noI18n='';
    else {button.dataset.noI18n='';list.dataset.noI18n='';}
    // Keep the popup inside its modal dialog when applicable: outside nodes
    // become inert while a modal is open, even in the top layer.
    (select.closest('dialog')??document.body).append(popup);
    select.classList.add('choice-source');select.tabIndex=-1;select.setAttribute('aria-hidden','true');select.after(button);
    if(select.id){button.id=select.id+'-choice';for(const label of labels)if(label.htmlFor===select.id)label.htmlFor=button.id;}
    const record={button,popup,place};bound.set(select,record);
    let lastTitle;
    function sync(){
      const value=select.selectedOptions[0]?.textContent??'';
      if(caption.textContent!==value)caption.textContent=value;
      if(button.disabled!==select.disabled)button.disabled=select.disabled;
      const title=select.getAttribute('aria-label')||sourceLabel?.textContent.trim()||value;
      if(title!==lastTitle){
        lastTitle=title;
        for(const node of [button,list])node.setAttribute('aria-label',title);
      }
    }
    const rows=new WeakMap();
    function fill(){
      const visible=[],query=search.value.toLocaleLowerCase();
      const focused=document.activeElement?.parentElement===list ? document.activeElement : null;
      for(const option of select.options){
        if(!option.textContent.toLocaleLowerCase().includes(query))continue;
        let row=rows.get(option);
        if(!row){
          row=document.createElement('button');row.type='button';row.setAttribute('role','option');
          if(technical)row.dataset.noI18n='';
          row.addEventListener('click',()=>{select.value=option.value;select.dispatchEvent(new Event('change',{bubbles:true}));sync();close();button.focus({preventScroll:true});});
          rows.set(option,row);
        }
        const selected=String(option.selected);
        if(row.getAttribute('aria-selected')!==selected)row.setAttribute('aria-selected',selected);
        if(row.disabled!==option.disabled)row.disabled=option.disabled;
        if(row.textContent!==option.textContent)row.textContent=option.textContent;
        visible.push(row);
      }
      if(list.children.length!==visible.length||visible.some((row,i)=>list.children[i]!==row)){
        // Translation can change the matches. Keep a surviving focused row
        // attached: even reinserting it with replaceChildren would blur it.
        const index=visible.indexOf(focused);
        if(index<0)list.replaceChildren(...visible);
        else {
          for(const row of [...list.children])if(row!==focused)row.remove();
          list.prepend(...visible.slice(0,index));
          list.append(...visible.slice(index+1));
        }
      }
      if(active!==record)return;
      // A filter can still be edited with no matches. A short menu has
      // nowhere to move focus, so dismiss it before focusing its trigger.
      const target=search.hidden ? visible.find(row=>!row.disabled) : search;
      if(!target)close();
      if(focused && (focused.disabled || focused.parentElement!==list)
          && (document.activeElement===document.body || document.activeElement===focused)){
        // A background tab cannot recover the lost row's keyboard focus.
        if(document.hasFocus())(target??button).focus();
        else if(target)close();
      }
    }
    function place(){
      const r=button.getBoundingClientRect(), padding=12, gap=5;
      const limit=Math.max(0,Math.min(360,innerWidth-2*padding));
      // Size from the rendered, translated options. A short
      // choice must not inherit the whole field width or a fixed 280px minimum.
      popup.style.width='max-content';popup.style.minWidth=Math.min(132,limit)+'px';popup.style.maxWidth=limit+'px';
      const width=popup.getBoundingClientRect().width;
      const below=innerHeight-r.bottom-padding-gap, above=r.top-padding-gap;
      const height=search.offsetHeight+list.scrollHeight+(search.hidden ? 0 : 10);
      const flip=below<Math.min(height,360) && above>below;
      popup.style.left=Math.max(padding,Math.min(r.left,innerWidth-width-padding))+'px';
      popup.style.maxHeight=Math.max(0,Math.min(360,flip ? above : below))+'px';
      popup.style.top=flip ? 'auto' : r.bottom+gap+'px';
      popup.style.bottom=flip ? innerHeight-r.top+gap+'px' : 'auto';
    }
    button.addEventListener('click',()=>{
      if(active?.button===button){close();return;}
      close();sync();search.value='';search.hidden=select.options.length<9;fill();
      const target=search.hidden ? list.querySelector('[aria-selected=true]:not(:disabled)')??list.querySelector('button:not(:disabled)') : search;
      if(!target)return;
      popup.showPopover();active=record;button.setAttribute('aria-expanded','true');place();
      target.focus({preventScroll:true});
      if (target.parentElement===list) {
        const option=target.getBoundingClientRect(), frame=list.getBoundingClientRect();
        if (option.bottom>frame.bottom) list.scrollTop+=option.bottom-frame.bottom;
      }
    });
    popup.addEventListener('keydown',event=>{if(event.key==='Escape'){event.preventDefault();event.stopPropagation();close();button.focus();}else if(['ArrowDown','ArrowUp','Home','End'].includes(event.key)){const rows=[...list.querySelectorAll('button:not(:disabled)')];let i=rows.indexOf(document.activeElement);i=event.key==='Home'?0:event.key==='End'?rows.length-1:(i+(event.key==='ArrowDown'?1:-1)+rows.length)%rows.length;event.preventDefault();rows[i]?.focus();}});
    button.addEventListener('keydown',event=>{if(['ArrowDown','ArrowUp'].includes(event.key)){event.preventDefault();button.click();}});
    search.addEventListener('input',fill);select.addEventListener('change',sync);
    const observer=new MutationObserver(()=>{
      sync();
      if(active!==record)return;
      fill();
      if(active===record)place();
    });
    observer.observe(select,{subtree:true,childList:true,characterData:true,attributes:true,attributeFilter:['disabled','label','selected','aria-label']});
    if(sourceLabel)observer.observe(sourceLabel,{subtree:true,childList:true,characterData:true});
    sync();
  }
  function discover(){
    for(const select of root.querySelectorAll('select'))enhance(select);
    if(active&&!active.button.isConnected){active.popup.remove();active.button.setAttribute('aria-expanded','false');active=null;}
    for(const popup of root.querySelectorAll('.choice-popup'))if(!root.querySelector('[aria-controls="'+popup.id+'"]'))popup.remove();
  }
  discover();const observer=new MutationObserver(discover);observer.observe(root,{subtree:true,childList:true});
  document.addEventListener('pointerdown',event=>{if(active&&!active.popup.contains(event.target)&&!active.button.contains(event.target))close();});
  window.addEventListener('resize',close);
  window.addEventListener('scroll',event=>{
    const parent=event.target;
    if(!active || parent instanceof Node && active.popup.contains(parent))return;
    const r=active.button.getBoundingClientRect();
    const clip=parent instanceof Element && parent.contains(active.button) ? parent.getBoundingClientRect() : null;
    if (!r.width || r.bottom<Math.max(0,clip?.top??0) || r.top>Math.min(innerHeight,clip?.bottom??innerHeight)) close();
    else active.place();
  },true);
  return {close,disconnect:()=>observer.disconnect()};
}
