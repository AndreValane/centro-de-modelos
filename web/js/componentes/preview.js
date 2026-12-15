import { ABAS, ATRASO_PREVIEW, CHAVE_ABA } from '../config.js';
import { apiPost } from '../api.js';
import { eModeloAtual, gravarStorage, modeloAtual, snapshotEstado, state, uiDe } from '../estado.js';
import { criar, els, limpar } from '../dom.js';
import { mensagemErro } from '../util.js';
import { salvarEstado } from './persistencia.js';
import {
  atualizarBarra3D,
  iniciarLoopVisor,
  limparCenaVisor,
  pararLoopVisor,
  redimensionarVisor,
  renderizar3DSeNecessario,
  sincronizarDestaque3D,
  visor,
} from './visor3d.js';

/* --------------------------------------------------------------------------
   Pré-visualização (2D + estado)
   -------------------------------------------------------------------------- */

const imagensAtuais = { frente: '', verso: '' };

export function limparImagensPreview() {
  imagensAtuais.frente = '';
  imagensAtuais.verso = '';
  if (els.imgFrente) {
    els.imgFrente.removeAttribute('src');
    els.imgFrente.hidden = true;
  }
  if (els.imgVerso) {
    els.imgVerso.removeAttribute('src');
    els.imgVerso.hidden = true;
  }
  if (els.avisoSemVerso) els.avisoSemVerso.hidden = true;
}

export function normalizarSrcImagem(src) {
  return typeof src === 'string' ? src.trim() : '';
}

export function definirImagem(chave, src) {
  const img = chave === 'frente' ? els.imgFrente : els.imgVerso;
  const valor = normalizarSrcImagem(src);
  imagensAtuais[chave] = valor;
  const srcAtual = img.getAttribute('src') || '';
  if (!valor) {
    // Sem imagem: remove de fato o src para nunca deixar a imagem anterior visível.
    if (srcAtual) img.removeAttribute('src');
    img.hidden = true;
    return;
  }
  if (srcAtual !== valor) img.src = valor;
  img.hidden = false;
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
    renderizarPreview();
    if (state.aba === '3d' && resultado.dados) {
      renderizar3DSeNecessario();
      redimensionarVisor();
      iniciarLoopVisor();
    }
  }
}

export function atualizarAbasUI() {
  for (const botao of els.abas) {
    const ativa = botao.dataset.aba === state.aba;
    botao.classList.toggle('ativa', ativa);
    botao.setAttribute('aria-selected', ativa ? 'true' : 'false');
    botao.tabIndex = ativa ? 0 : -1;
  }
}

export function renderizarPreview() {
  const modelo = modeloAtual();
  if (!modelo) return;
  const ui = uiDe(modelo);
  const temItens = modelo.estado.itens.length > 0;
  const dados = (temItens && ui.preview && ui.preview.dados) ? ui.preview.dados : null;
  const erro = (temItens && ui.preview && ui.preview.erro) ? ui.preview.erro : '';
  const modo = state.aba;

  atualizarAbasUI();

  els.previewCena.dataset.modo = modo;
  els.previewCena.classList.toggle('xadrez', !!dados && modo !== '3d');
  els.previewCena.classList.toggle('modo-3d', !!dados && modo === '3d');

  els.painelFrente.hidden = !(dados && modo === 'frente');
  els.painelVerso.hidden = !(dados && modo === 'verso');
  els.painel3d.hidden = !(dados && modo === '3d');

  if (dados) {
    els.previewVazio.hidden = true;
    els.previewErro.hidden = true;
    const temVerso = !!normalizarSrcImagem(dados.verso);
    definirImagem('frente', dados.frente);
    definirImagem('verso', dados.verso);
    if (els.imgVerso) els.imgVerso.hidden = !temVerso;
    if (els.avisoSemVerso) els.avisoSemVerso.hidden = temVerso;
  } else if (erro) {
    els.previewVazio.hidden = true;
    els.previewErro.hidden = false;
    els.previewErroTexto.textContent = erro;
    definirImagem('frente', '');
    definirImagem('verso', '');
    if (els.avisoSemVerso) els.avisoSemVerso.hidden = true;
  } else {
    els.previewVazio.hidden = false;
    els.previewErro.hidden = true;
    definirImagem('frente', '');
    definirImagem('verso', '');
    if (els.avisoSemVerso) els.avisoSemVerso.hidden = true;
    if (!temItens) {
      els.previewVazioTitulo.textContent = 'Nenhum item para visualizar';
      els.previewVazioTexto.textContent = 'Crie ou selecione um item para ver a pré-visualização aqui.';
    } else if (ui.previewCarregando) {
      els.previewVazioTitulo.textContent = 'Gerando pré-visualização…';
      els.previewVazioTexto.textContent = 'Aguarde um instante.';
    } else {
      els.previewVazioTitulo.textContent = 'Pré-visualização';
      els.previewVazioTexto.textContent = 'A pré-visualização aparecerá aqui em breve.';
    }
  }

  els.previewCarregando.hidden = !ui.previewCarregando;
  els.btnAtualizarPreview.classList.toggle('carregando', !!ui.previewCarregando);

  renderizarDetalhesPreview(dados);

  if (!dados) {
    pararLoopVisor();
    if (visor.grupo || visor.token) limparCenaVisor();
  } else if (modo !== '3d') {
    pararLoopVisor();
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

export function mudarAba(aba) {
  if (!ABAS.includes(aba) || state.aba === aba) return;
  state.aba = aba;
  gravarStorage(CHAVE_ABA, aba);

  renderizarPreview();

  if (aba !== '3d') {
    pararLoopVisor();
    return;
  }
  const modelo = modeloAtual();
  if (!modelo) return;
  const ui = uiDe(modelo);
  const temDados = modelo.estado.itens.length > 0 && ui.preview && ui.preview.dados;
  if (temDados) {
    renderizar3DSeNecessario();
    window.requestAnimationFrame(() => {
      redimensionarVisor();
      iniciarLoopVisor();
    });
  }
}
