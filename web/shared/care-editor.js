'use strict';

function setupDiaryEditor(form, status, api, active, save, saved, careIcon = () => '') {
  form.querySelector('[data-photo-controls]').innerHTML = `<fieldset class="care-photo-picker">
        <legend>日记图片</legend>
        <div class="care-photo-tools"><button type="button" class="care-more" data-local-photo>${careIcon('photo')}从电脑选择</button>
          <input type="file" name="photo" accept="image/jpeg,image/png" hidden>
          <button class="care-more" data-pick-record type="button">${careIcon('profile')}从检测记录选图</button></div>
        <p class="skin-session-note">可添加一张 JPG 或 PNG 图片，最大 8 MB。纯文字最多 500 字，配图最多 300 字。</p>
        <label class="skin-field" data-record-select hidden>检测照片<select name="assessment"><option value="">选择一条记录</option></select></label>
        <img class="care-diary-photo" data-photo-preview alt="选中的日记图片" hidden>
        <button class="care-more" data-clear-photo type="button" hidden>取消图片</button>
      </fieldset>`;
  let draft = null;
  form.addEventListener('reset', () => {
    draft = null;
    resetPreview();
    clear.hidden = true;
  });
  const photo = form.elements.photo;
  form.querySelector('[data-local-photo]').onclick = () => photo.click();
  const assessment = form.elements.assessment;
  const preview = form.querySelector('[data-photo-preview]');
  const picker = form.querySelector('[data-pick-record]');
  const clear = form.querySelector('[data-clear-photo]');
  let reportPage = 0;
  let selection = 0;

  function resetPreview() {
    preview.hidden = true;
    preview.removeAttribute('src');
    clear.hidden = !photo.files.length && !assessment.value;
    return ++selection;
  }

  picker.addEventListener('click', async () => {
    picker.disabled = true;
    try {
      const records = await api.history(reportPage + 1, 20);
      if (!active()) return;
      for (const record of records.items.filter(item => item.image_path)) {
        assessment.add(new Option(record.create_time + ' · 记录 #' + record.id, record.id));
      }
      reportPage = records.page;
      const hasMore = reportPage * records.size < records.total;
      picker.textContent = '查看更多检测照片';
      picker.hidden = !hasMore;
      form.querySelector('[data-record-select]').hidden = assessment.options.length < 2;
      if (assessment.options.length < 2 && !hasMore) status.textContent = '你的检测记录中暂无照片。';
    } catch (error) {
      if (active()) status.textContent = api.friendly(error);
    } finally {
      picker.disabled = false;
    }
  });
  photo.addEventListener('change', () => {
    if (!photo.files.length) return;
    assessment.value = '';
    const current = resetPreview();
    const file = photo.files[0];
    if (!['image/jpeg','image/png'].includes(file.type)) {
      photo.value = '';
      resetPreview();
      status.textContent = '请选择 JPG 或 PNG 图片。';
      return;
    }
    if (file.size > 8 * 1024 * 1024) {
      photo.value = '';
      resetPreview();
      status.textContent = '请选择 8 MB 以内的图片。';
      return;
    }
    status.textContent = '';
    const reader = new FileReader();
    reader.onload = () => {
      if (!active() || current !== selection) return;
      preview.src = reader.result;
      preview.hidden = false;
    };
    reader.readAsDataURL(file);
  });
  assessment.addEventListener('change', async () => {
    photo.value = '';
    const current = resetPreview();
    if (!assessment.value) return;
    try {
      const image = await api.imageUrl(assessment.value);
      if (!active() || current !== selection) return;
      preview.src = image;
      preview.hidden = false;
      status.textContent = '';
    } catch {
      if (!active() || current !== selection) return;
      assessment.value = '';
      resetPreview();
      status.textContent = '这条检测记录的照片不可用，请换一张。';
    }
  });
  clear.addEventListener('click', () => {
    photo.value = '';
    assessment.value = '';
    resetPreview();
  });

  form.addEventListener('submit', event => {
    event.preventDefault();
    const feelings = [...form.querySelectorAll('[name="feeling"]:checked')].map(input => input.value);
    const note = form.elements.note.value.trim();
    const file = photo.files[0];
    const assessmentId = assessment.value ? Number(assessment.value) : null;
    if (!feelings.length && !note && !file && !assessmentId) {
      status.textContent = '请选择感受、填写备注或添加图片。';
      return;
    }
    // Only the legacy text endpoint supports up to 500 characters.
    if (note.length > 300) {
      if (file || assessmentId) {
        status.textContent = '图片日记的备注最多 300 字，请缩短备注或取消图片。';
        return;
      }
      save(form.querySelector('[type=submit]'), () => api.addCareEntry({feelings, note}), saved);
      return;
    }
    const key = JSON.stringify([feelings, note, selection]);
    if (draft?.key !== key) draft = {key, requestId: api.uuid()};
    save(form.querySelector('[type=submit]'),
      () => api.addCottageEntry({feelings, note, assessment_id: assessmentId, request_id: draft.requestId}, file), saved);
  });
}
