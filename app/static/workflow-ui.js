'use strict';
let activeStage='details';
const stageTargets={details:'.intake-panel',review:'#review',plan:'#plan-section',questions:'#question-section'};
function switchStage(stage){const changed=stage!==activeStage;activeStage=stage;for(const [name,target] of Object.entries(stageTargets))document.querySelector(target).hidden=name!==stage;if(changed)window.scrollTo({top:0,behavior:'smooth'});}
const nav=el('nav');nav.className='actions';nav.setAttribute('aria-label','Case steps');
for(const [key,label] of [['details','1. Case details'],['review','2. Check information'],['plan','3. Family plan'],['questions','Family questions']]){const b=el('button',label);b.className='secondary';b.onclick=()=>{if(key!=='details'&&!current){$('message').textContent='Save a case or open its case ID first.';return;}if(key==='plan'&&current.flags.some(f=>f.status!=='resolved')){$('message').textContent='Finish checking the information before preparing the family plan.';return;}$('message').textContent='';switchStage(key);};nav.append(b);}document.querySelector('.intake-panel').before(nav);
const summary=$('summary-text');summary.parentElement.hidden=true;
const structured=el('div');summary.parentElement.before(structured);
const detailFields=[['Symptoms','What the patient experienced'],['Diagnosis documented by the clinician','Leave blank if no diagnosis was documented'],['Medicines in the discharge record (if any)','Do not copy from the prescription just to make the documents agree'],['Follow-up date or instructions','Leave blank if not stated'],['Warning signs documented by the clinician','Leave blank if not stated'],['Diet, activity and other instructions','Leave blank if not stated']].map(([label,hint])=>{const field=input(structured,label,'textarea');field.placeholder=hint;return [label,field];});
const extractPrevious=$('extract').onclick;$('extract').onclick=()=>{summary.value=detailFields.filter(([,field])=>field.value.trim()).map(([label,field])=>`${label}: ${field.value.trim()}`).join('\n');extractPrevious();};
const previousShow=show;show=async function(data){const position=window.scrollY,oldStage=activeStage,oldCase=current?.id;await previousShow(data);$('case-status').textContent=`${current.input.patient_alias} | Case ID: ${current.id}`;for(const label of $('clinical-editor').querySelectorAll('label'))if(label.textContent.startsWith('Why did you make')){label.querySelector('input').value='Coordinator corrected the saved source information';label.hidden=true;}
  const singleFlags=(current.flags||[]).filter(f=>{if(f.status==='resolved'||f.kind==='unreadable'||f.kind==='prescription_review'||f.kind==='conflict'||f.kind==='instruction_difference'||f.kind==='duplicate')return false;const l=hasContent(f.left),r=hasContent(f.right);return (l!==r)||(l&&r&&JSON.stringify(f.left)===JSON.stringify(f.right));});
  const oldBulk=$('bulk-accept-btn');if(oldBulk)oldBulk.remove();
  if(singleFlags.length){const bulk=el('button',`Accept ${singleFlags.length} non-conflicting item(s)`);bulk.id='bulk-accept-btn';bulk.className='secondary';bulk.onclick=()=>run(async()=>{let latest=current;for(const f of singleFlags){const val=hasContent(f.left)?readable(f.left):readable(f.right);latest=await api(`/cases/${latest.id}/flags/${f.id}/resolve`,{expected_revision:latest.revision,action:'verified_value',value:val,reason:'Coordinator accepted non-conflicting single-document information',evidence:`Coordinator review of saved case evidence: ${f.path}`});}await show(latest);},$('review-error'));$('flags').before(bulk);}
  const next=activeStage==='details'?'review':activeStage;switchStage(next);if(oldStage===next&&oldCase===current.id)requestAnimationFrame(()=>window.scrollTo({top:position,behavior:'instant'}));};
const originalFlag=showFlag;
function singleSidedValue(flag){
  const hasL=hasContent(flag.left),hasR=hasContent(flag.right);
  if(hasL&&!hasR)return readable(flag.left);
  if(!hasL&&hasR)return readable(flag.right);
  return null;
}
function missingTargetLabel(flag){
  const ctx=medicineContext(flag);
  if(ctx)return `${ctx.medName} (${ctx.fieldLabel.toLowerCase()})`;
  if(flag.path==='follow_up')return 'follow-up visit instructions';
  if(flag.path==='warning_signs')return 'warning signs (when to seek urgent help)';
  return flag.path.split('.').slice(-2).join(' ').replaceAll('_',' ')||'this detail';
}
showFlag=function(card,flag){
  card.append(el('h3',flagTitle(flag)));
  if(flag.kind==='prescription_review'){originalFlag(card,flag);for(const label of card.querySelectorAll('label')){if(label.textContent.startsWith('Why is')){label.querySelector('input').value='Coordinator checked the prescription extraction';label.hidden=true;}if(label.textContent.startsWith('Where did')){label.querySelector('input').value='Saved prescription photograph reviewed by coordinator';label.hidden=true;}}return;}
  const hasL=hasContent(flag.left),hasR=hasContent(flag.right);
  const ctx=medicineContext(flag);
  const own=docLabelForId(flag.path.split('.')[0]);
  if(flag.kind==='unreadable'){
    card.append(el('p',`${own||'Source document'} contains writing that could not be read reliably: ${readable(flag.left)}`));
  }else if(flag.kind==='duplicate'){
    card.append(el('p',`${own||'Source document'} lists this medicine twice:`));
    if(flag.left)card.append(el('p',`Entry 1: ${readable(flag.left)}`));
    if(flag.right)card.append(el('p',`Entry 2: ${readable(flag.right)}`));
  }else if(ctx&&!hasL&&!hasR){
    card.append(el('p',`Neither document records ${ctx.fieldLabel.toLowerCase()} for ${ctx.medName}. Confirm none is needed, or enter it below.`));
    if(ctx.med)card.append(el('small',`Recorded medicine: ${readable(ctx.med)}`));
  }else if(ctx){
    card.append(el('p',`${ctx.docLabel} — ${ctx.medName}: ${ctx.fieldLabel} is ${readable(flag.left)}`));
    if(ctx.med)card.append(el('small',`Recorded medicine: ${readable(ctx.med)}`));
  }else if(!hasL&&!hasR){
    card.append(el('p',`Neither document mentions ${missingTargetLabel(flag)}. Confirm none is needed, or enter it below.`));
  }else{
    if(own){
      card.append(el('p',`${own}: ${readable(flag.left)}`));
    }else{
      card.append(el('p',`Discharge summary: ${hasL?readable(flag.left):'Not mentioned'}`));
      card.append(el('p',`Prescription: ${hasR?readable(flag.right):'Not mentioned'}`));
    }
  }
  if(flag.status==='resolved'){card.append(el('p','Checked and saved'+(flag.decision?.value?`: ${flag.decision.value}`:'')));return;}
  const disagreement=flag.kind==='duplicate'||(hasL&&hasR&&JSON.stringify(flag.left)!==JSON.stringify(flag.right));
  const autoValue=disagreement?null:singleSidedValue(flag);
  const isUnreadable=flag.kind==='unreadable';
  const promptText=isUnreadable
    ?'Enter what you verified in the original document, or hold for doctor clarification:'
    :disagreement
      ?'The documents differ (or contain a duplicate entry). Enter the confirmed wording or clarify:'
      :autoValue
        ?`Accept "${autoValue}" for the family plan?`
        :`No ${missingTargetLabel(flag)} found — confirm none is needed, or enter it:`;
  const choice=el('fieldset');choice.append(el('legend',promptText));card.append(choice);
  const radioName=`confirm-${flag.id}`;
  let yes=null;
  if(!isUnreadable&&!disagreement){
    const yesText=autoValue?'Yes, accept this':'Confirm none stated (not applicable)';
    const yesLabel=el('label',yesText);yes=el('input');yes.type='radio';yes.name=radioName;yesLabel.prepend(yes);choice.append(yesLabel);
  }
  const enterLabel=el('label',isUnreadable||disagreement?'Enter confirmed wording to use':'Enter confirmed / missing information');
  const enter=el('input');enter.type='radio';enter.name=radioName;enterLabel.prepend(enter);choice.append(enterLabel);
  const holdLabel=el('label','Hold case & ask treating doctor to clarify (blocks family plan release)');
  const hold=el('input');hold.type='radio';hold.name=radioName;holdLabel.prepend(hold);choice.append(holdLabel);
  const replacement=input(card,'Confirmed information to include in family plan (required)','textarea');
  replacement.placeholder='Type the exact medicine/instruction/schedule you confirmed';
  replacement.parentElement.hidden=true;
  if(yes)yes.onchange=()=>{replacement.parentElement.hidden=true;};
  enter.onchange=()=>{replacement.parentElement.hidden=false;};
  hold.onchange=()=>{replacement.parentElement.hidden=true;};
  button(card,'Save check',async()=>{
    if(!(yes?.checked)&&!enter.checked&&!hold.checked)throw Error('Choose one option above first.');
    if(enter.checked&&!replacement.value.trim())throw Error('Type the confirmed information in the box above, or select "Confirm none stated" / "Hold case".');
    const correction=enter.checked?replacement.value.trim():'';
    const action=hold.checked?'escalate':correction?'verified_value':autoValue?'verified_value':'verified_absent';
    await show(await api(`/cases/${current.id}/flags/${flag.id}/resolve`,{
      expected_revision:current.revision,
      action,
      value:action==='verified_value'?(correction||autoValue):null,
      reason:correction?'Coordinator entered confirmed clinical information':hold.checked?'Coordinator requested doctor clarification':'Coordinator confirmed the displayed status',
      evidence:`Coordinator review of saved case evidence: ${flag.path}`
    }));
  });
};
const suggestions=el('div');$('plan-lines').before(suggestions);
const referenceTerm=input(suggestions,'Search MedlinePlus for a confirmed condition (optional)');
referenceTerm.placeholder='Condition or medicine name only; no patient details';
const referenceResults=el('div');suggestions.append(referenceResults);
button(suggestions,'Find trusted care information',async()=>{
  const result=await api(`/cases/${current.id}/references`,{expected_revision:current.revision,term:referenceTerm.value.trim()});
  await show(result.case);referenceResults.replaceChildren();
  if(!result.references.length)referenceResults.append(el('p','No matching health-topic summaries found. Continue with saved instructions.'));
  for(const source of result.references){const card=el('details');const heading=el('summary',source.title);const link=el('a','Read on MedlinePlus.gov');link.href=source.url;link.target='_blank';link.rel='noopener noreferrer';card.append(heading,el('p',source.excerpt),link);referenceResults.append(card);}
});
button(suggestions,'Draft instructions from saved information',async()=>{
  const draft=await api(`/cases/${current.id}/plan/suggest`,{expected_revision:current.revision});
  $('plan-lines').replaceChildren();$('script').value='';
  suggestions.querySelectorAll('.suggestion-draft').forEach(node=>node.remove());
  const review=el('div');review.className='suggestion-draft';suggestions.append(review);const selected=[];
  const draftCase=current.id,draftRevision=current.revision;
  review.append(el('p','Select only instructions you have checked. These are model drafts, not approved advice.'));
  for(const line of draft.lines){const check=input(review,line.text,'checkbox');review.append(el('small',line.evidence));for(const id of line.source_ids||[]){const source=(draft.references||[]).find(item=>item.id===id);if(source){const link=el('a',`Source: ${source.title}`);link.href=source.url;link.target='_blank';link.rel='noopener noreferrer';review.append(link);}}selected.push([check,line]);}
  button(review,'Use selected instructions',async()=>{if(current.id!==draftCase||current.revision!==draftRevision){review.remove();throw Error('The case changed. Generate a new draft.');}const lines=selected.filter(([check])=>check.checked).map(([,line])=>line);if(!lines.length)throw Error('Select at least one checked instruction.');$('plan-lines').replaceChildren();lines.forEach(planLine);$('script').value=lines.map(line=>line.text).join(' ');review.remove();});
});
switchStage('details');
