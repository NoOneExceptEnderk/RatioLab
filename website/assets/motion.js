// SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
// SPDX-License-Identifier: GPL-3.0-only
// RatioLab showcase decoder and wave mapping adapted for Three.js.
  const vertexSource = `
precision highp float;
attribute vec3 aMaterial;
uniform vec4 uFlexShape, uFlexBody, uArcFirst, uArcSecond;
uniform vec3 uFlexCenter;
varying vec3 N;
varying vec2 radial;
float waveSin(float angle){
 float x=mod(angle+3.141592653589793,6.283185307179586)-3.141592653589793;
 if(x>1.570796326794897)x=3.141592653589793-x;
 if(x< -1.570796326794897)x= -3.141592653589793-x;
 float q=x*x;
 return x*(1.0+q*(-0.166666666666667+q*(0.008333333333333+q*(-0.000198412698413+q*(0.000002755731922+q*(-0.000000025052108+q*0.000000000160590))))));
}
float waveCos(float angle){return waveSin(angle+1.570796326794897);}
float arcCoeff(int k){return k<4?uArcFirst[k]:uArcSecond[k-4];}
vec2 waveFrame(float u,float d,float w,float flex,float wave,out vec2 tangent){
 float angle=u+flex-wave,t=angle;
 for(int j=0;j<4;j++){
  float f=t-angle,der=1.0;
  for(int k=0;k<8;k++){float h=2.0*float(k+1);f+=arcCoeff(k)*waveSin(h*t);der+=h*arcCoeff(k)*waveCos(h*t);}
  t-=f/der;
 }
 float ct=waveCos(t),st=waveSin(t),cu=waveCos(u+flex),su=waveSin(u+flex);
 vec2 E=vec2(uFlexShape.z*ct,uFlexShape.w*st);
 vec2 N=normalize(vec2(ct/uFlexShape.z,st/uFlexShape.w));
 vec2 T=vec2(-uFlexShape.z*st,uFlexShape.w*ct);float speed=length(T);
 float curvature=uFlexShape.z*uFlexShape.w/(speed*speed*speed);
 T*=uFlexBody.x*(1.0+d*curvature)/speed;
 E+=d*N;float c=waveCos(wave),s=waveSin(wave);mat2 rotation=mat2(c,s,-s,c);E=rotation*E;
 tangent=normalize(mix((uFlexBody.x+d)*vec2(-su,cu),rotation*T,w));
 return mix((uFlexBody.x+d)*vec2(cu,su),E,w);
}
vec2 wavePoint(float u,float d,float w,float flex,float wave){vec2 tangent;return waveFrame(u,d,w,flex,wave,tangent);}

void main(){
 vec3 p=position,nn=normal;
 if(uFlexBody.w>0.5){
  p.xy=wavePoint(aMaterial.x,aMaterial.y,aMaterial.z,uFlexShape.x,uFlexShape.y)+uFlexCenter.xy;
  vec2 oldT,newT;
  waveFrame(aMaterial.x,aMaterial.y,aMaterial.z,0.0,0.0,oldT);
  waveFrame(aMaterial.x,aMaterial.y,aMaterial.z,uFlexShape.x,uFlexShape.y,newT);
  vec2 oldN=vec2(oldT.y,-oldT.x),newN=vec2(newT.y,-newT.x);
  nn.xy=dot(nn.xy,oldT)*newT+dot(nn.xy,oldN)*newN;
 }
  N=normalMatrix*nn;
  radial=p.xy-uFlexCenter.xy;
 gl_Position=projectionMatrix*modelViewMatrix*vec4(p,1.0);
}`;
  const wrappedAngle=angle=>{const v=angle%(2*Math.PI);return v>Math.PI?v-2*Math.PI:v< -Math.PI?v+2*Math.PI:v;};
  function deformationUniforms(mesh,phase){
    const d=mesh.deformation;
    return d?{flexShape:[wrappedAngle(d.flexOffset+d.flexRate*phase),wrappedAngle(d.waveOffset+d.waveRate*phase),...d.ellipseAxes],flexBody:[d.pitchRadius,d.bodyLength,d.diaphragm,1],arcFirst:d.arcCoefficients.slice(0,4),arcSecond:d.arcCoefficients.slice(4,8),center:d.center}:{flexShape:[0,0,1,1],flexBody:[1,1,0,0],arcFirst:[0,0,0,0],arcSecond:[0,0,0,0],center:[0,0,0]};
  }
  // Float64 counterpart of the canonical material map: eight Newton steps.
  function waveFrame(material,d,flex,wave){
    const [u,offset,weight]=material,[a,b]=d.ellipseAxes,rp=d.pitchRadius,angle=u+flex-wave;let theta=angle;
    for(let j=0;j<8;j++){
      let residual=theta-angle,derivative=1;
      d.arcCoefficients.forEach((c,k)=>{const h=2*(k+1);residual+=c*Math.sin(h*theta);derivative+=h*c*Math.cos(h*theta);});
      theta-=residual/derivative;
    }
    const ct=Math.cos(theta),st=Math.sin(theta),cu=Math.cos(u+flex),su=Math.sin(u+flex),c=Math.cos(wave),s=Math.sin(wave);
    const length=Math.hypot(ct/a,st/b),nx=ct/a/length,ny=st/b/length;
    const ex=a*ct+offset*nx,ey=b*st+offset*ny,speed=Math.hypot(a*st,b*ct),curvature=a*b/(speed*speed*speed),scale=rp*(1+offset*curvature)/speed;
    const tx=-a*st*scale,ty=b*ct*scale;
    const tangent=[(1-weight)*(rp+offset)*(-su)+weight*(c*tx-s*ty),(1-weight)*(rp+offset)*cu+weight*(s*tx+c*ty)];
    const tl=Math.hypot(...tangent);
    return {position:[(1-weight)*(rp+offset)*cu+weight*(c*ex-s*ey),(1-weight)*(rp+offset)*su+weight*(s*ex+c*ey)],tangent:tangent.map(v=>v/tl)};
  }
  function deformVertex(position,normal,material,d,phase){
    if(!d)return {position:[...position],normal:[...normal]};
    const old=waveFrame(material,d,0,0),now=waveFrame(material,d,d.flexOffset+d.flexRate*phase,d.waveOffset+d.waveRate*phase);
    const oldT=old.tangent,newT=now.tangent,oldN=[oldT[1],-oldT[0]],newN=[newT[1],-newT[0]],along=normal[0]*oldT[0]+normal[1]*oldT[1],across=normal[0]*oldN[0]+normal[1]*oldN[1];
    return {position:[now.position[0]+d.center[0],now.position[1]+d.center[1],position[2]],normal:[along*newT[0]+across*newN[0],along*newT[1]+across*newN[1],normal[2]]};
  }
  async function decodeGeometry(data,buffer,id,cryptoAPI=globalThis.crypto){
    if(data.metadata?.id!==id)throw Error('Scene identity mismatch');
    const info=data.geometryBuffer;
    if(data.metadata.format!=='ratiolab-showcase/3'||!info||info.uri!==id+'.bin'||info.byteOrder!=='little-endian'||!Number.isSafeInteger(info.byteLength)||info.byteLength<=0||!/^[a-f0-9]{64}$/.test(info.sha256)||Object.prototype.toString.call(buffer)!=='[object ArrayBuffer]'||buffer.byteLength!==info.byteLength||!Array.isArray(data.meshes))throw Error('Invalid geometry buffer');
    if(new Uint8Array(new Uint32Array([1]).buffer)[0]!==1)throw Error('Unsupported byte order');
    if(cryptoAPI?.subtle){const hash=Array.from(new Uint8Array(await cryptoAPI.subtle.digest('SHA-256',buffer)),v=>v.toString(16).padStart(2,'0')).join('');if(hash!==info.sha256)throw Error('Geometry checksum mismatch');}
    const ranges=[];
    const meshes=data.meshes.map(mesh=>{
      const views=mesh.bufferViews;if(!views||!['positions','normals','indices'].every(k=>Object.hasOwn(views,k))||Object.keys(views).some(k=>!['positions','normals','indices','materials'].includes(k)))throw Error('Invalid buffer fields');
      const decoded={...mesh};
      for(const [field,v]of Object.entries(views)){
        if(Object.hasOwn(mesh,field)||!v||v.componentType!==(field==='indices'?'uint32':'float32')||!Number.isSafeInteger(v.byteOffset)||v.byteOffset<0||v.byteOffset%4||!Number.isSafeInteger(v.length)||v.length<=0||!Number.isSafeInteger(v.length*4)||v.length*4>buffer.byteLength-v.byteOffset)throw Error('Invalid buffer view');
        ranges.push([v.byteOffset,v.byteOffset+v.length*4]);decoded[field]=field==='indices'?new Uint32Array(buffer,v.byteOffset,v.length):new Float32Array(buffer,v.byteOffset,v.length);
      }
      return decoded;
    });
    ranges.sort((a,b)=>a[0]-b[0]);if(ranges.some((r,i)=>i&&r[0]<ranges[i-1][1]))throw Error('Overlapping buffer views');
    return {...data,meshes};
  }
  const identity = () => [1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1];
  function mul(a, b) {
    const out = Array(16).fill(0);
    for (let c=0;c<4;c++) for(let r=0;r<4;r++) for(let k=0;k<4;k++) out[c*4+r]+=a[k*4+r]*b[c*4+k];
    return out;
  }
  function translate(v) { const m=identity(); m[12]=v[0];m[13]=v[1];m[14]=v[2];return m; }
  function rotate(axis, angle) {
    const length=Math.hypot(...axis),x=axis[0]/length,y=axis[1]/length,z=axis[2]/length,c=Math.cos(angle),s=Math.sin(angle),t=1-c;
    return [t*x*x+c,t*x*y+s*z,t*x*z-s*y,0,t*x*y-s*z,t*y*y+c,t*y*z+s*x,0,t*x*z+s*y,t*y*z-s*x,t*z*z+c,0,0,0,0,1];
  }
  function rotation(spin, phase) {
    return mul(translate(spin.pivot), mul(rotate(spin.axis, spin.rate*phase), translate(spin.pivot.map(v=>-v))));
  }
  function point(matrix, p) { return [0,1,2].map(i=>matrix[i]*p[0]+matrix[4+i]*p[1]+matrix[8+i]*p[2]+matrix[12+i]); }
  function transform(mesh, phase) {
    const d=mesh.transform;
    if(d.kind==='fixed') return identity();
    const spin=rotation(d.rotation, phase);
    if(d.kind!=='orbital') return spin;
    const orbit=point(rotation(d.orbit, phase),d.orbit.center);
    return mul(translate(orbit.map((v,i)=>v-d.orbit.center[i])),spin);
  }

export {transform,decodeGeometry,vertexSource,deformationUniforms};
