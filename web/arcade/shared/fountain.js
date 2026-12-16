// An opt-in, locally synthesised music-box phrase. No autoplay or external audio.
export function fountainMusic(button) {
  const notes = [64,67,72,76,74,72,67,0,62,65,69,72,71,67,64,0,
    60,64,67,69,72,76,74,0,71,69,67,64,62,64,60,0];
  const secondsPerBeat = .36;
  let audio, next, index, timer, enabled = false;
  const Audio = window.AudioContext || window.webkitAudioContext;
  if (!Audio) button.hidden = true;

  function schedule() {
    while (enabled && next < audio.currentTime + .18) {
      const pitch = notes[index++ % notes.length];
      if (pitch && next >= audio.currentTime) {
        const voice = audio.createOscillator();
        const volume = audio.createGain();
        voice.frequency.value = 440 * 2 ** ((pitch - 69) / 12);
        volume.gain.setValueAtTime(.0001,next);
        volume.gain.exponentialRampToValueAtTime(.055,next+.025);
        volume.gain.exponentialRampToValueAtTime(.0001,next+.82);
        voice.connect(volume).connect(audio.destination);
        voice.start(next);
        voice.stop(next+.85);
      }
      next += secondsPerBeat;
    }
  }
  function stop() {
    window.IsleSettings?.fountain(false);
    clearInterval(timer);
    enabled = false;
    audio?.close();
    audio = null;
    button.setAttribute('aria-pressed','false');
    button.textContent = '♫ 喷泉音乐';
  }
  button.onclick = async () => {
    if (audio) return stop();
    try {
      const player = audio = new Audio();
      await player.resume();
      if (player !== audio) return;
      enabled = true;
      window.IsleSettings?.fountain(true);
      index = 0;
      next = audio.currentTime + .05;
      schedule();
      timer = setInterval(schedule,100);
      button.setAttribute('aria-pressed','true');
      button.textContent = '♫ 关闭音乐';
    } catch {
      stop();
      button.textContent = '音乐不可用';
    }
  };
  document.addEventListener('visibilitychange', () => { if (document.hidden) stop(); });
  window.addEventListener('pagehide',stop);
  return () => enabled ? (audio.currentTime / secondsPerBeat) % 1 : null;
}
