import { CHAVE_MODELO_SALVO } from '../config.js';
import { apiDelete, apiGet } from '../api.js';
import {
  eModeloAtual,
  gravarStorage,
  lerStorage,
  modeloAtual,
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
import { EVENTO_MINIATURA, miniaturaDoModelo, removerMiniatura } from './miniaturas.js';
import { atualizarPreview, renderizarPreview } from './preview.js';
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
   Ícone/foto do modelo (miniatura 3D gerada → miniatura do manifesto → texto)
   -------------------------------------------------------------------------- */

function textoIconeModelo(modelo) {
  return (modelo && modelo.icone) || inicialDe(modelo && modelo.nome);
}

function imagemDoModelo(modelo) {
  if (!modelo) return '';
  const gerada = miniaturaDoModelo(modelo.id);
  if (gerada) return gerada;
  return modelo.miniatura ? urlSegura(modelo.miniatura, '') : '';
}

/** (Re)aplica a foto/ícone no quadro `.cartao-icone` de um cartão da galeria. */
function preencherIconeCartao(icone, modelo) {
  if (!icone || !modelo) return;
  limpar(icone);
  const textoIcone = textoIconeModelo(modelo);
  const urlImagem = imagemDoModelo(modelo);
  if (urlImagem) {
    const img = document.createElement('img');
    img.className = 'cartao-miniatura';
    img.alt = '';
    img.loading = 'lazy';
    img.decoding = 'async';
    img.draggable = false;
    img.addEventListener('error', () => {
      if (img.parentNode !== icone) return;
      // Miniatura indisponível: volta ao ícone/emoji do modelo.
      img.remove();
      icone.classList.remove('cartao-icone-miniatura');
      icone.textContent = textoIcone;
    });
    img.src = urlImagem;
    icone.classList.add('cartao-icone-miniatura');
    icone.appendChild(img);
  } else {
    icone.classList.remove('cartao-icone-miniatura');
    icone.textContent = textoIcone;
  }
}

/** (Re)aplica a foto/ícone no cabeçalho do modelo selecionado. */
function renderizarIconeCabecalho(modelo) {
  const el = els.modeloIcone;
  if (!el) return;
  limpar(el);
  if (!modelo) {
    el.classList.remove('modelo-icone-foto');
    el.textContent = '◆';
    return;
  }
  const textoIcone = textoIconeModelo(modelo);
  const urlImagem = imagemDoModelo(modelo);
  if (urlImagem) {
    const img = document.createElement('img');
    img.className = 'modelo-icone-img';
    img.alt = '';
    img.decoding = 'async';
    img.draggable = false;
    img.addEventListener('error', () => {
      if (img.parentNode !== el) return;
      img.remove();
      el.classList.remove('modelo-icone-foto');
      el.textContent = textoIcone;
    });
    el.classList.add('modelo-icone-foto');
    img.src = urlImagem;
    el.appendChild(img);
  } else {
    el.classList.remove('modelo-icone-foto');
    el.textContent = textoIcone;
  }
}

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
    preencherIconeCartao(icone, modelo);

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

  // Em telas pequenas a galeria é um drawer: fecha para exibir o modelo escolhido.
  if (estaGaleriaAberta()) fecharGaleria({ restaurarFoco: false });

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
  renderizarIconeCabecalho(modelo);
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
    removerMiniatura(modelo.id);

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

/* --------------------------------------------------------------------------
   Drawer da galeria (telas ≤ 1279px)
   -------------------------------------------------------------------------- */

export function estaGaleriaAberta() {
  return !!(els.colunaGaleria && els.colunaGaleria.classList.contains('aberta'));
}

export function abrirGaleria() {
  if (!els.colunaGaleria) return;
  els.colunaGaleria.classList.add('aberta');
  if (els.scrimGaleria) els.scrimGaleria.hidden = false;
  if (els.btnAbrirGaleria) els.btnAbrirGaleria.setAttribute('aria-expanded', 'true');
  document.body.classList.add('galeria-aberta');
  if (els.btnFecharGaleria) {
    // O drawer usa visibility/transform com transição: foca no próximo quadro, quando já está visível.
    window.requestAnimationFrame(() => {
      try {
        if (estaGaleriaAberta()) els.btnFecharGaleria.focus({ preventScroll: true });
      } catch (erro) {
        /* elemento pode não ser focável */
      }
    });
  }
}

export function fecharGaleria({ restaurarFoco = true } = {}) {
  if (!els.colunaGaleria) return;
  const estavaAberta = estaGaleriaAberta();
  els.colunaGaleria.classList.remove('aberta');
  if (els.scrimGaleria) els.scrimGaleria.hidden = true;
  if (els.btnAbrirGaleria) els.btnAbrirGaleria.setAttribute('aria-expanded', 'false');
  document.body.classList.remove('galeria-aberta');
  if (restaurarFoco && estavaAberta && els.btnAbrirGaleria) {
    try {
      els.btnAbrirGaleria.focus({ preventScroll: true });
    } catch (erro) {
      /* elemento pode não ser focável */
    }
  }
}

let eventosGaleriaInicializados = false;

export function inicializarEventosGaleria() {
  if (eventosGaleriaInicializados) return;
  eventosGaleriaInicializados = true;

  if (els.btnAbrirGaleria) {
    els.btnAbrirGaleria.addEventListener('click', () => abrirGaleria());
  }
  if (els.btnFecharGaleria) {
    els.btnFecharGaleria.addEventListener('click', () => fecharGaleria());
  }
  if (els.scrimGaleria) {
    els.scrimGaleria.addEventListener('click', () => fecharGaleria());
  }
  window.addEventListener('keydown', (ev) => {
    if ((ev.key === 'Escape' || ev.key === 'Esc')
      && estaGaleriaAberta()
      && !document.querySelector('dialog[open]')) {
      fecharGaleria();
    }
  });

  // Se a janela crescer para o layout desktop com o drawer aberto, fecha o drawer
  // (o scrim e o bloqueio de rolagem não podem ficar presos na tela larga).
  if (typeof window.matchMedia === 'function') {
    const mqDesktop = window.matchMedia('(min-width: 1280px)');
    const aoMudarLargura = (ev) => {
      if (ev.matches && estaGaleriaAberta()) fecharGaleria({ restaurarFoco: false });
    };
    if (typeof mqDesktop.addEventListener === 'function') mqDesktop.addEventListener('change', aoMudarLargura);
    else if (typeof mqDesktop.addListener === 'function') mqDesktop.addListener(aoMudarLargura);
  }
}

/* --------------------------------------------------------------------------
   Atualização ao vivo das miniaturas (evento disparado por miniaturas.js)
   -------------------------------------------------------------------------- */

let eventoMiniaturaRegistrado = false;

function registrarEventoMiniatura() {
  if (eventoMiniaturaRegistrado) return;
  eventoMiniaturaRegistrado = true;
  window.addEventListener(EVENTO_MINIATURA, (ev) => {
    try {
      const detalhe = ev && ev.detail ? ev.detail : null;
      const id = detalhe && detalhe.modelId ? String(detalhe.modelId) : '';
      if (!id) return;

      const modelo = state.modelos.find((m) => m && m.id === id);
      if (modelo) {
        for (const botao of els.galeria.querySelectorAll('.cartao-modelo')) {
          if (botao.dataset.modelo !== id) continue;
          const icone = botao.querySelector('.cartao-icone');
          if (icone) preencherIconeCartao(icone, modelo);
        }
      }

      if (state.modeloId === id) {
        const atual = modeloAtual();
        if (atual) renderizarIconeCabecalho(atual);
      }
    } catch (erro) {
      /* atualização visual não deve interromper o fluxo */
    }
  });
}

registrarEventoMiniatura();
