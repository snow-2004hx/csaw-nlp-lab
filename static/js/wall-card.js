// 交流墙卡片：长正文就地展开 / 收起（仅列表页，详情页本就展示全文）
(function () {
  document.addEventListener('click', function (event) {
    var btn = event.target.closest('.wall-desc-toggle');
    if (!btn) return;
    // 按钮位于卡片整条链接内，阻止冒泡，避免点击时跳转帖子详情
    event.preventDefault();
    event.stopPropagation();
    var desc = btn.parentElement.querySelector('.wall-card-desc');
    if (!desc) return;

    if (desc.classList.contains('is-open')) {
      desc.classList.remove('is-open');
      desc.textContent = desc.dataset.collapsed || desc.textContent;
      btn.textContent = '展开全文';
    } else {
      if (!desc.dataset.collapsed) desc.dataset.collapsed = desc.textContent;
      desc.textContent = desc.dataset.full;
      desc.classList.add('is-open');
      btn.textContent = '收起';
    }
  });
})();
