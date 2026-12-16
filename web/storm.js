// The island and the fair share the same rain field and thunder timing.
function createIslandStorm(T,scene,ocean){
  const prefs=window.IsleSettings;
  const reduced=matchMedia('(prefers-reduced-motion: reduce)');
  let drops,bolt,clock=0,age=Infinity,next=2.6,thunder=0;
  function resetStrike(){
    next=2.6;age=Infinity;thunder=0;
    ocean.uFlash.value=0;
  }
  document.addEventListener('visibilitychange',resetStrike);
  function makeRain(){
    // Each pair of vertices is one wind-blown streak. Depth testing hides the
    // back half of the shower behind roofs and trees, even while orbiting.
    const geometry=new T.BufferGeometry(),count=8200;
    const pos=new Float32Array(count*6),tip=new Float32Array(count*2);
    for(let i=0;i<count;i++){
      const x=Math.random()*46-23,y=Math.random()*26,z=Math.random()*46-23;
      pos.set([x,y,z,x,y,z],i*6);
      tip[i*2+1]=1;
    }
    geometry.setAttribute('position',new T.BufferAttribute(pos,3));
    geometry.setAttribute('tip',new T.BufferAttribute(tip,1));
    const material=new T.ShaderMaterial({
      transparent:true,depthWrite:false,
      uniforms:{clock:{value:0},strength:{value:0}},
      vertexShader:`
        attribute float tip;
        uniform float clock,strength;
        varying float opacity;
        void main(){
          float seed=fract(position.x*12.47+position.z*7.16);
          float y=mod(position.y-clock*(10.+5.*seed),26.);
          vec3 p=vec3(position.x+.24*y,y-1.65,position.z+.06*y);
          p+=vec3(.24,1.,.06)*tip*(.20+.26*seed);
          vec4 view=modelViewMatrix*vec4(p,1.);
          opacity=strength*(.34+.32*seed)*(1.-tip*.77)
            *smoothstep(3.,10.,-view.z)*(1.-smoothstep(23.,43.,-view.z));
          gl_Position=projectionMatrix*view;
        }`,
      fragmentShader:`
        varying float opacity;
        void main(){gl_FragColor=vec4(.80,.92,1.,opacity);}
      `
    });
    const lines=new T.LineSegments(geometry,material);
    lines.frustumCulled=false;
    scene.add(lines);
    return lines;
  }
  function strike(){
    // Draw only at the start of a strike. The ocean shader places this texture
    // on the distant sky so buildings and the island naturally occlude it.
    if(!bolt){
      const canvas=document.createElement('canvas');
      canvas.width=canvas.height=512;
      bolt=new T.CanvasTexture(canvas);
      bolt.generateMipmaps=false;bolt.minFilter=T.LinearFilter;
      ocean.uBolt.value=bolt;
    }
    const ctx=bolt.image.getContext('2d');
    ctx.clearRect(0,0,512,512);
    function branch(x,y,dx,steps,main){
      ctx.beginPath();ctx.moveTo(x,y);
      const forks=[];
      for(let i=0;i<steps;i++){
        x+=dx+(Math.random()-.5)*(main?58:32);
        y+=main?14+Math.random()*14:8+Math.random()*12;
        ctx.lineTo(x,y);
        if(main&&i%5===2)forks.push([x,y]);
      }
      ctx.lineJoin='round';
      ctx.shadowColor='#b3cdff';ctx.shadowBlur=16;
      ctx.strokeStyle=main?'#a6cfff':'#9cbaff99';ctx.lineWidth=main?8:3;ctx.stroke();
      ctx.shadowBlur=5;ctx.strokeStyle=main?'#ffffff':'#e3eeff';ctx.lineWidth=main?3:1.4;ctx.stroke();
      for(const [i,[fx,fy]] of forks.entries())branch(fx,fy,i%2?12:-12,6+Math.random()*6,false);
    }
    branch(276,0,-3,24,true);
    bolt.needsUpdate=true;
    ocean.uStrikeX.value=(Math.random()<.5?-1:1)*(.33+Math.random()*.23);
    age=0;thunder=.65+Math.random()*.95;next=8+Math.random()*10;
  }
  function update(dt,weight,running){
    if(weight>0&&!drops)drops=makeRain();
    if(drops){
      drops.visible=weight>0;
      drops.material.uniforms.strength.value=weight;
      if(weight>0){
        if(running)clock+=dt;
        drops.material.uniforms.clock.value=clock;
        drops.geometry.setDrawRange(0,{low:6400,medium:11200,high:16400}[prefs.settings.quality]);
      }
    }
    const live=running&&weight>.5&&!document.hidden;
    prefs.rain(live);
    if(!live||reduced.matches){
      resetStrike();
    }else{
      age+=dt;
      next-=dt;
      if(next<=0)strike();
      if(thunder&&age>=thunder){prefs.thunder();thunder=0}
    }
    // A single soft pulse, with a longer tail than the visible bolt.
    const flash=age<1?Math.min(1,age/.08)*Math.exp(-Math.max(0,age-.1)*4.8):0;
    ocean.uFlash.value=flash;
    return flash;
  }
  return {update};
}
