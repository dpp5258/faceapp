import { GIFEncoder, applyPalette, quantize } from './vendor/gifenc/gifenc.mjs';

function sharedPalette(frames) {
  const colors = [];
  for (let frame = 0; frame < frames.length; frame += 3) {
    const pixels = new Uint8ClampedArray(frames[frame]);
    for (let i = (frame % 7) * 4; i < pixels.length; i += 36) {
      colors.push(pixels[i], pixels[i + 1], pixels[i + 2], 255);
    }
  }
  return quantize(new Uint8Array(colors), 256);
}

self.onmessage = ({ data: { frames, size, duration } }) => {
  try {
    const palette = sharedPalette(frames);
    const encoder = GIFEncoder();
    for (let frame = 0; frame < frames.length; frame++) {
      const pixels = new Uint8ClampedArray(frames[frame]);
      const delay = 10 * (Math.round((frame + 1) * duration / frames.length / 10) -
        Math.round(frame * duration / frames.length / 10));
      encoder.writeFrame(applyPalette(pixels, palette), size, size, {
        delay, repeat: 0, palette: frame === 0 ? palette : undefined,
      });
      if (frame % 4 === 0) self.postMessage({ progress: (frame + 1) / frames.length });
    }
    encoder.finish();
    const bytes = encoder.bytes();
    self.postMessage({ bytes }, [bytes.buffer]);
  } catch (error) {
    self.postMessage({ error: error.message });
  }
};
