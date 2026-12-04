// Animated water stays in the scene, so waves and sunlight respond to camera movement.
const oceanUniforms={uTime:{value:0},uDeep:{value:new T.Color('#438caa').convertSRGBToLinear()},uShallow:{value:new T.Color('#88c8cd').convertSRGBToLinear()},uSky:{value:new T.Color('#dce7e8').convertSRGBToLinear()}};
const oceanMaterial=new T.ShaderMaterial({
  uniforms:oceanUniforms,
  vertexShader:`
    uniform float uTime;
    varying vec3 vWorld;
    void main(){
      vec3 p=position;
      p.z+=0.065*sin(p.x*1.05+uTime*1.3)+0.035*cos(p.y*1.4-uTime*.9);
      vec4 world=modelMatrix*vec4(p,1.0);
      vWorld=world.xyz;
      gl_Position=projectionMatrix*viewMatrix*world;
    }
  `,
  fragmentShader:`
    uniform float uTime;
    uniform vec3 uDeep,uShallow,uSky;
    varying vec3 vWorld;
    float wave(vec2 p){
      return sin(p.x*2.7+p.y*.8+uTime*.9)*.055
        +sin(p.y*4.1-p.x*.7-uTime*.65)*.038
        +sin(p.x*7.8+p.y*5.2+uTime*.8)*.015
        +sin(p.x*14.0-p.y*10.0-uTime*1.1)*.005;
    }
    void main(){
      vec2 p=vWorld.xz;
      p+=vec2(sin(p.y*.35+uTime*.18),cos(p.x*.27-uTime*.12))*.35;
      float h=wave(p);
      float dx=(wave(p+vec2(.025,0.0))-h)/.025;
      float dz=(wave(p+vec2(0.0,.025))-h)/.025;
      vec3 normal=normalize(vec3(-dx,1.0,-dz));
      vec3 viewDir=normalize(cameraPosition-vWorld);
      vec3 halfDir=normalize(viewDir+normalize(vec3(-.35,.9,.25)));
      float coast=length(p/vec2(6.7,4.7));
      float shallow=1.0-smoothstep(1.0,2.0,coast);
      vec3 color=mix(uDeep,uShallow,shallow*.64);
      float swell=sin(p.x*.55+p.y*.85-uTime*.32)*sin(p.y*.45+uTime*.2);
      color+=swell*.035;
      // Visible drifting ribbons travel across the surface, even on small screens.
      vec2 flow=p+vec2(uTime*.45,-uTime*.28);
      float crest=sin(flow.x*1.9+flow.y*2.7+sin(flow.y*1.1)*.65);
      float breakup=.5+.5*sin(flow.x*3.3-flow.y*1.2);
      float ribbons=smoothstep(.88,.995,crest)*smoothstep(.15,.7,breakup);
      color+=vec3(.29,.42,.40)*ribbons*.38;
      // Narrow animated highlights, with a second broad reflection below them.
      float sun=max(dot(normal,halfDir),0.0);
      float glint=pow(sun,145.0);
      float softLight=pow(sun,18.0)*.09;
      float broken=.55+.45*sin(p.x*17.0+p.y*11.0+uTime*2.1);
      color+=vec3(1.0,.98,.85)*(glint*2.8*broken+softLight);
      float fresnel=pow(1.0-max(dot(viewDir,normal),0.0),3.0);
      color=mix(color,uSky,fresnel*.36);
      // Low foam bands immediately outside the island's irregular coastline.
      float irregular=.035*sin(atan(p.y,p.x)*5.0)+.018*cos(atan(p.y,p.x)*9.0);
      float shoreDistance=coast-1.0-irregular;
      float band=sin(shoreDistance*45.0+uTime*2.8);
      float foam=smoothstep(.72,1.0,band)*smoothstep(-.02,.04,shoreDistance)*(1.0-smoothstep(.05,.23,shoreDistance));
      color=mix(color,vec3(.8,.94,.93),foam*.65);
      float fog=smoothstep(35.0,80.0,length(cameraPosition-vWorld));
      gl_FragColor=vec4(mix(color,uSky,fog),1.0);
      #include <tonemapping_fragment>
      #include <encodings_fragment>
    }
  `
});
water.geometry.dispose();
water.material=oceanMaterial;
water.geometry=new T.PlaneGeometry(200,200,160,160);
water.receiveShadow=false;
