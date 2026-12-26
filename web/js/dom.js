/* Acesso e criação de elementos de DOM. */

export const $ = (id) => document.getElementById(id);

export function criar(tag, classe, texto) {
  const el = document.createElement(tag);
  if (classe) el.className = classe;
  if (texto !== undefined && texto !== null) el.textContent = String(texto);
  return el;
}

/** Cria um <svg class="icone"><use href="#icone-<nome>"/></svg> a partir do sprite do index.html. */
export function criarIcone(nome, classe = 'icone') {
  const NS = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(NS, 'svg');
  svg.setAttribute('class', classe);
  svg.setAttribute('aria-hidden', 'true');
  svg.setAttribute('focusable', 'false');
  const use = document.createElementNS(NS, 'use');
  use.setAttribute('href', `#icone-${nome}`);
  svg.appendChild(use);
  return svg;
}

export function limpar(el) {
  while (el.firstChild) el.removeChild(el.firstChild);
}

function porClasse(seletor) {
  return Array.from(document.querySelectorAll(seletor));
}

export const els = {
  layout: $('layout'),
  // Cabeçalho e tema
  btnTema: $('btn-tema'),
  metaTema: $('meta-theme-color'),
  btnAbrirGaleria: $('btn-abrir-galeria'),
  // Galeria
  colunaGaleria: $('coluna-galeria'),
  scrimGaleria: $('scrim-galeria'),
  btnFecharGaleria: $('btn-fechar-galeria'),
  galeria: $('galeria'),
  contagemModelos: $('contagem-modelos'),
  btnImportarModelo: $('btn-importar-modelo'),
  btnImportarModeloTexto: $('btn-importar-modelo-texto'),
  inputImportarModelo: $('input-importar-modelo'),
  importarStatus: $('importar-status'),
  // Estados de página
  estadoCarregando: $('estado-carregando'),
  estadoErro: $('estado-erro'),
  estadoErroTexto: $('estado-erro-texto'),
  btnTentarCarregar: $('btn-tentar-carregar'),
  estadoVazio: $('estado-vazio'),
  // Cabeçalho do modelo
  conteudoModelo: $('conteudo-modelo'),
  modeloIcone: $('modelo-icone'),
  modeloNome: $('modelo-nome'),
  modeloDescricao: $('modelo-descricao'),
  estadoSalvamento: $('estado-salvamento'),
  estadoSalvamentoTexto: $('estado-salvamento-texto'),
  btnExcluirModelo: $('btn-excluir-modelo'),
  btnExcluirModeloTexto: $('btn-excluir-modelo-texto'),
  avisoErroModelo: $('aviso-erro-modelo'),
  // Editor
  btnNovoItem: $('btn-novo-item'),
  listaItens: $('lista-itens'),
  itensVazio: $('itens-vazio'),
  dadosItemSub: $('dados-item-sub'),
  formItem: $('form-item'),
  formItemVazio: $('form-item-vazio'),
  secaoParametros: $('secao-parametros'),
  contagemParametros: $('contagem-parametros'),
  formParametros: $('form-parametros'),
  parametrosVazio: $('parametros-vazio'),
  // Pré-visualização 3D
  previewNome: $('preview-nome'),
  previewSub: $('preview-sub'),
  btnExpandirPreview: $('btn-expandir-preview'),
  btnExpandirPreviewTexto: $('btn-expandir-preview-texto'),
  previewCaixa: $('preview-caixa'),
  previewExpandidoTopo: $('preview-expandido-topo'),
  previewExpandidoTitulo: $('preview-expandido-titulo'),
  previewExpandidoSub: $('preview-expandido-sub'),
  btnFecharExpandido: $('btn-fechar-expandido'),
  previewScrim: $('preview-scrim'),
  previewCena: $('preview-cena'),
  painel3d: $('painel-3d'),
  visor3d: $('visor3d'),
  visor3dMsg: $('visor3d-msg'),
  visor3dDica: $('visor3d-dica'),
  visor3dCamera: $('visor3d-camera'),
  btnCameraZoomIn: $('btn-camera-zoom-in'),
  btnCameraZoomOut: $('btn-camera-zoom-out'),
  btnCameraReset: $('btn-camera-reset'),
  visor3dBarba: $('visor3d-barra'),
  visor3dBarbaTexto: $('visor3d-barra-texto'),
  visor3dDestinos: $('visor3d-destinos'),
  visor3dModos: $('visor3d-modos'),
  dicaFaceForm: $('dica-face-form'),
  previewVazio: $('preview-vazio'),
  previewVazioTitulo: $('preview-vazio-titulo'),
  previewVazioTexto: $('preview-vazio-texto'),
  previewErro: $('preview-erro'),
  previewErroTexto: $('preview-erro-texto'),
  previewCarregando: $('preview-carregando'),
  previewDetalhes: $('preview-detalhes'),
  blocoInfo: $('bloco-info'),
  listaInfo: $('lista-info'),
  blocoAvisos: $('bloco-avisos'),
  listaAvisos: $('lista-avisos'),
  arquivoSugerido: $('arquivo-sugerido'),
  arquivoSugeridoValor: $('arquivo-sugerido-valor'),
  // Geração
  seletorMaterial: $('seletor-material'),
  seletorQualidade: $('seletor-qualidade'),
  perfilDescricao: $('perfil-descricao'),
  perfilAviso: $('perfil-aviso'),
  btnGerarEste: $('btn-gerar-este'),
  btnGerarTodos: $('btn-gerar-todos'),
  resultadosGeracao: $('resultados-geracao'),
  // Diversos
  listaLogos: $('lista-logos'),
  dialogo: $('dialogo-confirmar'),
  dialogoTitulo: $('dialogo-titulo'),
  dialogoMensagem: $('dialogo-mensagem'),
  dialogoCancelar: $('dialogo-cancelar'),
  dialogoConfirmarBtn: $('dialogo-confirmar-btn'),
  toasts: $('toasts'),
};

/** Lista de botões de uma barra de ferramentas (não é um snapshot: consulta ao vivo). */
export function botoesPorClasse(seletor) {
  return porClasse(seletor);
}
