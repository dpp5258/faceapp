import { GAMES } from './games.js';
import { summary, dailySummary } from './shared/store.js';
import { mountLobby } from './lobby.js';
import { gameIcon } from './shared/art.js';

const $ = id => document.getElementById(id);
let lobby;
const links = GAMES.map(game => {
  const link = document.createElement('a');
  link.href = game.entry;
  link.dataset.game = game.id;
  link.innerHTML = gameIcon(game.id) + '<span><strong>' + game.name + '</strong><small></small></span>';
  link.title = game.tagline;
  link.onpointerenter = link.onfocus = () => lobby?.select(game.id);
  link.onpointerleave = link.onblur = () => lobby?.select(null);
  $('cards').append(link);
  return link;
});

function refresh() {
  const stats = summary();
  $('arcade-points').textContent = stats.arcadePoints;
  links.forEach(link => {
    const game = link.dataset.game;
    link.querySelector('small').textContent = stats.counts[game] ?
      '最高 ' + stats.best[game] + ' 分' : GAMES.find(g => g.id === game).length;
  });
  const { missions, stars } = dailySummary();
  $('stars').textContent = stars;
  $('mission-progress').textContent = missions.filter(m => m.done).length + ' / ' + missions.length;
  $('mission-list').innerHTML = missions.map(m =>
    `<div class="mission ${m.done?'done':''}"><span aria-label="${m.done?'已完成':'未完成'}">${m.done?'✓':''}</span>${m.name}<b>+${m.reward} ★</b></div>`
  ).join('');
}
refresh();
window.addEventListener('pageshow', refresh);
window.addEventListener('storage', refresh);
document.addEventListener('visibilitychange', () => { if (!document.hidden) refresh(); });
setInterval(refresh, 60000);
if (matchMedia('(max-width: 1150px)').matches) document.querySelector('.missions').open = false;

try {
  lobby = mountLobby({
    view: $('lobby-view'), status: $('lobby-status'), markers: $('lobby-markers'),
    tools: $('lobby-tools'), reset: $('lobby-reset'), games: GAMES,
    onSelect: id => location.assign(GAMES.find(g => g.id === id).entry),
  });
} catch (error) {
  console.warn('3D 游园加载失败', error);
}
if (!lobby) {
  $('lobby-view').hidden = true;
  $('lobby-status').hidden = false;
}
