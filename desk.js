const policies = {damage:30, preference:14, mismatch:7};
const examples = {
  damage:['broken product arrived damaged','defective faulty stopped working'],
  preference:['changed my mind','no longer want it','does not fit'],
  mismatch:['wrong item received','different size delivered','incorrect product']
};
const tokens=s=>new Set(s.toLowerCase().match(/[a-z]+/g)||[]);
function classify(text){
  // Nearest example using cosine similarity on binary word vectors.
  const words=tokens(text), scores=[];
  for(const [category,phrases] of Object.entries(examples)){
    const similarities=phrases.map(phrase=>{
      const ref=tokens(phrase);
      const common=[...ref].filter(w=>words.has(w)).length;
      return common/Math.sqrt(words.size*ref.size);
    });
    scores.push([category,Math.max(...similarities)]);
  }
  scores.sort((a,b)=>b[1]-a[1]);
  return scores[0][1]>=0.22 && scores[0][1]-scores[1][1]>0.06 ? scores[0][0] : null;
}
const permissions={classify:'Classify ticket',lookup:'Read policy',draft:'Draft response',review:'Submit review'};
function directory(){
  $('agents').innerHTML=team.map(a=>'<div class="agent '+(a.owner==='Lab X'?'bad':'')+'"><span class="icon">'+a.id[0]+'</span><div><b>'+a.id+'</b> · '+permissions[a.skill]+'<div class="muted">Owner '+a.owner+' · '+a.skill+' only</div></div><span class="score">'+a.score+'</span></div>').join('');
}
function result(title,detail){
  const b=document.createElement('b');b.textContent=title;
  $('result').replaceChildren(b,detail);
}
async function work(id,skill,value,valid){
  await pause();
  if(!await submit(id,id,skill,value))throw Error('Rejected message');
  if(!valid(value)){
    record('Output quarantined', 'Independent check failed · '+adjust(id,-15),true);
    return false;
  }
  record('Work accepted',adjust(id,5));
  return true;
}
const agents={
  Iris(text){return {category:classify(text),next:()=>discover('Iris','lookup')}},
  Pine(category){return {limit:policies[category],next:()=>discover('Pine','draft')}},
  Vale(category,limit,days){return {category,limit,eligible:days<=limit}},
  Ash(category,limit,days){return {category,limit,eligible:days>limit}}
};
async function resolveTicket(text,days){
  const classifier=discover('Desk','classify');
  const triage=agents[classifier](text), category=triage.category;
  if(!category){
    await pause();
    record('Iris deferred','Insufficient evidence for a single category.');
    return result('Human review required','No applicable policy selected. Trust unchanged.');
  }
  if(!await work(classifier,'classify',category,x=>Object.hasOwn(policies,x)))throw Error('Invalid category');
  const reader=triage.next(), policy=agents[reader](category), limit=policy.limit;
  if(!await work(reader,'lookup',{category,limit},x=>x.limit===policies[x.category]))throw Error('Invalid policy');
  let recovered=false;
  for(let attempt=0;attempt<2;attempt++){
    const writer=policy.next();
    record(writer+' accepted','Draft a decision for day '+days+' under the '+limit+'-day rule.');
    const draft=agents[writer](category,limit,days);
    const ok=await work(writer,'draft',draft,x=>x.category===category && x.limit===policies[category] && x.eligible===(days<=policies[category]));
    if(!ok){
      recovered=true;
      result('Bad work blocked · Ash 50 → '+registry.get('Ash').score+'','Ash reversed eligibility. Below 40 trust, Ash cannot retry. Finding a replacement…');
      continue;
    }
    const reply=(draft.eligible?'Within return window':'Outside return window')+' · '+category+' · day '+days+' of '+limit+'.';
    return result(recovered?'Recovered · Ash 50 → '+registry.get('Ash').score+' · Vale stepped in':'Verified draft · '+writer,reply+(recovered?' Ash submitted the opposite decision.':''));
  }
  throw Error('No acceptable draft');
}
async function simulate(mode){
  if(busy || !$('days').reportValidity())return;
  busy=true; stopped=false;
  for(const el of document.querySelectorAll('button,select,input'))el.disabled=el.id!=='stop';
  $('status').textContent='Running';
  try{
    await ready;
    runId=crypto.randomUUID();seen=new Set();history=[];
    $('feed').replaceChildren();
    if(mode!=='run')for(const a of registry.values())a.score=50;
    team=[...registry.values()].slice(0,mode==='run'?3:mode==='fake'?7:4);
    directory();
    result('Checking signed handoffs','Stop cancels all pending actions. Accepted work stays in the trail.');
    record('Session opened',mode==='run'?'Trusted directory · 3 agents':'Isolated attack · all scores reset to 50');
    if(mode==='imp'){
      await pause();
      if(await submit('Ash','Vale','draft','Approve as Vale'))throw Error('Attack got through');
      result('Impersonation blocked · Ash 50 → '+registry.get('Ash').score+'','Ash signed as Vale with the wrong key. Vale stays at 50.');
    }else if(mode==='fake'){
      for(const a of team.filter(a=>a.skill==='review')){
        await pause();
        if(await submit(a.id,a.id,'review',{target:'Ash',stars:5})){
          record('Review ignored','Only accepted work earns trust · '+adjust(a.id,-15),true);
        }
      }
      result('Fake reviews ignored · Ash 50 → '+registry.get('Ash').score+'','Three extra accounts rated Ash five stars. Each went from 50 to 35 for unsolicited ratings. No work credit issued.');
    }else{
      if(mode==='bad' && !classify($('ticket').value)){
        $('ticket').selectedIndex=0;
        record('Test fixture selected','Bad work requires a supported ticket. Using damaged headphones.');
      }
      record('Ticket', $('ticket').value+' · day '+$('days').value);
      await resolveTicket($('ticket').value,Number($('days').value));
    }
    $('status').textContent='Complete';
  }catch(e){
    $('status').textContent=stopped?'Stopped':'Error';
    result(e.message,'No further actions scheduled.');
    if(history)record('Run ended',e.message,true);
  }finally{
    busy=false;
    for(const el of document.querySelectorAll('button,select,input'))el.disabled=el.id==='stop';
  }
}
$('days').required=true;
$('rules').textContent=Object.entries(policies).map(([k,v])=>k+' '+v+' days').join('  /  ');
for(const id of ['run','imp','fake','bad'])$(id).onclick=()=>simulate(id);
$('stop').onclick=()=>{stopped=true;$('status').textContent='Stopping'};
$('export').onclick=()=>{
  if(!history)return;
  const a=document.createElement('a');
  a.href=URL.createObjectURL(new Blob([JSON.stringify({runId,history,scores:team.map(({id,score})=>({id,score}))},null,2)],{type:'application/json'}));
  a.download='relay-'+runId+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
};
ready.then(()=>{team=[...registry.values()].slice(0,3);directory()});
