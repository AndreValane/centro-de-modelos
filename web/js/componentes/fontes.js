/* ==========================================================================
   Fontes disponíveis (GET /api/fontes)
   ========================================================================== */

import { PREFIXO_FONTE_NAO_INSTALADA } from '../config.js';
import { apiGet } from '../api.js';
import { state } from '../estado.js';
import { mensagemErro } from '../util.js';

/** Normaliza uma lista de opções de fonte ({ valor, rotulo } ou string) sem duplicatas. */
export function normalizarOpcoesFonte(brutas) {
  const lista = [];
  const vistos = new Set();
  if (!Array.isArray(brutas)) return lista;
  for (const bruto of brutas) {
    let valor = '';
    let rotulo = '';
    if (typeof bruto === 'string') {
      valor = bruto;
      rotulo = bruto;
    } else if (bruto && typeof bruto === 'object') {
      if (bruto.valor === undefined || bruto.valor === null) continue;
      valor = String(bruto.valor);
      rotulo = (bruto.rotulo !== undefined && bruto.rotulo !== null && String(bruto.rotulo).trim() !== '')
        ? String(bruto.rotulo)
        : valor;
    } else {
      continue;
    }
    if (!valor || !valor.trim() || vistos.has(valor)) continue;
    vistos.add(valor);
    lista.push({ valor, rotulo });
  }
  return lista;
}

/** Valida e normaliza a resposta de GET /api/fontes. */
export function normalizarRespostaFontes(dados) {
  if (!dados || typeof dados !== 'object' || dados.ok === false) {
    throw new Error((dados && dados.erro) || 'O servidor não retornou a lista de fontes.');
  }
  if (dados.fontes !== undefined && dados.fontes !== null && !Array.isArray(dados.fontes)) {
    throw new Error('Resposta inválida do servidor.');
  }
  const fontes = normalizarOpcoesFonte(dados.fontes);
  const padrao = (dados.padrao === undefined || dados.padrao === null) ? '' : String(dados.padrao);
  return { fontes, padrao };
}

/** Opções efetivas para um campo `tipo: "fonte"`: lista da API ou `campo.opcoes` como fallback. */
export function opcoesFonteDoCampo(campo, estado = state) {
  if (estado && Array.isArray(estado.fontes) && estado.fontes.length) {
    return estado.fontes.map((o) => ({ valor: String(o.valor), rotulo: String(o.rotulo) }));
  }
  return normalizarOpcoesFonte(campo && campo.opcoes);
}

/**
 * Monta as opções do select de fonte e decide a seleção inicial.
 * - valor vazio: seleciona o padrão (ou a primeira opção) sem gravar nada;
 * - valor fora da lista: adiciona opção provisória "Fonte atual (não instalada): <valor>";
 * - sem opções disponíveis: sinaliza fallback para input de texto.
 */
export function montarOpcoesFonte(campo, valorAtual, estado = state) {
  const base = opcoesFonteDoCampo(campo, estado);
  if (!base.length) return { opcoes: [], selecionado: -1, semOpcoes: true };

  const opcoes = base.map((o) => ({ valor: String(o.valor), rotulo: String(o.rotulo) }));
  const atual = (valorAtual === undefined || valorAtual === null) ? '' : String(valorAtual);
  // Caminhos de fonte no Windows diferem apenas em maiúsculas/minúsculas
  // (ex.: C:/Windows/Fonts/... x C:/WINDOWS/Fonts/...): compare normalizado.
  const chaveFonte = (v) => String(v || '').replace(/\\/g, '/').trim().toLowerCase();
  let selecionado = -1;

  if (atual !== '') {
    const alvo = chaveFonte(atual);
    selecionado = opcoes.findIndex((o) => chaveFonte(o.valor) === alvo);
    if (selecionado < 0) {
      opcoes.push({
        valor: atual,
        rotulo: PREFIXO_FONTE_NAO_INSTALADA + atual,
        provisoria: true,
      });
      selecionado = opcoes.length - 1;
    }
  } else {
    const padrao = (estado && estado.fontePadrao !== undefined && estado.fontePadrao !== null)
      ? String(estado.fontePadrao)
      : '';
    if (padrao !== '') selecionado = opcoes.findIndex((o) => o.valor === padrao);
    if (selecionado < 0) selecionado = 0;
  }

  return { opcoes, selecionado, semOpcoes: false };
}

/** Carrega a lista de fontes no início; em caso de falha mantém a tela funcional. */
export async function carregarFontes() {
  state.fontesCarregando = true;
  try {
    const dados = await apiGet('/api/fontes');
    if (!dados || dados.ok !== true) {
      throw new Error((dados && dados.erro) || 'O servidor não retornou a lista de fontes.');
    }
    const { fontes, padrao } = normalizarRespostaFontes(dados);
    state.fontes = fontes;
    state.fontePadrao = padrao;
    state.fontesErro = null;
    return true;
  } catch (erro) {
    state.fontes = [];
    state.fontePadrao = '';
    state.fontesErro = mensagemErro(erro);
    return false;
  } finally {
    state.fontesCarregando = false;
    state.fontesCarregadas = true;
  }
}
