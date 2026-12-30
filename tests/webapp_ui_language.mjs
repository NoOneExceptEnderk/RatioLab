// SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
// SPDX-License-Identifier: GPL-3.0-only
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const source = new URL('../webapp/ui-language.js',import.meta.url);
const module = new vm.SourceTextModule(fs.readFileSync(source,'utf8'));
await module.link(()=>{throw Error('Unexpected localization dependency');}); await module.evaluate();
const data = JSON.parse(fs.readFileSync(new URL('../src/ratiolab_resources/ui-translations.json',import.meta.url)));
const {LANGUAGES,translate} = module.namespace;
assert.deepEqual(LANGUAGES,data.languages);
const precisionValues = ['−0,000000000003','1.25000000000001','-2.5e+12'];
const stageCounts = ['Pinion','Wheel','Sun','Planet'].map(part => `${part} teeth · stage {value} {arg1}`);
const quickRow = '{value}. i={arg1}; {message2}; {arg3}';
for (const code of Object.keys(LANGUAGES)) {
  for (const raw of ['2.000000000012345','−0,000000000003','M3×12','N·m','user-design.json','  \n']) assert.equal(translate(raw,code,data),raw);
  assert.ok(translate('At 1500.00000000001 rpm input',code,data).includes('1500.00000000001'));
  assert.ok(translate('Face width · mm',code,data).endsWith(' · mm'));
  const messages = data.translations[code];
  const reason='Stage chains require circular shaft connections.';
  assert.ok(translate('Stage 3: '+reason,code,data).endsWith(messages[reason]));
  for (const key of ['Manage stages','Total ratio','Local ratio','Total output speed','Local output speed',
    'Global input speed','Signed input RPM at the first stage, about its local input axis.',
    'Snap rotation','Increment (°)','Show in detail','Hold Shift to rotate freely. Press Esc to cancel a drag.',
    'Enter an increment greater than 0° and at most 360°.',
    'Prescribed strain-wave motion in the placed stage frames; no elastic analysis.',
    'The interference check does not support placed strain-wave deformation.',
    'Cycloidal output shaft hardware requires its original machined shaft. Disable generated keys, retaining rings and shims for a stage chain.']) {
    assert.ok(messages[key],`${code}: ${key}`);
    if(code!=='en')assert.notEqual(translate(key,code,data),key);
  }
  const expected = key => code === 'en' ? key : messages[key];
  assert.equal(translate('Normal module [mm]',code,data),expected('Normal module')+' [mm]');
  assert.equal(translate('Rotation direction',code,data),expected('Rotation direction'));
  assert.equal(translate('Three stages · double helical',code,data),
    expected('Three stages')+' · '+expected('double helical'));
  assert.equal(translate('Spiral teeth · 90° shafts',code,data),
    expected('Spiral teeth')+' · '+expected('90° shafts'));
  // Only these search results need an integer index and a complete set of fields.
  const numeric = Object.keys(messages).filter(key =>
    key.includes('{value}') && !stageCounts.includes(key) && key !== quickRow);
  for (const value of precisionValues) {
    for (const template of numeric) {
      assert.equal(translate(template.replace('{value}',value),code,data),expected(template).replace('{value}',value));
    }
  }
  for (const template of stageCounts) {
    assert.ok(messages[template],`${code}: ${template}`);
    for (const [stage,teeth] of [[2,35],[3,48],[4,56]]) {
      const input = template.replace('{value}',stage).replace('{arg1}',teeth);
      assert.equal(translate(input,code,data),expected(template).replace('{value}',stage).replace('{arg1}',teeth));
    }
    // An invalid index leaves both fields together in the ordinary stage caption.
    const caption = template.replace('{value} {arg1}','{arg0}');
    for (const value of precisionValues) {
      const input = template.replace('{value}',value).replace('{arg1}','35');
      assert.equal(translate(input,code,data),expected(caption).replace('{arg0}',`${value} 35`));
    }
  }
  assert.ok(messages[quickRow],`${code}: ${quickRow}`);
  const changes = "{'Wheel': ('Bore', 'Wheel · Wheel · {arg1}'), 'name': ('{value}', '{message2}')}";
  for (const [index,ratio,footprint,z,direction] of [
    [1,'-3.14285714286','124 × 60','26','axial'],
    [2,'+2.33333333333','Ø 54','26.111','along Z'],
    [12,'−1.23456789012e+06','Ø 5e-6','2.3E-7','axial'],
  ]) {
    const input = `${index}. i=${ratio}; ${footprint} mm · ${z} mm ${direction}; ${changes}`;
    const depth = expected(`{value} mm ${direction}`).replace('{value}',z);
    const output = expected(quickRow).replace('{value}',index).replace('{arg1}',ratio)
      .replace('{message2}',`${footprint} mm · ${depth}`).replace('{arg3}',changes);
    assert.equal(translate(input,code,data),output);
  }
  for (const value of precisionValues) {
    const input = `${value}. i=+2.33333333333; Ø 54 mm · 26.111 mm along Z; {'Wheel': 'Bore; {arg1}'}`;
    assert.equal(translate(input,code,data),input);
  }
}
assert.equal(translate('A↔ Language','it',data),'A↔ Lingua');
assert.equal(translate('☀ Theme','it',data),'☀ Tema');
assert.equal(translate('Face width\u2009·\u2009mm','it',data),'Larghezza dentatura\u2009·\u2009mm');
const toolSummary=translate('Usable contact ratio: 1.64876 · Geometry warnings: 0. Apply changes parameters; run an interference check separately.','it',data);
assert.match(toolSummary,/Avvisi geometrici: 0/);assert.match(toolSummary,/1\.64876/);assert.doesNotMatch(toolSummary,/Geometry warnings/);
console.log('Nine-language catalog and unchanged engineering values PASS');
