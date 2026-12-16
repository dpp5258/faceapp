// Device preferences are independent of account and never include personal data.
(() => {
  const key = 'faceapp.island.options.v1';
  const defaults = {music:false,sea:false,wind:false,gulls:false,storm:true,volume:32,quality:'high',interval:90,
    voyage:true,motion:!matchMedia('(prefers-reduced-motion: reduce)').matches};
  let settings = {...defaults};
  try {
    const saved = JSON.parse(localStorage.getItem(key));
    for (const k of Object.keys(defaults)) {
      if (typeof saved?.[k] === typeof defaults[k]) settings[k] = saved[k];
    }
  } catch { /* The session can still use defaults. */ }
  if (![45,90,180,300].includes(settings.interval)) settings.interval=90;
  if (!['low','medium','high'].includes(settings.quality)) settings.quality='high';
  settings.volume = Math.min(100,Math.max(0,settings.volume));
  const voices = [64,67,71,74,76,0,71,0,62,66,69,73,74,0,69,0,60,64,67,71,72,0,67,0,59,62,66,69,67,0,62,0];
  let audio, gain, timer, beat=0, active=false, fountain=false;
  const channels = {};
  let raining=false,noiseBuffer;
  const rolls=new Set();
  function rain(enabled){
    if(raining===enabled)return;
    raining=enabled;
    sync();
  }
  function thunder(){
    if(!active||!settings.storm||!raining||document.hidden)return;
    // A short attack followed by a low, distant rolling echo.
    const now=audio.currentTime;
    const source=audio.createBufferSource(),filter=audio.createBiquadFilter(),env=audio.createGain();
    source.buffer=noiseBuffer;
    filter.type='lowpass';
    filter.frequency.setValueAtTime(650,now);
    filter.frequency.exponentialRampToValueAtTime(105,now+.55);
    filter.Q.value=1.15;
    env.gain.setValueAtTime(0,now);
    env.gain.linearRampToValueAtTime(.88,now+.075);
    env.gain.linearRampToValueAtTime(.32,now+.44);
    env.gain.linearRampToValueAtTime(.78,now+.83);
    env.gain.exponentialRampToValueAtTime(.001,now+3.9);
    source.connect(filter).connect(env).connect(gain);
    rolls.add(source);
    source.onended=()=>rolls.delete(source);
    source.start();
  }
  function note(freq, duration, volume, glide=1) {
    const osc=audio.createOscillator(), env=audio.createGain(), start=audio.currentTime;
    osc.frequency.value=freq;
    osc.frequency.exponentialRampToValueAtTime(freq*glide,start+duration);
    env.gain.value=.0001;
    env.gain.exponentialRampToValueAtTime(volume,start+.04);
    env.gain.exponentialRampToValueAtTime(.0001,start+duration);
    osc.connect(env).connect(gain);
    osc.start(); osc.stop(start+duration+.02);
  }
  function tick() {
    const pitch=voices[beat%voices.length];
    if (settings.music && !fountain && pitch) {
      note(440*2**((pitch-69)/12),1.5,.09);
      if (beat%4===0) note(440*2**((pitch-81)/12),2.1,.06);
    }
    if (settings.gulls && [3,5].includes(beat%29)) note(1250,.46,.026,.58);
    for (const id of ['sea','wind']) {
      const amount = id==='sea' ? .09+.06*Math.sin(beat*.51) : .12+.05*Math.sin(beat*.27);
      channels[id].gain.setTargetAtTime(settings[id]?amount:0,audio.currentTime,.3);
    }
    beat++;
  }
  function init() {
    audio = new AudioContext();
    gain=audio.createGain();
    gain.connect(audio.destination);
    const buf=audio.createBuffer(1,audio.sampleRate*4,audio.sampleRate);
    noiseBuffer=buf;
    const samples=buf.getChannelData(0);
    for (let i=0;i<samples.length;i++) samples[i]=Math.random()*2-1;
    for (const id of ['sea','wind','rain']) {
      const noise=audio.createBufferSource(),filter=audio.createBiquadFilter();
      const channel=channels[id]=audio.createGain();
      channel.gain.value=0;
      filter.type=id==='sea'?'lowpass':'bandpass';
      filter.frequency.value={sea:1400,wind:310,rain:3100}[id];
      noise.buffer=buf; noise.loop=true;
      noise.connect(filter).connect(channel).connect(gain); noise.start();
    }
  }
  function sync() {
    const wet=raining&&settings.storm&&!document.hidden&&settings.volume>0;
    if(!wet){
      for(const source of rolls)source.stop();
      rolls.clear();
      if(audio)channels.rain.gain.setTargetAtTime(0,audio.currentTime,.045);
    }
    const enabled=wet||(!document.hidden && ['music','sea','wind','gulls'].some(id=>settings[id]) && settings.volume>0);
    if (!enabled) {
      active=false;
      clearInterval(timer);
      audio?.suspend().catch(()=>{});
      return;
    }
    if (!audio && !navigator.userActivation?.hasBeenActive) return;
    if (!window.AudioContext) return;
    if (!audio) init();
    if(wet)channels.rain.gain.setTargetAtTime(.084,audio.currentTime,.18);
    gain.gain.setTargetAtTime(settings.volume/100,audio.currentTime,.04);
    if (!active || audio.state==='suspended') {
      active=true;
      audio.resume().catch(()=>{active=false});
      clearInterval(timer); tick(); timer=setInterval(tick,485);
    }
  }
  function save(patch) {
    Object.assign(settings,patch);
    try { localStorage.setItem(key,JSON.stringify(settings)); } catch { /* session only */ }
    sync();
    window.dispatchEvent(new CustomEvent('island-options',{detail:patch}));
  }
  function chime(leaving) {
    if(!active||!settings.sea)return;
    note(leaving?440:659,.85,.13);
    note(leaving?330:880,1.35,.068);
  }
  window.IsleSettings={settings,save,chime,rain,thunder,reset:()=>save(defaults),fountain:enabled=>{fountain=enabled},
    pixelRatio:()=>Math.min(devicePixelRatio||1,{low:.72,medium:1,high:2}[settings.quality])};
  for (const event of ['pointerdown','keydown']) document.addEventListener(event,()=>{
    if (!active || audio?.state==='suspended') sync();
  },true);
  document.addEventListener('visibilitychange',sync);
  window.addEventListener('pagehide',()=>{ clearInterval(timer); active=false; audio?.suspend().catch(()=>{}); });
  window.addEventListener('pageshow',sync);
})();
