/* ==========================================================================
   Centro de Modelos — configuração e constantes da interface
   ========================================================================== */

export const ATRASO_SALVAR = 700;
export const ATRASO_PREVIEW = 600;

export const CHAVE_MODELO_SALVO = 'centroDeModelos.modeloSelecionado';
export const CHAVE_DESTINO_FACE = 'centroDeModelos.destinoFace3d';
export const CHAVE_PERFIL_IMPRESSAO = 'centroDeModelos.perfilImpressao';
export const CHAVE_TEMA = 'centroDeModelos.tema';
export const CHAVE_MINIATURAS = 'centroDeModelos.miniaturas3d';

export const TEMA_CLARO = 'claro';
export const TEMA_ESCURO = 'escuro';

export const PERFIL_LIMPO_ID = 'limpo';
export const PERFIL_LIMPO_FALLBACK = {
  id: PERFIL_LIMPO_ID,
  nome: 'Sem perfil (limpo)',
  descricao: 'Exporta o .3mf sem configurações de impressão (arquivo limpo).',
};

/** Prefixo dos checkboxes "Incluir ..." que controlam os demais campos do mesmo grupo. */
export const PREFIXO_CONTROLE_INCLUSAO = 'incluir_';

/** Rótulo provisório para uma fonte salva que não está instalada/disponível. */
export const PREFIXO_FONTE_NAO_INSTALADA = 'Fonte atual (não instalada): ';

export const TIPOS_LOGO_PERMITIDOS = ['.svg', '.png'];
export const TIPOS_MODELO_PERMITIDOS = ['.stl', '.3mf'];
export const TAMANHO_MAXIMO_MODELO = 50 * 1024 * 1024;

/** Fallback de modelo protegido quando o manifesto/backend informa `protegido`. */
export const MODELO_BASE_ID = 'chaveiro_qr';

/**
 * Configuração específica dos modelos importados (seleção de face no 3D).
 * Destinos possíveis de uma face escolhida no 3D (campo do item + rótulo + cor do destaque).
 */
export const DESTINOS_FACE = [
  { id: 'nome', rotulo: 'Nome', nome: 'Nome', campo: 'superficie_nome', cor: '#3b82f6' },
  { id: 'logo', rotulo: 'Logo', nome: 'Logo', campo: 'superficie_logo', cor: '#8b5cf6' },
  { id: 'qr', rotulo: 'QR', nome: 'QR Code', campo: 'superficie_qr', cor: '#f59e0b' },
];
export const DESTINO_FACE_PADRAO = 'qr';
export const LIMITE_CLIQUE_PX = 3;
export const LIMITE_CLIQUE_MS = 350;
