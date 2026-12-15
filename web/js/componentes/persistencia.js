import { ATRASO_SALVAR } from '../config.js';
import { apiPost } from '../api.js';
import { eModeloAtual, modeloAtual, snapshotEstado, uiDe } from '../estado.js';
import { els } from '../dom.js';
import { mensagemErro } from '../util.js';

/* --------------------------------------------------------------------------
   Salvamento automático
   -------------------------------------------------------------------------- */

export function agendarSalvamento(modelo) {
  const ui = uiDe(modelo);
  if (ui.excluido) return;
  ui.sujo = true;
  ui.erroSalvar = null;
  if (ui.timerSalvar) clearTimeout(ui.timerSalvar);
  ui.timerSalvar = window.setTimeout(() => {
    ui.timerSalvar = null;
    salvarEstado(modelo);
  }, ATRASO_SALVAR);
  if (eModeloAtual(modelo)) atualizarSelo();
}

export async function salvarEstado(modelo) {
  const ui = uiDe(modelo);
  if (ui.excluido) return false;
  if (ui.timerSalvar) {
    clearTimeout(ui.timerSalvar);
    ui.timerSalvar = null;
  }
  if (ui.promessaSalvar) {
    ui.salvarDeNovo = true;
    return ui.promessaSalvar;
  }

  const promessa = (async () => {
    let ok = true;
    do {
      if (ui.excluido) {
        ok = false;
        break;
      }
      ui.salvarDeNovo = false;
      ui.sujo = false;
      const payload = snapshotEstado(modelo);
      ui.salvando = true;
      ui.erroSalvar = null;
      if (eModeloAtual(modelo)) atualizarSelo();
      try {
        const resp = await apiPost(`/api/modelos/${encodeURIComponent(modelo.id)}/estado`, payload);
        if (!resp || resp.ok !== true) {
          throw new Error((resp && resp.erro) || 'Não foi possível salvar o estado.');
        }
        ui.ultimoSalvoEm = Date.now();
        ok = true;
      } catch (erro) {
        ok = false;
        // Se o modelo foi excluído enquanto salvava, o erro não interessa mais.
        if (!ui.excluido) {
          ui.sujo = true;
          ui.erroSalvar = mensagemErro(erro);
        }
      }
    } while (ok && ui.salvarDeNovo && !ui.excluido);
    ui.salvando = false;
    ui.promessaSalvar = null;
    if (eModeloAtual(modelo)) atualizarSelo();
    return ok;
  })();

  ui.promessaSalvar = promessa;
  return promessa;
}

export function atualizarSelo() {
  const modelo = modeloAtual();
  const el = els.estadoSalvamento;
  if (!modelo) return;
  const ui = uiDe(modelo);
  if (ui.salvando) {
    el.dataset.estado = 'salvando';
    els.estadoSalvamentoTexto.textContent = 'Salvando…';
    el.disabled = true;
    el.title = 'Salvando alterações no servidor local.';
  } else if (ui.erroSalvar) {
    el.dataset.estado = 'erro';
    els.estadoSalvamentoTexto.textContent = 'Falha ao salvar · tentar de novo';
    el.disabled = false;
    el.title = ui.erroSalvar;
  } else if (ui.sujo || ui.timerSalvar) {
    el.dataset.estado = 'pendente';
    els.estadoSalvamentoTexto.textContent = 'Alterações pendentes…';
    el.disabled = true;
    el.title = 'As alterações serão salvas automaticamente em instantes.';
  } else {
    el.dataset.estado = 'salvo';
    els.estadoSalvamentoTexto.textContent = 'Tudo salvo';
    el.disabled = true;
    el.title = ui.ultimoSalvoEm
      ? `Salvo às ${new Date(ui.ultimoSalvoEm).toLocaleTimeString('pt-BR')}.`
      : 'Estado salvo no computador.';
  }
}
