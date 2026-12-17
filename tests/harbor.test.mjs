import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';

const read = name => readFileSync(new URL('../web/'+name,import.meta.url),'utf8');
const controller=read('harbor/harbor.js');

// Exercise the actual ticket controller without a GPU or a live account.
function island({signed=false, motion=true, voyage=true, reduced=false, search='', type='navigate'}={}){
  const frames=[], events={}, panels=[], order=[];
  let now=0;
  const node=()=>({style:{},dataset:{},focus(){},setAttribute(){},addEventListener(){},
    replaceChildren(){},querySelector:()=>node(),showModal(){this.open=true},close(){this.open=false}});
  const root={...node(),classList:{add(){},remove(){}},appendChild(el){panels.push(el)}};
  const api={isLoggedIn:()=>signed,getUser:()=>signed?{username:'小岛民'}:null,
    logout(){signed=false;order.push('logout')}};
  const context=vm.createContext({
    root,addMarker(){},buildHarbor:()=>({frame(...args){frames.push(args)}}),
    window:{IsleSettings:{settings:{motion,voyage},chime(){order.push('sound')}},
      addEventListener(k,fn){events[k]=fn}},
    matchMedia:()=>({matches:reduced}),detectApi:()=>api,
    history:{replaceState(state,title,url){context.location.href=url.href}},
    document:{createElement:node,documentElement:node(),referrer:''},
    performance:{now:()=>now,getEntriesByType:()=>[{type}]},
    oceanUniforms:{uTime:{value:0}},location:{href:'http://localhost/web/island.html'+search},URL,
    renderer:{domElement:node()},playing:motion,clearTimeout(){},setTimeout(){},
    districtDialog:node(),draw:()=>context.port.frame()
  });
  vm.runInContext(controller+';globalThis.port=createHarbor()',context);
  const {port}=context;
  port.start();
  return {port,root,order,frames,events,modal:panels[0],advance(ms){now+=ms;port.frame()}};
}

const arrival='?arrival=boat';

test('choosing the island as a member plays one voyage and returns to the scene',()=>{
  const s=island({signed:true,search:arrival});
  assert.equal(s.root.dataset.harbor,'voyage');
  s.advance(3250);
  assert.equal(s.frames.at(-1)[0],.5);
  s.advance(3250);
  assert.equal(s.modal.open,false);
  s.port.start();
  assert.equal(s.modal.open,false);
});

test('guest arrival offers a ticket after landing, skipping or reduced motion',()=>{
  for(const options of [{},{skip:true},{motion:false},{voyage:false},{reduced:true}]){
    const s=island({search:arrival,...options});
    if(options.skip)s.modal.oncancel({preventDefault(){}});
    else s.advance(6500);
    assert.equal(s.root.dataset.harbor,'ticket');
    assert.match(s.modal.innerHTML,/登录并登岛/);
    assert.match(s.modal.innerHTML,/游客体验/);
    s.modal.onclick({target:{closest:()=>({dataset:{port:'guest'}})}});
    assert.equal(s.modal.open,false);
  }
});

test('restored views, direct links and scene links bypass the opening',()=>{
  for(const options of [{search:''},{type:'reload'},{type:'back_forward'},
      {search:arrival+'&clinic=records'},{search:arrival+'&care=plan'},{search:arrival+'&office=1'}]){
    assert.equal(island({search:arrival,...options}).root.dataset.harbor,undefined,JSON.stringify(options));
  }
});

test('session is cleared before departure and skip goes to the switch form',()=>{
  const s=island({signed:true});
  s.port.ticket();
  assert.match(s.modal.innerHTML,/岛民通行证/);
  s.port.depart(true);
  assert.deepEqual(s.order,['logout','sound']);
  s.advance(1000);
  assert.equal(s.frames.at(-1)[2],true);
  s.modal.oncancel({preventDefault(){}});
  assert.match(s.modal.innerHTML,/已退出上一账号/);
  assert.doesNotMatch(s.modal.innerHTML,/岛民通行证/);
  assert.equal(s.root.dataset.harbor,'ticket');
});

test('windmill preference never prevents sign-out',()=>{
  const s=island({signed:true,voyage:false});
  s.port.depart();
  assert.deepEqual(s.order,['logout']);
  assert.match(s.modal.innerHTML,/登录并登岛/);
  assert.equal(s.root.dataset.harbor,'ticket');
});
