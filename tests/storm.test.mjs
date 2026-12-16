import test from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import { readFileSync } from 'node:fs';

const script = name => readFileSync(new URL('../web/' + name, import.meta.url), 'utf8');
const world = vm.createContext({});
vm.runInContext(script('three.min.js'),world);
vm.runInContext(script('island-sky.js'),world);
vm.runInContext(script('storm.js'),world);

function fixture() {
  const sky = {uFlash:{},uBolt:{},uStrikeX:{}};
  const scene = new world.THREE.Scene();
  const reduced = {matches:false};
  let visibility,wet=false,rolls=0;
  const pen = {clearRect(){},beginPath(){},moveTo(){},lineTo(){},stroke(){}};
  world.document = {
    hidden:false,
    addEventListener(type,callback){if(type==='visibilitychange')visibility=callback},
    createElement(){return {getContext:()=>pen}}
  };
  world.matchMedia=()=>reduced;
  world.window={IsleSettings:{
    settings:{quality:'high'},rain(on){wet=on},thunder(){rolls++}
  }};
  const storm = world.createIslandStorm(world.THREE,scene,sky);
  return {scene,sky,reduced,visibility,step:storm.update,wet:()=>wet,rolls:()=>rolls};
}

test('old fixed weather still selects the rainy preset',()=>{
  assert.equal(world.islandClimateId('cloudy'),'rainy');
  for(const id of ['sunny','rainy','sunset','night','auto'])assert.equal(world.islandClimateId(id),id);
});

test('rain is built once, flashes precede thunder and sunny skies clear the effects',()=>{
  const s=fixture();
  s.step(.1,0,false);
  assert.equal(s.scene.children.length,0);
  for(let i=0;i<28;i++)s.step(.1,1,true);
  assert.ok(s.sky.uFlash.value>0);
  assert.equal(s.rolls(),0);
  for(let i=0;i<20;i++)s.step(.1,1,true);
  assert.equal(s.rolls(),1);
  assert.equal(s.scene.children.length,1);
  assert.equal(s.wet(),true);
  s.step(.1,0,false);
  assert.equal(s.wet(),false);
  assert.equal(s.scene.children[0].visible,false);
  assert.equal(s.sky.uFlash.value,0);
});

test('pausing, leaving the tab, or reducing motion cancels a pending thunder roll',()=>{
  for(const mode of ['pause','hidden','reduce']){
    const s=fixture();
    for(let i=0;i<28;i++)s.step(.1,1,true);
    assert.ok(s.sky.uFlash.value>0);
    if(mode==='hidden')s.visibility();
    if(mode==='reduce')s.reduced.matches=true;
    for(let i=0;i<20;i++)assert.equal(s.step(.1,1,mode!=='pause'),0);
    assert.equal(s.rolls(),0);
  }
});
