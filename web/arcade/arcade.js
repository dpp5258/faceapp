// 游戏中心首页：读注册表 → 渲染卡片 → 显示积分（arcade-design.md §5.2）

import { GAMES } from './games.js';
import { summary } from './shared/store.js';

const grid = document.getElementById('cards');
const pointsEl = document.getElementById('arcade-points');

function render() {
  const s = summary();
  pointsEl.textContent = String(s.arcadePoints ?? 0);
  grid.innerHTML = '';

  for (const g of GAMES) {
    const played = (s.counts?.[g.id] ?? 0) > 0;
    const best = s.best?.[g.id] ?? 0;

    const card = document.createElement('article');
    card.className = 'card';
    card.dataset.tint = g.tint;

    const icon = document.createElement('div');
    icon.className = 'card-icon';
    icon.setAttribute('aria-hidden', 'true');
    icon.textContent = g.icon;

    const title = document.createElement('h2');
    title.className = 'card-title';
    title.textContent = g.name;

    const tagline = document.createElement('p');
    tagline.className = 'card-tagline';
    tagline.textContent = g.tagline;

    const bestEl = document.createElement('p');
    bestEl.className = 'card-best';
    bestEl.textContent = played ? `最高 ${best} 分` : '未玩过';

    const start = document.createElement('a');
    start.className = 'card-start';
    start.href = g.entry;
    start.textContent = '开始';
    start.setAttribute('aria-label', `开始 ${g.name}`);

    card.append(icon, title, tagline, bestEl, start);
    grid.appendChild(card);
  }
}

render();

// 从游戏页返回时（bfcache）刷新一次积分
window.addEventListener('pageshow', (e) => {
  if (e.persisted) render();
});
