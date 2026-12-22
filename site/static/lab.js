const form = document.querySelector('.filters');
if (form) {
  const rows = document.querySelectorAll('[data-row]');
  const filters = form.querySelectorAll('select');
  function update() {
    let count = 0;
    for (const row of rows) {
      let visible = true;
      for (const filter of filters) {
        if (filter.value && filter.value !== row.dataset[filter.name]) {
          visible = false;
          break;
        }
      }
      row.hidden = !visible;
      if (visible) count++;
    }
    form.querySelector('output').value = `${count} / ${rows.length}`;
  }
  form.addEventListener('change', update);
  form.addEventListener('reset', () => queueMicrotask(update));
  form.hidden = false;
  update();
}

const clips = document.querySelector('.clips');
if (clips) {
  const player = document.querySelector('video');
  const monitor = document.querySelector('#preview');
  const title = monitor.querySelector('h2');
  const direct = monitor.querySelector('#direct');
  const error = monitor.querySelector('#unsupported');
  const toast = document.querySelector('.toast');
  let timeout;
  for (const button of clips.querySelectorAll('button')) button.hidden = false;
  monitor.hidden = false;
  player.addEventListener('error', () => { error.hidden = false; });
  clips.addEventListener('click', async event => {
    const button = event.target.closest('button');
    if (!button) return;
    const item = button.closest('li');
    const url = item.querySelector('a').href;
    if (button.hasAttribute('data-copy')) {
      try {
        await navigator.clipboard.writeText(button.dataset.copy);
        toast.textContent = toast.dataset.success;
      } catch {
        toast.textContent = toast.dataset.error;
      }
      clearTimeout(timeout);
      timeout = setTimeout(() => { toast.textContent = ''; }, 3500);
      return;
    }
    title.textContent = item.querySelector('b').textContent;
    title.focus();
    direct.href = url;
    direct.hidden = false;
    error.hidden = true;
    player.src = url;
    player.play().catch(reason => {
      if (reason.name === 'NotSupportedError') error.hidden = false;
    });
  });
}
