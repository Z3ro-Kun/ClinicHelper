'use strict';
// Nurse-facing view. API data stays structured; it is never the editing interface.
const documentNames={summary:'Discharge summary',prescription:'Prescription'};
const fieldNames={name:'Medicine name',dose:'Dose',frequency:'How often',duration:'For how long',follow_up:'Follow-up visit',warning_signs:'When to seek urgent help'};
function readable(value){
  if(value==null)return 'Not recorded';
  if(Array.isArray(value))return value.length?value.map(readable).join('; '):'Not recorded';
  if(typeof value==='string')return value;
  if(value.instruction)return readable(value.instruction);
  if('value' in value)return value.value||(value.status==='unreadable'?'Could not read this writing':'Not recorded');
  if(value.name)return ['name','dose','frequency','duration'].map(k=>`${fieldNames[k]}: ${readable(value[k])}`).join(' | ');
  if(value.region||value.line)return value.line?`Marked unreadable at line ${value.line}`:`Marked unreadable handwriting on image ${value.page||1}`;
  return 'Check the marked source document';
}
function docLabelForId(docId){
  if(docId==='summary'||docId===current?.input?.summary?.document_id)return 'Discharge summary';
  if(docId==='prescription'||docId===current?.input?.prescription?.document_id)return 'Prescription';
  return documentNames[docId]||null;
}
function medicineContext(flag){
  const bits=(flag.path||'').split('.');
  if(bits.length<4||bits[1]!=='medicines')return null;
  const doc=bits[0]===current?.input?.summary?.document_id||bits[0]==='summary'
    ?current?.input?.summary
    :bits[0]===current?.input?.prescription?.document_id||bits[0]==='prescription'
      ?current?.input?.prescription:null;
  const idx=Number(bits[2]);
  const med=Number.isInteger(idx)?doc?.medicines?.[idx]:null;
  const medName=med?.name?.value||`Medicine #${Number.isInteger(idx)?idx+1:'?'}`;
  const fieldLabel=fieldNames[bits[3]]||bits[3];
  return {docLabel:docLabelForId(bits[0])||'Document',medName,fieldLabel,med};
}
function hasContent(value){
  if(value==null)return false;
  if(Array.isArray(value))return value.length>0;
  if(typeof value==='string')return Boolean(value.trim());
  if(value.instruction)return hasContent(value.instruction);
  if('status' in value)return value.status==='present'&&Boolean(value.value&&value.value.trim());
  if(value.name)return true;
  if(value.region||value.line)return false;
  return true;
}
function flagTitle(flag){
  if(flag.kind==='prescription_review')return 'Prescription needs manual review';
  if(flag.kind==='duplicate')return `Duplicate medicine entry (${flag.path.split('.').at(-1)||'medicine'})`;
  if(flag.path==='follow_up')return hasContent(flag.left)||hasContent(flag.right)?'Confirm the follow-up visit':'Confirm follow-up visit (missing in both documents)';
  if(flag.path==='warning_signs')return hasContent(flag.left)||hasContent(flag.right)?'Confirm when to seek urgent help':'Confirm warning signs (missing in both documents)';
  if(flag.kind==='unrecognized_item'){
    const own=docLabelForId(flag.path.split('.')[0]);
    return own?`Confirm clinical note (${own})`:'Confirm this clinical note';
  }
  if(flag.kind==='care_instruction_review'){
    const own=docLabelForId(flag.path.split('.')[0]);
    const cat=(flag.left?.category||'care').replaceAll('_',' ');
    return `Confirm ${cat} instruction${own?` (${own})`:''}`;
  }
  if(flag.path.startsWith('care_instructions.')){
    const cat=flag.path.split('.')[1].replaceAll('_',' ');
    if(flag.kind==='instruction_difference')return `Compare ${cat} instructions (documents differ)`;
    const onlyIn=hasContent(flag.left)?'Discharge summary':hasContent(flag.right)?'Prescription':'';
    return onlyIn?`Confirm ${cat} instruction (from ${onlyIn})`:`Confirm ${cat} instruction`;
  }
  if(flag.kind==='unreadable')return 'Writing could not be read reliably';
  if(flag.path.startsWith('medicines.'))return `Check ${flag.path.split('.').slice(1).map(part=>fieldNames[part]||part).join(' — ')}`;
  const ctx=medicineContext(flag);
  if(ctx)return `Check ${ctx.medName} — ${ctx.fieldLabel} (${ctx.docLabel})`;
  const bits=flag.path.split('.');
  if(bits.includes('medicines'))return `Check ${fieldNames[bits.at(-1)]||'medicine entry'}`;
  return flag.kind==='conflict'?'The documents disagree':'Confirm this care instruction';
}
function showFlag(card,flag){
  card.append(el('h3',flagTitle(flag)),el('p',flag.status==='resolved'?'Reviewed':flag.status==='escalated'?'Waiting for clarification':'Needs your review'));
  if(flag.kind==='prescription_review'){
    card.append(el('p','No medicines were identified reliably. Check the photograph and add only medicines you can verify. An empty result does not mean none were prescribed.'));
    const review=el('button','Open prescription and medicine form');review.className='secondary';review.onclick=()=>{
      $('review-editor-details').open=true;
      const originals=$('clinical-editor').querySelectorAll('section.source-card details');if(originals[1])originals[1].open=true;
      $('review-editor-details').scrollIntoView({behavior:'smooth',block:'start'});
    };card.append(review);
  }
  else if(flag.left==null&&flag.right==null)card.append(el('p','This information was not found in either document. Confirm it with the treating team, or record that it is not applicable.'));
  else {
    const own=flag.path.startsWith('summary.')?'Discharge summary':flag.path.startsWith('prescription.')?'Prescription':null;
    card.append(el('p',`${own||'Discharge summary'}: ${readable(flag.left)}`));
    if(!own)card.append(el('p',`Prescription: ${readable(flag.right)}`));
    const references=[];function sources(node){if(node&&typeof node==='object'){if(Array.isArray(node)){node.forEach(sources);return;}if(Array.isArray(node.sources))for(const source of node.sources){const place=source.line?`line ${source.line}`:`image ${source.page}`;references.push(`${documentNames[source.document_id]||'Document'}, ${place}`);}else Object.values(node).forEach(sources);}}
    sources(flag.left);sources(flag.right);
    if(references.length)card.append(el('small',`Check original: ${[...new Set(references)].join('; ')}`));
  }
  if(flag.decision)card.append(el('p',`Previous review: ${flag.decision.value||flag.decision.reason}`));
  const select=el('select');select.setAttribute('aria-label','What did you confirm?');
  const choices=flag.kind==='prescription_review'?
    [['escalate','Ask the treating team to clarify'],['verified_absent','I checked: this document contains no medicines']]:
    [['verified_value','I confirmed the correct information'],['verified_absent','I checked: this is not applicable'],['escalate','Ask the treating team to clarify']];
  for(const [value,label] of choices){const o=el('option',label);o.value=value;select.append(o);}card.append(select);
  const value=input(card,'Confirmed information'),reason=input(card,'Why is this the correct decision?'),evidence=input(card,'Where did you check? (document, page, or treating clinician)');
  if(flag.decision){select.value=flag.decision.action;value.value=flag.decision.value||'';reason.value=flag.decision.reason;evidence.value=flag.decision.evidence;}
  const toggle=()=>{value.parentElement.hidden=select.value!=='verified_value';};select.onchange=toggle;toggle();
  button(card,'Save review',async()=>show(await api(`/cases/${current.id}/flags/${flag.id}/resolve`,{action:select.value,value:select.value==='verified_value'?value.value:null,reason:reason.value,evidence:evidence.value,expected_revision:current.revision})));
}
function sourceOptions(select,doc,key){
  const first=el('option','Choose where you read this');first.value='';select.append(first);
  const source=current.sources?.[key];
  (source?.lines||[]).forEach((line,i)=>{const o=el('option',`Line ${i+1}: ${line.slice(0,80)}`);o.value=`line:${i+1}`;select.append(o);});
  (source?.pages||[]).forEach((_,i)=>{const o=el('option',`${source.kind==='mixed'?'Embedded image':'Page'} ${i+1} (whole image)`);o.value=`page:${i+1}`;select.append(o);});
}
function editField(parent,label,field,doc,key){
  const box=el('div');box.className='clinical-field';parent.append(box);
  const value=input(box,label,'text',field.value||'');
  const status=el('select');status.setAttribute('aria-label',`${label}: readability`);
  for(const [v,t] of [['present','Readable'],['missing','Not stated'],['unreadable','Cannot read']]){const o=el('option',t);o.value=v;status.append(o);}status.value=field.status;box.append(status);
  const evidence=el('select');evidence.setAttribute('aria-label',`${label}: source`);sourceOptions(evidence,doc,key);box.append(evidence);
  const ref=field.sources?.[0];if(ref)evidence.value=ref.line?`line:${ref.line}`:`page:${ref.page}`;
  let changed=false;
  value.oninput=()=>{changed=true;status.value=value.value.trim()?'present':'missing';};
  status.onchange=()=>{changed=true;if(status.value!=='present')value.value='';};
  evidence.onchange=()=>{changed=true;};
  return ()=>{
    if(!changed)return structuredClone(field);
    if(status.value==='missing')return {value:null,status:'missing',sources:[]};
    if(!evidence.value)throw Error(`Choose a source for ${label.toLowerCase()}.`);
    if(status.value==='present'&&!value.value.trim())throw Error(`Enter ${label.toLowerCase()}, or choose “Not stated” / “Cannot read”.`);
    const [kind,n]=evidence.value.split(':');const ref={document_id:doc.document_id};
    if(kind==='line')ref.line=Number(n);else {ref.page=Number(n);ref.region=[0,0,1,1];}
    return {value:status.value==='present'?value.value.trim():null,status:status.value,sources:[ref]};
  };
}
const missingField=()=>({value:null,status:'missing',sources:[]});
function renderEditor(){
  const root=$('clinical-editor');root.replaceChildren();const readers=[];
  for(const key of ['summary','prescription']){
    const doc=current.input[key],section=el('section');section.className='source-card';
    section.append(el('h3',documentNames[key]));
    const sources=el('details');sources.append(el('summary','Open original document'));renderSource(sources,current.sources?.[key]);section.append(sources);
    const meds=el('div');section.append(el('h4','Medicines'),meds);const medReaders=[];
    function addMedicine(med){const row=el('article');row.className='entry';const fields={};for(const name of ['name','dose','frequency','duration'])fields[name]=editField(row,fieldNames[name],med[name],doc,key);const record={active:true,read:()=>Object.fromEntries(Object.entries(fields).map(([k,read])=>[k,read()]))};medReaders.push(record);const remove=el('button','Remove this medicine');remove.className='secondary';remove.onclick=()=>{record.active=false;row.remove();};row.append(remove);meds.append(row);}
    doc.medicines.forEach(addMedicine);
    const add=el('button','Add a medicine from this document');add.className='secondary';add.onclick=()=>addMedicine(Object.fromEntries(['name','dose','frequency','duration'].map(k=>[k,missingField()])));section.append(add);
    if(!doc.medicines.length)section.append(el('p','No medicines extracted. Check the original before continuing.'));
    const groups={};
    for(const [group,title] of [['follow_up','Follow-up visits'],['warning_signs','Urgent warning signs'],['unrecognized_items','Other clinical notes']]){
      section.append(el('h4',title));groups[group]=[];
      const rows=el('div');section.append(rows);
      const addItem=field=>{const row=el('div');rows.append(row);const read=editField(row,title,field,doc,key);const record={active:true,read};groups[group].push(record);const remove=el('button','Remove entry');remove.className='secondary';remove.onclick=()=>{record.active=false;row.remove();};row.append(remove);};doc[group].forEach(addItem);
      const add=el('button',`Add ${title.toLowerCase()}`);add.className='secondary';add.onclick=()=>addItem(missingField());section.append(add);
    }
    const care=[];section.append(el('h4','Diet, activity and other care advice'));
    function addCare(item){const row=el('div');section.append(row);const category=el('select');category.setAttribute('aria-label','Type of care advice');for(const name of ['diet','activity','environment','monitoring','wound_care','device_use','hydration','sleep','lifestyle','other']){const o=el('option',name.replaceAll('_',' '));o.value=name;category.append(o);}category.value=item.category;row.append(category);const read=editField(row,'Care advice',item.instruction,doc,key);const record={active:true,read:()=>({category:category.value,instruction:read()})};care.push(record);const remove=el('button','Remove care advice');remove.className='secondary';remove.onclick=()=>{record.active=false;row.remove();};row.append(remove);}
    doc.care_instructions.forEach(addCare);const addCareButton=el('button','Add care advice');addCareButton.className='secondary';addCareButton.onclick=()=>addCare({category:'other',instruction:missingField()});section.append(addCareButton);
    if(doc.unreadable_regions.length)section.append(el('p',`${doc.unreadable_regions.length} unreadable area(s) also need review in the checklist above.`));
    readers.push(()=>{const result=structuredClone(doc);result.medicines=medReaders.filter(r=>r.active).map(r=>r.read());for(const [group,rows] of Object.entries(groups))result[group]=rows.filter(r=>r.active).map(r=>r.read());result.care_instructions=care.filter(r=>r.active).map(r=>r.read());return [key,result];});root.append(section);
  }
  const reason=input(root,'Why did you make these corrections?');
  button(root,'Save document corrections',async()=>{const extraction={patient_alias:current.input.patient_alias,...Object.fromEntries(readers.map(read=>read()))};await show(await api(`/cases/${current.id}/correct`,{expected_revision:current.revision,extraction,reason:reason.value}));});
}
const technicalShow=show;
show=async function(data){$('flags').hidden=true;try{await technicalShow(data);$('case-status').textContent=`${current.input.patient_alias} - ${current.status==='approved'?'Plan released':'Review in progress'}`;
  $('flags').replaceChildren();for(const flag of current.flags){const card=el('article');card.className='flag '+flag.status;showFlag(card,flag);$('flags').append(card);}
  const count=current.flags.filter(f=>f.status!=='resolved').length;
  $('release').textContent=count?`${count} item(s) need your review before the family plan can be prepared.`:'Review complete. Prepare and check the family instructions below.';
  $('translate').disabled=count>0;renderEditor();
  if(current.flags.some(f=>f.kind==='prescription_review'&&f.status!=='resolved'))$('review-editor-details').open=true;
  }finally{$('flags').hidden=false;}
};
