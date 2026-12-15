import { criar, els } from '../dom.js';

export function mostrarToast(texto, tipo = 'info') {
  const el = criar('div', `toast ${tipo}`.trim(), texto);
  el.setAttribute('role', 'status');
  els.toasts.appendChild(el);
  window.setTimeout(() => {
    el.classList.add('saindo');
    window.setTimeout(() => {
      if (el.parentNode) el.parentNode.removeChild(el);
    }, 240);
  }, 3600);
}

export function confirmarAcao({ titulo, mensagem, rotuloConfirmar = 'Confirmar', perigo = true }) {
  return new Promise((resolve) => {
    const dlg = els.dialogo;
    if (!dlg || typeof dlg.showModal !== 'function') {
      resolve(window.confirm(`${titulo}\n\n${mensagem}`));
      return;
    }
    els.dialogoTitulo.textContent = titulo;
    els.dialogoMensagem.textContent = mensagem;
    els.dialogoConfirmarBtn.textContent = rotuloConfirmar;
    els.dialogoConfirmarBtn.className = 'botao ' + (perigo ? 'botao-perigo' : 'botao-primario');
    dlg.returnValue = '';
    const aoFechar = () => resolve(dlg.returnValue === 'confirmar');
    dlg.addEventListener('close', aoFechar, { once: true });
    try {
      dlg.showModal();
    } catch (erro) {
      dlg.removeEventListener('close', aoFechar);
      resolve(window.confirm(`${titulo}\n\n${mensagem}`));
    }
  });
}
