{
  const paths={
    draft:'M3 17 17 3l4 4L7 21H3ZM7 13l2 2m1-5 2 2m1-5 2 2M4 3v6m-2-3h4m10 15h6m-3-3v6',
    intersect:'M15 12a6.5 6.5 0 1 1-13 0 6.5 6.5 0 1 1 13 0Zm7 0a6.5 6.5 0 1 1-13 0 6.5 6.5 0 1 1 13 0Z',
    save:'M5 3h9l5 5v13H5ZM14 3v6h5M12 11v7m-3-3 3 3 3-3',
    download:'M12 3v12m-5-5 5 5 5-5M4 15v4a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-4',
    arrow:'M4 12h16m-7-7 7 7-7 7',
    external:'M5 19 19 5M6 5h13v13',
    right:'m9 6 6 6-6 6', menu:'M3 8h18M3 16h18',close:'M5 5l14 14m0-14L5 19',
    github:'M12 .7a11.6 11.6 0 0 0-3.66 22.61c.58.11.79-.25.79-.56v-2.17c-3.23.7-3.91-1.37-3.91-1.37-.53-1.34-1.29-1.69-1.29-1.69-1.06-.72.08-.71.08-.71 1.16.08 1.77 1.19 1.77 1.19 1.04 1.78 2.71 1.27 3.38.97.1-.75.41-1.27.74-1.56-2.58-.29-5.3-1.29-5.3-5.74 0-1.27.45-2.3 1.19-3.12-.12-.29-.52-1.47.11-3.07 0 0 .98-.31 3.2 1.19a11.2 11.2 0 0 1 5.83 0c2.22-1.5 3.19-1.19 3.19-1.19.64 1.6.24 2.78.12 3.07a4.49 4.49 0 0 1 1.19 3.12c0 4.46-2.72 5.44-5.31 5.73.42.36.79 1.07.79 2.15v3.2c0 .31.21.67.8.56A11.61 11.61 0 0 0 12 .7z',
    play:'M6 4.3q0-1.1 1.1-.55l13 7.6q1.25.65 0 1.3l-13 7.6Q6 20.8 6 19.7Z',
    pause:'M5.5 4h4.4v16H5.5zm8.6 0h4.4v16h-4.4z',
    rotate:'M3.3 10a8.8 8.8 0 1 1 1.3 7M3.3 4v6H9',
    layers:'m2 7 10-5 10 5-10 5ZM2 12l10 5 10-5M2 17l10 5 10-5',
    pan:'M12 2v20M2 12h20M8.5 5.5 12 2l3.5 3.5M8.5 18.5 12 22l3.5-3.5M5.5 8.5 2 12l3.5 3.5M18.5 8.5 22 12l-3.5 3.5',
    expand:'M9 4H4v5m11-5h5v5M4 15v5h5m6 0h5v-5',
    orbit:'M10 19c-4-.35-8-2.1-8-5.5C2 10.7 6.4 8 12 8s10 2.7 10 5.5c0 2.15-2.5 4.35-6.5 5M7 16l3 3-3 2.7M12 3v10',
    search:'M18 10.5A7.5 7.5 0 1 1 3 10.5a7.5 7.5 0 0 1 15 0Zm-2.4 5.6 5 5',
    plus:'M4 12h16M12 4v16',check:'m4 12 5 5L20 6',
    windows:'M1 4l9.4-1.3v8.4H1zm10.6-1.5L23 1v10.1H11.6zM1 12.35h9.4v8.5L1 19.5zm10.6 0H23V23l-11.4-1.7z',
    mac:'M17.3.8q.4 2.3-1.6 4.2-1.4 1.55-3.6 1.45Q12 4 13.95 2.25 15.55.8 17.3.8M20.9 8.45c-3.2-3.5-6.6-1.1-8.6-1.1-2.2 0-3.8-2.3-7.25.1C-.4 11.6 5.4 23 8.68 23c1.58 0 2.1-1 3.8-1 1.8 0 2.35 1 4.06 1 2 0 4.6-4.02 5.06-6.24-3.3-1.4-4.66-5.61-.7-8.31',
    linux:'m5 7 5 5-5 5m8 0h6M2 4h20v16H2Z',
    box:'m3 7 9-5 9 5v10l-9 5-9-5zm0 0 9 5 9-5m-9 5v10',
    tools:'M4 5h16M4 12h16M4 19h16M8 3v4m8 3v4m-7 3v4',
    book:'M12 6C9 4 6 3.5 2 4v15c4-.5 7 0 10 2 3-2 6-2.5 10-2V4c-4-.5-7 0-10 2zm0 0v15',
    zoom:'M17.5 10.5a7 7 0 1 1-14 0 7 7 0 0 1 14 0ZM16 16l5 5M7.5 10.5h6m-3 3v-6',
  };
  window.setIcon=(el,id)=>{
    const fill=['play','pause','github','windows','mac'].includes(id);
    el.innerHTML=`<svg aria-hidden="true" viewBox="0 0 24 24" fill="${fill?'currentColor':'none'}" stroke="${fill?'none':'currentColor'}" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.7"><path d="${paths[id]}"/></svg>`;
  };
  document.querySelectorAll('[data-icon]').forEach(i=>setIcon(i,i.dataset.icon));
  const menu=document.querySelector('#menu');
  function toggle(open){
    menu.setAttribute('aria-expanded',open);
    document.querySelector('#nav').classList.toggle('open',open);
    setIcon(menu.firstElementChild,open?'close':'menu');
  }
  menu.onclick=()=>toggle(menu.getAttribute('aria-expanded')!=='true');
  // The icon itself is replaced on click, but the original path is stable.
  document.addEventListener('click',e=>{
    if(menu.getAttribute('aria-expanded')==='true' && !e.composedPath().includes(menu))toggle(false);
  });
  document.addEventListener('keydown',e=>{
    if(e.key==='Escape' && menu.getAttribute('aria-expanded')==='true'){
      toggle(false); menu.focus();
    }
  });
  const chapters=document.querySelector('#chapters');
  if(chapters){
    const trigger=document.querySelector('.chapter-toggle');
    function showIndex(open){
      trigger.setAttribute('aria-expanded',open);
      chapters.classList.toggle('open',open);
    }
    trigger.onclick=()=>showIndex(!chapters.classList.contains('open'));
    chapters.addEventListener('click',e=>{if(e.target.closest('a'))showIndex(false);});
    document.addEventListener('keydown',e=>{
      if(e.key==='Escape' && chapters.classList.contains('open') && !document.querySelector('dialog[open]')){
        showIndex(false);trigger.focus();
      }
    });
  }
  const dial=document.querySelector('#study-dial');
  if(dial){
    const sun=dial.querySelector('#study-sun'),carrier=dial.querySelector('#study-carrier');
    const planets=dial.querySelectorAll('.study-planet'),arc=dial.querySelector('#study-progress');
    const input=document.querySelector('#sun-turns'),output=document.querySelector('#carrier-turns');
    const range=document.querySelector('#study-turns');
    const reduced=matchMedia('(prefers-reduced-motion: reduce)');
    let frame=0,anchor,last;
    function show(turns){
      if(turns===last)return;
      last=turns;
      // The fixed 54-tooth ring gives 1 + 54/18 = 4. Each planet spins at
      // -1/2 the sun's rate in world space, hence -3/4 inside the carrier.
      const degrees=turns*360;
      sun.setAttribute('transform',`rotate(${degrees})`);
      carrier.setAttribute('transform',`rotate(${degrees/4})`);
      for(const planet of planets)planet.setAttribute('transform',`rotate(${-degrees*.75} 36 0)`);
      arc.setAttribute('stroke-dashoffset',1-turns/4);
      input.textContent=turns.toFixed(2);
      output.textContent=(turns/4).toFixed(2);
      range.value=turns;
      range.style.setProperty('--progress',turns*25+'%');
      range.setAttribute('aria-valuetext',`${input.textContent} input turns, ${output.textContent} output turns`);
    }
    function progress(){
      const {top,height}=dial.getBoundingClientRect();
      return Math.max(0,Math.min(1,(innerHeight-top)/(innerHeight+height)));
    }
    function follow(){
      frame=0;
      if(reduced.matches)return;
      const f=progress();
      if(f===0||f===1)anchor=null;
      // After a drag, pass through the selected angle without jumping on
      // the next scroll. Both ends of the page interval still map to 0 or 4.
      if(!anchor)show(4*f);
      else if(f<anchor.at)show(anchor.turns*f/anchor.at);
      else show(anchor.turns+(4-anchor.turns)*(f-anchor.at)/(1-anchor.at));
    }
    function schedule(){
      if(!reduced.matches&&!frame)frame=requestAnimationFrame(follow);
    }
    range.addEventListener('input',()=>{
      const turns=range.valueAsNumber;
      anchor={at:progress(),turns};
      show(turns);
    });
    range.parentElement.hidden=false;
    show(0);
    addEventListener('scroll',schedule,{passive:true});
    addEventListener('resize',schedule);
    reduced.addEventListener('change',schedule);
    const resize=new ResizeObserver(schedule);
    resize.observe(dial);
    resize.observe(document.querySelector('.opening'));
    schedule();
  }
  const dialog=document.querySelector('.lightbox');
  if(dialog){
    dialog.onclick=()=>dialog.close();
    for(const section of document.querySelectorAll('.feature')){
      const screen=section.querySelector('.screen'), image=screen.querySelector('img');
      const labels=section.querySelectorAll('figcaption span');
      const steps=section.querySelectorAll('details');
      function preview(step){
        for(const other of steps)if(other!==step)other.open=false;
        const {image:src,caption,app}=step.dataset;
        image.src=src;image.alt=app+': '+caption;
        labels[0].textContent=app;labels[1].textContent=caption;
        screen.setAttribute('aria-label','Enlarge '+image.alt);
      }
      for(const step of steps){
        step.addEventListener('toggle',()=>{if(step.open)preview(step);});
      }
      screen.onclick=()=>{
        const full=dialog.querySelector('img');
        full.src=image.src; full.alt=image.alt;
        dialog.showModal();
      };
    }
  }
  const platforms=document.querySelectorAll('[data-os]');
  if(platforms.length){
    function showPlatform(name) {
      for(const btn of platforms){
        const selected=btn.dataset.os===name;
        btn.setAttribute('aria-pressed',selected);
        document.querySelector('#os-'+btn.dataset.os).hidden=!selected;
      }
    }
    platforms.forEach(btn=>btn.onclick=()=>showPlatform(btn.dataset.os));
    const os=navigator.userAgentData?.platform || navigator.platform;
    showPlatform(/Mac/i.test(os)?'mac':/Linux/i.test(os)?'linux':'win');
    document.querySelector('.os').hidden=false;
  }
  document.documentElement.classList.add('site-js');
}
