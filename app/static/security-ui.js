'use strict';

// Adds the privacy confirmation to the existing intake workflow.
$('extract').onclick=()=>run(async()=>{
  if(!$('synthetic-confirmed').checked) throw Error('Confirm that this is a synthetic case.');
  if(!$('prescription').files[0]) throw Error('Choose a prescription file.');
  const data=new FormData();
  data.append('patient_alias',$('alias').value);
  data.append('summary_text',$('summary-text').value);
  data.append('synthetic_confirmed','true');
  if($('summary-file').files[0]) data.append('summary_file',$('summary-file').files[0]);
  data.append('prescription',$('prescription').files[0]);
  if($('intake-audio').files[0]) data.append('question_audio',$('intake-audio').files[0]);
  await show(await api('/intake',data));
});

new MutationObserver(()=>document.querySelectorAll('#sources img').forEach(image=>{
  image.removeAttribute('style');
  image.classList.add('source-image');
})).observe($('sources'),{childList:true,subtree:true});
