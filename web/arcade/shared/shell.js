import { findGame } from '../games.js';
import { gameIcon, parkArt } from './art.js';
import { summary } from './store.js';

const game = findGame(document.body.dataset.game);
const apple = game.id === 'apple';
const stats = summary();
const record = stats.counts[game.id] ? '最高 ' + stats.best[game.id] + ' 分' : '还没有标准成绩';
const actions = ['抬眉','闭眼','耸鼻','示齿','鼓腮','撅嘴'];

function stage(overlay) {
  return `<canvas id="stage" class="${overlay?'game-overlay':'game-canvas'}" width="520" height="420"
    tabindex="-1" aria-label="${game.name}游戏画面"></canvas>`;
}

document.body.insertAdjacentHTML('beforeend', `
  <main class="game-shell">
    <nav class="game-nav">
      <a href="../">← 返回游戏中心</a>
      <strong>${gameIcon(game.id)}${game.place}</strong>
      <span id="personal-best">${record}</span>
    </nav>
    <div class="game-book">
      <aside class="game-art">
        ${parkArt(game.id)}
        <span>${game.coach}教练</span>
      </aside>
      <section class="game-setup" id="game-setup" aria-label="开始设置">
        <h1>${game.name}</h1>
        <p class="tagline">${game.tagline}</p>
        ${game.controls ? '' : `<ol class="action-list">${actions.map((a,i)=>'<li><b>'+(i+1)+'</b>'+a+'</li>').join('')}</ol>`}
        ${game.id === 'exercise' ? `<div class="game-difficulty" id="routine-options">
          <strong>选择课程</strong>
          <div class="difficulty-row" role="group" aria-label="选择课程">
            <button type="button" data-routine="rehab" aria-pressed="true">康复六动作<small>面神经康复</small></button>
            <button type="button" data-routine="yoga" aria-pressed="false">面部瑜伽<small>外观保养</small></button>
            <button type="button" data-routine="omt" aria-pressed="false">口面肌功能<small>口呼吸 / 吞咽</small></button>
          </div>
          <p id="routine-description"></p>
        </div>` : ''}
        <div class="game-difficulty" id="difficulty-options" hidden>
          <strong>选择难度</strong>
          <div class="difficulty-row" role="group" aria-label="选择难度">
            <button type="button" data-level="easy">轻松</button>
            <button type="button" data-level="standard" aria-pressed="true">标准</button>
            <button type="button" data-level="challenge">挑战</button>
          </div>
          <p id="difficulty-description" aria-live="polite"></p>
        </div>
        <div class="game-actions">
          <button class="btn primary" id="use-camera" type="button">${game.controls?'用摄像头玩':'开启摄像头跟练'}</button>
          ${game.controls ? '<button class="btn" id="use-keyboard" type="button">用按键玩</button>' : ''}
        </div>
        <p class="privacy-note">摄像头画面仅在本机处理，游戏结束后关闭。</p>
      </section>
      <section class="game-result" id="result" hidden>
        <h2 id="result-title" tabindex="-1"></h2>
        <p id="result-detail"></p>
        <div id="action-results" hidden></div>
        <p id="result-best"></p>
        <p id="visit-bonus" hidden></p>
        <div class="game-actions">
          <button class="btn primary" id="btn-again" type="button">再来一局</button>
          <button class="btn" id="change-mode" type="button">更改设置</button>
        </div>
        <div id="diary-action" hidden></div>
      </section>
    </div>
    <div class="game-status">
      <p id="input-mode" role="status"></p>
      <button class="btn" id="stop-round" type="button" hidden>退出本局</button>
    </div>
    <section class="game-panel${apple?' apple-panel':''}" id="game-panel" aria-label="游戏区" hidden>
      <header class="game-hud">
        <strong>${game.name}</strong>
        <span id="active-difficulty" hidden></span>
        <span class="timer" id="hud-timer"></span>
        <span id="hud-extra"></span>
        <span class="game-score">本局得分 <b id="hud-score">0</b></span>
      </header>
      <div class="game-arena">
        <div class="game-cam${apple?' apple-cam':''}" id="camera-panel">
          <video id="camera" playsinline muted autoplay></video>
          ${apple ? stage(true) : '<div class="face-guide"></div>'}
          <span class="game-cam-tag" id="camera-state"></span>
        </div>
        ${apple ? '' : stage(false)}
      </div>
      <div class="game-progress" ${apple?'hidden':''}><i id="hud-progress"></i></div>
      <div class="game-bottom">
        <div class="coach-hint">${gameIcon(game.id)}<p id="hud-hint" role="status"></p></div>
        ${game.controls ? '<div class="game-controls" id="game-controls" role="group" aria-label="屏幕按键" hidden></div>' : ''}
      </div>
    </section>
    <footer>游戏供娱乐和日常活动参考，成绩和游园星保存在当前浏览器。</footer>
  </main>`);

try {
  await import(`../${game.id}/${game.id}.js`);
} catch (error) {
  document.getElementById('game-setup').hidden = true;
  document.getElementById('input-mode').textContent = '游戏加载失败，请刷新页面重试。';
  console.error(error);
}
