(() => {
  const motionTab = document.getElementById('motion-tab');
  const instructionTab = document.getElementById('instructions-tab');
  const image = document.getElementById('instruction-preview');
  const status = document.getElementById('instruction-preview-status');
  const page = document.getElementById('instruction-page');
  let request = 0;
  let started = false;
  function loadPage() {
    started = true;
    const token = ++request;
    const number = page.value;
    const next = new Image();
    image.hidden = true;
    image.style.display = 'none';
    status.hidden = false;
    status.textContent = 'Loading preview...';
    next.onload = () => {
      if (token !== request) return;
      image.src = next.src;
      image.alt = `Instructions page ${number}`;
      image.hidden = false;
      image.style.display = 'block';
      status.hidden = true;
    };
    next.onerror = () => {
      if (token === request) { started = false; status.textContent = 'Preview could not load. Reopen the tab or use Open PDF.'; }
    };
    next.src = image.dataset.src.replace(/page\/\d+\.png/, `page/${number}.png`);
  }
  function select(instructions) {
    [motionTab, instructionTab].forEach((tab, index) => {
      const active = instructions === Boolean(index);
      tab.classList.toggle('active', active);
      tab.setAttribute('aria-selected', String(active));
      tab.tabIndex = active ? 0 : -1;
      document.getElementById(tab.getAttribute('aria-controls')).hidden = !active;
    });
    if (instructions && image && !started) loadPage();
  }
  motionTab.addEventListener('click', () => select(false));
  instructionTab.addEventListener('click', () => select(true));
  [motionTab, instructionTab].forEach(tab => tab.addEventListener('keydown', event => {
    if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
    event.preventDefault();
    const instructions = tab === motionTab;
    select(instructions);
    (instructions ? instructionTab : motionTab).focus();
  }));
  page?.addEventListener('change', loadPage);
  select(new URL(location.href).searchParams.get('tab') === 'instructions');
})();
