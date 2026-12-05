const clamp = (value, min, max) => Math.min(max, Math.max(min, value));
const radians = (degrees) => degrees * Math.PI / 180;

export const neutralPose = {
  yaw: 0, pitch: 0, roll: 0,
  leftBlink: 0, rightBlink: 0,
  leftBrow: 0, rightBrow: 0, jaw: 0,
  gazeX: 0, gazeY: 0, smile: 0,
};
const channels = Object.keys(neutralPose);

export function readFace(result) {
  const scores = result.faceBlendshapes[0]?.categories;
  const matrix = result.facialTransformationMatrixes[0]?.data;
  if (!scores?.length || matrix?.length !== 16) return null;
  const face = Object.fromEntries(scores.map(({ categoryName, score }) => [categoryName, score]));
  const score = (name) => face[name] ?? 0;

  // The raw image is mirrored for the performer. Anatomical left maps to stage left.
  return {
    yaw: -Math.atan2(matrix[8], matrix[10]),
    pitch: Math.atan2(-matrix[9], Math.hypot(matrix[8], matrix[10])),
    roll: Math.atan2(matrix[1], matrix[0]),
    leftBlink: score('eyeBlinkLeft'),
    rightBlink: score('eyeBlinkRight'),
    leftBrow: .78 * score('browOuterUpLeft') + .22 * score('browInnerUp'),
    rightBrow: .78 * score('browOuterUpRight') + .22 * score('browInnerUp'),
    jaw: score('jawOpen'),
    gazeX: .5 * (score('eyeLookInLeft') - score('eyeLookOutLeft') +
      score('eyeLookOutRight') - score('eyeLookInRight')),
    gazeY: .5 * (score('eyeLookUpLeft') + score('eyeLookUpRight') -
      score('eyeLookDownLeft') - score('eyeLookDownRight')),
    smile: .5 * (score('mouthSmileLeft') + score('mouthSmileRight')),
  };
}

export function calibrate(samples) {
  const baseline = { ...neutralPose };
  for (const channel of channels) {
    const ordered = samples.map((sample) => sample[channel]).sort((a, b) => a - b);
    baseline[channel] = ordered[Math.floor(ordered.length / 2)];
  }
  return baseline;
}

function deadZone(value, threshold) {
  return Math.sign(value) * Math.max(0, Math.abs(value) - threshold);
}

function activation(value, threshold, full) {
  return clamp((value - threshold) / (full - threshold), 0, 1);
}

export function mapPose(face, baseline) {
  return {
    yaw: clamp(deadZone(face.yaw - baseline.yaw, radians(.9)) / radians(34), -1, 1),
    pitch: clamp(deadZone(face.pitch - baseline.pitch, radians(1)) / radians(22), -1, 1),
    roll: clamp(deadZone(face.roll - baseline.roll, radians(.75)), -radians(28), radians(28)),
    leftBlink: activation(face.leftBlink, .11, .57),
    rightBlink: activation(face.rightBlink, .11, .57),
    leftBrow: activation(face.leftBrow - baseline.leftBrow, .018, .38),
    rightBrow: activation(face.rightBrow - baseline.rightBrow, .018, .38),
    jaw: activation(face.jaw - Math.min(.1, baseline.jaw), .02, .48),
    gazeX: clamp(deadZone(face.gazeX - baseline.gazeX, .035) / .37, -1, 1),
    gazeY: clamp(deadZone(face.gazeY - baseline.gazeY, .041) / .42, -1, 1),
    smile: activation(face.smile - Math.min(.13, baseline.smile), .035, .56),
  };
}

export function smoothPose(previous, target, delta, returning = false) {
  const pose = {};
  for (const channel of channels) {
    const difference = target[channel] - previous[channel];
    let response = 37;
    if (returning) {
      response = 140;
    } else if (channel.endsWith('Blink')) {
      response = difference > 0 ? 12 : 29;
    } else if (channel === 'yaw' || channel === 'pitch' || channel === 'roll') {
      // Faster for intentional movement, steadier when the performer holds still.
      response = 77 - Math.min(Math.abs(difference) * 200, 47);
    }
    pose[channel] = previous[channel] + difference * (1 - Math.exp(-delta / response));
  }
  return pose;
}

export function mixPose(from, to, amount) {
  const pose = {};
  for (const channel of channels) {
    pose[channel] = from[channel] + (to[channel] - from[channel]) * amount;
  }
  return pose;
}

export function sampleClip(clip, time) {
  let first = 0;
  let last = clip.length - 1;
  if (time <= clip[first].time) return clip[first].pose;
  if (time >= clip[last].time) return clip[last].pose;
  while (last - first > 1) {
    const middle = Math.floor((first + last) / 2);
    if (clip[middle].time <= time) first = middle;
    else last = middle;
  }
  const start = clip[first];
  const next = clip[last];
  return mixPose(start.pose, next.pose, (time - start.time) / (next.time - start.time));
}
