// Local simulation. The directory is the trusted issuer. No external registration.
const $ = id => document.getElementById(id);
const roster = [
  ['Iris','Desk','classify'], ['Pine','Shop','lookup'], ['Vale','Care','draft'],
  ['Ash','Lab X','draft'], ['Echo1','Lab X','review'], ['Echo2','Lab X','review'], ['Echo3','Lab X','review']
];
const keys = new Map(), registry = new Map();
const algorithm = {name:'ECDSA', hash:'SHA-256'};
const bytes = data => new TextEncoder().encode(JSON.stringify(data));
async function enrol(){
  for(const [id,owner,skill] of roster){
    const pair = await crypto.subtle.generateKey({name:'ECDSA',namedCurve:'P-256'},false,['sign','verify']);
    keys.set(id,pair.privateKey);
    registry.set(id,{id,owner,skill,publicKey:pair.publicKey,score:50});
  }
}
const ready = enrol();
let team, runId, history, seen, busy=false, stopped=false;
function record(title,detail,warn=false){
  history.push({title,detail,warn});
  const row=document.createElement('div');
  row.className=warn?'event warn':'event';
  const label=document.createElement('b');
  label.textContent=String(history.length).padStart(2,'0')+'  '+title;
  row.append(label,document.createElement('br'),detail);
  $('feed').prepend(row);
  $('feed').scrollTop=0;
}
function adjust(id,delta){
  const a=registry.get(id), old=a.score;
  a.score=Math.max(0,Math.min(100,old+delta));
  directory();
  return id+' '+old+' → '+a.score;
}
function discover(caller,skill){
  const pool=team.filter(a=>a.skill===skill && a.score>=40)
    .sort((a,b)=>b.score-a.score || a.id.localeCompare(b.id));
  if(!pool.length) throw Error('No eligible partner');
  record(caller+' chose '+pool[0].id,skill+' permission · '+pool.map(a=>a.id+' '+a.score).join(', ')+(pool.length>1?' · highest score, then ID':' · only eligible match'));
  return pool[0].id;
}
// The transport supplies the actual enrolled sender independently of the claim.
async function submit(sender,claim,action,output){
  const packet={runId,claim,action,output,nonce:crypto.randomUUID()};
  const signature=await crypto.subtle.sign(algorithm,keys.get(sender),bytes(packet));
  const agent=registry.get(claim);
  const verified=agent && await crypto.subtle.verify(algorithm,agent.publicKey,signature,bytes(packet));
  checkStop();
  if(!verified || sender!==claim || seen.has(packet.nonce) || packet.runId!==runId || agent.skill!==action){
    record('Identity or permission rejected',sender+' claimed '+claim+' · '+adjust(sender,-15),true);
    return false;
  }
  seen.add(packet.nonce);
  record(claim+' signed · '+action,JSON.stringify(output));
  return true;
}
function checkStop(){if(stopped) throw Error('Stopped by operator')}
async function pause(){await new Promise(resolve=>setTimeout(resolve,850));checkStop()}
