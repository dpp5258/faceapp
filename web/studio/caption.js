import { sampleClip } from './motion.js';

const reactions = [
  {
    text: '你认真的？',
    gesture: '挑眉',
    score: (pose) => Math.max(pose.leftBrow, pose.rightBrow) * (1 - .55 * pose.jaw),
    threshold: .23,
  },
  {
    text: '啊？！',
    gesture: '张嘴',
    score: (pose) => pose.jaw * (1 - .45 * pose.smile),
    threshold: .35,
  },
  {
    text: '笑死我了',
    gesture: '微笑',
    score: (pose) => pose.smile,
    threshold: .39,
  },
  {
    text: '懂我意思吧',
    gesture: '单眼眨动',
    score: (pose) => Math.abs(pose.leftBlink - pose.rightBlink),
    threshold: .49,
  },
];

export function suggestCaption(clip) {
  const duration = clip.at(-1).time;
  const poses = [];
  for (let time = 0; time <= duration; time += 40) poses.push(sampleClip(clip, time));

  let best = null;
  let bestStrength = 0;
  for (const { text, gesture, score, threshold } of reactions) {
    const scores = poses.map(score);
    // Require a short run of strong frames so a single noisy sample cannot pick a caption.
    for (let i = 0; i < scores.length - 3; i++) {
      const average = (scores[i] + scores[i + 1] + scores[i + 2] + scores[i + 3]) / 4;
      const strength = (average - threshold) / (1 - threshold);
      if (strength > bestStrength) {
        bestStrength = strength;
        best = { text, gesture };
      }
    }
  }
  return best;
}
