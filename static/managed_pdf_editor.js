(() => {
  'use strict';
  const data = JSON.parse(document.getElementById('pdf-editor-data').textContent);
  const form = document.getElementById('pdf-review-form');
  const sheet = document.getElementById('pdf-sheet');
  const workspace = document.getElementById('pdf-workspace');
  const image = document.getElementById('managed-page-image');
  const layer = document.getElementById('pdf-fields');
  const selector = document.getElementById('preview-page');
  const status = document.getElementById('pdf-load-status');
  const saveStatus = document.getElementById('pdf-save-status');
  const originals = new Map(data.fields.map(f => [f.name, f.value]));
  const values = new Map(originals);
  const history = [], future = [], changes = {};
  const cache = new Map(), pending = new Map();
  let page = 1, scale = 1, request = 0, dirty = false, submitting = false;
  let dialogField;
  const answerDialog = document.getElementById('pdf-answer-dialog');
  const answerText = document.getElementById('pdf-answer-text');
  const translationDialog = document.getElementById('pdf-translation-dialog');
  function setValue(name, value, remember = true) {
    const before = values.get(name);
    if (value === before) return;
    if (remember) { history.push({name, before, after: value}); future.length = 0; }
    values.set(name, value);
    if (value === originals.get(name)) delete changes[name]; else changes[name] = value;
    dirty = true;
    saveStatus.textContent = 'Unsaved changes';
    document.getElementById('pdf-changes').value = JSON.stringify(changes);
    syncControls();
  }
  function syncControls() {
    for (const input of layer.children) {
      const value = values.get(input.dataset.name);
      if (input.type === 'checkbox') input.checked = value.replace(/^\//,'') === input.dataset.on;
      else if (input !== document.activeElement) input.value = value;
      input.classList.toggle('changed', Object.hasOwn(changes, input.dataset.name));
    }
    document.getElementById('pdf-undo').disabled = !history.length;
    document.getElementById('pdf-redo').disabled = !future.length;
  }
  function drawFields() {
    layer.replaceChildren();
    for (const field of data.fields.filter(f => f.page === page)) {
      const input = document.createElement(field.multiline ? 'textarea' : 'input');
      if (!field.multiline) input.type = field.kind === 'checkbox' ? 'checkbox' : 'text';
      input.className = 'pdf-field';
      input.dataset.name = field.name;
      input.dataset.on = field.on || '';
      input.setAttribute('aria-label', field.label);
      input.title = field.label;
      input.autocomplete = 'off'; input.spellcheck = false;
      if (field.maxlen) input.maxLength = field.maxlen;
      const [x0,y0,x1,y1] = field.rect;
      Object.assign(input.style, {left: `${100*x0/field.width}%`, top: `${100*y0/field.height}%`,
        width: `${100*(x1-x0)/field.width}%`, height: `${100*(y1-y0)/field.height}%`,
        fontSize: `${Math.min(field.font || 9, (y1-y0)*.72)*scale}px`});
      if (field.comb && field.maxlen) {
        input.classList.add('comb');
        const cell = (x1-x0)/field.maxlen*scale;
        input.style.letterSpacing = `${Math.max(0,cell-6*scale)}px`;
        input.style.textIndent = `${Math.max(0,(cell-6*scale)/2)}px`;
      }
      input.addEventListener('input', () => setValue(field.name,
        field.kind === 'checkbox' ? (input.checked ? field.on : 'Off') : input.value));
      if (field.multiline) input.addEventListener('dblclick', () => {
        dialogField = field;
        document.getElementById('pdf-answer-label').textContent = field.label;
        answerText.value = values.get(field.name);
        answerText.maxLength = field.maxlen || 30000;
        answerDialog.showModal(); answerText.focus();
      });
      layer.append(input);
    }
    syncControls();
  }
  function resize() {
    const size = data.pages[page-1];
    sheet.style.width = `${size.width*scale}px`; sheet.style.height = `${size.height*scale}px`;
    document.getElementById('pdf-zoom').textContent = `${Math.round(scale*100)}%`;
    drawFields();
  }
  function url(number) { return image.dataset.pageUrl.replace(/filled-page\/\d+\.png/, `filled-page/${number}.png`); }
  async function fetchPage(number) {
    if (cache.has(number)) return cache.get(number);
    if (pending.has(number)) return pending.get(number);
    const promise = (async () => {
      const response = await fetch(url(number), {cache:'no-store'});
      if (!response.ok) throw new Error('Could not load PDF page.');
      const object = URL.createObjectURL(await response.blob());
      cache.set(number, object); return object;
    })().finally(() => pending.delete(number));
    pending.set(number,promise); return promise;
  }
  async function show(number) {
    page = Math.max(1,Math.min(data.pages.length,number)); selector.value = String(page);
    const current = ++request, target = page;
    sheet.hidden = true; status.hidden = false; status.textContent = `Loading page ${page}...`;
    document.getElementById('pdf-previous').disabled = page === 1;
    document.getElementById('pdf-next').disabled = page === data.pages.length;
    try {
      const source = await fetchPage(target);
      if (current !== request) return;
      image.src = source; await image.decode();
      if (current !== request) return;
      resize(); sheet.hidden = false; status.hidden = true; workspace.scrollTop = 0;
      if (target < data.pages.length) fetchPage(target+1).catch(() => {});
    } catch (error) {
      if (current !== request) return;
      status.textContent = 'Page could not load. ';
      const retry = document.createElement('button'); retry.type = 'button'; retry.textContent = 'Retry'; retry.onclick = () => show(target); status.append(retry);
    }
  }
  selector.onchange = () => show(Number(selector.value));
  document.getElementById('pdf-previous').onclick = () => show(page-1);
  document.getElementById('pdf-next').onclick = () => show(page+1);
  document.getElementById('pdf-zoom-in').onclick = () => { scale = Math.min(2.5,scale+.2); resize(); };
  document.getElementById('pdf-zoom-out').onclick = () => { scale = Math.max(.4,scale-.2); resize(); };
  document.getElementById('pdf-fit').onclick = () => { scale = Math.max(.4,Math.min(2.5,(workspace.clientWidth-48)/data.pages[page-1].width)); resize(); };
  document.getElementById('pdf-undo').onclick = () => { const edit=history.pop(); if(edit){future.push(edit);setValue(edit.name,edit.before,false);} };
  document.getElementById('pdf-redo').onclick = () => { const edit=future.pop(); if(edit){history.push(edit);setValue(edit.name,edit.after,false);} };
  document.getElementById('pdf-reset-button').onclick = () => {
    if (!confirm('Discard all saved and unsaved PDF corrections and restore the questionnaire-generated document? Client responses will not be changed.')) return;
    document.getElementById('pdf-reset').value='1';
    document.getElementById('pdf-changes').value='{}';
    form.requestSubmit(form.querySelector('button[type=submit]'));
  };
  document.getElementById('pdf-answer-close').onclick = () => answerDialog.close();
  document.getElementById('pdf-answer-apply').onclick = () => {setValue(dialogField.name,answerText.value);answerDialog.close();};
  document.getElementById('pdf-translations')?.addEventListener('click', () => translationDialog.showModal());
  for (const id of ['pdf-translation-close','pdf-translation-done']) document.getElementById(id).onclick = () => translationDialog.close();
  for (const input of translationDialog.querySelectorAll('input:not([type=hidden]),textarea')) input.addEventListener('input', () => {dirty=true;saveStatus.textContent='Unsaved changes';});
  form.addEventListener('submit', async event => {
    event.preventDefault();
    if (event.submitter?.getAttribute('formaction')) {
      const confirmation = form.querySelector('[name=review_confirmed]');
      if (confirmation && !confirmation.checked) {
        event.preventDefault(); confirmation.focus();
        confirmation.setCustomValidity('Confirm the document review before downloading.'); confirmation.reportValidity();
        confirmation.addEventListener('change',()=>confirmation.setCustomValidity(''),{once:true}); return;
      }
    }
    const button = event.submitter;
    if (submitting) return;
    submitting=true;
    saveStatus.textContent='Saving...';
    try {
      const response = await fetch(button?.getAttribute('formaction') || location.href,
        {method:'POST',body:new FormData(form),cache:'no-store',headers:{Accept:'application/json'}});
      if (!response.ok) {
        const document = new DOMParser().parseFromString(await response.text(),'text/html');
        const message=document.querySelector('.alert-danger')?.textContent || document.querySelector('p')?.textContent || 'The document could not be saved.';
        throw new Error(message.trim());
      }
      if (response.headers.get('content-type')?.includes('application/pdf')) {
        const object=URL.createObjectURL(await response.blob());
        const link=document.createElement('a');link.href=object;link.download='Reviewed-form.pdf';link.click();
        setTimeout(()=>URL.revokeObjectURL(object),60000);
      }
      dirty=false;
      location.reload();
    } catch(error) {
      submitting=false;
      saveStatus.textContent='Not saved';
      status.hidden=false;status.textContent=error.message;status.setAttribute('role','alert');
      status.scrollIntoView({block:'nearest'});
    }
  });
  window.addEventListener('beforeunload', event => {if(dirty&&!submitting){event.preventDefault();event.returnValue='';}});
  window.addEventListener('pagehide',()=>{for(const object of cache.values())URL.revokeObjectURL(object);});
  scale = Math.max(.4,Math.min(1.5,(workspace.clientWidth-48)/data.pages[0].width));
  show(1);
})();
