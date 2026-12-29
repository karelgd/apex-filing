(() => {
  const select = document.getElementById('preview-page');
  const image = document.getElementById('managed-page-image');
  const status = document.getElementById('preview-status');
  const retry = document.getElementById('preview-retry');
  const scroll = image.parentElement;
  const pages = new Map();
  let request = 0;

  function loadPage(number) {
    if (!pages.has(number)) {
      const url = image.dataset.pageUrl.replace(/filled-page\/\d+\.png/, `filled-page/${number}.png`);
      const promise = fetch(url, {cache: 'no-store'}).then(async (response) => {
        if (!response.ok || !response.headers.get('Content-Type')?.startsWith('image/png')) throw new Error('Preview unavailable');
        return URL.createObjectURL(await response.blob());
      }).catch((error) => { pages.delete(number); throw error; });
      pages.set(number, promise);
    }
    return pages.get(number);
  }

  async function showPage() {
    const selected = Number(select.value);
    const token = ++request;
    image.hidden = true;
    status.hidden = false;
    retry.hidden = true;
    status.querySelector('span').textContent = `Loading page ${selected}...`;
    scroll.setAttribute('aria-busy', 'true');
    try {
      const url = await loadPage(selected);
      if (token !== request) return;
      image.src = url;
      await image.decode();
      if (token !== request) return;
      image.alt = `Filled ${image.dataset.formName || 'I-589'} page ${selected}`;
      image.hidden = false;
      status.hidden = true;
      scroll.scrollTop = 0;
      if (selected < select.options.length) loadPage(selected + 1).catch(() => {});
    } catch (error) {
      if (token !== request) return;
      const failed = pages.get(selected);
      pages.delete(selected);
      if (failed) failed.then(URL.revokeObjectURL).catch(() => {});
      status.querySelector('span').textContent = 'This preview could not load.';
      retry.hidden = false;
    } finally {
      if (token === request) scroll.setAttribute('aria-busy', 'false');
    }
  }
  select.addEventListener('change', showPage);
  retry.addEventListener('click', showPage);
  function clearPages() {
    request++;
    pages.forEach((promise) => promise.then(URL.revokeObjectURL).catch(() => {}));
    pages.clear();
  }
  document.querySelector('.managed-review form').addEventListener('submit', clearPages);
  window.addEventListener('pagehide', clearPages);
  window.addEventListener('pageshow', (event) => { if (event.persisted) showPage(); });
  showPage();
})();
