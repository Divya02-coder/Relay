const $ = id => document.getElementById(id);
const roles = {Iris:'Classify', Pine:'Read policy', Vale:'Write decision', Ash:'Test writer'};
let trail=[], request, socket, timer;
$('message').value=$('ticket').value;
$('ticket').onchange=()=>{$('message').value=$('ticket').value};
$('export').disabled=true;

function row(parent,title,detail,warn=false){
  const div=document.createElement('div'), b=document.createElement('b');
  div.className=warn?'event warn':'event';
  b.textContent=title;
  div.append(b,document.createElement('br'),detail);
  $(parent).prepend(div);
}
function map(scores,selected,mode){
  $('map').replaceChildren();
  const names=Object.keys(scores);
  const paths={bad:['Iris','Pine','Ash','Vale'],fake:['Echo1','Echo2','Echo3','Ash'],imp:['Ash','Vale']};
  const order=paths[mode]||names;
  order.forEach((name,i)=>{
    const last=trail.findLast(e=>e.name===name);
    if(i){
      const arrow=document.createElement('span');
      arrow.textContent=mode==='fake'&&i<3?'+':mode==='imp'?'⇢':mode==='bad'&&i===3?'↻':'→';
      $('map').append(arrow);
    }
    const button=document.createElement('button');
    button.textContent=name+' · '+scores[name];
    button.className=last?(last.rejected?'failed':'active'):'';
    button.setAttribute('aria-pressed',name===selected);
    button.onclick=()=>map(scores,name,mode);
    $('map').append(button);
    if(name===selected)$('inspect').textContent=name+' / '+(roles[name]||'Test reviewer')+' · '+(last?last.reason:'Select an agent to inspect its latest step.');
  });
}
async function refresh(initial=false){
  const data=await (await fetch('/history')).json();
  $('history').textContent=data.entries.length?'':'Run the regular team to start a history.';
  for(const e of data.entries.reverse())row('history',e.name+' · '+e.old+' → '+e.score,e.reason+' · '+e.stamp+' UTC');
  if(initial)map(data.scores,'Iris','run');
}
function controls(busy){
  for(const id of ['run','bad','imp','fake','message','days','ticket'])$(id).disabled=busy;
  $('stop').disabled=!busy;
  $('export').disabled=busy||!trail.length;
}
function finish(status,title,detail){
  clearTimeout(timer);
  if(socket)socket.close();
  socket=null;
  $('status').textContent=status;
  const b=document.createElement('b');
  b.textContent=title;
  $('result').replaceChildren(b,detail);
  controls(false);
  refresh().catch(()=>{$('history').textContent='History unavailable.'});
}
function run(mode){
  if(socket||!$('days').reportValidity()||!$('message').reportValidity())return;
  controls(true);
  trail=[];
  request={mode,ticket:$('message').value,days:Number($('days').value)};
  $('feed').replaceChildren();
  $('map').replaceChildren();
  $('inspect').textContent='Discovering agents…';
  $('status').textContent='Running';
  $('result').textContent=mode==='run'?'Checking signed handoffs…':'Isolated simulation · regular scores are safe.';
  const ws=socket=new WebSocket('ws://'+location.host+'/live');
  ws.onopen=()=>{if(ws===socket)ws.send(JSON.stringify(request))};
  ws.onclose=()=>{if(ws===socket)finish('Error','Connection closed','Check the local server and retry.')};
  ws.onmessage=msg=>{
    if(ws!==socket)return;
    const e=JSON.parse(msg.data);
    if(e.error)return finish('Error',e.error,'');
    trail.push(e);
    map(e.scores,e.name,mode);
    row('feed',e.name+' · '+e.old+' → '+e.score,e.reason,e.rejected);
    $('feed').scrollTop=0;
    if(e.result)return finish('Complete',e.result,e.reason);
    timer=setTimeout(()=>ws.send('next'),850);
  };
}
$('days').required=true;
for(const mode of ['run','bad','fake','imp'])$(mode).onclick=()=>run(mode);
$('stop').onclick=()=>finish('Stopped','Stopped by operator','Completed steps remain recorded.');
$('export').onclick=()=>{
  const a=document.createElement('a');
  a.href=URL.createObjectURL(new Blob([JSON.stringify({request,trail},null,2)],{type:'application/json'}));
  a.download='relay-'+trail[0].run+'.json';
  a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href),1000);
};
refresh(true).catch(()=>{$('history').textContent='Cannot reach local history.'});
