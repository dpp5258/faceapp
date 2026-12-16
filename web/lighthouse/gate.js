// Run before either the island or the report can paint a restored page.
try {
  const guard = JSON.parse(sessionStorage.getItem('faceapp.guard'));
  if (guard?.state?.level === 'locked' || guard?.state?.level === 'blur') {
    document.documentElement.dataset.guard = guard.state.level;
  }
} catch { /* Storage unavailable. The control panel will explain on activation. */ }
