// Cover a protected page before any account data or restored image can paint.
try {
  const guard = JSON.parse(sessionStorage.getItem('faceapp.guard'));
  const page = document.documentElement;
  if (guard?.state?.level === 'locked') page.dataset.guard = 'locked';
  else if (guard?.enabled || guard?.state?.level === 'blur') page.dataset.guard = 'covered';
} catch { /* Storage unavailable. The control panel will explain on activation. */ }
