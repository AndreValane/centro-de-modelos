import { CHAVE_PERFIL_IMPRESSAO, PERFIL_LIMPO_FALLBACK, PERFIL_LIMPO_ID } from '../config.js';
import { apiGet } from '../api.js';
import { gravarStorage, lerStorage, state } from '../estado.js';
import { els, limpar } from '../dom.js';
import { mensagemErro } from '../util.js';
import { normalizarCatalogoPerfis } from '../modelo.js';

/* --------------------------------------------------------------------------
   Perfis de impressão (Material × Qualidade)
   -------------------------------------------------------------------------- */

export function perfilPorId(id) {
  const alvo = (id === undefined || id === null) ? '' : String(id);
  return state.perfis.find((p) => p.id === alvo) || null;
}

export function nomeDoPerfil(id, nomeInformado) {
  const direto = (nomeInformado === undefined || nomeInformado === null) ? '' : String(nomeInformado).trim();
  if (direto) return direto;
  const alvo = (id === undefined || id === null) ? '' : String(id);
  if (!alvo) return '';
  const achado = perfilPorId(alvo);
  if (achado) return achado.nome;
  // Fallback: compõe o nome a partir do material/qualidade se o perfil não estiver na lista.
  for (const material of state.materiais) {
    for (const qualidade of state.qualidades) {
      if (`${material.id}_${qualidade.id}` === alvo) return `${material.nome} — ${qualidade.nome}`;
    }
  }
  return alvo;
}

/** O catálogo atual tem a grade material × qualidade (API nova)? */
function catalogoEmGrade() {
  const materiais = Array.isArray(state.materiais) ? state.materiais : [];
  const qualidades = Array.isArray(state.qualidades) ? state.qualidades : [];
  if (!materiais.length || !qualidades.length) return false;
  return state.perfis.some((p) => p
    && p.material && p.qualidade
    && materiais.some((m) => m.id === p.material)
    && qualidades.some((q) => q.id === p.qualidade));
}

/** Perfil efetivamente selecionado agora (id combinado material_qualidade; "limpo" como último fallback). */
export function perfilSelecionadoAtual() {
  const material = els.seletorMaterial ? String(els.seletorMaterial.value || '') : '';
  const qualidade = els.seletorQualidade ? String(els.seletorQualidade.value || '') : '';
  if (material && qualidade) {
    const combinado = `${material}_${qualidade}`;
    if (perfilPorId(combinado)) return combinado;
  }
  // Modo legado/fallback: o primeiro seletor lista diretamente os perfis disponíveis.
  if (material && perfilPorId(material)) return material;
  if (perfilPorId(state.perfilSelecionado)) return state.perfilSelecionado;
  return PERFIL_LIMPO_ID;
}

function descricaoDoPerfil(perfil) {
  if (!perfil) return '';
  const direta = String(perfil.descricao || '').trim();
  if (direta) return direta;
  const material = state.materiais.find((m) => m.id === perfil.material);
  const qualidade = state.qualidades.find((q) => q.id === perfil.qualidade);
  const partes = [];
  const descMaterial = material ? String(material.descricao || '').trim() : '';
  const descQualidade = qualidade ? String(qualidade.descricao || '').trim() : '';
  if (descMaterial) partes.push(descMaterial);
  if (descQualidade) partes.push(descQualidade);
  return partes.join(' · ');
}

export function atualizarDescricaoPerfil() {
  const perfil = perfilPorId(perfilSelecionadoAtual());
  if (els.perfilDescricao) {
    const descricao = descricaoDoPerfil(perfil);
    els.perfilDescricao.textContent = descricao;
    els.perfilDescricao.hidden = !descricao;
  }
  if (els.perfilAviso) {
    if (state.perfisErro) {
      els.perfilAviso.textContent = 'Não foi possível carregar os perfis de impressão. Usando o perfil limpo.';
      els.perfilAviso.hidden = false;
    } else {
      els.perfilAviso.hidden = true;
      els.perfilAviso.textContent = '';
    }
  }
}

function preencherSelect(select, opcoes, valor) {
  if (!select) return;
  limpar(select);
  for (const opcao of opcoes) {
    const el = document.createElement('option');
    el.value = opcao.id;
    el.textContent = opcao.nome;
    select.appendChild(el);
  }
  if (valor !== undefined && valor !== null && opcoes.some((o) => o.id === valor)) select.value = valor;
}

export function renderizarSeletorPerfis() {
  const selectMaterial = els.seletorMaterial;
  const selectQualidade = els.seletorQualidade;
  const perfis = (Array.isArray(state.perfis) && state.perfis.length) ? state.perfis.slice() : [{ ...PERFIL_LIMPO_FALLBACK }];
  if (!Array.isArray(state.materiais)) state.materiais = [];
  if (!Array.isArray(state.qualidades)) state.qualidades = [];

  // Preferência: escolha explícita do usuário > valor salvo > padrão da API > "limpo"/primeiro.
  let desejado;
  if (state.perfilAlterado && perfis.some((p) => p.id === state.perfilSelecionado)) desejado = state.perfilSelecionado;
  else if (state.perfilPreferido && perfis.some((p) => p.id === state.perfilPreferido)) desejado = state.perfilPreferido;
  else if (perfis.some((p) => p.id === state.perfilPadrao)) desejado = state.perfilPadrao;
  else if (perfis.some((p) => p.id === PERFIL_LIMPO_ID)) desejado = PERFIL_LIMPO_ID;
  else desejado = perfis[0].id;

  if (catalogoEmGrade()) {
    const materiais = state.materiais.slice();
    const qualidades = state.qualidades.slice();
    let perfil = perfis.find((p) => p.id === desejado) || null;
    if (!perfil || !perfil.material || !perfil.qualidade) {
      perfil = perfis.find((p) => p.material && p.qualidade) || null;
    }
    let materialId = perfil && materiais.some((m) => m.id === perfil.material) ? perfil.material : '';
    let qualidadeId = perfil && qualidades.some((q) => q.id === perfil.qualidade) ? perfil.qualidade : '';
    if (!materialId || !qualidadeId || !perfis.some((p) => p.id === `${materialId}_${qualidadeId}`)) {
      const valido = perfis.find((p) => p.material && p.qualidade
        && materiais.some((m) => m.id === p.material)
        && qualidades.some((q) => q.id === p.qualidade)
        && p.id === `${p.material}_${p.qualidade}`);
      const escolhido = valido || perfis.find((p) => p.material && p.qualidade) || null;
      if (escolhido) {
        materialId = escolhido.material;
        qualidadeId = escolhido.qualidade;
        perfil = escolhido;
      }
    }
    preencherSelect(selectMaterial, materiais, materialId);
    preencherSelect(selectQualidade, qualidades, qualidadeId);
    if (selectQualidade) selectQualidade.disabled = qualidades.length === 0;
    state.perfilSelecionado = (perfil && perfilPorId(perfil.id)) ? perfil.id : desejado;
  } else {
    // Fallback/legado: sem grade material × qualidade, lista os perfis disponíveis no primeiro seletor.
    const opcoes = perfis.map((p) => ({ id: p.id, nome: p.nome || p.id }));
    preencherSelect(selectMaterial, opcoes, desejado);
    preencherSelect(selectQualidade, [{ id: '', nome: '—' }], '');
    if (selectQualidade) selectQualidade.disabled = true;
    state.perfilSelecionado = desejado;
  }
  atualizarDescricaoPerfil();
}

function selecionarPerfilNoCatalogo(id) {
  const perfil = perfilPorId(id);
  if (!perfil) return;
  state.perfilAlterado = true;
  state.perfilSelecionado = id;
  state.perfilPreferido = id;
  gravarStorage(CHAVE_PERFIL_IMPRESSAO, id);
  if (catalogoEmGrade()) {
    if (els.seletorMaterial && perfil.material) els.seletorMaterial.value = perfil.material;
    if (els.seletorQualidade && perfil.qualidade) els.seletorQualidade.value = perfil.qualidade;
  } else if (els.seletorMaterial) {
    els.seletorMaterial.value = perfil.id;
  }
  atualizarDescricaoPerfil();
}

function aoMudarMaterial() {
  const materialId = els.seletorMaterial ? String(els.seletorMaterial.value || '') : '';
  if (!catalogoEmGrade()) {
    if (perfilPorId(materialId)) selecionarPerfilNoCatalogo(materialId);
    return;
  }
  if (!state.materiais.some((m) => m.id === materialId)) return;
  const qualidadeAtual = els.seletorQualidade ? String(els.seletorQualidade.value || '') : '';
  let perfil = perfilPorId(`${materialId}_${qualidadeAtual}`);
  if (!perfil) {
    const qualidade = state.qualidades.find((q) => perfilPorId(`${materialId}_${q.id}`));
    if (qualidade) perfil = perfilPorId(`${materialId}_${qualidade.id}`);
  }
  if (!perfil) perfil = state.perfis.find((p) => p.material === materialId) || null;
  if (!perfil) {
    renderizarSeletorPerfis();
    return;
  }
  selecionarPerfilNoCatalogo(perfil.id);
}

function aoMudarQualidade() {
  const qualidadeId = els.seletorQualidade ? String(els.seletorQualidade.value || '') : '';
  if (!catalogoEmGrade()) {
    if (perfilPorId(qualidadeId)) selecionarPerfilNoCatalogo(qualidadeId);
    return;
  }
  if (!state.qualidades.some((q) => q.id === qualidadeId)) return;
  const materialAtual = els.seletorMaterial ? String(els.seletorMaterial.value || '') : '';
  let perfil = perfilPorId(`${materialAtual}_${qualidadeId}`);
  if (!perfil) {
    const material = state.materiais.find((m) => perfilPorId(`${m.id}_${qualidadeId}`));
    if (material) perfil = perfilPorId(`${material.id}_${qualidadeId}`);
  }
  if (!perfil) perfil = state.perfis.find((p) => p.qualidade === qualidadeId) || null;
  if (!perfil) {
    renderizarSeletorPerfis();
    return;
  }
  selecionarPerfilNoCatalogo(perfil.id);
}

export function inicializarEventosPerfis() {
  if (els.seletorMaterial) els.seletorMaterial.addEventListener('change', aoMudarMaterial);
  if (els.seletorQualidade) els.seletorQualidade.addEventListener('change', aoMudarQualidade);
}

export async function carregarPerfis() {
  state.perfisCarregando = true;
  try {
    const dados = await apiGet('/api/perfis');
    if (!dados || dados.ok !== true) {
      throw new Error((dados && dados.erro) || 'O servidor não retornou os perfis de impressão.');
    }
    const catalogo = normalizarCatalogoPerfis(dados);
    if (!catalogo.perfis.length) throw new Error('O servidor não retornou nenhum perfil de impressão.');
    const padrao = catalogo.padrao
      || (catalogo.perfis.some((p) => p.id === PERFIL_LIMPO_ID) ? PERFIL_LIMPO_ID : catalogo.perfis[0].id);
    if (!state.perfilPreferido) state.perfilPreferido = lerStorage(CHAVE_PERFIL_IMPRESSAO);
    state.materiais = catalogo.materiais;
    state.qualidades = catalogo.qualidades;
    state.perfis = catalogo.perfis;
    state.perfilPadrao = padrao;
    state.perfisErro = null;
  } catch (erro) {
    // Mantém a geração funcional com o perfil limpo e avisa discretamente.
    state.materiais = [];
    state.qualidades = [];
    state.perfis = [{ ...PERFIL_LIMPO_FALLBACK }];
    state.perfilPadrao = PERFIL_LIMPO_ID;
    state.perfisErro = mensagemErro(erro);
  } finally {
    state.perfisCarregando = false;
    renderizarSeletorPerfis();
  }
}
