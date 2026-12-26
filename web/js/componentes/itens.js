import { eModeloAtual, itemAtual, modeloAtual, uiDe } from '../estado.js';
import { criar, els, limpar } from '../dom.js';
import { eControleInclusao, gruposCondicionais, itemPadrao, resumoItem } from '../modelo.js';
import { confirmarAcao, mostrarToast } from './avisos.js';
import { agendarSalvamento } from './persistencia.js';
import { anexarCamposAgrupados, criarCampoFormulario } from './campos.js';
import { agendarPreview } from './preview.js';
import { atualizarDestaque3D, definirModoSelecao, resetarVista3D } from './visor3d.js';
import { renderizarBotoesGerar } from './geracao.js';
import { renderizarGaleria } from './galeria.js';

/* --------------------------------------------------------------------------
   Itens / variantes e formulários do modelo
   -------------------------------------------------------------------------- */

export function renderizarListaItens() {
  const modelo = modeloAtual();
  if (!modelo) return;
  const ui = uiDe(modelo);
  const itens = modelo.estado.itens;
  limpar(els.listaItens);

  els.itensVazio.hidden = itens.length > 0;
  els.listaItens.hidden = itens.length === 0;

  itens.forEach((item, indice) => {
    const selecionado = indice === ui.itemSelecionado;
    const { nome, detalhe } = resumoItem(modelo, item, indice);
    const li = criar('li', 'item-linha' + (selecionado ? ' selecionado' : ''));

    const btnSel = criar('button', 'item-selecionar');
    btnSel.type = 'button';
    if (selecionado) btnSel.setAttribute('aria-current', 'true');
    btnSel.setAttribute('aria-label', `Selecionar item ${indice + 1}: ${nome}`);
    const idx = criar('span', 'item-indice', indice + 1);
    idx.setAttribute('aria-hidden', 'true');
    const textos = criar('span', 'item-textos');
    textos.appendChild(criar('span', 'item-nome', nome));
    if (detalhe) textos.appendChild(criar('span', 'item-sub', detalhe));
    btnSel.append(idx, textos);
    btnSel.addEventListener('click', () => selecionarItem(modelo, indice));

    const btnRem = criar('button', 'botao botao-perigo-fantasma botao-pequeno item-remover', 'Remover');
    btnRem.type = 'button';
    btnRem.setAttribute('aria-label', `Remover item ${indice + 1}: ${nome}`);
    btnRem.addEventListener('click', () => removerItem(modelo, indice));

    li.append(btnSel, btnRem);
    els.listaItens.appendChild(li);
  });
}

export function selecionarItem(modelo, indice) {
  const ui = uiDe(modelo);
  if (indice < 0 || indice >= modelo.estado.itens.length) return;
  if (ui.itemSelecionado === indice) return;
  ui.itemSelecionado = indice;
  definirModoSelecao(false);
  resetarVista3D();
  renderizarListaItens();
  renderizarFormularioItem();
  agendarPreview(modelo);
  atualizarDestaque3D();
}


export function novoItem(modelo) {
  const ui = uiDe(modelo);
  const item = itemPadrao(modelo);
  modelo.estado.itens.push(item);
  ui.itemSelecionado = modelo.estado.itens.length - 1;
  definirModoSelecao(false);
  resetarVista3D();

  renderizarListaItens();
  renderizarFormularioItem();
  renderizarBotoesGerar();
  renderizarGaleria();
  agendarSalvamento(modelo);
  agendarPreview(modelo);
  atualizarDestaque3D();

  if (window.matchMedia && window.matchMedia('(min-width: 700px)').matches) {
    const primeiro = els.formItem.querySelector('input:not([type="file"]):not([type="checkbox"]), textarea, select, input[type="checkbox"]');
    if (primeiro) {
      try { primeiro.focus(); } catch (erro) { /* ignora */ }
    }
  }
}

export async function removerItem(modelo, indice) {
  const itens = modelo.estado.itens;
  if (indice < 0 || indice >= itens.length) return;
  const ui = uiDe(modelo);
  const alvo = itens[indice];
  const { nome } = resumoItem(modelo, alvo, indice);

  const confirmado = await confirmarAcao({
    titulo: 'Remover item',
    mensagem: `Tem certeza de que deseja remover "${nome}"? Essa ação não pode ser desfeita.`,
    rotuloConfirmar: 'Remover',
    perigo: true,
  });
  if (!confirmado) return;

  const pos = modelo.estado.itens.indexOf(alvo);
  if (pos < 0) return;

  modelo.estado.itens.splice(pos, 1);
  const restantes = modelo.estado.itens.length;
  if (restantes === 0) {
    ui.itemSelecionado = -1;
  } else {
    if (ui.itemSelecionado > pos) ui.itemSelecionado -= 1;
    if (ui.itemSelecionado >= restantes) ui.itemSelecionado = restantes - 1;
    if (ui.itemSelecionado < 0) ui.itemSelecionado = 0;
  }

  ui.preview = null;
  ui.previewVersao++;
  definirModoSelecao(false);

  agendarSalvamento(modelo);
  if (eModeloAtual(modelo)) {
    renderizarListaItens();
    renderizarFormularioItem();
    renderizarBotoesGerar();
    renderizarGaleria();
    renderizarPreview();
    agendarPreview(modelo);
    mostrarToast(`Item "${nome}" removido.`);
  } else {
    renderizarGaleria();
  }
}

export function aoEditarItem(modelo) {
  agendarSalvamento(modelo);
  if (eModeloAtual(modelo)) {
    renderizarListaItens();
    agendarPreview(modelo);
    // Mantém o destaque 3D coerente quando a face é alterada pelo seletor do formulário.
    atualizarDestaque3D();
  }
}

export function aoEditarParametro(modelo) {
  agendarSalvamento(modelo);
  if (eModeloAtual(modelo)) agendarPreview(modelo);
}

export function atualizarCamposCondicionaisFormulario(modelo, item) {
  const mapa = gruposCondicionais(modelo);
  if (!mapa.size || !els.formItem) return;
  const controladorPorCampo = new Map();
  for (const { controle, dependentes } of mapa.values()) {
    for (const depId of dependentes) controladorPorCampo.set(depId, controle);
  }
  for (const env of els.formItem.querySelectorAll('.campo[data-campo]')) {
    const controle = controladorPorCampo.get(env.dataset.campo);
    if (!controle) continue;
    env.hidden = !item[controle.id];
  }
}

export function renderizarFormularioItem() {
  const modelo = modeloAtual();
  if (!modelo) return;
  const ui = uiDe(modelo);
  limpar(els.formItem);

  const item = itemAtual(modelo);
  if (!item) {
    els.formItem.hidden = true;
    els.formItemVazio.hidden = false;
    els.dadosItemSub.textContent = modelo.estado.itens.length ? 'Selecione um item para editar.' : 'Crie um item para começar.';
    return;
  }

  els.formItem.hidden = false;
  els.formItemVazio.hidden = true;
  const { nome } = resumoItem(modelo, item, ui.itemSelecionado);
  els.dadosItemSub.textContent = `Editando: ${nome}`;

  if (!modelo.campos.length) {
    els.formItem.appendChild(criar('p', 'vazio-form', 'Este modelo não define campos para os itens.'));
    return;
  }

  anexarCamposAgrupados(els.formItem, modelo.campos, (campo) => criarCampoFormulario(
    campo,
    item[campo.id],
    (novoValor) => {
      item[campo.id] = novoValor;
      // Atualiza a visibilidade dos campos dependentes na hora, sem recriar o formulário
      // (mantém foco, valores digitados e o layout da grade).
      if (eControleInclusao(campo)) atualizarCamposCondicionaisFormulario(modelo, item);
      aoEditarItem(modelo);
    },
    { modelo, item, grande: true }
  ));
  atualizarCamposCondicionaisFormulario(modelo, item);
}

export function renderizarFormularioParametros() {
  const modelo = modeloAtual();
  if (!modelo) return;
  limpar(els.formParametros);

  const params = modelo.estado.parametros;
  const total = modelo.parametros.length;
  els.contagemParametros.hidden = total === 0;
  els.contagemParametros.textContent = total === 1 ? '1 ajuste' : `${total} ajustes`;

  if (!total) {
    els.formParametros.hidden = true;
    els.parametrosVazio.hidden = false;
    return;
  }
  els.formParametros.hidden = false;
  els.parametrosVazio.hidden = true;

  anexarCamposAgrupados(els.formParametros, modelo.parametros, (param) => criarCampoFormulario(
    param,
    params[param.id],
    (novoValor) => {
      params[param.id] = novoValor;
      aoEditarParametro(modelo);
    },
    { modelo }
  ));
}

/** Re-renderiza os formulários atuais que possuem campos `tipo: "fonte"` (após /api/fontes). */
export function renderizarCamposFonteAtuais() {
  const modelo = modeloAtual();
  if (!modelo) return;
  const ehFonte = (c) => c && String(c.tipo || '').toLowerCase() === 'fonte';
  if (Array.isArray(modelo.campos) && modelo.campos.some(ehFonte)) renderizarFormularioItem();
  if (Array.isArray(modelo.parametros) && modelo.parametros.some(ehFonte)) renderizarFormularioParametros();
}
