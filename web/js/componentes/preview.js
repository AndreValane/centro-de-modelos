import { ATRASO_PREVIEW } from '../config.js';
import { apiPost } from '../api.js';
import { eModeloAtual, itemAtual, modeloAtual, snapshotEstado, uiDe } from '../estado.js';
import { criar, els, limpar } from '../dom.js';
import { mensagemErro } from '../util.js';
import { resumoItem } from '../modelo.js';
import { salvarEstado } from './persistencia.js';
import { agendarMiniaturaDoPreview } from './miniaturas.js';
import {
  atualizarBarra3D,
  iniciarLoopVisor,
  limparCenaVisor,
  pararLoopVisor,
  redimensionarVisor,
  renderizar3DSeNecessario,
  resetarVista3D,
  sincronizarDestaque3D,
  visor,
} from './visor3d.js';

/* --------------------------------------------------------------------------
   Pré-visualização 3D (estado, cabeçalho, detalhes e modo expandido)
   -------------------------------------------------------------------------- */

let estadoExpandido = false;

export function estaExpandido() {
  return estadoExpandido;
}

export function definirExpandido(ativo, { restaurarFoco = true } = {}) {
  const expandir = !!ativo;
  if (expandir && els.btnExpandirPreview && els.btnExpandirPreview.disabled) return;

  estadoExpandido = expandir;

  if (els.previewCaixa) {
    els.previewCaixa.classList.toggle('expandida', expandir);
    if (expandir) {
      els.previewCaixa.setAttribute('role', 'dialog');
      els.previewCaixa.setAttribute('aria-modal', 'true');
      els.previewCaixa.setAttribute('aria-label', 'Visualização 3D ampliada');
      els.previewCaixa.setAttribute('tabindex', '-1');
    } else {
      els.previewCaixa.removeAttribute('role');
      els.previewCaixa.removeAttribute('aria-modal');
      els.previewCaixa.removeAttribute('aria-label');
      els.previewCaixa.removeAttribute('tabindex');
    }
  }
  if (els.previewExpandidoTopo) els.previewExpandidoTopo.hidden = !expandir;
  if (els.previewScrim) els.previewScrim.hidden = !expandir;
  document.body.classList.toggle('preview-expandida', expandir);

  if (els.btnExpandirPreview) {
    els.btnExpandirPreview.setAttribute('aria-pressed', expandir ? 'true' : 'false');
    els.btnExpandirPreview.title = expandir
      ? 'Recolher a visualização 3D (F)'
      : 'Expandir a visualização 3D (F)';
  }
  if (els.btnExpandirPreviewTexto) {
    els.btnExpandirPreviewTexto.textContent = expandir ? 'Recolher' : 'Expandir';
  }

  window.requestAnimationFrame(() => {
    redimensionarVisor();
    iniciarLoopVisor();
    if (expandir) {
      try {
        if (els.btnFecharExpandido) els.btnFecharExpandido.focus({ preventScroll: true });
      } catch (erro) {
        /* foco opcional */
      }
    } else if (restaurarFoco) {
      try {
        if (els.btnExpandirPreview) els.btnExpandirPreview.focus({ preventScroll: true });
      } catch (erro) {
        /* foco opcional */
      }
    }
  });
}

export function alternarExpandido() {
  definirExpandido(!estadoExpandido);
}

export function agendarPreview(modelo, atraso = ATRASO_PREVIEW) {
  if (!eModeloAtual(modelo)) return;
  const ui = uiDe(modelo);
  if (ui.excluido) return;

  if (!modelo.estado.itens.length) {
    if (ui.previewTimer) {
      clearTimeout(ui.previewTimer);
      ui.previewTimer = null;
    }
    ui.previewSeq++;
    ui.previewCarregando = false;
    ui.preview = null;
    ui.previewVersao++;
    renderizarPreview();
    return;
  }

  if (ui.previewTimer) clearTimeout(ui.previewTimer);
  ui.previewTimer = window.setTimeout(() => {
    ui.previewTimer = null;
    if (eModeloAtual(modelo)) atualizarPreview(modelo);
  }, atraso);
}

export async function atualizarPreview(modelo) {
  const ui = uiDe(modelo);
  if (ui.excluido) return;
  if (ui.previewTimer) {
    clearTimeout(ui.previewTimer);
    ui.previewTimer = null;
  }
  const itens = modelo.estado.itens;
  if (!itens.length) {
    ui.previewSeq++;
    ui.previewCarregando = false;
    ui.preview = null;
    ui.previewVersao++;
    if (eModeloAtual(modelo)) renderizarPreview();
    return;
  }

  if (ui.itemSelecionado < 0 || ui.itemSelecionado >= itens.length) ui.itemSelecionado = 0;
  const indice = ui.itemSelecionado;
  const seq = ++ui.previewSeq;
  const payload = snapshotEstado(modelo);
  const itemEnviado = payload.itens[indice] || {};

  ui.previewCarregando = true;
  if (eModeloAtual(modelo)) renderizarPreview();

  // Salva o estado antes de pré-visualizar (uma falha no salvamento não bloqueia a pré-visualização)
  await salvarEstado(modelo);
  if (seq !== ui.previewSeq || ui.excluido) return;

  let resultado;
  try {
    const resp = await apiPost(`/api/modelos/${encodeURIComponent(modelo.id)}/preview`, {
      parametros: payload.parametros,
      item: itemEnviado,
    });
    if (!resp || resp.ok !== true || !resp.preview) {
      throw new Error((resp && resp.erro) || 'O servidor não retornou a pré-visualização.');
    }
    resultado = { dados: resp.preview };
  } catch (erro) {
    resultado = { erro: mensagemErro(erro) };
  }
  if (seq !== ui.previewSeq || ui.excluido) return;

  ui.preview = resultado;
  ui.previewVersao++;
  ui.previewCarregando = false;

  if (eModeloAtual(modelo)) {
    if (resultado.dados) {
      try {
        agendarMiniaturaDoPreview(modelo.id, resultado.dados.vista3d);
      } catch (erro) {
        console.warn('Não foi possível agendar a miniatura 3D:', erro);
      }
    }
    renderizarPreview();
    if (resultado.dados) {
      renderizar3DSeNecessario();
      window.requestAnimationFrame(() => {
        redimensionarVisor();
        iniciarLoopVisor();
      });
    }
  }
}

export function renderizarPreview() {
  const modelo = modeloAtual();
  if (!modelo) return;
  const ui = uiDe(modelo);
  const temItens = modelo.estado.itens.length > 0;
  const dados = (temItens && ui.preview && ui.preview.dados) ? ui.preview.dados : null;
  const erro = (temItens && ui.preview && ui.preview.erro) ? ui.preview.erro : '';

  els.previewCena.classList.toggle('modo-3d', !!dados);
  els.painel3d.hidden = !dados;

  if (dados) {
    els.previewVazio.hidden = true;
    els.previewErro.hidden = true;
  } else if (erro) {
    els.previewVazio.hidden = true;
    els.previewErro.hidden = false;
    els.previewErroTexto.textContent = erro;
  } else {
    els.previewVazio.hidden = false;
    els.previewErro.hidden = true;
    if (!temItens) {
      els.previewVazioTitulo.textContent = 'Nenhum item para visualizar';
      els.previewVazioTexto.textContent = 'Crie ou selecione um item para ver a pré-visualização aqui.';
    } else if (ui.previewCarregando) {
      els.previewVazioTitulo.textContent = 'Gerando pré-visualização…';
      els.previewVazioTexto.textContent = 'Aguarde um instante.';
    } else {
      els.previewVazioTitulo.textContent = 'Pré-visualização 3D';
      els.previewVazioTexto.textContent = 'A pré-visualização aparecerá aqui em breve.';
    }
  }

  els.previewCarregando.hidden = !ui.previewCarregando;

  const item = itemAtual(modelo);
  const nomeDoItem = item ? resumoItem(modelo, item, ui.itemSelecionado).nome : '';

  els.previewNome.textContent = 'Pré-visualização 3D';
  if (dados) {
    els.previewSub.textContent = nomeDoItem ? `${modelo.nome} · ${nomeDoItem}` : modelo.nome;
  } else {
    els.previewSub.textContent = 'Selecione um item para visualizar.';
  }
  if (els.previewExpandidoTitulo) els.previewExpandidoTitulo.textContent = modelo.nome;
  if (els.previewExpandidoSub) {
    els.previewExpandidoSub.textContent = dados
      ? ('Pré-visualização 3D' + (nomeDoItem ? ` · ${nomeDoItem}` : ''))
      : '';
  }

  const podeExpandir = !!(dados && modelo.estado.itens.length);
  if (els.btnExpandirPreview) els.btnExpandirPreview.disabled = !podeExpandir;
  if (!podeExpandir && estadoExpandido) {
    definirExpandido(false, { restaurarFoco: false });
  }

  renderizarDetalhesPreview(dados);

  if (!dados) {
    pararLoopVisor();
    if (visor.grupo || visor.token) limparCenaVisor();
  }

  atualizarBarra3D();
  sincronizarDestaque3D();
}

export function renderizarDetalhesPreview(dados) {
  limpar(els.listaInfo);
  limpar(els.listaAvisos);

  if (!dados) {
    els.previewDetalhes.hidden = true;
    return;
  }
  const info = Array.isArray(dados.info) ? dados.info : [];
  const avisos = Array.isArray(dados.avisos) ? dados.avisos : [];
  const arquivo = dados.arquivo_sugerido ? String(dados.arquivo_sugerido) : '';

  els.previewDetalhes.hidden = !(info.length || avisos.length || arquivo);

  els.blocoInfo.hidden = info.length === 0;
  for (const texto of info) els.listaInfo.appendChild(criar('li', '', texto));

  els.blocoAvisos.hidden = avisos.length === 0;
  for (const texto of avisos) els.listaAvisos.appendChild(criar('li', '', texto));

  els.arquivoSugerido.hidden = !arquivo;
  els.arquivoSugeridoValor.textContent = arquivo;
}

function campoEditavel(alvo) {
  if (!alvo) return false;
  const tag = alvo.tagName ? String(alvo.tagName).toUpperCase() : '';
  if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return true;
  return alvo.isContentEditable === true;
}

export function inicializarEventosPreview() {
  if (els.btnExpandirPreview) {
    els.btnExpandirPreview.addEventListener('click', alternarExpandido);
  }
  if (els.btnFecharExpandido) {
    els.btnFecharExpandido.addEventListener('click', () => definirExpandido(false));
  }
  if (els.previewScrim) {
    els.previewScrim.addEventListener('click', () => definirExpandido(false));
  }

  window.addEventListener('keydown', (ev) => {
    if (!ev) return;
    const dialogoAberto = !!document.querySelector('dialog[open]');

    if (ev.key === 'Escape' || ev.key === 'Esc') {
      if (dialogoAberto) return;
      if (els.previewScrim && els.previewScrim.hidden === false) {
        if (visor.modoSelecao) return;
        definirExpandido(false);
      }
      return;
    }

    if (dialogoAberto) return;
    if (document.body.classList.contains('galeria-aberta')) return;
    if (ev.ctrlKey || ev.altKey || ev.metaKey) return;
    if (campoEditavel(ev.target)) return;
    if (ev.repeat) return;

    const tecla = ev.key;
    if (tecla === 'f' || tecla === 'F') {
      if (els.btnExpandirPreview && !els.btnExpandirPreview.disabled) {
        ev.preventDefault();
        definirExpandido(!estadoExpandido);
      }
      return;
    }
    if (tecla === 'r' || tecla === 'R') {
      resetarVista3D();
    }
  });
}
