'use strict';
const feedbackBox=document.createElement('div');feedbackBox.className='entry';
const feedbackLabel=document.createElement('label');feedbackLabel.textContent='Was this approved plan easy to understand?';
const feedbackSelect=document.createElement('select');
for(let rating=1;rating<=5;rating++){const option=document.createElement('option');option.value=rating;option.textContent=`${rating} / 5`;feedbackSelect.append(option);}
const feedbackButton=document.createElement('button');feedbackButton.textContent='Send rating';
feedbackButton.onclick=()=>run(async()=>{await request('/feedback',{rating:Number(feedbackSelect.value)});feedbackButton.disabled=true;feedbackButton.textContent='Rating recorded';});
feedbackLabel.append(feedbackSelect);feedbackBox.append(feedbackLabel,feedbackButton);$('plan').append(feedbackBox);
