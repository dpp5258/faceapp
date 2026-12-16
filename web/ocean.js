// Animated water stays in the scene, so waves and sunlight respond to camera movement.
function createIslandOcean(T,water,scaleX=1,scaleZ=1){
const oceanUniforms={
  uScale:{value:new T.Vector2(scaleX,scaleZ)},
  uVillage:{value:0},uCoast:{value:null},
  uFlash:{value:0},uBolt:{value:null},uStrikeX:{value:0},
  uTime:{value:0}, uHeight:{value:1}, uGlint:{value:1}, uFoam:{value:1},
  uDeep:{value:new T.Color()}, uShallow:{value:new T.Color()}, uSky:{value:new T.Color()},
  uReflection:{value:new T.Color()}, uMix:{value:new T.Vector4(1,0,0,0)},
  uSunny:{value:null},uRainy:{value:null},uSunset:{value:null},uNight:{value:null}
};
const oceanMaterial=new T.ShaderMaterial({
  uniforms:oceanUniforms,
  vertexShader:`
    uniform float uTime,uHeight;
    uniform vec2 uScale;
    varying vec3 vWorld;
    varying vec3 vScreen;
    void main(){
      vec3 p=position;
      p.z+=uHeight*(.065*sin(p.x*1.05+uTime*1.3)+.035*cos(p.y*1.4-uTime*.9));
      // Extend the distant backdrop above the horizon at the lowest camera pitch.
      p.z+=smoothstep(45.,95.,length(p.xy))*14.;
      vec4 world=modelMatrix*vec4(p,1.0);
      vWorld=world.xyz;
      vWorld.xz/=uScale;
      gl_Position=projectionMatrix*viewMatrix*world;
      vScreen=gl_Position.xyw;
      vScreen.x*=projectionMatrix[1][1]/projectionMatrix[0][0];
    }
  `,
  fragmentShader:`
    uniform float uTime,uHeight,uGlint,uFoam;
    uniform float uVillage;
    uniform sampler2D uCoast;
    uniform vec3 uDeep,uShallow,uSky,uReflection;
    uniform vec4 uMix;
    uniform sampler2D uSunny,uRainy,uSunset,uNight;
    uniform sampler2D uBolt;
    uniform float uFlash,uStrikeX;
    varying vec3 vWorld,vScreen;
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
      vec3 normal=normalize(vec3(-dx*uHeight,1.,-dz*uHeight));
      vec3 viewDir=normalize(cameraPosition-vWorld);
      vec3 halfDir=normalize(viewDir+normalize(vec3(-.35,.9,.25)));
      float coast=length(p/vec2(6.7,4.7));
      float shallow=1.0-smoothstep(1.0,2.0,coast);
      vec3 color=mix(uDeep,uShallow,shallow*.64);
      float swell=sin(p.x*.55+p.y*.85-uTime*.32)*sin(p.y*.45+uTime*.2);
      color*=1.+swell*.14*uHeight;
      // Visible drifting ribbons travel across the surface, even on small screens.
      vec2 flow=p+vec2(uTime*.45,-uTime*.28);
      float crest=sin(flow.x*1.9+flow.y*2.7+sin(flow.y*1.1)*.65);
      float breakup=.5+.5*sin(flow.x*3.3-flow.y*1.2);
      float ribbons=smoothstep(.88,.995,crest)*smoothstep(.15,.7,breakup);
      color+=vec3(.29,.42,.40)*ribbons*.24*uFoam;
      // Narrow animated highlights, with a second broad reflection below them.
      float sun=max(dot(normal,halfDir),0.0);
      float glint=pow(sun,145.0);
      float softLight=pow(sun,18.0)*.09;
      float broken=.55+.45*sin(p.x*17.0+p.y*11.0+uTime*2.1);
      color+=vec3(1.0,.98,.85)*(glint*1.8*broken+softLight)*uGlint;
      // The camera looks down. Use the same projected coordinates for the
      // distant sky and the broken reflection on the moving surface.
      vec2 screen=vScreen.xy/vScreen.z;
      float x=screen.x*.5;
      float y=.5-screen.y*.5;
      float path=abs(x+.044+dx*.095+h*.22);
      float shimmer=(1.-smoothstep(.005,.098+y*.16,path))*(1.-smoothstep(.14,.60,y));
      color+=uReflection*shimmer*(.08+.75*ribbons+.22*broken);
      float fresnel=pow(1.0-max(dot(viewDir,normal),0.0),3.0);
      color=mix(color,uSky,fresnel*.36);
      // Low foam bands immediately outside the island's irregular coastline.
      float irregular=.035*sin(atan(p.y,p.x)*5.0)+.018*cos(atan(p.y,p.x)*9.0);
      float shoreDistance=coast-1.0-irregular;
      if(uVillage>.5){
        vec2 polar=vWorld.xz/vec2(7.22,5.08);
        float a=atan(polar.y,polar.x);
        float radius=.8+texture2D(uCoast,vec2(a/6.2831853,.5)).r*.425;
        shoreDistance=length(polar)-radius+.013*sin(a*19.+uTime*1.6)+h*.16;
      }
      float band=sin(shoreDistance*45.0+uTime*2.8);
      float foam=smoothstep(.72,1.0,band)*smoothstep(-.02,.04,shoreDistance)*(1.0-smoothstep(.05,.23,shoreDistance));
      if(uVillage>.5){
        float brokenSurf=.5+.5*sin(p.x*3.2+h*14.)*cos(p.y*3.8+uTime);
        foam*=smoothstep(.18,.8,brokenSurf);
        foam+=.65*smoothstep(.32,.82,brokenSurf)*(1.-smoothstep(.0,.04,abs(shoreDistance)));
        color=mix(color,uShallow, .48*(1.-smoothstep(0.,.21,shoreDistance)));
      }
      color=mix(color,vec3(.8,.94,.93),foam*.59*uFoam);
      // A short-lived ring at each impact, anchored to the sea, not the camera.
      if(uMix.y>.001){
        vec2 grid=vWorld.xz*1.45;
        vec3 seed=fract(floor(grid).xyx*vec3(.1031,.11369,.13787));
        seed+=dot(seed,seed.yzx+19.19);
        vec3 rnd=fract((seed.xxy+seed.yzz)*seed.zyx);
        float age=fract(uTime*.66+rnd.z);
        float d=length(fract(grid)-.26-.48*rnd.xy);
        float ring=1.-smoothstep(.007,.034,abs(d-.23*age));
        color+=vec3(.29,.47,.56)*ring*(1.-age)*uMix.y*.36;
      }
      float fog=smoothstep(35.0,80.0,length(cameraPosition-vWorld));
      gl_FragColor=vec4(mix(color,uSky,fog),1.0);
      #include <tonemapping_fragment>
      #include <encodings_fragment>
      // Canvas skies are already in display colour space.
      if(y<.46){
        vec2 uv=vec2(.5+x/2.4,1.-y/.46);
        vec3 sky=texture2D(uSunny,uv).rgb*uMix.x+texture2D(uRainy,uv).rgb*uMix.y
          +texture2D(uSunset,uv).rgb*uMix.z;
        vec3 night=texture2D(uNight,uv).rgb;
        float starField=smoothstep(.035,.085,length(vec2(x+.044,y-.073)));
        float twinkle=1.-starField*(.17+.17*sin(x*195.+y*137.+uTime*1.8));
        sky+=night*uMix.w*mix(1.,twinkle,smoothstep(.55,.9,night.b));
        float horizon=1.-smoothstep(.088,.25+h*.10,y);
        float stars=uMix.w*smoothstep(.54,.92,night.b)*(1.-smoothstep(.26,.46,y));
        gl_FragColor.rgb=mix(gl_FragColor.rgb,sky,max(horizon,stars));
      }
      if(uFlash>.001){
        float offset=x-uStrikeX;
        float halo=exp(-13.*offset*offset-9.*y*y);
        float reflection=exp(-abs(offset+dx*.06)*13.)*(.12+.2*ribbons);
        gl_FragColor.rgb+=vec3(.63,.79,1.)*uFlash*(.4*halo+reflection);
        vec2 uv=vec2(.5+offset/.32,1.-(y-.015)/.245);
        if(uv.x>0.&&uv.x<1.&&uv.y>0.&&uv.y<1.){
          vec4 bolt=texture2D(uBolt,uv);
          gl_FragColor.rgb=mix(gl_FragColor.rgb,bolt.rgb,bolt.a*min(1.,uFlash*1.7)*smoothstep(0.,.19,uv.y));
        }
      }
    }
  `
});
water.geometry.dispose();
water.material=oceanMaterial;
water.geometry=new T.PlaneGeometry(200,200,160,160);
water.scale.set(scaleX,scaleZ,1);
water.receiveShadow=false;
return oceanUniforms;
}
