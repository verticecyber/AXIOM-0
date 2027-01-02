const copyFeedback = new WeakMap();
function revealCopyControls() {
  document.querySelectorAll('[data-agent-copy], [data-agent-copy-value]')
    .forEach(button => { button.hidden = false; });
}
document.addEventListener('DOMContentLoaded', revealCopyControls);
if (typeof document$ !== 'undefined') document$.subscribe(revealCopyControls);
document.addEventListener('click', async event => {
  const button = event.target.closest('[data-agent-copy], [data-agent-copy-value]');
  if (!button) return;
  const status = button.parentElement.querySelector('[data-agent-copy-status]');
  const pt = (document.documentElement?.lang ?? '').toLowerCase().startsWith('pt');
  const original = copyFeedback.get(button)?.original ?? button.textContent;
  const showFeedback = (state, label, message) => {
    clearTimeout(copyFeedback.get(button)?.timer);
    button.textContent = label;
    button.dataset.copyFeedback = state;
    if (status) status.textContent = message;
    const timer = setTimeout(() => {
      button.textContent = original;
      delete button.dataset.copyFeedback;
      if (status) status.textContent = '';
      copyFeedback.delete(button);
    }, 1500);
    copyFeedback.set(button, { original, timer });
  };
  try {
    let value = button.dataset.agentCopyValue;
    if (value === undefined) {
      const response = await fetch(button.dataset.agentCopy);
      if (!response.ok) throw new Error('fetch failed');
      value = await response.text();
    }
    await navigator.clipboard.writeText(value);
    showFeedback('success', pt ? 'Copiado' : 'Copied', pt ? 'Copiado.' : 'Copied.');
  } catch (_) {
    showFeedback('failure', pt ? 'Cópia falhou' : 'Copy failed',
      pt ? 'Cópia indisponível; use o link Markdown.' : 'Copy failed; use the Markdown link.');
  }
});
