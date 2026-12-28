const $ = id => document.getElementById(id);
const modes = ['run','bad','fake','imp','policy','probe','rate'];
let trail=[], request, socket, timer, profiles, version=0;
$('message').value=$('ticket').value;
$('ticket').onchange=()=>{$('message').value=$('ticket').value};

function row(parent,title,detail,warn=false,route=null){
  const div=document.createElement('div'), b=document.createElement('b');
  div.className=warn?'event warn':'event';
  b.textContent=title;
  div.append(b,document.createElement('br'),detail);
  if(route){
    const line=document.createElement('span');
    line.textContent=route.candidates.map(c=>{
      const why=c.reason!=='eligible'?c.reason:c.specialist?'specialist':'eligible';
      return c.name+' · '+why+' · rank '+c.rank+' · rating '+c.quality;
    }).join(' · ');
    div.append(line);
  }
  $(parent).prepend(div);
  $(parent).scrollTop=0;
}
function map(scores, selected){
  $('map').replaceChildren();
  for(const [name,score] of Object.entries(scores)){
    const last=trail.findLast(e=>e.name===name);
    const p=profiles[name], offline=['run','probe'].includes(request?.mode) && request.offline===name;
    const button=document.createElement('button'), role=document.createElement('span');
    button.textContent=name+' · '+score;
    role.textContent=offline?'Offline':p.role;
    button.append(role);
    button.className=last?(last.rejected?'failed':'active'):'';
    button.setAttribute('aria-pressed',name===selected);
    button.onclick=()=>map(scores,name);
    $('map').append(button);
    if(name===selected){
      const skills=p.specialty.length?' · '+p.specialty.join(', '):'';
      $('inspect').textContent=name+' · Owner '+p.owner+' · '+p.role+' only'+skills+
        (last?' — '+last.reason:'');
    }
  }
}
async function refresh(initial=false){
  const current=++version;
  const data=await (await fetch('/history')).json();
  if(current!==version)return;
  $('history').textContent=data.entries.length?'':'No regular credits yet.';
  for(const e of data.entries.reverse())row('history',e.name+' · '+e.old+' → '+e.score,e.reason+' · '+e.stamp+' UTC');
  if(initial){
    profiles=data.profiles;
    for(const id of data.orders) $('order').add(new Option(id+' · '+data.records[id][0],id));
    $('limits').textContent=Object.entries(data.limits).map(([k,v])=>k+' '+v+' days').join(' · ');
    map(data.scores,'Iris');
    $('status').textContent='Ready';
    controls(false);
  }
}
function controls(busy){
  for(const id of [...modes,'sender','target','fault','replacement','stars','order','message','days','ticket','offline','step'])$(id).disabled=busy;
  $('stop').disabled=!busy;
  $('next').disabled=true;
  $('export').disabled=busy||!trail.length;
}
function result(label,title,detail){
  const small=document.createElement('small'), b=document.createElement('b'), span=document.createElement('span');
  small.textContent=label;
  b.textContent=title;
  span.textContent=detail;
  $('result').replaceChildren(small,b,span);
}
function finish(status,title,detail){
  clearTimeout(timer);
  if(socket)socket.close();
  socket=null;
  $('status').textContent=status;
  result(status==='Complete'?(['run','rate'].includes(request.mode)?'Regular team':'Isolated simulation'):status,title,detail);
  controls(false);
  refresh().catch(()=>{$('history').textContent='History unavailable.'});
}
function next(){
  $('next').disabled=true;
  $('status').textContent='Running';
  if(socket?.readyState===WebSocket.OPEN)socket.send('next');
}
function run(mode){
  if(socket||!$('days').reportValidity()||!$('message').reportValidity())return;
  controls(true);
  trail=[];
  request={mode,order_id:$('order').value,ticket:$('message').value,days:Number($('days').value),sender:$('sender').value,target:$('target').value,stars:Number($('stars').value),
    replacement:$('replacement').value,fault:$('fault').value,offline:['run','probe'].includes(mode)?$('offline').value:'none'};
  $('feed').replaceChildren();
  $('map').replaceChildren();
  $('inspect').textContent='Discovering agents…';
  $('status').textContent='Running';
  result('Discovery','Checking signed handoffs',['run','rate'].includes(mode)?'Using saved scores.':'This test leaves regular scores unchanged.');
  const ws=socket=new WebSocket((location.protocol==='https:'?'wss://':'ws://')+location.host+'/live');
  ws.onopen=()=>{if(ws===socket)ws.send(JSON.stringify(request))};
  ws.onclose=()=>{if(ws===socket)finish('Error','Connection closed','Check the local server and retry.')};
  ws.onmessage=msg=>{
    if(ws!==socket)return;
    const e=JSON.parse(msg.data);
    if(e.error)return finish('Error',e.error,'');
    trail.push(e);
    map(e.scores,e.name);
    const title=e.name+(e.route?' → '+(e.route.winner||'No match'):'')+'  ·  '+e.old+' → '+e.score;
    row('feed',title,e.reason,e.rejected,e.route);
    if(e.result)return finish('Complete',e.result,e.draft||e.reason);
    result('Step '+trail.length,title,e.reason);
    if($('step').checked){
      $('next').disabled=false;
      $('status').textContent='Paused';
    }else timer=setTimeout(next,900);
  };
}
$('fault').onchange=()=>{$('custom').hidden=$('fault').value!=='text'};
$('next').onclick=next;
for(const mode of modes)$(mode).onclick=()=>run(mode);
$('stop').onclick=()=>finish('Stopped','Stopped by operator','Completed steps remain recorded.');
$('export').onclick=()=>{
  const a=document.createElement('a');
  a.href=URL.createObjectURL(new Blob([JSON.stringify({request,trail,status:$('status').textContent},null,2)],{type:'application/json'}));
  a.download='relay-'+trail[0].run+'.json';
  a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href),1000);
};
for(const id of modes)$(id).disabled=true;
refresh(true).catch(()=>{$('status').textContent='Unavailable'});
