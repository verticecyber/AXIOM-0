const support = document.getElementById('support');
const tablist = support.querySelector('[role="tablist"]');
const tabs = [...tablist.querySelectorAll('[role="tab"]')];

function selectTab(selected) {
  for (const tab of tabs) {
    const active = tab === selected;
    tab.setAttribute('aria-selected', String(active));
    tab.tabIndex = active ? 0 : -1;
    document.getElementById(tab.getAttribute('aria-controls')).hidden = !active;
  }
}

const pixTab = document.getElementById('support-pix-tab');
const defaultsToPix = support.dataset.default === 'pix' || window.location.hash === '#apoie';
selectTab(defaultsToPix ? pixTab : tabs[0]);
tablist.hidden = false;
window.addEventListener('hashchange', () => {
  if (window.location.hash === '#apoie') selectTab(pixTab);
});

for (const tab of tabs) {
  tab.addEventListener('click', () => selectTab(tab));
  tab.addEventListener('keydown', event => {
    const index = tabs.indexOf(tab);
    let next;
    switch (event.key) {
      case 'ArrowLeft': next = tabs[(index - 1 + tabs.length) % tabs.length]; break;
      case 'ArrowRight': next = tabs[(index + 1) % tabs.length]; break;
      case 'Home': next = tabs[0]; break;
      case 'End': next = tabs[tabs.length - 1]; break;
      default: return;
    }
    event.preventDefault();
    selectTab(next);
    next.focus();
  });
}

// Material saves its palette under the documentation mount, including the Pages prefix.
const docsMount = new URL('../documentacao/', document.currentScript.src);
const paletteKey = docsMount.pathname + '.__palette';
const systemDark = window.matchMedia('(prefers-color-scheme: dark)');

function syncTheme() {
  let scheme = document.body.dataset.mdColorScheme;
  if (!scheme) {
    try {
      scheme = JSON.parse(localStorage.getItem(paletteKey))?.color?.scheme;
    } catch {
      // Private windows can block storage.
    }
  }
  const dark = scheme === 'slate' || (scheme !== 'default' && systemDark.matches);
  support.dataset.theme = dark ? 'slate' : 'default';
}

syncTheme();
systemDark.addEventListener('change', syncTheme);
window.addEventListener('pageshow', syncTheme);
window.addEventListener('storage', event => {
  if (event.key === paletteKey || event.key === null) syncTheme();
});
if (document.body.hasAttribute('data-md-color-scheme')) {
  new MutationObserver(syncTheme).observe(document.body, {
    attributes: true, attributeFilter: ['data-md-color-scheme'],
  });
}

const button = support.querySelector('.pix-copy');
const code = support.querySelector('#pix-code');
const manual = support.querySelector('.pix-manual');
const status = support.querySelector('.pix-status');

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
