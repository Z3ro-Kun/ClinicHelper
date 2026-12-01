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
  const singleFlags=(current.flags||[]).filter(f=>{if(f.status==='resolved'||f.kind==='unreadable'||f.kind==='prescription_review'||f.kind==='conflict'||f.kind==='instruction_difference')return false;const l=hasContent(f.left),r=hasContent(f.right);return (l!==r)||(l&&r&&JSON.stringify(f.left)===JSON.stringify(f.right));});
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
showFlag=function(card,flag){
  card.append(el('h3',flagTitle(flag)));
  if(flag.kind==='prescription_review'){originalFlag(card,flag);for(const label of card.querySelectorAll('label')){if(label.textContent.startsWith('Why is')){label.querySelector('input').value='Coordinator checked the prescription extraction';label.hidden=true;}if(label.textContent.startsWith('Where did')){label.querySelector('input').value='Saved prescription photograph reviewed by coordinator';label.hidden=true;}}return;}
  const hasL=hasContent(flag.left),hasR=hasContent(flag.right);
  const ctx=medicineContext(flag);
  if(ctx){
    card.append(el('p',`${ctx.docLabel} — ${ctx.medName}: ${ctx.fieldLabel} is ${readable(flag.left)}`));
    if(ctx.med)card.append(el('small',`Recorded medicine: ${readable(ctx.med)}`));
  }else if(!hasL&&!hasR){
    card.append(el('p','Neither the discharge summary nor the prescription mentions this. Choose "Needs correction" to enter it, or "Correct" to confirm none is needed.'));
  }else{
    const own=docLabelForId(flag.path.split('.')[0]);
    if(own){
      card.append(el('p',`${own}: ${readable(flag.left)}`));
    }else{
      card.append(el('p',`Discharge summary: ${hasL?readable(flag.left):'Not mentioned'}`));
      card.append(el('p',`Prescription: ${hasR?readable(flag.right):'Not mentioned'}`));
    }
  }
  if(flag.status==='resolved'){card.append(el('p','Checked and saved'+(flag.decision?.value?`: ${flag.decision.value}`:'')));return;}
  const disagreement=hasL&&hasR&&JSON.stringify(flag.left)!==JSON.stringify(flag.right);
  const autoValue=disagreement?null:singleSidedValue(flag);
  const promptText=disagreement
    ?'The two documents differ. Which value should be used?'
    :autoValue
      ?`Accept "${autoValue}" for the family plan?`
      :(!hasL&&!hasR?'Confirm if this item is not applicable, or add it below:':'Is this information correct?');
  const choice=el('fieldset');choice.append(el('legend',promptText));card.append(choice);
  const yesLabel=el('label',autoValue?'Yes, accept this':'Correct'),yes=el('input');yes.type='radio';yes.name=`confirm-${flag.id}`;yesLabel.prepend(yes);
  const noLabel=el('label','Needs correction / clarification'),no=el('input');no.type='radio';no.name=yes.name;noLabel.prepend(no);choice.append(yesLabel,noLabel);
  const replacement=input(card,'Corrected information (optional)','textarea');replacement.parentElement.hidden=true;
  no.onchange=()=>replacement.parentElement.hidden=false;yes.onchange=()=>replacement.parentElement.hidden=true;
  if(disagreement)card.append(el('p','Enter the confirmed information below; selecting Yes/Correct cannot choose between two conflicting values.'));
  button(card,'Save check',async()=>{
    if(!yes.checked&&!no.checked)throw Error('Choose an option first.');
    if(yes.checked&&disagreement)throw Error('Choose Needs correction and enter the confirmed information.');
    if(yes.checked&&flag.kind==='unreadable')throw Error('This writing needs clarification. Enter a verified correction or leave it pending.');
    const supplied=autoValue;
    const correction=no.checked?replacement.value.trim():'';
    const action=correction?'verified_value':no.checked?'escalate':supplied?'verified_value':'verified_absent';
    await show(await api(`/cases/${current.id}/flags/${flag.id}/resolve`,{expected_revision:current.revision,action,value:action==='verified_value'?(correction||supplied):null,reason:correction?'Coordinator corrected the displayed information':no.checked?'Coordinator requested clarification':'Coordinator confirmed the displayed information',evidence:`Coordinator review of saved case evidence: ${flag.path}`}));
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
