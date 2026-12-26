import { CHAVE_TEMA, TEMA_CLARO, TEMA_ESCURO } from './config.js';
import { gravarStorage, lerStorage } from './estado.js';
import { els } from './dom.js';

/* --------------------------------------------------------------------------
   Tema claro / escuro (data-tema no <html>, preferência em localStorage)
   -------------------------------------------------------------------------- */

const CORES_TOPO = { [TEMA_CLARO]: '#f4f6fb', [TEMA_ESCURO]: '#0b1120' };

export function temaAtual() {
  return document.documentElement.dataset.tema === TEMA_ESCURO ? TEMA_ESCURO : TEMA_CLARO;
}

export function aplicarTema(tema) {
  const alvo = tema === TEMA_ESCURO ? TEMA_ESCURO : TEMA_CLARO;
  document.documentElement.dataset.tema = alvo;
  if (els.metaTema) els.metaTema.setAttribute('content', CORES_TOPO[alvo]);
  if (els.btnTema) {
    const escuro = alvo === TEMA_ESCURO;
    els.btnTema.setAttribute('aria-pressed', escuro ? 'true' : 'false');
    els.btnTema.setAttribute('aria-label', escuro ? 'Ativar tema claro' : 'Ativar tema escuro');
    els.btnTema.title = escuro
      ? 'Tema escuro ativo · clique para usar o tema claro'
      : 'Tema claro ativo · clique para usar o tema escuro';
  }
}

export function definirTema(tema, { persistir = true } = {}) {
  aplicarTema(tema);
  if (persistir) gravarStorage(CHAVE_TEMA, temaAtual());
}

export function alternarTema() {
  definirTema(temaAtual() === TEMA_ESCURO ? TEMA_CLARO : TEMA_ESCURO);
}

function temaPreferidoSalvo() {
  const salvo = lerStorage(CHAVE_TEMA);
  return (salvo === TEMA_CLARO || salvo === TEMA_ESCURO) ? salvo : '';
}

export function inicializarTema() {
  const prefereEscuro = typeof window.matchMedia === 'function'
    && window.matchMedia('(prefers-color-scheme: dark)').matches;
  aplicarTema(temaPreferidoSalvo() || (prefereEscuro ? TEMA_ESCURO : TEMA_CLARO));

  if (els.btnTema) els.btnTema.addEventListener('click', alternarTema);

  // Sem escolha manual salva, acompanha mudanças do tema do sistema operacional.
  if (typeof window.matchMedia === 'function') {
    const mq = window.matchMedia('(prefers-color-scheme: dark)');
    const aoMudarSistema = (ev) => {
      if (temaPreferidoSalvo()) return;
      aplicarTema(ev.matches ? TEMA_ESCURO : TEMA_CLARO);
    };
    if (typeof mq.addEventListener === 'function') mq.addEventListener('change', aoMudarSistema);
    else if (typeof mq.addListener === 'function') mq.addListener(aoMudarSistema);
  }
}
