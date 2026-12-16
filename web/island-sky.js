// Keep previously pinned cloudy days in the same weather slot.
function islandClimateId(id){return id==='cloudy'?'rainy':id}

// Shared by the generated island and the standalone Three.js fair.
function createIslandSky(T, oceanUniforms){
  const presets=[
    {id:'sunny', name:'晴天', icon:'<circle cx="12" cy="12" r="4.5"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5"/>',
      sky:['#78c6e8','#d8eff3','#fff1c4'], deep:'#3386a6', shallow:'#89dcca', waterLight:'#e6bc72',
      sunlight:'#ffe3af', ambient:'#fff5df', sunPower:1.28, fill:.65, exposure:.92,
      height:.85, speed:1, glint:.85, foam:.88, beacon:0, windows:0},
    {id:'rainy', name:'雨天', icon:'<path d="M5 14a4 4 0 0 1 .1-8 6 6 0 0 1 11.5 1 3.6 3.6 0 1 1 1.3 7H5Z"/><path d="m8 17-1.6 3m6.6-3-2.5 5m7.5-5-1.6 3"/>',
      sky:['#40536f','#647d99','#a3bfcb'], deep:'#193b56', shallow:'#40818c', waterLight:'#4a718b',
      sunlight:'#abc9ea', ambient:'#accce5', sunPower:.42, fill:.68, exposure:.81,
      height:2.5, speed:1.65, glint:.18, foam:.86, beacon:1, windows:.42},
    {id:'sunset', name:'晚霞', icon:'<path d="M2 16h20M5 20h14M7 16a5 5 0 0 1 10 0M12 4v3M3 9l2 2m14 0 2-2"/>',
      sky:['#906fa4','#fc967c','#ffdd92'], deep:'#805678', shallow:'#ec9771', waterLight:'#ffad50',
      sunlight:'#ff9b4c', ambient:'#ffafa5', sunPower:1.14, fill:.55, exposure:.81,
      height:1.08, speed:.83, glint:.25, foam:.53, beacon:.55, windows:.52},
    {id:'night', name:'星夜', icon:'<path d="M19.8 15.4A8.6 8.6 0 0 1 8.4 4a8.7 8.7 0 1 0 11.4 11.4Z"/><path d="M17 2v6M14 5h6m1 4v3m-1.5-1.5h3"/>',
      sky:['#091733','#20345e','#45547e'], deep:'#0c2241', shallow:'#28597a', waterLight:'#658ecb',
      sunlight:'#678ac8', ambient:'#809cd9', sunPower:.52, fill:.42, exposure:.58,
      height:.86, speed:.7, glint:.085, foam:.22, beacon:1, windows:1}
  ];
  // Offscreen skies are built once. Only shader weights change during transitions.
  function makeSky(preset){
    const canvas=document.createElement('canvas');
    canvas.width=2400;canvas.height=460;
    const ctx=canvas.getContext('2d');
    const sky=ctx.createLinearGradient(0,0,0,185);
    preset.sky.forEach((color,i)=>sky.addColorStop(i*.5,color));
    ctx.fillStyle=sky;
    ctx.fillRect(0,0,2400,460);
    let seed=17;
    function random(){
      seed=(seed*16807)%2147483647;
      return seed/2147483647;
    }
    const night=preset.id==='night', dusk=preset.id==='sunset';
    if(night){
      for(let i=0;i<580;i++){
        const x=random()*2400,y=random()**1.5*445;
        const size=i%15===0 ? 2 : .45+random()*.93;
        ctx.fillStyle=i%4===0?'#ffebb5':'#dff7ff';
        ctx.globalAlpha=.48+random()*.52;
        ctx.beginPath();ctx.arc(x,y,size,0,Math.PI*2);ctx.fill();
        if(i%15===0){
          ctx.fillRect(x-.54,y-5,1.08,10);
          ctx.fillRect(x-4,y-.54,8,1.08);
        }
      }
      ctx.globalAlpha=1;
    }
    if(preset.id!=='rainy'){
      const x=1156, y=dusk?105:73, radius=dusk?40:night?29:27;
      const halo=ctx.createRadialGradient(x,y,5,x,y,dusk?340:185);
      halo.addColorStop(0,night?'#ebfaffdd':'#fffdddeb');
      halo.addColorStop(.35,night?'#b8dfff39':'#ffe7a582');
      halo.addColorStop(1,night?'#afcfff00':'#ffcd8200');
      ctx.fillStyle=halo;
      ctx.fillRect(x-350,y-350,700,700);
      ctx.fillStyle=night?'#f1f8ff':'#fffad6';
      ctx.beginPath();ctx.arc(x,y,radius,0,Math.PI*2);ctx.fill();
      if(night){
        ctx.fillStyle='#d9e7f8';
        for(const [dx,dy,r] of [[-10,8,6],[1,16,3],[11,-8,4],[-15,-6,2]]){
          ctx.beginPath();ctx.arc(x+dx,y+dy,r,0,Math.PI*2);ctx.fill();
        }
      }
    }
    // Angular cloud banks echo the island's faceted trees and roofs.
    function cloud(x,y,w,h,top,base){
      ctx.save();ctx.translate(x,y);ctx.scale(w/300,h/90);
      const shape=new Path2D('M0 81L18 62 52 58 77 28 113 25 142 4 181 9 207 35 239 36 266 64 281 65 300 80 224 86 56 86Z');
      ctx.fillStyle=top;ctx.fill(shape);ctx.clip(shape);
      ctx.fillStyle=base;
      ctx.fill(new Path2D('M-4 85L42 68 92 70 111 53 154 56 179 39 205 53 236 52 264 72 302 69 302 90 -4 90Z'));
      ctx.restore();
    }
    if(preset.id==='rainy'){
      for(let i=0;i<14;i++)cloud(i*210-160,25+random()*61,255+random()*230,52,'#a6bed177','#698297aa');
      for(let i=0;i<11;i++)cloud(i*258-118,-41+random()*39,310+random()*210,98,'#8099b3','#596f89');
      for(let i=0;i<6;i++)cloud(i*470-130,-94,620,110+random()*41,'#5d7690','#40536f');
    }else if(!night){
      for(const [x,y,w,h] of [[120,58,295,55],[497,82,204,30],[730,31,245,45],
        [975,112,124,17],[1232,65,207,34],[1564,89,335,56],[1844,11,236,39],[2150,70,209,38]]){
        cloud(x,y,w,dusk?h*.72:h,dusk?'#ffce9dcc':'#ffffffe0',dusk?'#df777eaa':'#c9e7f0dd');
      }
    }
    const texture=new T.CanvasTexture(canvas);
    texture.minFilter=T.LinearFilter;
    texture.generateMipmaps=false;
    return texture;
  }

  for(const preset of presets){
    const name='u'+preset.id[0].toUpperCase()+preset.id.slice(1);
    oceanUniforms[name].value=makeSky(preset);
    for(const key of ['deep','shallow','waterLight','sunlight','ambient']){
      preset[key]=new T.Color(preset[key]);
      if(['deep','shallow','waterLight'].includes(key))preset[key].convertSRGBToLinear();
    }
    preset.haze=new T.Color(preset.sky[2]);
  }
  return presets;
}
