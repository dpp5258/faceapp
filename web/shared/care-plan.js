'use strict';

function renderCarePlan(body, status, api, active, sourceRecord, onExpired, reportUrl = api.summaryUrl) {
  const week = SkinCare.careWeek();
  body.innerHTML = `<div class="care-plan">
    <div data-plan-current>
    <header class="care-plan-heading"><h3>本周护理计划</h3><p data-plan-period></p>
      <button type="button" class="care-more" data-plan-history>查看往周</button>
    </header>
    <div class="care-plan-layout">
      <section><h4 data-plan-count>本周事项</h4><progress aria-label="本周护理进度" max="1" value="0"></progress>
        <div data-plan-items></div></section>
      <details class="care-add" ${sourceRecord ? 'open' : ''}><summary>＋ 添加护理事项</summary>
      <form class="care-plan-create">
        <label class="skin-field" data-plan-source hidden>从本次报告选一条建议
          <select name="suggestion"><option value="">自己填写</option></select>
        </label>
        <p class="skin-form-description" data-plan-source-note hidden></p>
        <label class="skin-field">护理事项<textarea name="task" rows="3" maxlength="200" required
          placeholder="例如：晚间护理后记录脸颊的感受"></textarea></label>
        <button type="submit" class="skin-save" disabled>添加到本周</button>
      </form></details>
    </div>
    </div>
    <section class="care-plan-history" data-plan-past hidden>
      <header class="care-plan-heading"><h3>往周护理计划</h3>
        <button type="button" class="care-more" data-plan-back>返回本周</button>
      </header>
      <label class="skin-field" data-plan-week-field hidden>选择一周<select data-plan-past-week></select></label>
      <div data-plan-history-items></div>
    </section>
  </div>`;
  body.querySelector('[data-plan-period]').textContent = week.label;
  const form = body.querySelector('.care-plan-create');
  const taskInput = form.elements.task;
  const suggestion = form.elements.suggestion;
  const submit = form.querySelector('button');
  const list = body.querySelector('[data-plan-items]');
  const count = body.querySelector('[data-plan-count]');
  const tasks = new Map();
  let retry = null;

  function reportError(error) {
    if (!active()) return;
    if (!api.isLoggedIn()) onExpired();
    else status.textContent = api.friendly(error);
  }

  function updateCount() {
    const done = [...tasks.values()].filter(task => task.completed).length;
    count.textContent = tasks.size ? '本周事项 · ' + done + '/' + tasks.size + ' 已完成' : '本周事项';
    const progress = body.querySelector('progress');
    progress.hidden = !tasks.size;
    progress.max = tasks.size || 1;
    progress.value = done;
    if (!tasks.size) list.textContent = '这周还没有护理事项。';
  }

  function addRow(task) {
    if (tasks.has(task.id)) return;
    if (!tasks.size) list.replaceChildren();
    tasks.set(task.id, task);
    const editor = document.createElement('form');
    editor.className = 'care-plan-item';
    editor.innerHTML = `<fieldset>
      <label class="care-plan-check"><input type="checkbox" name="completed"><span></span></label>
      <details><summary></summary><label class="skin-field">执行备注<input name="note" maxlength="300" placeholder="例如：已完成，感觉还好"></label>
      <button class="care-more" type="submit">保存备注</button></details>
    </fieldset>`;
    const completed = editor.elements.completed;
    const note = editor.elements.note;
    completed.checked = task.completed;
    const summary = editor.querySelector('summary');
    note.value = task.note;
    summary.textContent = task.note || '添加备注';
    editor.querySelector('.care-plan-check span').textContent = task.text;
    editor.classList.toggle('is-completed', task.completed);
    if (task.assessment_id) {
      const sourceLink = document.createElement('a');
      sourceLink.textContent = '查看来源报告';
      sourceLink.href = reportUrl(task.assessment_id, 'plan');
      editor.append(sourceLink);
    }
    list.append(editor);

    async function persist() {
      const fields = editor.querySelector('fieldset');
      fields.disabled = true;
      try {
        const updated = await api.updateCareTask(task.id, {completed: completed.checked, note: note.value.trim()});
        if (!active()) return;
        tasks.set(task.id, updated);
        summary.textContent = updated.note || '添加备注';
        editor.querySelector('details').open = false;
        editor.classList.toggle('is-completed', updated.completed);
        status.textContent = '护理事项已更新。';
        updateCount();
      } catch (error) {
        completed.checked = tasks.get(task.id).completed;
        reportError(error);
      } finally {
        fields.disabled = false;
      }
    }
    completed.addEventListener('change', persist);
    editor.addEventListener('submit', event => {
      event.preventDefault();
      persist();
    });
  }

  setupPlanHistory(body, status, api, active, week.key, reportError, reportUrl, task => {
    addRow(task);
    updateCount();
  });

  async function loadCurrent() {
    status.textContent = '正在读取本周计划…';
    try {
      const plan = await api.weeklyCarePlan(week.key);
      if (!active()) return;
      plan.items.forEach(addRow);
      updateCount();
      submit.disabled = false;
      status.textContent = '';
    } catch (error) {
      reportError(error);
      if (!active() || !api.isLoggedIn()) return;
      const retryButton = document.createElement('button');
      retryButton.type = 'button';
      retryButton.className = 'care-more';
      retryButton.textContent = '重新读取计划';
      retryButton.onclick = loadCurrent;
      status.append(' ', retryButton);
    }
  }
  loadCurrent();

  if (sourceRecord) {
    const hint = body.querySelector('[data-plan-source-note]');
    hint.hidden = false;
    hint.textContent = '正在读取报告建议…';
    api.assessment(sourceRecord).then(report => {
      if (!active()) return;
      const advice = (report.suggestion || '').trim();
      if (report.is_demo || report.data_status === 'legacy_bad' || advice.length > 1500) {
        hint.textContent = '该报告的建议不可导入，可以自己填写事项。';
        return;
      }
      const lines = advice.split(/\r?\n/)
        .map(line => line.trim()).filter(line => line && !line.startsWith('#'))
        .map(line => line.replace(/^(?:[-*•]\s+|\d+[.)、]\s*)/, '').replace(/\*\*/g, '').trim());
      const options = [...new Set(lines.filter(Boolean))].slice(0, 8);
      for (const [index, text] of options.entries()) {
        const shortened = text.slice(0, 200);
        const item = new Option(shortened, String(index + 1));
        item.dataset.task = shortened;
        suggestion.add(item);
      }
      body.querySelector('[data-plan-source]').hidden = !options.length;
      hint.textContent = options.length ? '选中的建议会填入下方，可以先改成你愿意执行的事项。' : '这条报告暂无可选建议，可以自己填写事项。';
    }).catch(error => {
      if (active() && !api.isLoggedIn()) onExpired();
      else if (active()) hint.textContent = api.friendly(error);
    });
    suggestion.addEventListener('change', () => {
      if (suggestion.value) taskInput.value = suggestion.selectedOptions[0].dataset.task;
    });
  }

  form.addEventListener('submit', async event => {
    event.preventDefault();
    const text = taskInput.value.trim();
    if (!text) {
      status.textContent = '请先填写护理事项。';
      return;
    }
    const assessmentId = suggestion.value ? sourceRecord : null;
    const key = JSON.stringify([text, assessmentId]);
    if (retry?.key !== key) retry = {key, id: api.uuid()};
    submit.disabled = true;
    try {
      const task = await api.addCareTask({week_start: week.key, text, request_id: retry.id, assessment_id: assessmentId});
      if (!active()) return;
      addRow(task);
      updateCount();
      form.reset();
      form.closest('details').open = false;
      retry = null;
      status.textContent = '已添加到本周护理计划。';
    } catch (error) {
      reportError(error);
    } finally {
      submit.disabled = false;
    }
  });
}

function setupPlanHistory(body, status, api, active, currentWeek, reportError, reportUrl, onCopied) {
  const current = body.querySelector('[data-plan-current]');
  const past = body.querySelector('[data-plan-past]');
  const show = body.querySelector('[data-plan-history]');
  const back = body.querySelector('[data-plan-back]');
  const weekSelect = body.querySelector('[data-plan-past-week]');
  const field = body.querySelector('[data-plan-week-field]');
  const list = body.querySelector('[data-plan-history-items]');
  const copied = new Set();
  let generation = 0;

  function render(entries) {
    list.replaceChildren();
    if (!entries.length) list.textContent = '这一周没有护理事项。';
    for (const task of entries) {
      const item = document.createElement('article');
      item.className = 'care-history-item';
      const title = document.createElement('h4');
      title.textContent = task.text;
      const detail = document.createElement('p');
      detail.textContent = (task.completed ? '已完成' : '未完成') + (task.note ? ' · ' + task.note : '');
      const actions = document.createElement('div');
      actions.className = 'care-history-actions';
      if (task.assessment_id) {
        const report = document.createElement('a');
        report.textContent = '查看来源报告';
        report.href = reportUrl(task.assessment_id, 'plan');
        actions.append(report);
      }
      const copy = document.createElement('button');
      copy.type = 'button';
      copy.className = 'care-more';
      copy.disabled = copied.has(task.id);
      copy.textContent = copy.disabled ? '已复制到本周' : '复制到本周';
      copy.addEventListener('click', async () => {
        copy.disabled = true;
        try {
          const result = await api.copyCareTask(task.id, currentWeek);
          if (!active()) return;
          copied.add(task.id);
          onCopied(result.task);
          copy.textContent = '已复制到本周';
          status.textContent = result.created ? '已复制到本周，往周的记录和备注已保留。' : '这项已在本周计划里。';
        } catch (error) {
          copy.disabled = false;
          reportError(error);
        }
      });
      actions.append(copy);
      item.append(title, detail, actions);
      list.append(item);
    }
  }

  async function loadWeek() {
    const request = ++generation;
    list.textContent = '正在读取往周计划…';
    status.textContent = '';
    try {
      const result = await api.weeklyCarePlan(weekSelect.value);
      if (active() && request === generation) render(result.items);
    } catch (error) {
      if (active() && request === generation) {
        list.textContent = '';
        reportError(error);
      }
    }
  }

  show.addEventListener('click', async () => {
    const request = ++generation;
    current.hidden = true;
    past.hidden = false;
    back.focus();
    field.hidden = true;
    status.textContent = '';
    list.textContent = '正在读取往周计划…';
    try {
      const result = await api.pastCareWeeks(currentWeek);
      if (!active() || request !== generation) return;
      if (!result.weeks.length) {
        list.textContent = '还没有往周的护理计划。';
        return;
      }
      weekSelect.replaceChildren(...result.weeks.map(week => new Option(SkinCare.careWeekLabel(new Date(week + 'T00:00:00'), true), week)));
      field.hidden = false;
      loadWeek();
    } catch (error) {
      if (active() && request === generation) {
        list.textContent = '';
        reportError(error);
      }
    }
  });
  back.addEventListener('click', () => {
    generation++;
    past.hidden = true;
    current.hidden = false;
    status.textContent = '';
    show.focus();
  });
  weekSelect.addEventListener('change', loadWeek);
}
