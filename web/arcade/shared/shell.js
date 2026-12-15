import { findGame } from '../games.js';

const game = findGame(document.body.dataset.game);
const apple = game.id === 'apple';

function stage(overlay) {
  const className = overlay ? 'game-overlay' : 'game-canvas';
  return `<canvas id="stage" class="${className}" width="520" height="420" tabindex="-1"
    aria-label="${game.name}游戏画面"></canvas>`;
}

document.body.insertAdjacentHTML('afterbegin', `
  <main class="game-shell">
    <nav class="game-nav"><a href="../">← 返回游戏中心</a></nav>
    <header class="game-header">
      <div><h1>${game.name}</h1><p>${game.tagline}</p></div>
      <div class="game-score">本局得分 <strong id="hud-score">0</strong></div>
    </header>

    <section class="game-setup" id="game-setup" aria-label="开始设置">
      <p>${game.controls ? '' : '面部操需要开启摄像头。'}摄像头画面在本机处理，游戏结束后关闭。</p>
      <div class="game-difficulty" id="difficulty-options" hidden>
        <label for="game-difficulty">难度</label>
        <select id="game-difficulty" aria-describedby="difficulty-description">
          <option value="easy">轻松</option>
          <option value="standard" selected>标准</option>
          <option value="challenge">挑战</option>
        </select>
        <p id="difficulty-description" aria-live="polite"></p>
      </div>
      <div class="game-actions">
        <button class="btn primary" id="use-camera" type="button">用摄像头玩</button>
        ${game.controls ? '<button class="btn" id="use-keyboard" type="button">用按键玩</button>' : ''}
      </div>
    </section>
    <div class="game-status">
      <p id="input-mode" role="status"></p>
      <button class="btn" id="stop-round" type="button" hidden>退出本局</button>
    </div>

    <section class="game-panel${apple ? ' apple-panel' : ''}" id="game-panel" aria-label="游戏区" hidden>
      <div class="game-cam${apple ? ' apple-cam' : ''}" id="camera-panel">
        <video id="camera" playsinline muted autoplay></video>
        ${apple ? stage(true) : ''}
        <span class="game-cam-tag" id="camera-state"></span>
      </div>
      <div class="game-play">
        <div class="game-hud">
          <span id="active-difficulty" hidden></span>
          <span class="timer" id="hud-timer"></span>
          <span id="hud-extra"></span>
        </div>
        ${apple ? '' : stage(false)}
        <div class="game-progress" ${apple ? 'hidden' : ''}><i id="hud-progress"></i></div>
        <p class="game-hint" id="hud-hint" role="status"></p>
        ${game.controls ? '<div class="game-controls" id="game-controls" role="group" aria-label="屏幕按键" hidden></div>' : ''}
      </div>
    </section>

    <section class="game-result" id="result" hidden>
      <h2 id="result-title" tabindex="-1"></h2>
      <p id="result-detail"></p>
      <p id="result-best"></p>
      <div class="game-actions">
        <button class="btn primary" id="btn-again" type="button">再来一局</button>
        <button class="btn" id="change-mode" type="button">更改本局设置</button>
        <a class="btn" href="../">返回游戏中心</a>
      </div>
    </section>
    <footer class="game-footer">游戏供娱乐和日常活动参考。</footer>
  </main>`);

try {
  await import(`../${game.id}/${game.id}.js`);
} catch (error) {
  document.getElementById('game-setup').hidden = true;
  document.getElementById('input-mode').textContent = '游戏加载失败，请刷新页面重试。';
  console.error(error);
}
