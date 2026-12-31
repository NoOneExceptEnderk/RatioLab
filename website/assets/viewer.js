import * as T from './three.module.min.js';
import {make} from './machines.js';

// Short-range contact shading in orthographic view space.
const shading=`
varying vec2 coord;
uniform sampler2D image, depth;
uniform vec2 size;
uniform float range, density;
float z(vec2 uv){return texture2D(depth,uv).x*range;}
void main(){
 vec4 c=texture2D(image,coord);
 if(c.a<.01){gl_FragColor=vec4(0.);return;}
 float d=z(coord);
 vec2 px=1./size;
 vec2 dx=vec2(px.x,0.),dy=vec2(0.,px.y);
 float l=d-z(coord-dx),r=z(coord+dx)-d,b=d-z(coord-dy),t=z(coord+dy)-d;
 vec2 slope=vec2(abs(l)<abs(r)?l:r,abs(b)<abs(t)?b:t);
 vec3 n=normalize(vec3(slope,1.));
 float w=0.,obstruction=0.;
 float angle=6.28*fract(52.982*fract(dot(gl_FragCoord.xy,vec2(.06711056,.00583715))));
 vec2 v=vec2(cos(angle),sin(angle));
 mat2 rot=mat2(-.73737,.67549,-.67549,-.73737);
 for(int j=0;j<20;j++){
   v=rot*v;
   float radius=1.5+density*(1.+float(j*j)*.084);
   vec2 offset=radius*v;
   vec3 path=vec3(offset,d-z(coord+px*offset));
   float dist=length(path);
   float diff=max(0.,dot(n,path)/dist-.045);
   obstruction+=diff*(1.-smoothstep(8.*density,65.*density,dist));
   w+=1.;
 }
 float shade=max(.10,1.-2.68*obstruction/w);
 gl_FragColor=vec4(c.rgb*shade,c.a);
}`;

export function viewer(canvas,axes,drawLabels,showMotion){
  const context=canvas.getContext('webgl2',{alpha:true,antialias:false,preserveDrawingBuffer:true,powerPreference:'low-power'});
  if(!context)return null;
  const renderer=new T.WebGLRenderer({canvas,context,alpha:true});
  renderer.setClearColor(0,0);
  const output=new T.WebGLRenderTarget(1,1,{depthTexture:new T.DepthTexture(1,1),samples:0});
  const scene=new T.Scene(),camera=new T.OrthographicCamera(-1,1,1,-1,1,800);
  camera.position.z=400;
  const uniforms={image:{value:output.texture},depth:{value:output.depthTexture},size:{value:new T.Vector2()},range:{value:1},density:{value:1}};
  const quad=new T.Mesh(new T.PlaneGeometry(2,2),new T.ShaderMaterial({
    uniforms,depthTest:false,depthWrite:false,vertexShader:'varying vec2 coord;void main(){coord=uv;gl_Position=vec4(position.xy,0.,1.);}',fragmentShader:shading,
  }));
  quad.frustumCulled=false;
  const vectors=[...axes.querySelectorAll('g')];
  const pan=new T.Vector2(),turn=new T.Quaternion(),point=new T.Vector3();
  const pointers=new Map();
  let model,active,phase=0,apart=1,target=1,zoom=1,panning=false;
  let lastPose='';
  function showAxes(){
    const pose=model.root.quaternion.toArray().join();
    if(lastPose===pose)return;
    lastPose=pose;
    const matrix=model.root.matrixWorld.elements;
    vectors.forEach((g,i)=>{
      const x=matrix[4*i],y=-matrix[4*i+1];
      const [line,text]=g.children;
      line.setAttribute('x2',22*x); line.setAttribute('y2',22*y);
      text.setAttribute('x',31*x); text.setAttribute('y',31*y+3);
    });
  }
  let frame=0,prev=0,inView=true,playRequested=false,rpm=60;
  const travelDuration=1200;
  let travelStamp=0;
  const reduced=matchMedia('(prefers-reduced-motion: reduce)');
  const invalid=()=>{if(!frame&&model&&inView&&!document.hidden)frame=requestAnimationFrame(draw);};
  const assembled=()=>target===0&&apart===0;
  function syncMotion(){
    // Keep the requested playback state, but forget elapsed time while apart.
    prev=0;
    showMotion(assembled(),assembled()&&playRequested);
  }
  function explode(state){
    if(target===Number(state))return;
    target=Number(state);
    travelStamp=performance.now();
    syncMotion();
    invalid();
  }
  function project(v){
    point.copy(v).applyMatrix4(model.root.matrixWorld);
    const k=canvas.clientWidth/(2*camera.right);
    return [canvas.clientWidth/2+(point.x-camera.position.x)*k,
            canvas.clientHeight/2-(point.y-camera.position.y)*k];
  }
  function diagram(w,h){
    if(apart!==1||target!==1){drawLabels(null);return;}
    // Keep the number positions consistent at different stopped shaft angles.
    const labels=model.groups.map(({tip,hit,leader})=>{
      const base=project(tip);
      return {base,hit:hit?project(hit):base,leader};
    });
    const axes=model.guides.map(line=>line.map(v=>project(new T.Vector3(...v))));
    drawLabels({labels,axes,w,h});
  }
  function draw(now){
    frame=0;
    if(!model||!inView||document.hidden)return;
    if(apart!==target){
      // Reverse from the displayed pose. Limit jumps on slow renderers and
      // when the tab wakes up, so the intermediate positions stay visible.
      const elapsed=T.MathUtils.clamp(now-travelStamp,0,150);
      travelStamp=now;
      const position=apart*travelDuration+(target===1?elapsed:-elapsed);
      apart=reduced.matches?target:T.MathUtils.clamp(position,0,travelDuration)/travelDuration;
      if(assembled())syncMotion();
    }
    // Render the first assembled frame at exactly the angle we stopped on.
    const moving=assembled()&&playRequested&&rpm!==0;
    if(moving&&prev){
      const dt=Math.min(.06,(now-prev)/1000);
      phase+=dt*(active==='worm'||active==='harmonic'?2.55:.91)*rpm/60;
    }
    prev=moving?now:0;
    const w=canvas.clientWidth,h=canvas.clientHeight;
    if(!w||!h)return;
    // Keep the original playback budget; resolve the extra detail when still.
    const limit=apart!==target||pointers.size?960:moving?1150:1540;
    const scale=Math.min(2.4,limit/Math.max(w,h));
    const rw=Math.round(w*scale),rh=Math.round(h*scale);
    if(canvas.width!==rw||canvas.height!==rh){
      renderer.setSize(rw,rh,false);output.setSize(rw,rh);uniforms.size.value.set(rw,rh);
    }
    model.update(phase,apart);
    const fit=model.frame(w/h), size=fit.width/zoom;
    showAxes();
    camera.position.set(fit.x-pan.x*size,fit.y+pan.y*size*h/w,400);
    camera.right=size/2;camera.left=-camera.right;
    camera.top=camera.right*h/w;camera.bottom=-camera.top;
    camera.updateProjectionMatrix();
    uniforms.range.value=(camera.far-camera.near)*rw/size;
    uniforms.density.value=rw/720;
    renderer.setRenderTarget(output);
    renderer.render(scene,camera);
    renderer.setRenderTarget(null);
    renderer.render(quad,camera);
    diagram(w,h);
    canvas.classList.add('rendered');
    if(moving||apart!==target)invalid();
  }
  function reset(){
    if(!model)return;
    pointers.clear();
    model.root.quaternion.copy(model.home);
    pan.set(0,0);zoom=1;
    invalid();
  }
  async function select(id,data,signal,exploded){
    const next=await make(id,data,signal);
    if(signal.aborted){next.dispose();return;}
    if(model){scene.remove(model.root);model.dispose();}
    active=data.metadata.family;scene.add(next.root);model=next;
    apart=target=Number(exploded);phase=0;prev=0;reset();
    return model.groups;
  }
  function move(x,y){
    pan.x=T.MathUtils.clamp(pan.x+x/canvas.clientWidth,-.38,.38);
    pan.y=T.MathUtils.clamp(pan.y+y/canvas.clientHeight,-.38,.38);
    invalid();
  }
  function rotate(x,y){
    // Screen-space rotation lets a horizontal drag turn even a coaxial stack.
    turn.setFromEuler(new T.Euler(y*.009,x*.009,0,'YXZ'));
    model.root.quaternion.premultiply(turn).normalize();
    invalid();
  }
  function magnify(ratio){
    zoom=T.MathUtils.clamp(zoom*ratio,.65,2.8);
    invalid();
  }
  canvas.addEventListener('pointerdown',e=>{
    if(!model||e.button!==0||pointers.size>=2)return;
    pointers.set(e.pointerId,new T.Vector2(e.clientX,e.clientY));
    canvas.setPointerCapture(e.pointerId);
  });
  canvas.addEventListener('pointermove',e=>{
    const pos=pointers.get(e.pointerId);
    if(!pos)return;
    const dx=e.clientX-pos.x,dy=e.clientY-pos.y;
    if(pointers.size===2){
      const [a,b]=pointers.values();
      const before=a.distanceTo(b);
      pos.set(e.clientX,e.clientY);
      if(before>2)magnify(a.distanceTo(b)/before);
      move(dx/2,dy/2);
    }else{
      pos.set(e.clientX,e.clientY);
      if(panning||e.shiftKey)move(dx,dy);else rotate(dx,dy);
    }
  });
  for(const type of ['pointerup','pointercancel','lostpointercapture']){
    canvas.addEventListener(type,e=>{if(pointers.delete(e.pointerId))invalid();});
  }
  canvas.addEventListener('wheel',e=>{
    if(!model||e.ctrlKey||(!e.shiftKey&&!canvas.closest('.large')))return;
    e.preventDefault();
    magnify(Math.exp(-.002*(e.deltaY||e.deltaX)));
  },{passive:false});
  canvas.addEventListener('keydown',e=>{
    if(!model||e.ctrlKey||e.altKey||e.metaKey)return;
    const delta={ArrowLeft:[-16,0],ArrowRight:[16,0],ArrowDown:[0,16],ArrowUp:[0,-16]}[e.key];
    if(delta){
      e.preventDefault();
      if(panning||e.shiftKey)move(...delta);else rotate(...delta);
    }
    if(['+','=','-'].includes(e.key)){e.preventDefault();magnify(e.key==='-'?1/1.12:1.12);}
  });
  new ResizeObserver(invalid).observe(canvas);
  new IntersectionObserver(([entry])=>{inView=entry.isIntersecting;prev=0;invalid();}).observe(canvas);
  document.addEventListener('visibilitychange',()=>{prev=0;invalid();});
  return {
    select,reset,explode,
    motion(play){playRequested=play;syncMotion();invalid();},
    speed(value){rpm=value;invalid();},
    highlight(id){model?.highlight(id);invalid();},
    pan(enabled){panning=enabled;},
    resize:invalid,
  };
}
