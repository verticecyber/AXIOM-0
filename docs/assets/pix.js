const pix = document.getElementById('apoie');
const button = pix.querySelector('.pix-copy');
const code = pix.querySelector('#pix-code');
const manual = pix.querySelector('.pix-manual');
const status = pix.querySelector('.pix-status');

if (navigator.clipboard?.writeText) {
  button.hidden = false;
  button.addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(code.value);
      status.textContent = 'Código copiado. Cole no Pix do seu banco.';
    } catch {
      manual.open = true;
      code.focus();
      code.select();
      status.textContent = 'Use a seleção para copiar o código.';
    }
  });
}
