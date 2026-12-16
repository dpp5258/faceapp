import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';

const read = name => readFileSync(new URL('../web/'+name,import.meta.url),'utf8');
const controller=read('harbor/harbor.js');

// Exercise the actual ticket controller without a GPU or a live account.
function island({signed=false, motion=true, voyage=true, reduced=false, search='', type='navigate', seen=false}={}){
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
    sessionStorage:{getItem:()=>seen,setItem(){seen=true}},
    document:{createElement:node,documentElement:node(),referrer:''},
    performance:{now:()=>now,getEntriesByType:()=>[{type}]},
    oceanUniforms:{uTime:{value:0}},location:{search,origin:'http://localhost'},URLSearchParams,
    renderer:{domElement:node()},playing:motion,clearTimeout(){},setTimeout(){},
    districtDialog:node(),draw:()=>context.port.frame()
  });
  vm.runInContext(controller+';globalThis.port=createHarbor()',context);
  const {port}=context;
  port.start();
  return {port,root,order,frames,events,modal:panels[0],advance(ms){now+=ms;port.frame()}};
}

test('first visit, landing, and skip all return to an interactive island',()=>{
  const s=island();
  assert.equal(s.root.dataset.harbor,'voyage');
  s.advance(3250);
  assert.equal(s.frames.at(-1)[0],.5);
  s.advance(3250);
  assert.equal(s.modal.open,false);
  s.port.start();
  assert.equal(s.modal.open,false);
  const early=island();
  early.modal.oncancel({preventDefault(){}});
  assert.equal(early.modal.open,false);
  assert.equal(early.root.dataset.harbor,undefined);
});

test('restored views, quiet mode and direct links bypass the opening',()=>{
  for(const options of [{seen:true},{type:'reload'},{type:'back_forward'},{motion:false},
      {voyage:false},{reduced:true},{search:'?clinic=records'},{search:'?care=plan'},{search:'?office=1'}]){
    assert.equal(island(options).root.dataset.harbor,undefined,JSON.stringify(options));
  }
});

test('session is cleared before departure and skip goes to the switch form',()=>{
  const s=island({signed:true,seen:true});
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
