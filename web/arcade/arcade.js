import { GAMES } from './games.js';
import { summary } from './shared/store.js';
import { mountLobby } from './lobby.js';

const grid = document.getElementById('cards');
const template = document.getElementById('game-card');
const points = document.getElementById('arcade-points');
const detail = document.getElementById('lobby-detail');
const enter = document.getElementById('lobby-enter');
const best = document.getElementById('lobby-best');
const view = document.getElementById('lobby-view');
const lobbyStatus = document.getElementById('lobby-status');
let selected;
let lobby;

const scores = GAMES.map(game => {
  const card = template.content.firstElementChild.cloneNode(true);
  card.href = game.entry;
  card.dataset.tint = game.tint;
  card.querySelector('.game-icon').textContent = game.icon;
  card.querySelector('strong').textContent = game.name;
  card.querySelector('.game-instruction').textContent = game.tagline;
  grid.append(card);
  return [game.id, card.querySelector('.game-best')];
});

function showScores() {
  const stats = summary();
  points.textContent = stats.arcadePoints;
  for (const [id, label] of scores) {
    label.textContent = formatBest(stats, id);
  }
  if (selected) best.textContent = formatBest(stats, selected);
}

function formatBest(stats, id) {
  return stats.counts[id] ? `最高 ${stats.best[id]} 分` : '未游玩';
}

function selectGame(id) {
  const game = GAMES.find(item => item.id === id);
  selected = id;
  document.getElementById('lobby-game').textContent = game.name;
  document.getElementById('lobby-instruction').textContent = game.tagline;
  enter.href = game.entry;
  enter.setAttribute('aria-label', `进入${game.name}`);
  detail.hidden = false;
  lobby.select(id);
  showScores();
}

try {
  lobby = mountLobby({
    view,
    status: lobbyStatus,
    markers: document.getElementById('lobby-markers'),
    tools: document.getElementById('lobby-tools'),
    reset: document.getElementById('lobby-reset'),
    games: GAMES,
    onSelect: selectGame,
  });
  if (lobby) selectGame(GAMES[0].id);
  else lobbyStatus.hidden = false;
} catch (error) {
  view.hidden = true;
  lobbyStatus.hidden = false;
  view.querySelector('canvas')?.remove();
  detail.hidden = true;
  console.warn('3D 游园加载失败', error);
}
showScores();
window.addEventListener('pageshow', showScores);
