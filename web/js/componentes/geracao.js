import { PERFIL_LIMPO_ID } from '../config.js';
import { apiPost, apiPostBlob } from '../api.js';
import { eModeloAtual, modeloAtual, snapshotEstado, uiDe } from '../estado.js';
import { criar, criarIcone, els, limpar } from '../dom.js';
import { dispararDownload, formatarDecimal, formatarInteiro, mensagemErro, urlSegura } from '../util.js';
import { resumoItem } from '../modelo.js';
import { mostrarToast } from './avisos.js';
import { agendarSalvamento, atualizarSelo, salvarEstado } from './persistencia.js';
import { nomeDoPerfil, perfilSelecionadoAtual } from './perfis.js';

/* --------------------------------------------------------------------------
   Geração de arquivos .3mf e resultados
   -------------------------------------------------------------------------- */

export function configurarBotaoGerar(botao, ocupado, textoNormal, textoOcupado) {
  limpar(botao);
  if (ocupado) {
    const spinner = criar('span', 'spinner');
    spinner.setAttribute('aria-hidden', 'true');
    botao.append(spinner, criar('span', '', textoOcupado));
  } else {
    botao.appendChild(criar('span', '', textoNormal));
  }
}

export function renderizarBotoesGerar() {
  const modelo = modeloAtual();
  if (!modelo) return;
  const ui = uiDe(modelo);
  const semItens = modelo.estado.itens.length === 0;
  const gerando = ui.gerando;

  configurarBotaoGerar(els.btnGerarEste, gerando === 'este', 'Gerar este (.3mf)', 'Gerando…');
  configurarBotaoGerar(els.btnGerarTodos, gerando === 'todos', 'Gerar todos (.3mf)', 'Gerando…');

  els.btnGerarEste.disabled = !!gerando || semItens;
  els.btnGerarTodos.disabled = !!gerando || semItens;
  els.btnGerarEste.title = semItens ? 'Crie ao menos um item para gerar.' : 'Gera somente o item selecionado.';
  els.btnGerarTodos.title = semItens ? 'Crie ao menos um item para gerar.' : 'Gera um arquivo .3mf para cada item da lista.';
}

export async function gerar(modelo, indice) {
  const ui = uiDe(modelo);
  if (ui.gerando || ui.excluindo || ui.excluido) return;
  if (!modelo.estado.itens.length) {
    mostrarToast('Crie ao menos um item antes de gerar.', 'erro');
    return;
  }
  if (indice !== null && (indice < 0 || indice >= modelo.estado.itens.length)) return;

  // Perfil escolhido no momento do clique; enviado mesmo que /api/perfis ainda esteja carregando.
  const perfilId = perfilSelecionadoAtual();
  const perfilNomeSelecionado = nomeDoPerfil(perfilId) || PERFIL_LIMPO_ID;

  ui.gerando = indice === null ? 'todos' : 'este';
  ui.resultados = {
    carregando: true, resultados: [], erros: [], quando: null, salvou: false,
    perfil: perfilId, perfilNome: perfilNomeSelecionado,
  };
  if (eModeloAtual(modelo)) {
    renderizarBotoesGerar();
    renderizarResultados();
  }

  const payload = snapshotEstado(modelo);
  const enviado = JSON.stringify(payload);

  // Salva o estado antes de gerar
  await salvarEstado(modelo);
  if (ui.excluido) return;

  let resposta = null;
  let erroHttp = null;
  try {
    resposta = await apiPost(`/api/modelos/${encodeURIComponent(modelo.id)}/gerar`, {
      parametros: payload.parametros,
      itens: payload.itens,
      indice: indice === null ? null : indice,
      perfil: perfilId,
    });
    if (resposta && resposta.ok === false) {
      erroHttp = (resposta.erro !== undefined && resposta.erro !== null && String(resposta.erro).trim())
        ? String(resposta.erro)
        : 'Não foi possível gerar os arquivos.';
      resposta = null;
    }
  } catch (erro) {
    erroHttp = mensagemErro(erro);
  }

  // O modelo pode ter sido excluído enquanto os arquivos eram gerados.
  if (ui.excluido) return;

  ui.gerando = null;

  // O backend salva o estado ao gerar; se nada mudou desde o envio, considera-se salvo
  if (!erroHttp) {
    if (JSON.stringify(snapshotEstado(modelo)) === enviado) {
      if (ui.timerSalvar) {
        clearTimeout(ui.timerSalvar);
        ui.timerSalvar = null;
      }
      ui.sujo = false;
      ui.erroSalvar = null;
      ui.ultimoSalvoEm = Date.now();
    } else {
      agendarSalvamento(modelo);
    }
  }

  const resultados = resposta && Array.isArray(resposta.resultados) ? resposta.resultados : [];
  const erros = resposta && Array.isArray(resposta.erros) ? resposta.erros.slice() : [];
  if (erroHttp) {
    let nomeErro = 'Geração de todos os itens';
    if (indice !== null) {
      const item = payload.itens[indice] || {};
      nomeErro = (item && typeof item === 'object' ? resumoItem(modelo, item, indice).nome : '') || 'Item selecionado';
    }
    erros.push({
      indice: indice === null ? null : indice,
      nome: nomeErro,
      erro: erroHttp,
    });
  }
  // Perfil usado: o retornado pela API (topo ou resultado) ou, na ausência, o nome do seletor.
  const primeiroResultado = resultados.find((it) => it && typeof it === 'object') || null;
  const perfilIdResposta = (resposta && resposta.perfil !== undefined && resposta.perfil !== null && String(resposta.perfil) !== '')
    ? String(resposta.perfil)
    : ((primeiroResultado && primeiroResultado.perfil !== undefined && primeiroResultado.perfil !== null && String(primeiroResultado.perfil) !== '')
      ? String(primeiroResultado.perfil)
      : perfilId);
  const perfilNomeResposta = nomeDoPerfil(
    perfilIdResposta,
    (resposta && resposta.perfil_nome) || (primeiroResultado && primeiroResultado.perfil_nome) || ''
  ) || perfilNomeSelecionado;

  ui.resultados = {
    carregando: false,
    resultados,
    erros,
    quando: Date.now(),
    salvou: !erroHttp,
    perfil: perfilIdResposta,
    perfilNome: perfilNomeResposta,
  };

  if (eModeloAtual(modelo)) {
    renderizarBotoesGerar();
    atualizarSelo();
    renderizarResultados();

    const totalOk = resultados.length;
    if (totalOk && !erros.length) {
      mostrarToast(totalOk === 1 ? 'Arquivo gerado e lista salva.' : `${totalOk} arquivos gerados e lista salva.`, 'sucesso');
    } else if (totalOk && erros.length) {
      mostrarToast(`${totalOk} arquivo(s) gerado(s) e ${erros.length} com erro.`, 'info');
    } else if (erros.length) {
      mostrarToast('Não foi possível gerar os arquivos.', 'erro');
    }
  }
}

export function renderizarResultados() {
  const modelo = modeloAtual();
  if (!modelo) return;
  const ui = uiDe(modelo);
  const r = ui.resultados;
  limpar(els.resultadosGeracao);
  if (!r) return;

  if (r.carregando) {
    const caixa = criar('div', 'resultado-carregando');
    const spinner = criar('span', 'spinner');
    spinner.setAttribute('aria-hidden', 'true');
    const texto = ui.gerando === 'todos'
      ? 'Gerando os arquivos .3mf… isso pode levar alguns instantes.'
      : 'Gerando o arquivo .3mf…';
    caixa.append(spinner, criar('span', '', texto));
    els.resultadosGeracao.appendChild(caixa);
    return;
  }

  const resultados = Array.isArray(r.resultados) ? r.resultados : [];
  const erros = Array.isArray(r.erros) ? r.erros : [];
  if (!resultados.length && !erros.length) return;

  const cabecalho = criar('div', 'resultados-cabecalho');
  const total = resultados.length;
  const perfilNome = r.perfilNome || nomeDoPerfil(r.perfil);
  const blocoTitulo = criar('div', 'resultados-titulo');
  blocoTitulo.appendChild(criar('strong', '', total === 0 ? 'Nenhum arquivo gerado' : (total === 1 ? '1 arquivo gerado' : `${total} arquivos gerados`)));
  if (perfilNome) {
    const perfilEl = criar('span', 'resultados-perfil', `Perfil: ${perfilNome}`);
    perfilEl.title = r.perfil ? `Perfil usado na geração: ${r.perfil}` : 'Perfil usado na geração';
    blocoTitulo.appendChild(perfilEl);
  }
  cabecalho.appendChild(blocoTitulo);

  const acoes = criar('div', 'resultados-acoes');
  if (r.salvou) {
    const selo = criar('span', 'selo selo-sucesso', '✓ Lista salva');
    selo.title = r.quando
      ? `Estado salvo pelo servidor ao gerar (${new Date(r.quando).toLocaleTimeString('pt-BR')}).`
      : 'Estado salvo pelo servidor.';
    acoes.appendChild(selo);
  }
  const arquivosZip = resultados
    .map((item) => (item && typeof item === 'object' && item.arquivo) ? String(item.arquivo) : '')
    .filter(Boolean);
  if (arquivosZip.length) {
    const btnZip = criar('button', 'botao botao-secundario botao-pequeno botao-zip');
    btnZip.type = 'button';
    btnZip.id = 'btn-baixar-zip';
    btnZip.title = 'Baixar todos os arquivos gerados em um único .zip';
    if (ui.zipPreparando) {
      const spinner = criar('span', 'spinner');
      spinner.setAttribute('aria-hidden', 'true');
      btnZip.append(spinner, criar('span', '', 'Preparando ZIP…'));
      btnZip.disabled = true;
      btnZip.setAttribute('aria-busy', 'true');
    } else {
      btnZip.textContent = 'Baixar todos (.zip)';
    }
    btnZip.addEventListener('click', () => baixarZip(modelo));
    acoes.appendChild(btnZip);
  }
  if (acoes.children.length) cabecalho.appendChild(acoes);
  els.resultadosGeracao.appendChild(cabecalho);

  for (const item of resultados) {
    if (!item || typeof item !== 'object') continue;
    const cartao = criar('div', 'resultado-item ok');

    const nome = criar('div', 'resultado-nome');
    const marca = criar('span', 'marca-ok', '✓');
    marca.setAttribute('aria-hidden', 'true');
    nome.append(marca, criar('span', '', item.nome || 'Item'));
    cartao.appendChild(nome);

    const metaPartes = [];
    if (typeof item.tamanho_mb === 'number' && Number.isFinite(item.tamanho_mb)) metaPartes.push(`${formatarDecimal(item.tamanho_mb, 2)} MB`);
    if (typeof item.verts === 'number' && Number.isFinite(item.verts)) metaPartes.push(`${formatarInteiro(item.verts)} vértices`);
    if (typeof item.tris === 'number' && Number.isFinite(item.tris)) metaPartes.push(`${formatarInteiro(item.tris)} triângulos`);
    if (item.arquivo) metaPartes.push(`Arquivo: ${item.arquivo}`);
    if (metaPartes.length) cartao.appendChild(criar('div', 'resultado-meta', metaPartes.join(' · ')));

    // Perfil individual do resultado (quando a API manda e difere do perfil do cabeçalho).
    const perfilItemNome = nomeDoPerfil(item.perfil, item.perfil_nome);
    if (perfilItemNome && perfilItemNome !== perfilNome) {
      cartao.appendChild(criar('div', 'resultado-meta resultado-meta-perfil', `Perfil: ${perfilItemNome}`));
    }

    const arquivo = item.arquivo ? String(item.arquivo) : 'arquivo.3mf';
    const fallbackUrl = '/saida/' + encodeURIComponent(arquivo);
    const link = criar('a', 'botao botao-primario botao-pequeno botao-download');
    link.append(criarIcone('baixar'), criar('span', '', `Baixar ${arquivo}`));
    link.href = urlSegura(item.url, fallbackUrl);
    link.setAttribute('download', arquivo);
    link.title = 'Baixar o arquivo .3mf gerado';
    cartao.appendChild(link);

    const avisos = Array.isArray(item.avisos) ? item.avisos : [];
    if (avisos.length) {
      cartao.appendChild(criar('div', 'resultado-meta resultado-meta-aviso', 'Avisos:'));
      const lista = criar('ul', 'resultado-avisos');
      for (const aviso of avisos) lista.appendChild(criar('li', '', aviso));
      cartao.appendChild(lista);
    }

    const info = Array.isArray(item.info) ? item.info : [];
    if (info.length) {
      const detalhes = document.createElement('details');
      detalhes.className = 'resultado-detalhes';
      detalhes.appendChild(criar('summary', '', 'Detalhes da geração'));
      const lista = document.createElement('ul');
      for (const linha of info) lista.appendChild(criar('li', '', linha));
      detalhes.appendChild(lista);
      cartao.appendChild(detalhes);
    }

    els.resultadosGeracao.appendChild(cartao);
  }

  for (const erro of erros) {
    const cartao = criar('div', 'resultado-item erro');
    const nome = criar('div', 'resultado-nome');
    const marca = criar('span', '', '✕');
    marca.setAttribute('aria-hidden', 'true');
    nome.append(marca, criar('span', '', (erro && erro.nome) ? erro.nome : 'Falha na geração'));
    cartao.appendChild(nome);
    cartao.appendChild(criar('div', 'resultado-meta', (erro && erro.erro) ? String(erro.erro) : 'Erro desconhecido.'));
    els.resultadosGeracao.appendChild(cartao);
  }
}

export async function baixarZip(modelo) {
  if (!modelo) return;
  const ui = uiDe(modelo);
  if (ui.zipPreparando || ui.excluindo || ui.excluido) return;
  const r = ui.resultados;
  const arquivos = (r && Array.isArray(r.resultados) ? r.resultados : [])
    .map((item) => (item && typeof item === 'object' && item.arquivo) ? String(item.arquivo) : '')
    .filter(Boolean);
  if (!arquivos.length) {
    mostrarToast('Nenhum arquivo gerado para baixar.', 'info');
    return;
  }

  ui.zipPreparando = true;
  if (eModeloAtual(modelo)) renderizarResultados();

  try {
    const blob = await apiPostBlob('/api/zip', { arquivos }, {
      mensagemJson: 'O servidor não retornou um arquivo ZIP.',
      mensagemVazia: 'O servidor retornou um arquivo ZIP vazio.',
    });
    dispararDownload(blob, 'chaveiros.zip');
    mostrarToast(arquivos.length === 1 ? 'ZIP com 1 arquivo baixado.' : `ZIP com ${arquivos.length} arquivos baixado.`, 'sucesso');
  } catch (erro) {
    mostrarToast('Não foi possível baixar o ZIP: ' + mensagemErro(erro), 'erro');
  } finally {
    ui.zipPreparando = false;
    if (eModeloAtual(modelo)) renderizarResultados();
  }
}
