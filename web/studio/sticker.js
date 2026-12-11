import { createStickerRenderer } from './islander.js';
import { sampleClip } from './motion.js';

const SIZE = 320;
const FPS = 16;

function captionLayout(ctx, text) {
  if (!text) return { lines: [], height: SIZE };
  const maxWidth = SIZE - 42;
  const setFont = (size) => {
    ctx.font = `800 ${size}px "Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", system-ui, sans-serif`;
  };
  setFont(29);
  if (ctx.measureText(text).width <= maxWidth) return { lines: [text], height: 266, step: 32 };

  const split = typeof Intl.Segmenter === 'function'
    ? [...new Intl.Segmenter('zh', { granularity: 'grapheme' }).segment(text)].map(({ segment }) => segment)
    : Array.from(text);
  let lines;
  let size = 26;
  do {
    setFont(size);
    lines = [''];
    for (const glyph of split) {
      const line = lines.length - 1;
      if (lines[line] && ctx.measureText(lines[line] + glyph).width > maxWidth) lines.push(glyph);
      else lines[line] += glyph;
    }
    if (lines.length <= 2) break;
    size -= 2;
  } while (size >= 16);
  return { lines, height: 244, step: size + 4 };
}

function makeBackground(ctx, color) {
  const gradient = ctx.createRadialGradient(SIZE / 2, 131, 12, SIZE / 2, 139, 221);
  gradient.addColorStop(0, color);
  gradient.addColorStop(1, '#11182c');
  return gradient;
}

function encodeFrames(frames, duration, progress) {
  return new Promise((resolve, reject) => {
    const worker = new Worker(new URL('./gif-worker.js', import.meta.url), { type: 'module' });
    worker.onmessage = ({ data }) => {
      if (data.progress !== undefined) {
        progress(.73 + .27 * data.progress);
        return;
      }
      worker.terminate();
      if (data.error) reject(new Error(data.error));
      else resolve(new Blob([data.bytes], { type: 'image/gif' }));
    };
    worker.onerror = (event) => {
      worker.terminate();
      reject(new Error(event.message || 'GIF worker failed'));
    };
    try {
      worker.postMessage({ frames, size: SIZE, duration }, frames);
    } catch (error) {
      worker.terminate();
      reject(error);
    }
  });
}

export async function makeSticker({ clip, character, caption, background, progress }) {
  await document.fonts.ready;
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = SIZE;
  const ctx = canvas.getContext('2d', { willReadFrequently: true });
  const layout = captionLayout(ctx, caption);
  const backdrop = makeBackground(ctx, background);
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.lineJoin = 'round';
  ctx.lineWidth = 4.5;
  ctx.strokeStyle = '#17182d';

  const duration = clip.at(-1).time;
  const count = Math.round(duration / 1000 * FPS);
  const frames = [];
  const scene = createStickerRenderer(character, SIZE, layout.height);
  try {
    for (let index = 0; index < count; index++) {
      ctx.fillStyle = backdrop;
      ctx.fillRect(0, 0, SIZE, SIZE);
      scene.render(sampleClip(clip, index * duration / count), ctx);
      ctx.fillStyle = '#fff9f1';
      for (const [line, text] of layout.lines.entries()) {
        const y = SIZE - 27 - (layout.lines.length - 1 - line) * layout.step;
        ctx.strokeText(text, SIZE / 2, y, SIZE - 42);
        ctx.fillText(text, SIZE / 2, y, SIZE - 42);
      }
      frames.push(ctx.getImageData(0, 0, SIZE, SIZE).data.buffer);
      if (index % 3 === 2) {
        progress(.73 * (index + 1) / count);
        // Give the main thread a chance to paint progress and process input.
        await new Promise((resolve) => setTimeout(resolve, 0));
      }
    }
  } finally {
    scene.dispose();
  }
  return encodeFrames(frames, duration, progress);
}
