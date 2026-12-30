(() => {
  'use strict';
  const data = JSON.parse(document.getElementById('pdf-editor-data').textContent);
  const form = document.getElementById('pdf-review-form');
  const workspace = document.getElementById('pdf-workspace');
  const pages = document.getElementById('pdf-pages');
  const status = document.getElementById('pdf-load-status');
  const saveStatus = document.getElementById('pdf-save-status');
  const originals = new Map(data.fields.map(f => [f.name, f.value]));
  const values = new Map(originals);
  const history = [], future = [], changes = {};
  const cache = new Map(), controls = new Map(), queue = [], views = [];
  const fieldsByPage = new Map();
  for (const field of data.fields) {
    if (!fieldsByPage.has(field.page)) fieldsByPage.set(field.page, []);
    fieldsByPage.get(field.page).push(field);
  }
  const positionKey = `pdf-review-position:${location.pathname}`;
  let page = 1, scale = 1, activeLoads = 0, scrollFrame = 0, dirty = false, submitting = false;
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
    for (const input of controls.keys()) {
      const value = values.get(input.dataset.name);
      if (input.type === 'checkbox') input.checked = value.replace(/^\//,'') === input.dataset.on;
      else if (input !== document.activeElement) input.value = value;
      input.classList.toggle('changed', Object.hasOwn(changes, input.dataset.name));
    }
    document.getElementById('pdf-undo').disabled = !history.length;
    document.getElementById('pdf-redo').disabled = !future.length;
  }
  function positionField(input, field) {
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
  }
  function drawFields(view) {
    for (const field of fieldsByPage.get(view.number) || []) {
      const input = document.createElement(field.multiline ? 'textarea' : 'input');
      if (!field.multiline) input.type = field.kind === 'checkbox' ? 'checkbox' : 'text';
      input.className = 'pdf-field';
      input.dataset.name = field.name;
      input.dataset.on = field.on || '';
      input.setAttribute('aria-label', field.label);
      input.title = field.label;
      input.autocomplete = 'off'; input.spellcheck = false;
      if (field.maxlen) input.maxLength = field.maxlen;
      positionField(input, field);
      input.addEventListener('input', () => setValue(field.name,
        field.kind === 'checkbox' ? (input.checked ? field.on : 'Off') : input.value));
      if (field.multiline) input.addEventListener('dblclick', () => {
        dialogField = field;
        document.getElementById('pdf-answer-label').textContent = field.label;
        answerText.value = values.get(field.name);
        answerText.maxLength = field.maxlen || 30000;
        answerDialog.showModal(); answerText.focus();
      });
      controls.set(input, field);
      view.layer.append(input);
    }
    syncControls();
  }
  function resize(nextScale = scale) {
    const anchor = views[page-1];
    const offset = anchor ? (workspace.getBoundingClientRect().top-anchor.sheet.getBoundingClientRect().top)/scale : 0;
    scale = nextScale;
    for (const view of views) {
      view.sheet.style.width = `${view.size.width*scale}px`;
      view.sheet.style.height = `${view.size.height*scale}px`;
    }
    for (const [input,field] of controls) positionField(input,field);
    document.getElementById('pdf-zoom').textContent = `${Math.round(scale*100)}%`;
    if (anchor) workspace.scrollTop += anchor.sheet.getBoundingClientRect().top-workspace.getBoundingClientRect().top+offset*scale;
    updatePosition();
  }
  function updatePosition() {
    const top = workspace.getBoundingClientRect().top + Math.min(150,workspace.clientHeight/3);
    page = views.find(view => view.sheet.getBoundingClientRect().bottom > top)?.number || views.length;
    document.getElementById('pdf-page-position').textContent = `Page ${page} of ${views.length}`;
  }
  async function loadPage(view) {
    view.state = 'loading'; activeLoads++;
    try {
      const url = workspace.dataset.pageUrl.replace(/filled-page\/\d+\.png/, `filled-page/${view.number}.png`);
      const response = await fetch(url,{cache:'no-store'});
      if (!response.ok) throw new Error('Could not load PDF page.');
      const object = URL.createObjectURL(await response.blob());
      cache.set(view.number,object); view.image.src = object;
      await view.image.decode();
      drawFields(view); view.sheet.classList.add('loaded'); view.status.hidden=true; view.state='loaded';
    } catch (error) {
      const object=cache.get(view.number); if(object) URL.revokeObjectURL(object); cache.delete(view.number);
      view.state='failed'; view.status.textContent=`Page ${view.number} could not load.`;
      const retry=document.createElement('button'); retry.type='button'; retry.textContent='Retry';
      retry.onclick=()=>{view.status.textContent=`Loading page ${view.number}...`; enqueue(view);}; view.status.append(retry);
    } finally {
      activeLoads--; pump();
    }
  }
  function pump() {
    queue.sort((a,b)=>Math.abs(a.number-page)-Math.abs(b.number-page));
    while(activeLoads<2 && queue.length) loadPage(queue.shift());
  }
  function enqueue(view) {
    if (!view || ['queued','loading','loaded'].includes(view.state)) return;
    view.state='queued'; queue.push(view); pump();
  }
  workspace.addEventListener('scroll',()=>{
    if (scrollFrame) return;
    scrollFrame=requestAnimationFrame(()=>{scrollFrame=0;updatePosition();});
  },{passive:true});
  document.getElementById('pdf-zoom-in').onclick = () => resize(Math.min(2.5,scale+.2));
  document.getElementById('pdf-zoom-out').onclick = () => resize(Math.max(.4,scale-.2));
  document.getElementById('pdf-fit').onclick = () => resize(Math.max(.4,Math.min(2.5,(workspace.clientWidth-48)/Math.max(...data.pages.map(p=>p.width)))));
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
        const link=document.createElement('a');link.href=object;link.download=form.dataset.downloadName;link.click();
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
  window.addEventListener('pagehide',()=>{
    try {sessionStorage.setItem(positionKey,JSON.stringify({scale,top:workspace.scrollTop,left:workspace.scrollLeft}));} catch {}
    for(const object of cache.values())URL.revokeObjectURL(object);
  });
  scale = Math.max(.4,Math.min(1.5,(workspace.clientWidth-48)/data.pages[0].width));
  let restored;
  try {restored=JSON.parse(sessionStorage.getItem(positionKey));} catch {}
  if(restored && Number.isFinite(restored.scale)) scale=Math.max(.4,Math.min(2.5,restored.scale));
  for (const [index,size] of data.pages.entries()) {
    const number=index+1, sheet=document.createElement('section'), image=document.createElement('img');
    const layer=document.createElement('div'), loading=document.createElement('div');
    sheet.className='pdf-sheet'; sheet.dataset.page=number; sheet.setAttribute('aria-label',`PDF page ${number}`);
    image.className='pdf-page-image'; image.alt=`PDF page ${number}`;
    layer.className='pdf-fields'; loading.className='pdf-page-status'; loading.setAttribute('role','status');
    loading.textContent=`Loading page ${number}...`; sheet.append(image,layer,loading); pages.append(sheet);
    views.push({number,size,sheet,image,layer,status:loading,state:'idle'});
  }
  resize();
  if(restored) {workspace.scrollTop=Number(restored.top)||0;workspace.scrollLeft=Number(restored.left)||0;updatePosition();}
  const observer=new IntersectionObserver(entries=>{
    for(const entry of entries) if(entry.isIntersecting) enqueue(views[Number(entry.target.dataset.page)-1]);
  },{root:workspace,rootMargin:'900px 0px'});
  for(const view of views) observer.observe(view.sheet);
  enqueue(views[page-1]);
})();
