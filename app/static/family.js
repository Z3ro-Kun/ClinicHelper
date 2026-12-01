'use strict';
const $=id=>document.getElementById(id);
let caseId='',recorder=null,stream=null,recording=false,audioURL='',activeLang='',planSpeakAvailable=false;
const replyAudioURLs=[];
const UI={
  en:{
    subtitle:'Approved care chat',planEyebrow:'YOUR APPROVED PLAN',planTitle:'Care instructions',
    hide:'Hide',show:'Show',exit:'Exit',autoDetect:'Auto-detect',
    placeholder:'Write your question…',send:'Send',refresh:'Check for replies',
    help:'Attach an image, PDF, DOCX or TXT · Record up to 60 seconds',
    greeting:'Hello. Replies here use only your clinician-approved care plan.',
    pending:'Your question has been sent to the care coordinator.',
    approved:'Answered',pendingStatus:'Pending review',
    noAudio:'Audio summary is temporarily unavailable. Your approved written plan remains available.',
    listen:'Listen',listenPlan:'Listen to plan',loadingAudio:'Loading audio…',
    changeCode:'Access code',codeTitle:'Change access code',newCode:'New access code (4–64 characters)',
    confirmCode:'Confirm new access code',saveCode:'Save code',cancel:'Cancel',
    codeMismatch:'Access codes do not match.',codeSaved:'Access code updated.',
  },
  hi:{
    subtitle:'स्वीकृत देखभाल चैट',planEyebrow:'आपकी स्वीकृत योजना',planTitle:'देखभाल निर्देश',
    hide:'छुपाएं',show:'दिखाएं',exit:'बाहर निकलें',autoDetect:'स्वतः भाषा पहचान',
    placeholder:'अपना प्रश्न लिखें…',send:'भेजें',refresh:'उत्तर जांचें',
    help:'छवि, PDF, DOCX या TXT संलग्न करें · 60 सेकंड तक रिकॉर्ड करें',
    greeting:'नमस्ते। यहाँ आपकी स्वीकृत देखभाल योजना और सत्यापित जानकारी के आधार पर उत्तर दिए जाते हैं।',
    pending:'आपका प्रश्न देखभाल समन्वयक को भेज दिया गया है।',
    approved:'उत्तर प्राप्त',pendingStatus:'समीक्षा लंबित',
    noAudio:'ऑडियो सारांश अस्थायी रूप से उपलब्ध नहीं है। आपकी स्वीकृत लिखित योजना उपलब्ध है।',
    listen:'सुनें',listenPlan:'योजना सुनें',loadingAudio:'ऑडियो लोड हो रहा है…',
    changeCode:'एक्सेस कोड',codeTitle:'एक्सेस कोड बदलें',newCode:'नया एक्सेस कोड (4–64 अक्षर)',
    confirmCode:'नया एक्सेस कोड दोबारा लिखें',saveCode:'कोड सहेजें',cancel:'रद्द करें',
    codeMismatch:'दोनों एक्सेस कोड मेल नहीं खाते।',codeSaved:'एक्सेस कोड बदल दिया गया है।',
  },
  te:{
    subtitle:'ఆమోదించబడిన సంరక్షణ చాట్',planEyebrow:'మీ ఆమోదించబడిన ప్రణాళిక',planTitle:'సంరక్షణ సూచనలు',
    hide:'దాచు',show:'చూపించు',exit:'బయటకు వెళ్ళండి',autoDetect:'భాష ఆటో-డిటెక్ట్',
    placeholder:'మీ ప్రశ్న వ్రాయండి…',send:'పంపండి',refresh:'సమాధానాలు చూడండి',
    help:'చిత్రం, PDF, DOCX లేదా TXT జత చేయండి · 60 సెకన్ల వరకు రికార్డ్ చేయండి',
    greeting:'నమస్కారం. ఇక్కడ మీ ఆమోదించబడిన సంరక్షణ ప్రణాళిక మరియు ధృవీకరించిన సమాచారం ఆధారంగా సమాధానాలు ఇవ్వబడతాయి.',
    pending:'మీ ప్రశ్న సంరక్షణ సమన్వయకర్తకు పంపబడింది.',
    approved:'సమాధానం ఇవ్వబడింది',pendingStatus:'సమీక్షలో ఉంది',
    noAudio:'ఆడియో సారాంశం తాత్కాలికంగా అందుబాటులో లేదు. మీ ఆమోదించబడిన వ్రాత ప్రణాళిక అందుబాటులో ఉంది.',
    listen:'వినండి',listenPlan:'ప్రణాళిక వినండి',loadingAudio:'ఆడియో లోడ్ అవుతోంది…',
    changeCode:'యాక్సెస్ కోడ్',codeTitle:'యాక్సెస్ కోడ్ మార్చండి',newCode:'కొత్త యాక్సెస్ కోడ్ (4–64 అక్షరాలు)',
    confirmCode:'కొత్త యాక్సెస్ కోడ్ నిర్ధారించండి',saveCode:'కోడ్ సేవ్ చేయండి',cancel:'రద్దు చేయండి',
    codeMismatch:'యాక్సెస్ కోడ్‌లు సరిపోలడం లేదు.',codeSaved:'యాక్సెస్ కోడ్ నవీకరించబడింది.',
  },
};
function copyFor(lang){return UI[lang]||UI.en;}
function node(tag,text,className=''){const element=document.createElement(tag);if(text!==undefined)element.textContent=text;if(className)element.className=className;return element;}
function endpoint(suffix){return '/family/'+encodeURIComponent(caseId)+suffix;}
async function request(suffix,body){const form=body instanceof FormData;const response=await fetch(endpoint(suffix),{method:body?'POST':'GET',credentials:'same-origin',headers:{...(!form?{'Content-Type':'application/json'}:{})},...(body?{body:form?body:JSON.stringify(body)}:{})});if(response.status===401||response.status===403){location.replace('/family');throw Error('Family access expired.');}if(!response.ok){const error=await response.json();throw Error(typeof error.detail==='string'?error.detail:JSON.stringify(error.detail));}return response;}
function applyLanguageLabels(lang){const t=copyFor(lang);$('header-subtitle').textContent=t.subtitle;$('plan-eyebrow').textContent=t.planEyebrow;$('plan-title').textContent=t.planTitle;$('toggle-plan').textContent=$('plan-lines').hidden?t.show:t.hide;$('speak-plan').textContent=t.listenPlan;$('change-code-btn').textContent=t.changeCode;$('code-dialog-title').textContent=t.codeTitle;$('new-code-label').textContent=t.newCode;$('confirm-code-label').textContent=t.confirmCode;$('save-code-btn').textContent=t.saveCode;$('cancel-code-btn').textContent=t.cancel;$('family-logout').textContent=t.exit;$('auto-detect-text').textContent=t.autoDetect;$('question').placeholder=t.placeholder;$('send').textContent=t.send;$('composer-help').textContent=t.help;refreshReplies.textContent=t.refresh;}
async function loadAudioInto(player,audioPath,autoplay=false){const response=await request(audioPath);const url=URL.createObjectURL(await response.blob());replyAudioURLs.push(url);player.src=url;player.hidden=false;if(autoplay)player.play().catch(()=>{});}
function bubble(text,kind,status='',audioPath='',sources=[]){const wrap=node('div','',`bubble-row ${kind}`),content=node('div','',`bubble ${kind}`);content.append(node('p',text));if(Array.isArray(sources)&&sources.length){const srcBox=node('div','','reply-sources');sources.forEach((url,i)=>{const a=node('a',`Source ${i+1}`);a.href=url;a.target='_blank';a.rel='noopener noreferrer';srcBox.append(a);});content.append(srcBox);}if(status)content.append(node('small',status));let player=null;if(kind==='assistant'&&audioPath){const controls=node('div','','reply-audio-bar');const listen=node('button',copyFor(activeLang).listen,'secondary small listen-btn');listen.type='button';player=node('audio');player.controls=true;player.hidden=true;listen.onclick=async()=>{listen.disabled=true;try{if(!player.src)await loadAudioInto(player,audioPath,true);else{player.hidden=false;player.play().catch(()=>{});}}catch(error){$('message').textContent=error.message;}finally{listen.disabled=false;}};controls.append(listen,player);content.append(controls);}wrap.append(content);$('conversation').append(wrap);return player;}
function clearReplyURLs(){while(replyAudioURLs.length)URL.revokeObjectURL(replyAudioURLs.pop());}
async function load(requestedLang=activeLang,autoplayQuestionId=''){const query=requestedLang?`?language=${encodeURIComponent(requestedLang)}`:'';const data=await(await request('/plan'+query)).json();activeLang=data.language||'en';$('language-select').value=activeLang;document.documentElement.lang=activeLang;applyLanguageLabels(activeLang);const t=copyFor(activeLang);$('plan-lines').replaceChildren(...data.lines.map(text=>node('p',text,'plan-line')));clearReplyURLs();$('conversation').replaceChildren();bubble(t.greeting,'assistant','',data.reply_audio_available?`/greeting/audio?language=${encodeURIComponent(activeLang)}`:'');let targetPlayer=null;data.questions.forEach(question=>{bubble(question.text,'user');const audioPath=question.reply_audio_available?`/questions/${encodeURIComponent(question.id)}/audio?language=${encodeURIComponent(activeLang)}`:'';const player=bubble(question.answer||t.pending,'assistant',question.answer?t.approved:t.pendingStatus,audioPath,question.sources||[]);if(autoplayQuestionId&&question.id===autoplayQuestionId&&player)targetPlayer=player;});planSpeakAvailable=Boolean(data.reply_audio_available);if(data.audio_available){$('audio-area').hidden=false;$('speak-plan').hidden=true;const audio=await request(`/audio?language=${encodeURIComponent(activeLang)}`);if(audioURL)URL.revokeObjectURL(audioURL);audioURL=URL.createObjectURL(await audio.blob());$('audio').src=audioURL;$('audio-note').textContent='';}else if(data.reply_audio_available){$('audio-area').hidden=true;$('audio').removeAttribute('src');$('speak-plan').hidden=false;$('audio-note').textContent='';}else{$('audio-area').hidden=true;$('speak-plan').hidden=true;$('audio-note').textContent=t.noAudio;}$('conversation').scrollTop=$('conversation').scrollHeight;if(targetPlayer){loadAudioInto(targetPlayer,`/questions/${encodeURIComponent(autoplayQuestionId)}/audio?language=${encodeURIComponent(activeLang)}`,true).catch(()=>{});}}
async function submit(){const text=$('question').value.trim(),file=$('attachment').files[0];if(!text&&!file)throw Error('Write a question, attach a document, or record a message.');$('send').disabled=true;$('message').textContent='Sending…';const autoDetect=$('auto-detect').checked;try{let result;if(file){const form=new FormData();form.append('attachment',file);form.append('caption',text);form.append('language',activeLang||'en');form.append('auto_detect',autoDetect?'true':'false');result=await(await request('/questions/attachment',form)).json();}else{result=await(await request('/questions',{text,language:autoDetect?'auto':(activeLang||'en'),auto_detect:autoDetect})).json();}if(autoDetect&&result.detected_language)activeLang=result.detected_language;$('question').value='';$('attachment').value='';showAttachment();await load(activeLang,result.reply_audio_available?result.id:'');$('message').textContent='';}finally{$('send').disabled=false;}}
async function sendRecording(blob,type){const form=new FormData();form.append('audio',blob,'question.webm');const autoDetect=$('auto-detect').checked;form.append('language',autoDetect?'auto':(activeLang||'en'));form.append('auto_detect',autoDetect?'true':'false');$('message').textContent='Transcribing and sending…';const result=await(await request('/questions/audio',form)).json();if(autoDetect&&result.detected_language)activeLang=result.detected_language;await load(activeLang,result.reply_audio_available?result.id:'');$('message').textContent='';}
function showAttachment(){const file=$('attachment').files[0];$('attachment-chip').hidden=!file;$('attachment-chip').textContent=file?`Attached: ${file.name} ×`:'';}
$('attachment').onchange=showAttachment;$('attachment-chip').onclick=()=>{$('attachment').value='';showAttachment();};$('send').onclick=()=>submit().catch(error=>$('message').textContent=error.message);$('question').addEventListener('keydown',event=>{if(event.key==='Enter'&&!event.shiftKey){event.preventDefault();$('send').click();}});
$('language-select').onchange=()=>{activeLang=$('language-select').value;$('auto-detect').checked=false;load(activeLang).catch(error=>$('message').textContent=error.message);};
$('speak-plan').onclick=async()=>{$('speak-plan').disabled=true;try{const audio=await request(`/plan/speak?language=${encodeURIComponent(activeLang)}`);if(audioURL)URL.revokeObjectURL(audioURL);audioURL=URL.createObjectURL(await audio.blob());$('audio').src=audioURL;$('audio-area').hidden=false;$('audio').play().catch(()=>{});}catch(error){$('message').textContent=error.message;}finally{$('speak-plan').disabled=false;}};
$('change-code-btn').onclick=()=>{$('code-error').textContent='';$('new-code').value='';$('confirm-code').value='';$('code-dialog').showModal();};
$('cancel-code-btn').onclick=()=>$('code-dialog').close();
$('code-form').onsubmit=async event=>{event.preventDefault();$('code-error').textContent='';const a=$('new-code').value.trim(),b=$('confirm-code').value.trim();if(a!==b){$('code-error').textContent=copyFor(activeLang).codeMismatch;return;}try{await request('/access-code',{new_code:a});$('code-dialog').close();$('message').textContent=copyFor(activeLang).codeSaved;}catch(error){$('code-error').textContent=error.message;}};
$('record').onclick=async()=>{try{if(recording){recorder.stop();return;}if(!navigator.mediaDevices||!window.MediaRecorder)throw Error('Microphone recording requires HTTPS or localhost.');stream=await navigator.mediaDevices.getUserMedia({audio:true});const chunks=[];recorder=new MediaRecorder(stream);recorder.ondataavailable=event=>{if(event.data.size)chunks.push(event.data);};recorder.onstop=()=>{stream.getTracks().forEach(track=>track.stop());recording=false;$('record').textContent='●';$('record').classList.remove('recording');sendRecording(new Blob(chunks,{type:recorder.mimeType}),recorder.mimeType).catch(error=>$('message').textContent=error.message);};recorder.start();recording=true;$('record').textContent='■';$('record').classList.add('recording');$('message').textContent='Recording… tap the square to stop and send.';setTimeout(()=>{if(recording)recorder.stop();},60000);}catch(error){$('message').textContent=error.message;}};
$('toggle-plan').onclick=()=>{const hidden=$('plan-lines').hidden;$('plan-lines').hidden=!hidden;$('audio-area').hidden=!hidden||!$('audio').src;$('toggle-plan').textContent=hidden?copyFor(activeLang).hide:copyFor(activeLang).show;};
$('family-logout').onclick=async()=>{await fetch('/family/logout',{method:'POST',credentials:'same-origin'});location.replace('/family');};
const refreshReplies=node('button','Check for replies','secondary small');
refreshReplies.onclick=()=>load(activeLang).catch(error=>$('message').textContent=error.message);
document.querySelector('.plan-card').append(refreshReplies);
const browserLang=(navigator.language||'').slice(0,2).toLowerCase();
if(['en','hi','te'].includes(browserLang))activeLang=browserLang;
fetch('/family/session',{credentials:'same-origin'}).then(async response=>{if(!response.ok){location.replace('/family');return;}caseId=(await response.json()).case_id;await load(activeLang);}).catch(error=>$('message').textContent=error.message);
