import { TAMANHO_MAXIMO_MODELO, TIPOS_MODELO_PERMITIDOS } from '../config.js';
import { apiPost } from '../api.js';
import { state, uiPorModelo } from '../estado.js';
import { criar, els } from '../dom.js';
import {
  descreverDimensoes,
  encurtar,
  extensaoDoArquivo,
  formatarInteiro,
  formatarTamanhoArquivo,
  lerArquivoComoDataURL,
  mensagemErro,
} from '../util.js';
import { mostrarToast } from './avisos.js';
import { salvarEstado } from './persistencia.js';
import { carregarModelos } from './galeria.js';

/* --------------------------------------------------------------------------
   Importação de modelos STL / 3MF
   -------------------------------------------------------------------------- */

export function atualizarBotaoImportar(ocupado) {
  const botao = els.btnImportarModelo;
  const rotulo = els.btnImportarModeloTexto;
  if (!botao || !rotulo) return;
  botao.disabled = !!ocupado;
  botao.setAttribute('aria-busy', ocupado ? 'true' : 'false');
  if (els.inputImportarModelo) els.inputImportarModelo.disabled = !!ocupado;
  if (ocupado) {
    if (!botao.querySelector('.spinner')) {
      const spinner = criar('span', 'spinner');
      spinner.setAttribute('aria-hidden', 'true');
      botao.insertBefore(spinner, rotulo);
    }
    rotulo.textContent = 'Importando modelo…';
  } else {
    const spinner = botao.querySelector('.spinner');
    if (spinner) spinner.remove();
    rotulo.textContent = 'Importar STL / 3MF';
  }
}

export function mostrarStatusImportacao(texto) {
  if (!els.importarStatus) return;
  if (!texto) {
    els.importarStatus.hidden = true;
    els.importarStatus.textContent = '';
    return;
  }
  els.importarStatus.textContent = texto;
  els.importarStatus.hidden = false;
}

export async function salvarPendenciasAntesDeImportar() {
  const promessas = [];
  for (const modelo of state.modelos) {
    const ui = uiPorModelo.get(modelo.id);
    if (!ui) continue;
    if (ui.sujo || ui.timerSalvar || ui.salvando || ui.promessaSalvar) {
      promessas.push(salvarEstado(modelo));
    }
  }
  if (promessas.length) await Promise.allSettled(promessas);
}

export async function importarModeloArquivo(arquivo) {
  if (!arquivo || state.importando) return;

  const nomeOriginal = arquivo.name || 'modelo.stl';
  const extensao = extensaoDoArquivo(nomeOriginal);
  if (!TIPOS_MODELO_PERMITIDOS.includes(extensao)) {
    mostrarToast('Formato não suportado. Escolha um arquivo STL (.stl) ou 3MF (.3mf).', 'erro');
    return;
  }
  if (Number(arquivo.size) > TAMANHO_MAXIMO_MODELO) {
    mostrarToast(
      `O arquivo tem ${formatarTamanhoArquivo(arquivo.size)} e excede o limite de importação de 50 MB.`,
      'erro'
    );
    return;
  }

  const nomeSemExtensao = nomeOriginal.replace(/\.[^.]+$/, '') || 'Modelo importado';
  const respostaNome = window.prompt('Nome do modelo (opcional):', nomeSemExtensao);
  if (respostaNome === null) {
    mostrarToast('Importação cancelada.', 'info');
    return;
  }
  const nome = String(respostaNome).trim() || nomeSemExtensao;

  state.importando = true;
  atualizarBotaoImportar(true);
  mostrarStatusImportacao(`Importando "${encurtar(nomeOriginal, 52)}"…`);

  try {
    const dataUrl = await lerArquivoComoDataURL(arquivo);
    const resp = await apiPost('/api/importar', {
      nome_arquivo: nomeOriginal,
      conteudo: dataUrl,
      nome,
    });
    if (!resp || resp.ok !== true) {
      throw new Error((resp && resp.erro) || 'O servidor não confirmou a importação.');
    }

    const id = resp.id ? String(resp.id) : '';

    // Preserva edições pendentes dos outros modelos antes de recarregar a lista.
    await salvarPendenciasAntesDeImportar();
    if (id) await carregarModelos({ selecionarId: id });
    else await carregarModelos();

    const resumo = [`Modelo "${nome}" importado.`];
    const dimensoes = descreverDimensoes(resp.dimensoes);
    if (dimensoes) resumo.push(dimensoes);
    const faces = Number(resp.faces);
    if (resp.faces !== undefined && resp.faces !== null && Number.isFinite(faces)) {
      resumo.push(`${formatarInteiro(faces)} ${faces === 1 ? 'face' : 'faces'}`);
    }
    mostrarToast(resumo.join(' '), 'sucesso');

    const avisos = Array.isArray(resp.avisos) ? resp.avisos.filter((a) => a) : [];
    if (avisos.length) {
      mostrarToast(`Aviso${avisos.length > 1 ? 's' : ''}: ${avisos.join(' ')}`, 'info');
    }

    if (state.erroCarregamento) {
      mostrarToast('O modelo foi importado, mas a galeria não pôde ser atualizada: ' + state.erroCarregamento, 'erro');
    } else if (id && !state.modelos.some((m) => m.id === id)) {
      mostrarToast('O modelo foi importado, mas não apareceu na lista. Recarregue a página para vê-lo.', 'erro');
    }
  } catch (erro) {
    mostrarToast('Não foi possível importar o modelo: ' + mensagemErro(erro), 'erro');
  } finally {
    state.importando = false;
    atualizarBotaoImportar(false);
    mostrarStatusImportacao('');
    if (els.inputImportarModelo) els.inputImportarModelo.value = '';
  }
}
