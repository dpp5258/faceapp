// Paint the sky once; the sun's halo is intentionally soft and storybook-like.
const skyCanvas=document.createElement('canvas');skyCanvas.width=1024;skyCanvas.height=1024;
const skyCtx=skyCanvas.getContext('2d');
const skyGradient=skyCtx.createLinearGradient(0,0,0,1024);
skyGradient.addColorStop(0,'#86bdd6');skyGradient.addColorStop(.24,'#c2e0e6');skyGradient.addColorStop(.65,'#edf0dc');skyGradient.addColorStop(1,'#c2dfe0');
skyCtx.fillStyle=skyGradient;skyCtx.fillRect(0,0,1024,1024);
const halo=skyCtx.createRadialGradient(735,115,8,735,115,450);
halo.addColorStop(0,'rgba(255,251,218,1)');halo.addColorStop(.12,'rgba(255,245,191,.93)');halo.addColorStop(.4,'rgba(255,240,190,.47)');halo.addColorStop(1,'rgba(255,245,205,0)');
skyCtx.fillStyle=halo;skyCtx.fillRect(0,0,1024,1024);
const skyTexture=new T.CanvasTexture(skyCanvas);skyTexture.encoding=T.sRGBEncoding;scene.background=skyTexture;
scene.fog.color.set('#d6e7dc');oceanUniforms.uSky.value.set('#d6e7dc').convertSRGBToLinear();
sun.color.set('#ffe3af');sun.intensity=1.28;renderer.toneMappingExposure=.92;
// Static architecture only needs its shadow map rendered once.
renderer.shadowMap.autoUpdate=false;renderer.shadowMap.needsUpdate=true;
const lightVeil=document.createElement('div');lightVeil.className='sunlight-veil';lightVeil.setAttribute('aria-hidden','true');root.insertBefore(lightVeil,root.querySelector('.brand'));
const sunOrb=document.createElement('div');sunOrb.className='sun-orb';sunOrb.setAttribute('aria-hidden','true');root.insertBefore(sunOrb,root.querySelector('.brand'));
const motionButton=document.createElement('button');motionButton.type='button';motionButton.className='sea-motion';motionButton.setAttribute('aria-label','暂停海浪动画');motionButton.textContent='海浪 · 流动中';root.appendChild(motionButton);
