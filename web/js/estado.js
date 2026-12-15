import { PERFIL_LIMPO_FALLBACK, PERFIL_LIMPO_ID } from './config.js';

/* --------------------------------------------------------------------------
   Estado global
   -------------------------------------------------------------------------- */

export const state = {
  modelos: [],
  modeloId: null,
  aba: 'frente',
  carregando: true,
  erroCarregamento: null,
  logos: [],
  importando: false,
  perfis: [{ ...PERFIL_LIMPO_FALLBACK }],
  materiais: [],
  qualidades: [],
  perfilPadrao: PERFIL_LIMPO_ID,
  perfilSelecionado: PERFIL_LIMPO_ID,
  perfilPreferido: null,
  perfilAlterado: false,
  perfisCarregando: false,
  perfisErro: null,
  fontes: [],
  fontePadrao: '',
  fontesErro: null,
  fontesCarregando: false,
  fontesCarregadas: false,
};

/** Dados de interface de cada modelo (não fazem parte do estado persistido). */
export const uiPorModelo = new Map();

/** IDs de modelos já excluídos: qualquer salvamento/preview tardio deles é ignorado. */
export const modelosExcluidos = new Set();


/* --------------------------------------------------------------------------
   Persistência local (preferências da interface)
   -------------------------------------------------------------------------- */

export function lerStorage(chave) {
  try {
    return window.localStorage.getItem(chave);
  } catch (erro) {
    return null;
  }
}

export function gravarStorage(chave, valor) {
  try {
    window.localStorage.setItem(chave, valor);
  } catch (erro) {
    /* armazenamento indisponível: segue sem persistir preferências */
  }
}

export function removerStorage(chave) {
  try {
    window.localStorage.removeItem(chave);
  } catch (erro) {
    /* armazenamento indisponível: nada a remover */
  }
}

/* --------------------------------------------------------------------------
   Seleção e snapshots
   -------------------------------------------------------------------------- */

export function uiDe(modelo) {
  let ui = uiPorModelo.get(modelo.id);
  if (!ui) {
    ui = {
      sujo: false,
      salvando: false,
      salvarDeNovo: false,
      promessaSalvar: null,
      timerSalvar: null,
      erroSalvar: null,
      ultimoSalvoEm: null,
      excluindo: false,
      excluido: modelosExcluidos.has(modelo.id),
      itemSelecionado: modelo.estado.itens.length ? 0 : -1,
      preview: null,
      previewVersao: 0,
      previewTimer: null,
      previewCarregando: false,
      previewSeq: 0,
      gerando: null,
      resultados: null,
      zipPreparando: false,
    };
    uiPorModelo.set(modelo.id, ui);
  }
  return ui;
}

export function modeloAtual() {
  if (!state.modeloId) return null;
  return state.modelos.find((m) => m.id === state.modeloId) || null;
}

export function eModeloAtual(modelo) {
  return !!modelo && modelo.id === state.modeloId;
}

export function itemAtual(modelo) {
  const ui = uiDe(modelo);
  const itens = modelo.estado.itens;
  if (ui.itemSelecionado < 0 || ui.itemSelecionado >= itens.length) return null;
  return itens[ui.itemSelecionado];
}

export function snapshotEstado(modelo) {
  return JSON.parse(JSON.stringify({
    parametros: modelo.estado.parametros || {},
    itens: modelo.estado.itens || [],
  }));
}
