// Cool metals and the same anodized accent as the model library.
export const finishes = {
  "nickel": [0.93,0.97,1.00],
  "steel": [0.71,0.79,0.87],
  "bright": [0.98,0.99,1.00],
  "titanium": [0.47,0.53,0.61],
  "shell": [0.32,0.40,0.49],
  "hub": [0.24,0.31,0.38],
  "base": [0.14,0.18,0.23],
  "black": [0.067,0.084,0.106],
  "anodized": [0.12,0.87,0.82],
  "ocean": [0.045,0.56,0.58]
};
export const mapping = [
  ["^gear:(gear$|.*pinion|.*_sun|sun_|disc_cycloidal|screw_za|generator_wave|bevel_input_a|.*worm|.*flexible_gear)", "anodized"],
  ["^(gear|support):.*(pin_|shaft|roller|NSK)", "bright"],
  ["^(gear|support):(.*flange|Wheel_generated|Bearing_wave)", "steel"],
  ["^support:.*(retainer|spacer|seeger)", "hub"],
  ["^gear:(bevel_input_b|.*_rim2|ring|s[0-9]+_ring|circular_spline)", "steel"],
  ["^gear:.*(shaft|eccentric|flexspline_cup|_hub|bushing|sleeve|bearing)", "titanium"],
  ["^housing:", "shell"],
  ["^support:.*bearing", "hub"],
  ["^support:", "titanium"]
];
const rules=mapping.map(([pattern,finish])=>[new RegExp(pattern,'i'),finish]);
export function finishFor({name,role='gear'}) {
  // Showcase models use kinematic roles (input/output/fixed/internal).
  const key=(role==='housing'||role==='support'?role:'gear')+':'+name;
  return rules.find(([pattern])=>pattern.test(key))?.[1] ?? 'nickel';
}
export const lighting = `
float band(float x, float width) {
  float v=x/width;
  return exp(-v*v);
}
vec3 finish(vec3 normal,vec3 tint,vec2 radial) {
  vec3 n=normalize(normal);
  if(n.z<0.0) n=-n;
  vec3 r=reflect(vec3(0.,0.,-1.),n);
  float key=clamp(dot(n,vec3(-.45,.72,.52)),0.,1.);
  float wrap=clamp(.53+.35*n.y+.13*n.x+.18*n.z,0.,1.);
  float rim=pow(1.-n.z,3.)*clamp(.74-.35*n.x+.5*n.y,0.,1.);
  // Broad strip lights, with narrower highlights on the turned shafts.
  float strip=2.2*band(-r.y+.37*r.x-.13*r.z+.65,.21)
             +1.4*band(-r.y-.44*r.x-.31,.14)
             +2.*band(r.x-.35*r.y-.87,.1)
             +.57*band(r.x+.25*r.y+.68,.22);
  float angle=atan(radial.y,radial.x+.0001);
  float brush=sin(2.*angle+1.6)+.25*sin(4.*angle-1.6)+.19*sin(6.*angle+3.);
  float face=1.-smoothstep(.003,.07,length(fwidth(n)));
  float polish=smoothstep(.22,.96,tint.r);
  float glint=strip*(.052+.147*polish)+.26*rim;
  vec3 alloy=tint*(.32+.34*key+.18*wrap+.115*face*brush)+vec3(glint);
  if(tint.g-tint.r>.45) {
    alloy=tint*(.47+.4*key+.24*wrap+.05*brush)+vec3(.039*strip+.34*rim);
  }
  return min(alloy,vec3(1.));
}`;
