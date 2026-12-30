// SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
// SPDX-License-Identifier: GPL-3.0-only
// Translate presentation nodes only. Input values and model identifiers stay canonical.
export const LANGUAGES = Object.freeze({'en':'English','it':'Italiano','es':'Español',
  'fr':'Français','de':'Deutsch','pt':'Português (Portugal)','ru':'Русский','zh-CN':'简体中文','ta':'தமிழ்'});

const templateCache = new WeakMap();
const placeholder = /\{(value|arg\d+|message\d+)\}/gu;
const numberPattern = '[+−\\-0-9.,eE]+';
const numberField = new RegExp('^'+numberPattern+'$','u');
const integerField = /^[0-9]+$/u;
// Capture indentation and the text through its last non-space. Include the
// additional whitespace recognized by Python; leave captured arguments intact.
const padded = /^([\s\u001c-\u001f\u0085]*)(.*[^\s\u001c-\u001f\u0085])?/su;
const thinDot = '\u2009·\u2009';
const delimiters = [' / ',' → ',' · ',thinDot];
const rowDelimiters = ['\r\n','\n',...delimiters];
const countBreak = /(?<=[0-9])( · |\u2009·\u2009)/u;
const countItem = /^([^0-9{}\n]+?) ([0-9]+)(?: ([0-9]+))?$/u;
// Admit the short QuickResult.text template only with its signed ratio,
// size_text() and opaque changes dictionary.
const quickRow = '{value}. i={arg1}; {message2}; {arg3}';
const decimal = '[0-9]+(?:[.,][0-9]+)?(?:[eE][+−-]?[0-9]+)?';
const quickFields = {
  value:'[1-9][0-9]*', arg1:'[+−-]'+decimal,
  message2:`(?:Ø |${decimal} × )${decimal} mm · ${decimal} mm (?:axial|along Z)`,
  arg3:'\\{[^\\n]*\\}',
};
const unitSuffix = /^(.+?)((?: · |\u2009·\u2009| \[)(?:mm|°|rpm|N|N[.· ]m|%)(?:\])?)$/u;
const controlSuffix = /^(.+?)( · |\u2009·\u2009|, )(Step size|Use Up\/Down to step|minimum [+−\-0-9.,eE]+(?:, maximum [+−\-0-9.,eE]+)?|maximum [+−\-0-9.,eE]+)$/u;
// Identify external names, commands and paths by their catalog literals.
const dataField = /\b(?:Opened|saved in|saved:|installed in|exported ·|[Ff]older\b[^{}\n]*|resource(?: missing)?:|already exists:|not found:|Details in|see|TXT \+ JSON ·|source positions? · nominal mm ·|Log:|Result:|Active design:|Connected ·|Verified package ready\.|millimetre manifest for|Fusion STEP import failed for|editable hybrid design:|parameter(?:\(s\))?:|Unknown [^{}\n]+(?:method|operation):?) \{arg/u;
const escapePattern = value => value.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
function templatesFor(messages) {
  if (templateCache.has(messages)) return templateCache.get(messages);
  const buckets = new Map(), blocks = new Map();
  for (const [source,target] of Object.entries(messages)) {
    const fields = [...source.matchAll(placeholder)];
    if (!fields.length) continue;
    const fixed=source.replace(placeholder,'');
    const quick=source===quickRow;
    if (!quick && !/[A-Za-z]{3}/u.test(fixed)) continue;
    const prefix=source.slice(0,fields[0].index), key=prefix.slice(0,1);
    const opaque=prefix && dataField.test(source);
    // A search count requires both a stage index and a tooth count.
    const stageCount=prefix.endsWith(' · stage ') && source.slice(prefix.length)==='{value} {arg1}';
    // Explicit line breaks bound each field in a multiline summary.
    const nested=fields.length===1 && fields[0][1].startsWith('message');
    const multiline=prefix && !source.includes('\n') && (opaque || nested);
    const wildcard=multiline?'.*':'[^\\n]*';
    const chunks=[], literals=[], names=new Set(); let position=0;
    for (const [i,field] of fields.entries()) {
      const literal=source.slice(position,field.index);
      if (position && literal) literals.push(literal);
      chunks.push(escapePattern(literal));
      const name=field[1];
      if (names.has(name)) chunks.push('\\k<'+name+'>');
      else {
        names.add(name);
        // A nested message can include its own separator. A path can also
        // contain the sentence that introduces a trailing error.
        const end=field.index+field[0].length;
        const beforeArg=fields[i+1]?.[1].startsWith('arg');
        const beforeNotice=opaque && name.startsWith('arg') && source.startsWith('. ',end);
        const greedy=(name.startsWith('message') && beforeArg && !opaque) || beforeNotice;
        const capture=greedy?wildcard:wildcard+'?';
        // Keep "Wildhaber" and names containing " and " out of numeric fields.
        const index=i===0 && prefix==='W' && source.startsWith(' = ',end);
        const numeric=name==='value' || index || (opaque && source.startsWith(' components ',end));
        const fieldPattern=quick?quickFields[name]:stageCount?'[0-9]+':numeric?numberPattern:capture;
        chunks.push('(?<'+name+'>'+fieldPattern+')');
      }
      position=field.index+field[0].length;
    }
    const suffix=source.slice(position);
    chunks.push(escapePattern(suffix));
    if (!buckets.has(key)) buckets.set(key,[]);
    const pattern=new RegExp('^'+chunks.join('')+'$','su');
    const entry={prefix,suffix,source,literals,pattern,target,
      literalLength:fixed.length,rawData:opaque||quick,wrapper:nested,
      nested:fields.filter(field=>field[1].startsWith('message')).length,
      numeric:fields.filter(field=>field[1]==='value').length,fieldCount:fields.length};
    buckets.get(key).push(entry);
    if (source.includes('\n')) {
      const size=source.split('\n').length;
      if (!blocks.has(size)) blocks.set(size,[]);
      blocks.get(size).push(entry);
    }
  }
  // Resolve equivalent entries independently of the order of the language catalog.
  // An advanced-search literal can occur inside the changes dictionary.
  for (const entries of buckets.values()) entries.sort((a,b)=>(b.source===quickRow)-(a.source===quickRow)||
    b.prefix.length-a.prefix.length||
    b.literalLength-a.literalLength||b.nested-a.nested||b.numeric-a.numeric||
    a.fieldCount-b.fieldCount||(a.source<b.source?1:-1));
  const wrappers=(buckets.get('')??[]).filter(entry=>entry.source.startsWith('{message') &&
    !entry.source.includes('\n') && entry.fieldCount<=2);
  const templates={buckets,blocks:[...blocks].sort(([a],[b])=>b-a),wrappers};
  templateCache.set(messages,templates); return templates;
}

function translateReport(text,localize,messages,blocks) {
  const lines=text.split('\n'), output=[];
  for (let start=0; start<lines.length;) {
    let block=lines[start], length=1;
    for (const [size,entries] of blocks) {
      // Recur on shorter spans only; the whole message was already tried.
      if (size>=lines.length || start+size>lines.length) continue;
      const candidate=lines.slice(start,start+size).join('\n');
      const bare=candidate.match(padded)[2];
      const matches=value=>Object.hasOwn(messages,value) || entries.some(entry=>matchTemplate(value,entry));
      if (matches(candidate) || (bare && bare!==candidate && matches(bare))) {
        block=candidate; length=size; break;
      }
    }
    output.push(localize(block));
    start+=length;
  }
  return output.join('\n');
}

function matchTemplate(text,{prefix,suffix,literals,pattern}) {
  if (!text.startsWith(prefix) || !text.endsWith(suffix)) return null;
  if (literals.some(literal=>!text.includes(literal))) return null;
  return pattern.exec(text);
}

function renderTemplate({target},match,localize) {
  return target.replace(placeholder,(_,name)=>name.startsWith('message')?localize(match.groups[name]):match.groups[name]);
}

function knownLabel(label,messages,buckets,numeric=integerField) {
  if (Object.hasOwn(messages,label)) return !label.match(placeholder);
  if (!/[0-9]/u.test(label)) return false;
  for (const entry of [...buckets.get(label.slice(0,1))??[],...buckets.get('')??[]]) {
    if (entry.rawData) continue;
    const match=matchTemplate(label,entry);
    if (match && Object.entries(match.groups).every(([name,value])=>
      name.startsWith('message') ? Object.hasOwn(messages,value) : numeric.test(value))) return true;
  }
  return false;
}

function captionFor(core,unit,messages,buckets,wrappers,localize) {
  function known(label) {
    const bare=label.match(unitSuffix);
    return knownLabel(label,messages,buckets) || (bare && knownLabel(bare[1],messages,buckets));
  }
  function isCount(label) {
    const match=label.replaceAll(thinDot,' · ').match(countItem);
    if (!match) return false;
    if (match[3]) return match[1].endsWith(' · stage') && Object.hasOwn(messages,match[1]+' {value} {arg1}');
    return Object.hasOwn(messages,match[1]+' {value}');
  }
  if (Object.hasOwn(messages,core)) return [core,messages[core]];
  if (!core.includes('\n')) {
    // Split only complete integer counts, preserving dots inside their titles.
    if (core.includes('·')) {
      const parts=core.split(countBreak);
      if (parts.length>1 && parts.every((part,i)=>i%2 || isCount(part)))
        return [core,parts.map((part,i)=>i%2?part:localize(part)).join('')];
    }
    // A translated command can put its label before or after the action.
    for (const wrapper of wrappers) {
      const match=matchTemplate(core,wrapper);
      if (match && match.slice(2).every(value=>/^[0-9]+$/u.test(value)) && known(match[1]))
        return [match[1],renderTemplate(wrapper,match,localize)];
    }
    const control=core.match(controlSuffix);
    if (control && known(control[1])) {
      const tail=core.slice(control[1].length);
      const action=Object.hasOwn(messages,tail)?messages[tail]:control[2]+localize(control[3]);
      return [control[1],localize(control[1])+action];
    }
    if (unit && knownLabel(unit[1],messages,buckets)) return [unit[1],localize(unit[1])+unit[2]];
    if (core.includes(thinDot) && !core.includes(' · ')) {
      const normal=core.replaceAll(thinDot,' · ');
      if (knownLabel(normal,messages,buckets,numberField))
        return [core,localize(normal).replaceAll(' · ',thinDot)];
    }
  }
  const colon=core.indexOf(': ');
  if (colon>=0) {
    const heading=core.slice(0,colon+2),label=core.slice(colon+2);
    if (Object.hasOwn(messages,heading) && Object.hasOwn(messages,label)) return [heading,messages[heading]+messages[label]];
  }
  return [core,undefined];
}

export function translate(text, language, catalog, depth=0) {
  // Keep the remaining text literal on excessive nesting, regardless of report length.
  if (!text || depth>=32) return text;
  const messages = catalog.translations[language] ?? {};
  if (Object.hasOwn(messages,text)) return messages[text];
  const [,indent,core] = text.match(padded);
  if (!core) return text;
  const localize=part=>translate(part,language,catalog,depth+1);
  const {buckets,blocks,wrappers}=templatesFor(messages);
  const unit=core.match(unitSuffix);
  const [stem,caption]=captionFor(core,unit,messages,buckets,wrappers,localize);
  const end=indent.length+core.length, unpadded=text.slice(0,end);
  for (const entry of [...buckets.get(text.slice(0,1))??[],...buckets.get('')??[]]) {
    const {prefix,source,rawData}=entry;
    // A literal indentation can match first. Retry without left padding
    // before allowing a leading wildcard to consume it.
    if (!prefix && (indent || caption!==undefined)) break;
    // Keep padding outside a fixed suffix or a numeric stage index.
    // Other arguments, including names with trailing spaces, stay intact.
    let match=matchTemplate(text,entry);
    if (end<text.length && (!match ||
        (source.endsWith(' · stage {arg0}') && integerField.test(unpadded.slice(prefix.length)))))
      match=matchTemplate(unpadded,entry);
    if (!match) continue;
    // Padding on an exact caption is not an empty field ("Increase ").
    // External names can themselves consist entirely of spaces.
    if (!rawData && Object.hasOwn(messages,core)) continue;
    // Keep the full template for an indexed label or a numeric range.
    if (caption!==undefined && prefix.length<stem.length && !rawData &&
        !match.slice(1).every(value=>numberField.test(value))) continue;
    // Keep an exact heading separate from a more specific summary below it.
    if (source.startsWith('{arg0}\n') && Object.hasOwn(messages,match[1])) {
      const body=text.slice(match[1].length+1);
      if (buckets.get(body.slice(0,1))?.some(other=>matchTemplate(body,other))) continue;
    }
    for (const delimiter of rawData?[]:rowDelimiters) {
      const boundary=delimiter+prefix;
      if (!source.includes(boundary) && text.includes(boundary,prefix.length)) {
        // A report row can carry a dictionary as a single raw field.
        if (Object.entries(match.groups).some(([name,value])=>name.startsWith('arg') &&
          value.startsWith('{') && value.includes(boundary) && value.match(padded)[2].endsWith('}'))) continue;
        const rows=text.slice(prefix.length).split(boundary).map(part=>prefix+part);
        // A prefix can occur inside a name in a nested error. Only split
        // standalone wrappers around independently known labels.
        if (prefix && entry.wrapper && !rows.every(row=>{
          const item=matchTemplate(row,entry);
          return item && knownLabel(item[1].match(padded)[2]??'',messages,buckets);
        })) continue;
        if (prefix || rows.every(row=>matchTemplate(row,entry))) return rows.map(localize).join(delimiter);
      }
    }
    return renderTemplate(entry,match,localize)+text.slice(match[0].length);
  }
  if (indent) return indent + localize(text.slice(indent.length));
  if (caption!==undefined) return text.replace(core,()=>caption);
  if (core !== text) return localize(core) + text.slice(core.length);
  if (core.includes('\n')) {
    // File templates have already consumed the original names verbatim.
    if (core.includes('\r\n') && !core.replaceAll('\r\n','').includes('\n'))
      return localize(core.replaceAll('\r\n','\n')).replaceAll('\n','\r\n');
    return translateReport(core,localize,messages,blocks);
  }
  const capitalized=core.slice(0,1).toUpperCase()+core.slice(1).toLowerCase();
  if (core[0]===core[0].toLowerCase() && Object.hasOwn(messages,capitalized)) return messages[capitalized];
  for (const prefix of ['☀ ','☾ ','文 ', 'A↔ ', '◐ ','✓ ','‹ ','○ ','● ','- ','• '])
    if (core.startsWith(prefix)) return prefix + localize(core.slice(prefix.length));
  for (const suffix of ['…','...',':'])
    if (core.endsWith(suffix)) return localize(core.slice(0,-suffix.length)) + suffix;
  if (unit) return localize(unit[1]) + unit[2];
  for (const delimiter of delimiters)
    if (core.includes(delimiter)) return core.split(delimiter).map(localize).join(delimiter);
  for (const prefix of ['Connect ','Create in ','Import in '])
    if (core.startsWith(prefix) && ['SolidCraft','Fusion','Autodesk Fusion'].includes(core.slice(prefix.length)))
      return localize(prefix.trim())+' '+core.slice(prefix.length);
  return text;
}

export async function initLanguage(language='en', root=document.body) {
  const response = await fetch(new URL('./ui-translations.json',import.meta.url));
  if (!response.ok) throw Error('Could not load interface languages.');
  const catalog = await response.json();
  const sources = new WeakMap(), attributes = new WeakMap();
  const attributeFilter = ['title','aria-label','aria-description','placeholder','alt','aria-valuetext'];
  const excluded = 'script,style,textarea,code,pre:not([data-localize-report]),[data-no-i18n],#document-name,#document-state';
  let current;
  const localize = source => translate(source,current,catalog);
  function text(node) {
    if (!node.parentElement || node.parentElement.closest(excluded)) return;
    let record = sources.get(node);
    if (!record || node.data !== record.display) record = {source:node.data};
    record.display = localize(record.source);
    sources.set(node,record);
    if (node.data !== record.display) node.data = record.display;
  }
  function element(node) {
    if (node.closest(excluded)) return;
    let records = attributes.get(node);
    if (!records) { records = {}; attributes.set(node,records); }
    for (const key of attributeFilter) {
      // Other sliders expose raw numeric or RPM values; component titles can be IDs.
      if (key === 'aria-valuetext' && node.id !== 'phase-range') continue;
      if (key === 'title' && node.dataset?.noI18nTitle !== undefined) continue;
      const value = node.getAttribute(key);
      if (value == null) continue;
      let record = records[key];
      if (!record || value !== record.display) record = {source:value};
      record.display = localize(record.source);
      records[key] = record;
      if (value !== record.display) node.setAttribute(key,record.display);
    }
  }
  function visit(node) {
    if (node.nodeType === 3) text(node);
    else if (node.nodeType === 1) {
      element(node);
      if (!node.matches(excluded)) for (const child of node.childNodes) visit(child);
    }
  }
  function setLanguage(code) {
    if (!Object.hasOwn(LANGUAGES,code)) throw Error('Unsupported interface language');
    current = code;
    document.documentElement.lang = code;
    visit(root);
    document.dispatchEvent(new CustomEvent('ratiolab-language-change',{detail:code}));
  }
  // The user can change the preference while the catalog is loading.
  setLanguage(typeof language === 'function' ? language() : language);
  const observer = new MutationObserver(records => {
    for (const record of records) {
      if (record.type === 'characterData') text(record.target);
      else if (record.type === 'attributes') element(record.target);
      else for (const node of record.addedNodes) visit(node);
    }
  });
  observer.observe(root,{subtree:true,childList:true,characterData:true,attributes:true,attributeFilter});
  return {setLanguage, translate:localize, disconnect:() => observer.disconnect()};
}
