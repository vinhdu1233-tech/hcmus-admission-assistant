// Component checks on actual functions from the pinned UI. DOM, account and service fixtures.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import vm from 'node:vm';
import net from 'node:net';
import {spawn} from 'node:child_process';
import {groupCalendarEvents} from '../ui/calendar-grouping.mjs';

function scope(names, bindings, file='app.js'){
  const src=readFileSync(new URL('../ui/'+file, import.meta.url),'utf8');
  const functions=names.map(name=>{
    const start=src.search(new RegExp('^(?:async )?function '+name+'\\(', 'm'));
    assert.ok(start>=0,name);
    const end=src.indexOf('\n}',start);
    assert.ok(end>start,name);
    return src.slice(start,end+2);
  });
  vm.runInNewContext(functions.join('\n'),bindings,{timeout:1000});
  return bindings;
}
const element=()=>({style:{},append(){},addEventListener(){},setAttribute(k,v){this[k]=v},
  replaceChildren(){this.cleared=true},focus(){this.focused=true},remove(){this.removed=true}});

test('JS-07 checklist progress and empty list',()=>{
  const planner=new Proxy({year:{value:'2026'}},{get:(t,k)=>t[k]??=element()});
  let tasks=[];
  const env=scope(['renderPlanner'],{planner,selectedMethod:()=>({id:'2',tasks}),selectedPath:()=>null,
    commonTasks:()=>[],document:{createElement:element},plannerState:{extra:[],done:[]},planReady:true,PORTAL:'fixture'});
  for(const [n,done,pct] of [[7,0,0],[7,5,71],[7,7,100],[0,0,0]]){
    tasks=Array.from({length:n},(_,i)=>({id:String(i),title:'Task'+i}));
    env.plannerState.done=tasks.slice(0,done).map(t=>t.id);
    env.renderPlanner();
    assert.equal(planner.percentage.textContent,pct+'%');
    assert.equal(planner.progress['aria-valuenow'],String(pct));
    assert.match(planner.counter.textContent,new RegExp('^'+done+' / '+n+' '));
  }
});

test('JS-08 conflicting milestones stay distinct from personal events',()=>{
  const a={year:2026,title:'deadline',id:'official-2026-1a-result',user_id:null,starts:50,ends:90};
  const b={...a,id:'official-2026-1b-result',ends:100};
  const c={...a,user_id:1,id:'personal'};
  assert.deepEqual(groupCalendarEvents([a,b,c]),[a,b,c]);
});

async function unusedPort(){
  const s=net.createServer();
  await new Promise((resolve,reject)=>s.once('error',reject).listen(0,'127.0.0.1',resolve));
  const port=s.address().port;
  await new Promise(resolve=>s.close(resolve));
  return port;
}
test('JS-09 proxy returns safe 503 when upstream unavailable',async()=>{
  const port=await unusedPort();
  let back=await unusedPort();
  while(back===port) back=await unusedPort();
  const child=spawn(process.execPath,['ui/server.mjs'],{env:{...process.env,PORT:String(port),
    API_ORIGIN:'http://127.0.0.1:'+back,CHAT_MODE:'api'},stdio:['ignore','pipe','pipe']});
  try {
    await new Promise((resolve,reject)=>{
      const timer=setTimeout(()=>reject(Error('startup timeout')),10000);
      child.stdout.on('data',x=>{if(x.toString().includes('FastAPI target:')){clearTimeout(timer);resolve()}});
      child.once('exit',()=>{clearTimeout(timer);reject(Error('server ended'))});
    });
    const res=await fetch('http://127.0.0.1:'+port+'/api/chat',{method:'POST',headers:{'content-type':'application/json'},
      body:JSON.stringify({message:'A01 2026?'}),signal:AbortSignal.timeout(15000)});
    assert.equal(res.status,503);
    const value=await res.json();
    assert.equal(value.error.code,'BACKEND_UNAVAILABLE');
    assert.equal(value.status,'error');
    assert.doesNotMatch(JSON.stringify(value),/127\.0\.0\.1|ECONNREFUSED|traceback/i);
  } finally { child.kill(); }
});

test('JS-10 one pending chat, input re-enabled after rejection',async()=>{
  let count=0, rejectRequest;
  const pending=element(), events=[];
  const env=scope(['sendQuestion'],{sending:false,els:{input:element()},element,
    openAssistant:async()=>true,updateCount(){},appendTyping:()=>pending,updateStatus(){},
    appendMessage:(value,author,details)=>{events.push([author,details?.status]);return element()},
    setBusy:busy=>{env.sending=busy;env.els.input.disabled=busy},
    askServer:()=>{count++;return new Promise((_,reject)=>{rejectRequest=reject})}});
  const first=env.sendQuestion('abc');
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(env.sending,true);
  await env.sendQuestion('second');
  assert.equal(count,1);
  rejectRequest(Error('offline fixture'));
  await first;
  assert.equal(env.els.input.disabled,false);
  assert.equal(env.els.input.focused,true);
  assert.equal(pending.removed,true);
  assert.deepEqual(events,[['user',undefined],['bot','error']]);
});

test('JS-11 clear private view on account switch',async()=>{
  let reloads=0;
  const env=scope(['clearPrivateView','verifyVisibleAccount'],{els:{messages:element()},historySelect:element(),
    chatOwner:1,activeThread:'one',planOwner:1,planVersion:1,planName:'A',accountKnown:true,planReady:true,
    plannerState:{done:['private'],extra:['private']},accountNow:async()=>({id:2}),location:{reload(){reloads++}},
    document:{hidden:false,getElementById:element},renderPlanner(){},closeAssistant(){}});
  await env.verifyVisibleAccount();
  assert.equal(reloads,1);
  assert.equal(env.els.messages.cleared,true);
  assert.equal(env.historySelect.cleared,true);
  assert.equal(env.activeThread,null);
  assert.equal(env.chatOwner,null);
  assert.equal(env.planOwner,null);
  assert.equal(env.plannerState.done.length+env.plannerState.extra.length,0);
});

test('JS-12 permission denied never displayed as subscribed',async()=>{
  const dom={},calls=[];
  const env=scope(['refreshPush'],{$:id=>dom[id]??=element(),user:{id:1},Notification:{permission:'denied'},
    navigator:{serviceWorker:{register:async()=>({pushManager:{getSubscription:async()=>null}})}},
    window:{isSecureContext:true,PushManager:{},Notification:{}},api:async path=>{calls.push(path);return {enabled:true}}},'portal.js');
  await env.refreshPush();
  assert.equal(dom['enable-push'].disabled,true);
  assert.match(dom['push-status'].textContent,/chặn thông báo/);
  assert.deepEqual(calls,['/push/config']);
});
