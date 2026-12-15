import { apiGet } from '../api.js';
import { state } from '../estado.js';
import { els, limpar } from '../dom.js';

export async function carregarLogos() {
  try {
    const dados = await apiGet('/api/logos');
    if (dados && dados.ok && Array.isArray(dados.logos)) {
      state.logos = dados.logos.filter((l) => l && l.nome);
      renderizarDatalistLogos();
    }
  } catch (erro) {
    /* silencioso: o campo de logo continua aceitando caminho manual */
  }
}

export function renderizarDatalistLogos() {
  limpar(els.listaLogos);
  for (const logo of state.logos) {
    const nome = String(logo.nome || '');
    if (!nome) continue;
    const url = String(logo.url || ('/logos/' + nome));
    const opcao = document.createElement('option');
    opcao.value = url.replace(/^\/+/, ''); // ex.: "logos/instagram.svg"
    opcao.label = nome;
    els.listaLogos.appendChild(opcao);
  }
}
