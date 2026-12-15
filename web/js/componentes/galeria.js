import { CHAVE_MODELO_SALVO } from '../config.js';
import { apiDelete, apiGet } from '../api.js';
import {
  eModeloAtual,
  gravarStorage,
  lerStorage,
  modelosExcluidos,
  removerStorage,
  state,
  uiDe,
  uiPorModelo,
} from '../estado.js';
import { criar, els, limpar } from '../dom.js';
import { inicialDe, mensagemErro, urlSegura } from '../util.js';
import { modeloProtegido, normalizarModelo } from '../modelo.js';
import { confirmarAcao, mostrarToast } from './avisos.js';
import { agendarSalvamento, atualizarSelo, salvarEstado } from './persistencia.js';
import { carregarLogos } from './logos.js';
import { atualizarPreview, limparImagensPreview, renderizarPreview } from './preview.js';
import { renderizarFormularioItem, renderizarFormularioParametros, renderizarListaItens } from './itens.js';
import { renderizarBotoesGerar, renderizarResultados } from './geracao.js';
import {
  iniciarLoopVisor,
  limparCenaVisor,
  pararLoopVisor,
  redimensionarVisor,
  renderizar3DSeNecessario,
} from './visor3d.js';

/* --------------------------------------------------------------------------
   Carregamento e galeria de modelos
   -------------------------------------------------------------------------- */

export async function carregarModelos({ selecionarId = null } = {}) {
  state.carregando = true;
  state.erroCarregamento = null;
  els.estadoCarregando.hidden = false;
  els.estadoErro.hidden = true;
  els.estadoVazio.hidden = true;
  els.conteudoModelo.hidden = true;
  limpar(els.galeria);
  const carregandoGaleria = criar('p', 'galeria-carregando');
  const spinner = criar('span', 'spinner');
  spinner.setAttribute('aria-hidden', 'true');
  carregandoGaleria.append(spinner, document.createTextNode('Carregando modelos…'));
  els.galeria.appendChild(carregandoGaleria);
  els.contagemModelos.hidden = true;

  try {
    const dados = await apiGet('/api/modelos');
    if (!dados.ok) throw new Error(dados.erro || 'O servidor não retornou a lista de modelos.');
    const lista = Array.isArray(dados.modelos) ? dados.modelos : [];
    state.modelos = lista.filter((m) => m && m.id).map(normalizarModelo);
    for (const m of state.modelos) modelosExcluidos.delete(m.id);
    uiPorModelo.clear();
    state.carregando = false;
    els.estadoCarregando.hidden = true;
    renderizarGaleria();

    if (!state.modelos.length) {
      state.modeloId = null;
      els.estadoVazio.hidden = false;
      document.title = 'Centro de Modelos';
      return;
    }

    const salvo = lerStorage(CHAVE_MODELO_SALVO);
    const inicial = state.modelos.find((m) => m.id === selecionarId)
      || state.modelos.find((m) => m.id === salvo)
      || state.modelos[0];
    selecionarModelo(inicial.id, { salvarAnterior: false });
    carregarLogos();
  } catch (erro) {
    state.carregando = false;
    state.erroCarregamento = mensagemErro(erro);
    els.estadoCarregando.hidden = true;
    els.estadoErroTexto.textContent = state.erroCarregamento;
    els.estadoErro.hidden = false;
    els.estadoVazio.hidden = true;
    els.conteudoModelo.hidden = true;
    limpar(els.galeria);
    els.galeria.appendChild(criar('p', 'galeria-vazia', 'Não foi possível carregar a galeria.'));
    els.contagemModelos.hidden = true;
  }
}

export function renderizarGaleria() {
  limpar(els.galeria);
  if (!state.modelos.length) {
    els.contagemModelos.hidden = true;
    return;
  }
  els.contagemModelos.hidden = false;
  els.contagemModelos.textContent = state.modelos.length === 1 ? '1 modelo' : `${state.modelos.length} modelos`;

  for (const modelo of state.modelos) {
    const ativo = modelo.id === state.modeloId;
    const botao = criar('button', 'cartao-modelo' + (ativo ? ' ativo' : ''));
    botao.type = 'button';
    botao.dataset.modelo = modelo.id;
    botao.setAttribute('aria-pressed', ativo ? 'true' : 'false');

    const icone = criar('span', 'cartao-icone');
    icone.setAttribute('aria-hidden', 'true');
    const textoIcone = modelo.icone || inicialDe(modelo.nome);
    const urlMiniatura = modelo.miniatura ? urlSegura(modelo.miniatura, '') : '';
    if (urlMiniatura) {
      const img = document.createElement('img');
      img.className = 'cartao-miniatura';
      img.alt = '';
      img.loading = 'lazy';
      img.draggable = false;
      img.addEventListener('error', () => {
        // Miniatura indisponível: volta ao ícone/emoji do modelo.
        img.remove();
        icone.classList.remove('cartao-icone-miniatura');
        icone.textContent = textoIcone;
      });
      img.src = urlMiniatura;
      icone.classList.add('cartao-icone-miniatura');
      icone.appendChild(img);
    } else {
      icone.textContent = textoIcone;
    }

    const textos = criar('span', 'cartao-texto');
    const nome = criar('span', 'cartao-nome', modelo.nome);
    if (modelo.erro) {
      const marca = criar('span', 'cartao-alerta', '⚠ estado');
      marca.title = 'Não foi possível carregar o estado salvo deste modelo.';
      nome.appendChild(marca);
    }
    const desc = criar('span', 'cartao-desc', modelo.descricao || 'Sem descrição.');
    const qtd = modelo.estado.itens.length;
    const meta = criar('span', 'cartao-meta', qtd === 0 ? 'Nenhum item' : (qtd === 1 ? '1 item' : `${qtd} itens`));
    textos.append(nome, desc, meta);
    botao.append(icone, textos);

    botao.addEventListener('click', () => selecionarModelo(modelo.id));
    els.galeria.appendChild(botao);
  }
}

export function atualizarSelecaoGaleria() {
  for (const botao of els.galeria.querySelectorAll('.cartao-modelo')) {
    const ativo = botao.dataset.modelo === state.modeloId;
    botao.classList.toggle('ativo', ativo);
    botao.setAttribute('aria-pressed', ativo ? 'true' : 'false');
  }
}

export function selecionarModelo(id, { salvarAnterior = true } = {}) {
  const modelo = state.modelos.find((m) => m.id === id);
  if (!modelo) return;

  if (salvarAnterior && state.modeloId && state.modeloId !== id) {
    const anterior = state.modelos.find((m) => m.id === state.modeloId);
    if (anterior) {
      const uiAnt = uiDe(anterior);
      if (uiAnt.previewTimer) {
        clearTimeout(uiAnt.previewTimer);
        uiAnt.previewTimer = null;
      }
      if (uiAnt.sujo || uiAnt.timerSalvar) salvarEstado(anterior);
    }
  }

  const mudou = state.modeloId !== id;
  state.modeloId = id;
  gravarStorage(CHAVE_MODELO_SALVO, id);

  if (mudou) {
    pararLoopVisor();
    limparCenaVisor();
    limparImagensPreview();
  }

  const ui = uiDe(modelo);
  const total = modelo.estado.itens.length;
  if (!total) ui.itemSelecionado = -1;
  else if (ui.itemSelecionado < 0 || ui.itemSelecionado >= total) ui.itemSelecionado = 0;

  els.estadoCarregando.hidden = true;
  els.estadoErro.hidden = true;
  els.estadoVazio.hidden = true;
  els.conteudoModelo.hidden = false;
  atualizarSelecaoGaleria();
  document.title = `${modelo.nome} · Centro de Modelos`;

  renderizarCabecalhoModelo(modelo);
  renderizarListaItens();
  renderizarFormularioItem();
  renderizarFormularioParametros();
  renderizarBotoesGerar();
  renderizarResultados();
  renderizarPreview();
  atualizarSelo();

  if (state.aba === '3d' && total && ui.preview && ui.preview.dados) {
    renderizar3DSeNecessario();
    redimensionarVisor();
    iniciarLoopVisor();
  }

  if (total) {
    atualizarPreview(modelo);
  } else {
    ui.previewSeq++;
    ui.previewCarregando = false;
    ui.preview = null;
    ui.previewVersao++;
    renderizarPreview();
  }
}

export function renderizarCabecalhoModelo(modelo) {
  els.modeloIcone.textContent = modelo.icone || inicialDe(modelo.nome);
  els.modeloNome.textContent = modelo.nome;
  els.modeloDescricao.textContent = modelo.descricao || '';
  els.modeloDescricao.hidden = !modelo.descricao;
  atualizarBotaoExcluir(modelo);
  if (modelo.erro) {
    els.avisoErroModelo.textContent = 'Não foi possível carregar o estado salvo deste modelo: ' + modelo.erro + ' Você pode continuar editando; as alterações serão salvas ao modificar.';
    els.avisoErroModelo.hidden = false;
  } else {
    els.avisoErroModelo.hidden = true;
  }
}

export function atualizarBotaoExcluir(modelo) {
  const botao = els.btnExcluirModelo;
  const rotulo = els.btnExcluirModeloTexto;
  if (!botao || !rotulo || !modelo) return;
  const ui = uiDe(modelo);
  const base = modeloProtegido(modelo);
  const ocupado = !!ui.excluindo;
  botao.disabled = base || ocupado;
  botao.setAttribute('aria-busy', ocupado ? 'true' : 'false');
  if (base) botao.title = 'Modelo base não pode ser excluído';
  else if (ocupado) botao.title = 'Excluindo o modelo…';
  else botao.title = 'Excluir este modelo da galeria';

  const spinner = botao.querySelector('.spinner');
  const icone = botao.querySelector('.icone-excluir');
  if (ocupado) {
    if (icone) icone.hidden = true;
    if (!spinner) {
      const sp = criar('span', 'spinner');
      sp.setAttribute('aria-hidden', 'true');
      botao.insertBefore(sp, rotulo);
    }
    rotulo.textContent = 'Excluindo…';
  } else {
    if (icone) icone.hidden = false;
    if (spinner) spinner.remove();
    rotulo.textContent = 'Excluir modelo';
  }
}

/* --------------------------------------------------------------------------
   Exclusão de modelo da galeria
   -------------------------------------------------------------------------- */

export function cancelarPendenciasDoModelo(ui) {
  ui.excluido = true;
  if (ui.timerSalvar) {
    clearTimeout(ui.timerSalvar);
    ui.timerSalvar = null;
  }
  if (ui.previewTimer) {
    clearTimeout(ui.previewTimer);
    ui.previewTimer = null;
  }
  ui.sujo = false;
  ui.salvarDeNovo = false;
  ui.erroSalvar = null;
  ui.previewSeq++;
  ui.previewCarregando = false;
  ui.preview = null;
  ui.previewVersao++;
  ui.resultados = null;
  ui.gerando = null;
  ui.zipPreparando = false;
}


/** Descarta a exibição do modelo selecionado (após excluí-lo), antes de recarregar a galeria. */
export function limparSelecaoAposExclusao() {
  pararLoopVisor();
  limparCenaVisor();
  limparImagensPreview();
  limpar(els.resultadosGeracao);
  limpar(els.listaItens);
  limpar(els.formItem);
  limpar(els.formParametros);
  els.listaItens.hidden = true;
  els.formItem.hidden = true;
  els.formParametros.hidden = true;
  els.itensVazio.hidden = true;
  els.formItemVazio.hidden = true;
  els.parametrosVazio.hidden = true;
  els.avisoErroModelo.hidden = true;
  document.title = 'Centro de Modelos';
  atualizarSelecaoGaleria();
}

export async function excluirModelo(modelo) {
  if (!modelo) return;
  if (modeloProtegido(modelo)) {
    mostrarToast('Modelo base não pode ser excluído.', 'erro');
    return;
  }
  const ui = uiDe(modelo);
  if (ui.excluindo || ui.excluido || !state.modelos.includes(modelo)) return;

  const confirmado = await confirmarAcao({
    titulo: 'Excluir modelo',
    mensagem: `Tem certeza de que deseja excluir o modelo "${modelo.nome}" da galeria? A pasta e os arquivos desse modelo serão removidos do computador. Essa ação não pode ser desfeita.`,
    rotuloConfirmar: 'Excluir modelo',
    perigo: true,
  });
  if (!confirmado) return;
  if (ui.excluindo || ui.excluido || !state.modelos.includes(modelo)) return;

  const tinhaPendencia = ui.sujo || !!ui.timerSalvar || !!ui.promessaSalvar;
  // Interrompe timers e ignora respostas atrasadas de salvamento/preview deste modelo.
  cancelarPendenciasDoModelo(ui);
  ui.excluindo = true;
  if (eModeloAtual(modelo)) {
    atualizarBotaoExcluir(modelo);
    atualizarSelo();
  }

  try {
    const resp = await apiDelete(`/api/modelos/${encodeURIComponent(modelo.id)}`);
    if (!resp || resp.ok !== true) {
      throw new Error((resp && resp.erro) || 'Não foi possível excluir o modelo.');
    }

    modelosExcluidos.add(modelo.id);
    ui.excluindo = false;

    const eraSelecionado = state.modeloId === modelo.id;
    const idAtual = eraSelecionado ? null : state.modeloId;
    state.modelos = state.modelos.filter((m) => m.id !== modelo.id);

    if (lerStorage(CHAVE_MODELO_SALVO) === modelo.id) removerStorage(CHAVE_MODELO_SALVO);

    if (eraSelecionado) {
      state.modeloId = null;
      limparSelecaoAposExclusao();
    } else {
      atualizarSelecaoGaleria();
    }

    // Recarrega a lista do servidor e seleciona o primeiro modelo (ou o que já estava ativo).
    await carregarModelos(idAtual ? { selecionarId: idAtual } : {});

    if (state.erroCarregamento) {
      mostrarToast(`Modelo "${modelo.nome}" excluído, mas a galeria não pôde ser atualizada: ${state.erroCarregamento}`, 'erro');
    } else {
      mostrarToast(`Modelo "${modelo.nome}" excluído.`, 'sucesso');
    }
  } catch (erro) {
    // Falha ao excluir: o modelo continua na galeria; restaura o estado normal.
    modelosExcluidos.delete(modelo.id);
    ui.excluido = false;
    ui.excluindo = false;
    if (tinhaPendencia && state.modelos.includes(modelo)) agendarSalvamento(modelo);
    if (eModeloAtual(modelo)) {
      renderizarCabecalhoModelo(modelo);
      atualizarSelo();
    }
    mostrarToast(`Não foi possível excluir o modelo: ${mensagemErro(erro)}`, 'erro');
  }
}
