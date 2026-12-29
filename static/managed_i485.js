(() => {
  const form = document.getElementById('i485-intake');
  if (!form) return;
  JSON.parse(document.getElementById('i485-missing-ids').textContent).forEach(id => {
    const input = document.getElementById(`answer-${id}`);
    if (!input) return;
    input.classList.add('is-invalid');
    input.setAttribute('aria-invalid', 'true');
    input.addEventListener('input', () => {
      if (input.value.trim()) {
        input.classList.remove('is-invalid');
        input.removeAttribute('aria-invalid');
      }
    });
  });
  function update() {
    const values = {...JSON.parse(document.getElementById('i485-saved-values').textContent), ...Object.fromEntries([...form.querySelectorAll('[data-key]')].map(el => [el.dataset.key, el.value]))};
    form.querySelectorAll('[data-i485-when]').forEach(el => {
      const active = Object.entries(JSON.parse(el.dataset.i485When)).every(([key, condition]) => {
        const value = values[key] || '';
        return typeof condition === 'object' && !Array.isArray(condition)
          ? /^\d+$/.test(value) && Number(value) >= condition.at_least
          : (Array.isArray(condition) ? condition : [condition]).includes(value);
      });
      el.hidden = !active;
      el.querySelectorAll('input,select,textarea').forEach(input => { input.disabled = !active; });
    });
  }
  form.addEventListener('change', update);
  update();
  document.querySelectorAll('.managed-question-link').forEach(link => link.addEventListener('click', event => {
    if (!form.querySelector('[data-key]')) return;
    event.preventDefault();
    document.getElementById('i485-jump').value = new URL(link.href).searchParams.get('q');
    document.getElementById('i485-jump-submit').click();
  }));
})();
