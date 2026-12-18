// 判定原语：4 款游戏全部由这三个组合（见 arcade-design.md §8.2）
//
// 四条铁律：
//   1. 用时间累加，不数帧（掉帧不影响判定）
//   2. 两段阈值（high 触发 / low 断开），单阈值会抖分
//   3. 必须校准（基线由 camera.js 的中位数给出）
//   4. 人脸丢失（lost）时游戏层不 feed，等于暂停计时

/**
 * 保持型：通道值（按 dir 变换后）≥ high 并连续保持 holdMs。
 *   dir: 'high' → v；'low' → -v（用于"向左转头"）；'abs' → |v|
 *   feed(channels, dtMs) → { value, progress(0..1), holding, done }
 */
export function createHold({ channel, low = 0.35, high = 0.6, holdMs = 2000, dir = 'high', read = null }) {
  const tf = (v) => (dir === 'low' ? -v : dir === 'abs' ? Math.abs(v) : v);
  let elapsed = 0;
  let holding = false;
  let done = false;

  return {
    get progress() { return Math.min(1, elapsed / holdMs); },
    reset() { elapsed = 0; holding = false; done = false; },
    feed(channels, dtMs) {
      const raw = read ? read(channels) : (channels[channel] ?? 0);
      const value = tf(raw);
      if (done) return { value, progress: 1, holding: false, done: true };

      if (holding) {
        if (value < low) {
          holding = false;           // 掉到 low 以下才算断开（防抖）
        } else {
          elapsed += dtMs;
        }
      } else if (value >= high) {
        holding = true;
      }

      if (elapsed >= holdMs) {
        elapsed = holdMs;
        done = true;
      }
      return { value, progress: Math.min(1, elapsed / holdMs), holding, done };
    },
  };
}

/**
 * 事件型：穿越 high 记一次，必须回落到 low 以下才能再记；冷却时间防连发。
 *   feed(channels, dtMs, nowMs) → { fired, value }
 */
export function createEvent({ channel, low = 0.2, high = 0.5, cooldownMs = 250, pick = null }) {
  let armed = true;
  let lastFired = -Infinity;

  const read = (channels) => {
    if (pick) return pick(channels);
    return channels[channel] ?? 0;
  };

  return {
    reset() { armed = true; lastFired = -Infinity; },
    feed(channels, dtMs, nowMs) {
      const value = read(channels);
      let fired = false;
      if (value >= high && armed && nowMs - lastFired >= cooldownMs) {
        fired = true;
        armed = false;
        lastFired = nowMs;
      } else if (value < low) {
        armed = true;
      }
      return { fired, value };
    },
  };
}

/**
 * 连击：连续成功次数与倍率（window 内无新 hit 则重新计数）
 *   hit(nowMs) → { streak, multiplier }
 */
export function createCombo({ window = 3000 } = {}) {
  let streak = 0;
  let lastAt = -Infinity;

  return {
    get streak() { return streak; },
    hit(nowMs) {
      streak = (nowMs - lastAt <= window) ? streak + 1 : 1;
      lastAt = nowMs;
      return { streak, multiplier: 1 + Math.floor(streak / 3) };
    },
    reset() { streak = 0; lastAt = -Infinity; },
  };
}

/** 0–100 取整并夹紧 */
export function clampScore(v) {
  return Math.max(0, Math.min(100, Math.round(v)));
}
