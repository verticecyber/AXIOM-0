const pix = document.getElementById('apoie');
const button = pix.querySelector('.pix-copy');
const code = pix.querySelector('#pix-code');
const manual = pix.querySelector('.pix-manual');
const status = pix.querySelector('.pix-status');

// Material saves the selected palette under the documentation mount.
const docsMount = new URL('../documentacao/', document.currentScript.src);
const paletteKey = docsMount.pathname + '.__palette';
const systemDark = window.matchMedia('(prefers-color-scheme: dark)');

function syncPixTheme() {
  let scheme;
  try {
    scheme = JSON.parse(localStorage.getItem(paletteKey))?.color?.scheme;
  } catch {
    // Storage can be blocked by the browser.
  }
  const dark = scheme === 'slate' || (scheme !== 'default' && systemDark.matches);
  pix.dataset.pixTheme = dark ? 'slate' : 'default';
}

syncPixTheme();
systemDark.addEventListener('change', syncPixTheme);
window.addEventListener('pageshow', syncPixTheme);
window.addEventListener('storage', event => {
  if (event.key === paletteKey || event.key === null) syncPixTheme();
});

if (navigator.clipboard?.writeText) {
  const defaultLabel = button.textContent;
  let feedbackTimer;
  button.hidden = false;
  button.addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(code.value);
      window.clearTimeout(feedbackTimer);
      button.textContent = 'Código copiado!';
      status.textContent = 'Cole no Pix do seu banco.';
      feedbackTimer = window.setTimeout(() => {
        button.textContent = defaultLabel;
        status.textContent = '';
      }, 2400);
    } catch {
      window.clearTimeout(feedbackTimer);
      button.textContent = defaultLabel;
      manual.open = true;
      code.focus();
      code.select();
      status.textContent = 'Use a seleção para copiar o código.';
    }
  });
}
