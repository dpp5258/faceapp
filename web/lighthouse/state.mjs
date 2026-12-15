// Timings are seconds. A sample contains a count only, never landmarks or pixels.
export const defaults = { sensitivity: 'standard', multiple: true, away: true, blur: true, lock: true };
export const delays = {
  relaxed:  { notice: 30, warn: 60, blur: 120, lock: 180, awayBlur: 60, awayLock: 120 },
  standard: { notice: 15, warn: 30, blur: 60,  lock: 120, awayBlur: 30, awayLock: 60 },
  strict:   { notice: 5,  warn: 10, blur: 15,  lock: 30,  awayBlur: 10, awayLock: 20 }
};

export function idle() {
  return { reason: '', level: 'idle', since: 0, candidate: '', candidateAt: 0 };
}

export function sample(state, count, now, settings) {
  if (state.level === 'locked') return state;
  const reason = count > 1 && settings.multiple ? 'multiple' :
    count === 0 && settings.away ? 'away' : '';
  if (reason !== state.reason) {
    // Hold the existing protection but never escalate on an unconfirmed frame.
    if (state.candidate !== reason || state.candidateAt == null) {
      return { ...state, candidate: reason, candidateAt: now };
    }
    if (now - state.candidateAt < (reason ? 1500 : 5000)) return state;
    if (!reason) return idle();
    state = { ...idle(), reason, since: state.candidateAt,
      protected: state.level === 'blur' };
  }
  if (!reason) return idle();
  if (state.ignoredUntil && now >= state.ignoredUntil) {
    state = { ...idle(), reason, since: state.ignoredUntil };
  }
  const elapsed = (now - state.since) / 1000;
  const t = delays[settings.sensitivity];
  const away = reason === 'away';
  let level = 'observe';
  if (state.allowed || state.ignoredUntil) level = 'ignored';
  else if (settings.lock && elapsed >= (away ? t.awayLock : t.lock)) level = 'locked';
  else if (state.protected || (settings.blur && elapsed >= (away ? t.awayBlur : t.blur))) level = 'blur';
  else if (!away && elapsed >= t.warn) level = 'warn';
  else if (!away && elapsed >= t.notice) level = 'notice';
  return { ...state, level, candidate: '', candidateAt: null };
}

export function ignore(state, now, wholeVisit) {
  if (state.reason !== 'multiple' || state.level !== 'warn') return state;
  return { ...state, level: 'ignored', allowed: wholeVisit, ignoredUntil: wholeVisit ? 0 : now + 60000 };
}
