// A restored page can contain the previous account's cached photos and profile.
window.addEventListener('pageshow', event => { if (event.persisted) location.reload(); });
