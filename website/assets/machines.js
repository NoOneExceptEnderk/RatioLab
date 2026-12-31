import * as T from './three.module.min.js';
import {decodeGeometry, transform, deformationUniforms, vertexSource} from './motion.js';
import {lighting, finishes, finishFor} from './matte.js';

// Display offsets only. Keep the kernel's assembled coordinates and rates.
// Each numbered group has one leader anchored to a representative component.
function illustration({family,parameters:p,mounts}) {
  const groups=[];
  function group(id,title,text,pattern,travel,anchor,point,leader) {
    groups.push({id,title,text,pattern,travel,anchor,point,leader});
  }
  const z=amount=>[0,0,amount];
  const guides=[];
  let angles;
  switch(family) {
    case 'cycloidal':
      angles=[17,50,24];
      group('shaft','Input shaft','The offset journal moves the bearing centre in a circle with a radius of 1.2 mm.',
        /^Shaft_input$/,z(-112),'Shaft_input',[2,0,0],[-.045,-.118]);
      group('bearing','Eccentric bearing','The 608 bearing lets the disc turn independently around the eccentric journal.',
        /^Disc_cycloidal_1_/,z(-85),'Disc_cycloidal_1_NSK_608',[7,2,3.1],[-.055,.128]);
      group('disc','Cycloidal disc','The 15 lobes roll against 16 rollers. Each turn of the input moves the disc back by one lobe.',
        /^Disc_cycloidal_1$/,z(-45),'Disc_cycloidal_1',[-4,-26,0],[-.134,-.085]);
      group('race','Roller ring','The stationary ring holds 16 roller pins on an 80 mm pitch circle.',
        /^(Ring_pin|Roller_ring|Pin_ring)/,z(22),'Ring_pin_carrier',[2,-44,0],[-.135,-.065]);
      group('output','Output flange','Six pins pick up the slow rotation of the disc. The centre bore accepts an external output shaft.',
        /_output/,z(85),'Flange_output',[10,6,13.38],[.075,.152]);
      guides.push([[0,0,-133],[0,0,139]]);
      break;
    case 'planetary': {
      angles=[15,124,-160];
      const pitch=p.module*(p.sun+2*p.planet)/2, r=pitch+7.5;
      const axis=p.module*(p.sun+p.planet)/2;
      group('shaft','Input shaft','The shaft and key drive the sun gear at the selected input speed.',
        /^(Shaft_input|Bearing_input)/,z(2.42*r),'Shaft_input',[0,0,0],[-.04,-.125]);
      group('sun','Sun gear',`The ${p.sun}-tooth sun drives all three planet gears at once.`,
        /^S1_Sun$/,z(1.7*r),'S1_Sun',[0,-p.sun*.6,p.width],[-.065,.16]);
      group('planets','Planet gears',`Three ${p.planet}-tooth planets spin on their pins and orbit the sun.`,
        /^S1_Planet_/,z(.57*r),'S1_Planet_1',[axis,0,p.width],[-.13,-.145]);
      group('ring','Ring gear',`The fixed ring has ${p.sun+2*p.planet} internal teeth. The planets roll along its inner surface.`,
        /^S1_(Ring|Retainer_ring)/,z(-.66*r),'S1_Ring',[0,pitch+4,p.width],[-.115,-.09]);
      group('carrier','Planet carrier','The three planet pins turn the carrier, delivering the reduced output speed.',
        /^S1_(PlanetCarrier|Pin_planet|Bearing_planetcarrier)/,z(-1.92*r),'S1_PlanetCarrier_lower',[axis*.68,0,-.2],[.105,-.121]);
      guides.push([z(-2.6*r),z(3*r)]);
      break;
    }
    case 'worm': {
      angles=[-85,140,10];
      const spread=distance=>m=>[m.name.endsWith('lower')?-distance:distance,42,0];
      group('blocks','Bearing blocks','The two blocks locate the bushings and keep the worm axis in place.',
        /^BushingBlock/,spread(31),'BushingBlock_upper',[16,0,8],[.185,.045]);
      group('bushings','Bushings','A plain bearing on each side supports the rotating worm shaft.',
        /^Bushing_shaft/,spread(13),'Bushing_shaft_lower',[-16,0,3],[-.125,-.025]);
      group('worm','Worm','Each revolution of the single-start worm advances the wheel by one tooth.',
        /^Screw_ZA$/,[0,42,0],'Screw_ZA',[0,0,0],[-.14,-.07]);
      group('wheel','Worm wheel','The 30-tooth wheel turns about an axis perpendicular to the worm.',
        /^Wheel_generated$/,[0,-22,0],'Wheel_generated',[10,-53,5],[.178,.09]);
      guides.push([[-63,42,0],[63,42,0]],[[0,-62,-58],[0,-62,58]]);
      break;
    }
    case 'parallel': {
      angles=[-60,50,14];
      const spacing=mounts.S1_Wheel.center[0];
      group('pinion','Pinion','The 20-tooth input pinion has a 20° helix opposite to the wheel’s helix.',
        /^S1_Pinion$/,z(-46),'S1_Pinion',[0,-16,0],[-.105,-.095]);
      group('input-bearing','Pinion bearing','The 626 bearing fits inside the pinion bore in this hardware preview.',
        /^S1_Pinion_Gear_/,z(-109),'S1_Pinion_Gear_NSK_626',[6,0,5.7],[-.13,.061]);
      group('wheel','Wheel','The 60-tooth wheel turns once for every three pinion revolutions, in the opposite direction.',
        /^S1_Wheel$/,z(0),'S1_Wheel',[-25,27,0],[-.19,-.122]);
      group('output-bearing','Wheel bearing','The larger 6201 bearing supports the wheel. The linked project opens the reference gear pair.',
        /^S1_Wheel_Gear_/,z(-108),'S1_Wheel_Gear_NSK_6201',[-9,0,3.7],[-.108,-.07]);
      group('shafts','Shafts','The two parallel shaft axes are 85.13 mm apart. Spacers and retainers locate the bearings.',
        /_(Shaft|Spacer|Retainer_ingranaggio)/,m=>z(m.mount==='S1_Pinion'?22:102),
        'S1_Wheel_Shaft_per_bearing',[0,0,10],[.105,.121]);
      guides.push([z(-135),z(68)],[[spacing,0,-135],[spacing,0,144]]);
      break;
    }
    case 'harmonic':
      angles=[14,123,19];
      group('cup','Flexspline','The thin-walled cup has 60 teeth. It flexes into mesh at two opposite regions.',
        /^Flexspline/,z(-162),'Flexspline_cup',[0,-58,2],[-.09,-.092]);
      group('spline','Circular spline','The rigid outer ring has 62 teeth, two more than the flexible cup.',
        /^Circular_spline/,z(-49),'Circular_spline_generated',[0,66,10],[.1,.105]);
      group('bearing','Wave bearing','The flexible bearing transfers the elliptical shape of the generator to the cup.',
        /^Bearing_wave/,z(52),'Bearing_wave_envelope',[0,-53,5],[-.104,-.09]);
      group('generator','Wave generator','The rotating elliptical input moves the two regions of tooth engagement around the ring.',
        /^Generator_wave/,z(151),'Generator_wave_prescribed',[23,12,10],[.098,.159]);
      guides.push([z(-244),z(220)]);
      break;
  }
  // Match the orthographic drawing (screen Y down) in Three's Y-up frame.
  const [yaw,pitch,roll]=angles.map(T.MathUtils.degToRad);
  const pose=new T.Matrix4().makeRotationZ(roll-Math.PI/2)
    .multiply(new T.Matrix4().makeRotationX(pitch-Math.PI))
    .multiply(new T.Matrix4().makeRotationZ(yaw-Math.PI/2));
  return {groups,guides,home:new T.Quaternion().setFromRotationMatrix(pose)};
}

const vertex = `
varying vec3 N;
varying vec2 radial;
uniform vec2 centre;
void main() {
  N=normalMatrix*normal;
  radial=position.xy-centre;
  gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);
}`;

const fragment = `
varying vec3 N;
varying vec2 radial;
uniform vec3 tint;
uniform float emphasis;
${lighting}
void main(){
  gl_FragColor=vec4(finish(N,tint,radial)*emphasis,1.);
}`;

function piece(m) {
  const geometry = new T.BufferGeometry();
  geometry.setIndex(new T.BufferAttribute(m.indices, 1));
  geometry.setAttribute('position', new T.BufferAttribute(m.positions, 3));
  geometry.setAttribute('normal', new T.BufferAttribute(m.normals, 3));
  if (m.materials) geometry.setAttribute('aMaterial', new T.BufferAttribute(m.materials, 3));
  const {minimum:lo,maximum:hi}=m.bounds;
  const uniforms = {
    tint:{value:new T.Vector3(...finishes[finishFor(m)])},
    centre:{value:new T.Vector2((lo[0]+hi[0])/2,(lo[1]+hi[1])/2)},
    emphasis:{value:1},
  };
  if (m.deformation) {
    for (const key of ['uFlexShape','uFlexBody','uArcFirst','uArcSecond','uFlexCenter'])
      uniforms[key] = {value:null};
  }
  const material = new T.ShaderMaterial({
    uniforms, vertexShader:m.deformation ? vertexSource : vertex, fragmentShader:fragment,
    side:T.DoubleSide,
  });
  const part = new T.Mesh(geometry,material);
  part.name = m.name;
  part.matrixAutoUpdate = false;
  return part;
}

// The longest strokes start first. Equal strokes share timing, including the
// common sideways displacement of the worm, bushings and bearing blocks.
// Traversing the same timeline backwards brings the inner pieces home first.
function travelTimeline(meshes) {
  const lengths=[...new Set(meshes.flatMap(m=>m.offset.map(Math.abs)))].filter(Boolean).sort((a,b)=>b-a);
  const stagger=lengths.length>1 ? .3 : 0;
  const starts=new Map(lengths.map((distance,i)=>[distance,stagger*i/Math.max(1,lengths.length-1)]));
  const tracks=[];
  for (const mesh of meshes) {
    mesh.shift=[0,0,0];
    mesh.offset.forEach((distance,k)=>{
      if(distance)tracks.push({shift:mesh.shift,k,distance,start:starts.get(Math.abs(distance))});
    });
  }
  let last=0;
  return progress=>{
    if(progress===last)return;
    last=progress;
    for (const {shift,k,distance,start} of tracks)
      shift[k]=distance*T.MathUtils.smoothstep(progress,start,start+1-stagger);
  };
}

function pose(part, m, mount, phase) {
  const matrix = transform(m, mount ? phase*mount.rate : phase);
  part.matrix.fromArray(matrix);
  if (mount) part.matrix.premultiply(mount.placement);
  for (let k=0; k<3; k++) part.matrix.elements[12+k] += m.shift[k];
  part.matrixWorldNeedsUpdate = true;
  if (m.deformation) {
    const uniforms = part.material.uniforms;
    const u = deformationUniforms(m,phase);
    uniforms.uFlexShape.value = u.flexShape;
    uniforms.uFlexBody.value = u.flexBody;
    uniforms.uArcFirst.value = u.arcFirst;
    uniforms.uArcSecond.value = u.arcSecond;
    uniforms.uFlexCenter.value = u.center;
  }
}

// Fit each component's swept cylinder, not its instantaneous tooth tips:
// the camera stays still during playback, even when a planet orbits the sun.
function envelope(m, id, mount) {
  const {minimum:lo,maximum:hi} = m.bounds;
  const axis = id==='worm' && m.name!=='Wheel_generated' ? 0 : 2;
  const center = lo.map((v,k)=>(v+hi[k])/2);
  const a = (axis+1)%3, b = (axis+2)%3;
  const {rotation,orbit} = m.transform;
  const pivot = rotation?.pivot ?? (mount ? [0,0,0] : center);
  const p = m.positions;
  let r2 = 0;
  for (let i=0; i<p.length; i+=3)
    r2 = Math.max(r2,(p[i+a]-pivot[a])**2+(p[i+b]-pivot[b])**2);
  center[a] = orbit ? 0 : pivot[a];
  center[b] = orbit ? 0 : pivot[b];
  if (mount) {
    center[0] += mount.center[0];
    center[1] += mount.center[1];
  }
  const radius = Math.sqrt(r2) + (orbit ? Math.hypot(pivot[a],pivot[b]) : 0);
  return {axis,center,radius,half:(hi[axis]-lo[axis])/2,shift:m.shift};
}

function framing(root, envelopes, aspect) {
  root.updateWorldMatrix(true,false);
  const e = root.matrixWorld.elements;
  function span(j) {
    let lo = Infinity, hi = -Infinity;
    for (const {axis,center,radius,half,shift} of envelopes) {
      let pos = 0;
      for (let k=0;k<3;k++) pos += e[j+4*k]*(center[k]+shift[k]);
      const c = Math.abs(e[j+4*axis]);
      const extent = half*c + radius*Math.sqrt(Math.max(0,1-c*c));
      lo = Math.min(lo,pos-extent);
      hi = Math.max(hi,pos+extent);
    }
    return [(lo+hi)/2,hi-lo];
  }
  const [x,w] = span(0), [y,h] = span(1);
  return {x,y,width:1.10*Math.max(w,h*aspect)};
}

export async function make(id,data,signal) {
  const response = await fetch(new URL(`${id}.bin`,import.meta.url),{signal});
  if (!response.ok) throw Error(`Unable to load ${id}: ${response.status}`);
  const buffer = await response.arrayBuffer();
  const {meshes,metadata} = await decodeGeometry(data,buffer,id);
  signal.throwIfAborted();
  const {groups,guides,home}=illustration(metadata);
  for (const mesh of meshes) {
    const group=groups.find(g=>g.pattern.test(mesh.name));
    if (!group) throw Error(`Missing illustration group for ${mesh.name}`);
    mesh.group=group.id;
    mesh.offset=typeof group.travel==='function'?group.travel(mesh):group.travel;
  }
  // Helical units use their own local coordinate systems. Align their teeth
  // once and drive both input angles from the reference pair's signed rates.
  const mounts = metadata.mounts ?? {};
  for (const mount of Object.values(mounts))
    mount.placement = new T.Matrix4().makeRotationZ(mount.angle).setPosition(...mount.center,0);
  const root = new T.Group();
  const parts = meshes.map(piece);
  // RatioLab leaves the separate shaft to CAD, but keeps its loose hardware
  // in the project. Only show those items when their shaft is also present.
  if (metadata.family==='cycloidal' && !parts.some(p=>p.name==='Shaft_output')) {
    const loose=new Set(['Shaft_output_Key','Retainer_output_Shim','Retainer_output_Seeger']);
    for (const part of parts) if (loose.has(part.name)) part.visible=false;
  }
  root.add(...parts);
  const followers=[];
  for (const g of groups) {
    const index=meshes.findIndex(m=>m.name===g.anchor&&m.group===g.id);
    const m=meshes[index];
    if (!m) throw Error(`Missing reference mesh for ${g.id}`);
    const tip=new T.Vector3(...g.point);
    if (m.mount) tip.applyMatrix4(mounts[m.mount].placement);
    g.tip=tip.add(new T.Vector3(...m.offset));
    const matrix=parts[index].matrix;
    if (m.transform.orbit) {
      // Follow the centre with the same matrix that moves the part. Keep
      // the leader on the near side of the wheel as it spins on its axis.
      const centre=new T.Vector3(...m.transform.orbit.center);
      const relative=new T.Vector3(...g.point).sub(centre);
      g.hit=tip.clone();
      followers.push(()=>g.hit.copy(centre).applyMatrix4(matrix).add(relative));
    } else if (m.name==='Bearing_wave_envelope') {
      // Intersect the negative Y ray with the rotating ellipse. The band is
      // thinner than the difference between its major and minor radii.
      const [a,b]=m.bounds.maximum, inset=b+g.point[1];
      g.hit=tip.clone();
      followers.push(()=>{
        const e=matrix.elements;
        g.hit.y=inset-1/Math.hypot(e[1]/a,e[5]/b);
      });
    }
  }
  const moveGroups=travelTimeline(meshes);
  const envelopes = meshes.filter((m,i)=>parts[i].visible).map(m=>envelope(m,metadata.family,mounts[m.mount]));
  return {
    root,home,groups,guides,
    highlight(id) {
      parts.forEach((part,i)=>{
        part.material.uniforms.emphasis.value=!id||meshes[i].group===id?1:.32;
      });
    },
    dispose() {
      for (const part of parts) {
        part.geometry.dispose();
        part.material.dispose();
      }
    },
    update(phase,apart) {
      moveGroups(apart);
      for (let i=0; i<parts.length; i++) {
        const m = meshes[i];
        pose(parts[i],m,mounts[m.mount],phase);
      }
      if(apart===1)for(const follow of followers)follow();
    },
    frame(aspect) {return framing(root,envelopes,aspect);},
  };
}
