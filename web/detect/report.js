/* Keep the upload panel focused on opening the saved analysis report. */
(function () {
  'use strict';

  function render(box, payload, { imageUrl } = {}) {
    const title = document.createElement('div');
    title.className = 'detect-report-title';
    if (imageUrl) {
      const photo = document.createElement('figure');
      photo.className = 'detect-photo';
      const img = document.createElement('img');
      img.src = imageUrl;
      img.alt = '本次检测照片';
      photo.append(img);
      title.append(photo);
    }
    const content = document.createElement('div');
    const heading = document.createElement('h3');
    heading.textContent = '分析完成';
    const link = document.createElement('a');
    link.className = 'detect-report-open';
    link.href = window.SkinIsland.detectApi.reportUrl(payload.id);
    link.textContent = '打开分析报告';
    content.append(heading, link);
    title.append(content);
    box.replaceChildren(title);
    return box;
  }

  window.SkinIsland = window.SkinIsland || {};
  window.SkinIsland.report = { render };
})();
