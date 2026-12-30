(() => {
  const status = document.getElementById('translation-status');
  const form = document.querySelector('.managed-review form');
  const text = status.querySelector('span');
  const button = status.querySelector('button');
  let dirty = false;
  form.addEventListener('input', () => { dirty = true; });
  const messages = {
    complete: 'English drafts are ready. Compare them with the originals before generating the PDF.',
    consent: 'Automatic translation requires the client\'s permission. Staff may enter English translations manually.',
    configuration: 'Translation is not activated: an OpenAI API key must be configured. Staff may translate manually.',
    budget: 'The $5 monthly translation allowance has been reached or cannot cover this request. Staff may translate manually.',
    too_large: 'These answers exceed the automatic translation limit. Staff must translate them manually.',
    pending: 'Translation is already processing. Reload this review shortly to check its status.',
    changed: 'The client\'s answers changed during translation. Reload this review to translate the current answers.',
    failed: 'Automatic translation did not complete. Originals are preserved. You may retry or enter English manually.',
    disabled: 'Automatic translation is disabled.'
  };
  async function translate(retry) {
    if (form.id === 'pdf-review-form') form.inert = true;
    button.hidden = true;
    text.textContent = 'Preparing English translations...';
    try {
      const data = new FormData();
      data.set('csrf_token', form.querySelector('[name="csrf_token"]').value);
      if (retry) data.set('retry', '1');
      const response = await fetch(status.dataset.url, {method: 'POST', body: data, cache: 'no-store'});
      if (!response.ok) throw new Error('Translation unavailable');
      const result = await response.json();
      if (result.count > 0) {
        if (!dirty) { location.reload(); return; }
        text.textContent = 'Translations are ready. Save your current edits, then reload this review.';
      } else text.textContent = messages[result.state] || messages.failed;
      if (result.state === 'failed') {
        button.hidden = false;
        button.onclick = () => translate(true);
      }
    } catch (error) {
      text.textContent = messages.failed;
      button.hidden = false;
      button.onclick = () => translate(true);
    } finally {
      if (form.id === 'pdf-review-form') form.inert = false;
    }
  }
  translate(false);
})();
