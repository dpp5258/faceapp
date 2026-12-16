import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

const source=readFileSync(new URL('../web/landscape.js',import.meta.url),'utf8');
const {heights,level,center,channel,crossings}=vm.runInNewContext(source+'\nrelief');

test('both edges of each bridge land flush with the paths and clear the stream',()=>{
  assert.equal(crossings.length,2);
  for(const {x,z,span,depth,deck} of crossings){
    for(let i=0;i<=8;i++){
      const v=z+depth*(i/8-.5);
      for(const sign of [-1,1]){
        const u=x+sign*span/2;
        assert.ok(channel(u,v)>0);
        assert.ok(Math.abs(heights(u,v)-deck)<.01);
      }
      assert.ok(level(v)<deck-.12);
    }
  }
});

test('the stream runs downhill, covers its bed and merges below low tide',()=>{
  let previous=Infinity;
  for(let i=0;i<=166;i++){
    const z=-3.1+i*.05;
    const y=level(z);
    assert.ok(y<=previous);
    assert.ok(heights(center(z),z)<y-.1);
    previous=y;
  }
  assert.ok(previous<-.57);
});

test('the pier, cabin and landmarks have distinct elevations',()=>{
  assert.ok(Math.abs(heights(-.26,4.2)-.685)<.05);
  assert.ok(heights(6.6,1.8)<0);
  assert.ok(heights(3,-2.2)>heights(-.7,-2));
  assert.ok(heights(-.7,-2)>heights(-3.9,-.85));
  assert.ok(heights(-3.9,-.85)>heights(-.55,2.5));
  assert.ok(Math.abs(heights(4.5,3.38)-.69)<.04);
});
