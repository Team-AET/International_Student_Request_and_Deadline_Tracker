document.querySelector('.reveal')?.addEventListener('click', event => {
  const input = document.getElementById('password');
  input.type = input.type === 'password' ? 'text' : 'password';
  event.target.textContent = input.type === 'text' ? 'Hide password' : 'Show password';
});
document.querySelectorAll('[data-confirm]').forEach(el => {
  el.addEventListener(el.tagName === 'FORM' ? 'submit' : 'click', event => {
    if (!confirm(el.dataset.confirm)) event.preventDefault();
  });
});
document.querySelectorAll('[data-date-pickers] input:is([type="date"], [type="month"])').forEach(input => {
  if (!input.showPicker || input.readOnly || input.disabled) return;
  input.addEventListener('click', event => {
    if (!event.isTrusted) return;
    try {
      input.showPicker();
    } catch {
      // Keep the native calendar button and keyboard input available.
    }
  });
});

// Local pagination preserves all server-side filters and form bindings.
document.querySelectorAll('table tbody').forEach(body => {
  const rows = Array.from(body.rows);
  if (rows.length <= 12) return;
  const controls = document.createElement('div');
  controls.className = 'actions';
  const previous = document.createElement('button');
  const next = document.createElement('button');
  const counter = document.createElement('span');
  previous.type = next.type = 'button';
  previous.className = next.className = 'btn btn-secondary';
  previous.textContent = 'Previous page';
  next.textContent = 'Next page';
  controls.append(previous, counter, next);
  body.closest('.table-wrap').after(controls);
  let page = 0;
  function show() {
    rows.forEach((row, index) => { row.hidden = Math.floor(index / 12) !== page; });
    counter.textContent = (page + 1) + ' / ' + Math.ceil(rows.length / 12);
    previous.disabled = page === 0;
    next.disabled = (page + 1) * 12 >= rows.length;
  }
  previous.onclick = () => { page--; show(); };
  next.onclick = () => { page++; show(); };
  show();
});
