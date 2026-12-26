import { CHAVE_MINIATURAS } from '../config.js';
import { lerStorage, modelosExcluidos, snapshotEstado, state } from '../estado.js';
import { apiPost } from '../api.js';
import { gerarMiniatura3D } from './visor3d.js';

/* --------------------------------------------------------------------------
   Miniaturas 3D dos modelos (geradas no navegador e cacheadas em localStorage)
   -------------------------------------------------------------------------- */

export const EVENTO_MINIATURA = 'centro-miniatura-atualizada';

const ATRASO_MINIATURA = 700;
const PAUSA_ENTRE_MODELOS = 120;
const LIMITE_DATA_URL = 600000;
const TAMANHO_FALLBACK = 160;
const MAX_MINIATURAS = 30;

/** Mapa em memória: modelId -> { d: dataUrl, h: hash da vista, t: timestamp ms }. */
const miniaturas = new Map();

/** Controle de agendamento/geração por modelo (debounce e fila de um pedido pendente). */
const estadosPorModelo = new Map();

let carregado = false;
let faltantesEmAndamento = false;

function dataUrlValida(valor) {
  return typeof valor === 'string' && valor.startsWith('data:image/');
}

function dispararEvento(modelId, dataUrl) {
  try {
    window.dispatchEvent(new CustomEvent(EVENTO_MINIATURA, {
      detail: { modelId, dataUrl: dataUrl || '' },
    }));
  } catch (erro) {
    /* ambiente sem CustomEvent/window: ignora */
  }
}

/** Hash determinístico e barato da vista (djb2 + tamanho); nunca lança. */
function hashVista(vista) {
  try {
    const texto = JSON.stringify(vista);
    if (typeof texto !== 'string') return String(Date.now());
    let h = 5381;
    for (let i = 0; i < texto.length; i++) {
      h = ((h << 5) + h + texto.charCodeAt(i)) | 0;
    }
    return `${(h >>> 0).toString(36)}-${texto.length}`;
  } catch (erro) {
    return String(Date.now());
  }
}

function esperar(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function idMaisAntigo(ids) {
  let antigo = null;
  let menorT = Infinity;
  for (const id of ids) {
    const entrada = miniaturas.get(id);
    const t = entrada && Number.isFinite(entrada.t) ? entrada.t : 0;
    if (t < menorT) {
      menorT = t;
      antigo = id;
    }
  }
  return antigo;
}

/**
 * Persiste o mapa em localStorage. Se estourar a cota, tenta gravar um subconjunto
 * descartando as entradas mais antigas (menor `t`) do armazenamento; o mapa em
 * memória continua sendo a fonte da sessão atual. Nunca lança.
 */
function persistirMiniaturas() {
  try {
    while (miniaturas.size > MAX_MINIATURAS) {
      const antigo = idMaisAntigo(miniaturas.keys());
      if (antigo === null) break;
      miniaturas.delete(antigo);
    }

    let ids = Array.from(miniaturas.keys()).sort((a, b) => {
      const ta = (miniaturas.get(a) || {}).t || 0;
      const tb = (miniaturas.get(b) || {}).t || 0;
      return ta - tb;
    });

    for (;;) {
      const obj = {};
      for (const id of ids) obj[id] = miniaturas.get(id);
      try {
        window.localStorage.setItem(CHAVE_MINIATURAS, JSON.stringify(obj));
        return;
      } catch (erroQuota) {
        if (!ids.length) return;
        // Remove a mais antiga do que será persistido e tenta novamente.
        ids = ids.slice(1);
        if (!ids.length) {
          // Nem a entrada mais nova cabe no armazenamento: mantém só em memória.
          return;
        }
      }
    }
  } catch (erro) {
    /* armazenamento indisponível ou erro inesperado: mantém em memória */
  }
}

function salvarMiniatura(modelId, dataUrl, hash) {
  const id = String(modelId);
  miniaturas.set(id, { d: dataUrl, h: hash, t: Date.now() });
  persistirMiniaturas();
  dispararEvento(id, dataUrl);
}

function garantirCarregado() {
  if (!carregado) carregarMiniaturas();
}

/* --------------------------------------------------------------------------
   API pública
   -------------------------------------------------------------------------- */

/** Lê as miniaturas persistidas para o mapa em memória. Idempotente. */
export function carregarMiniaturas() {
  if (carregado) return;
  carregado = true;
  try {
    const bruto = lerStorage(CHAVE_MINIATURAS);
    if (!bruto) return;
    let dados;
    try {
      dados = JSON.parse(bruto);
    } catch (erroJson) {
      dados = null;
    }
    if (!dados || typeof dados !== 'object' || Array.isArray(dados)) return;
    const entradas = [];
    for (const [id, valor] of Object.entries(dados)) {
      if (!id || !valor || typeof valor !== 'object') continue;
      if (!dataUrlValida(valor.d)) continue;
      const t = Number(valor.t);
      entradas.push([String(id), {
        d: valor.d,
        h: typeof valor.h === 'string' ? valor.h : '',
        t: Number.isFinite(t) ? t : 0,
      }]);
    }
    // Mantém no máximo MAX_MINIATURAS entradas, priorizando as mais recentes.
    entradas.sort((a, b) => b[1].t - a[1].t);
    for (const [id, entrada] of entradas.slice(0, MAX_MINIATURAS)) {
      miniaturas.set(id, entrada);
    }
  } catch (erro) {
    /* leitura defensiva: segue com o mapa vazio */
  }
}

/** Data URL da miniatura do modelo ou '' se não houver. */
export function miniaturaDoModelo(modelId) {
  try {
    garantirCarregado();
    if (!modelId) return '';
    const entrada = miniaturas.get(String(modelId));
    return entrada && dataUrlValida(entrada.d) ? entrada.d : '';
  } catch (erro) {
    return '';
  }
}

/** Remove a miniatura do modelo do mapa/localStorage e avisa a interface. */
export function removerMiniatura(modelId) {
  try {
    garantirCarregado();
    const id = String(modelId || '');
    if (!id) return;
    const st = estadosPorModelo.get(id);
    if (st) {
      if (st.timer) {
        clearTimeout(st.timer);
        st.timer = null;
      }
      st.pedido = null;
      st.desejadoHash = null;
    }
    const tinha = miniaturas.delete(id);
    if (tinha) persistirMiniaturas();
    dispararEvento(id, '');
  } catch (erro) {
    /* nunca lança */
  }
}

function estadoDoModelo(modelId) {
  let st = estadosPorModelo.get(modelId);
  if (!st) {
    st = { timer: null, emAndamento: false, pedido: null, desejadoHash: null };
    estadosPorModelo.set(modelId, st);
  }
  return st;
}

async function processarPedidos(modelId, st) {
  if (st.emAndamento) return;
  st.emAndamento = true;
  try {
    while (st.pedido) {
      const pedidoAtual = st.pedido;
      st.pedido = null;
      const { vista, hash } = pedidoAtual;

      try {
        if (modelosExcluidos.has(modelId)) continue;
        const emCache = miniaturas.get(modelId);
        if (emCache && emCache.h === hash) continue;

        let dataUrl = '';
        try {
          dataUrl = await gerarMiniatura3D(vista);
        } catch (erro) {
          dataUrl = '';
        }
        if (!dataUrlValida(dataUrl)) continue;

        if (dataUrl.length > LIMITE_DATA_URL) {
          try {
            dataUrl = await gerarMiniatura3D(vista, { tamanho: TAMANHO_FALLBACK });
          } catch (erro) {
            dataUrl = '';
          }
          if (!dataUrlValida(dataUrl) || dataUrl.length > LIMITE_DATA_URL) continue;
        }

        // Um pedido mais novo chegou durante a geração: descarta este resultado antigo.
        if (st.pedido && st.pedido.hash !== hash) continue;
        if (st.desejadoHash !== hash) continue;
        if (modelosExcluidos.has(modelId)) continue;

        salvarMiniatura(modelId, dataUrl, hash);
      } catch (erro) {
        /* falha em um pedido não interrompe a fila */
      }
    }
  } finally {
    st.emAndamento = false;
  }
}

/**
 * Agendada pelo fluxo de preview quando chega uma vista nova do modelo.
 * Síncrona e nunca lança. Aplica debounce por modelo e mantém no máximo um
 * pedido pendente enquanto outra geração do mesmo modelo estiver em andamento.
 */
export function agendarMiniaturaDoPreview(modeloId, vista) {
  try {
    if (!modeloId || !vista) return;
    garantirCarregado();
    const id = String(modeloId);
    if (modelosExcluidos.has(id)) return;

    const hash = hashVista(vista);
    const st = estadoDoModelo(id);
    st.desejadoHash = hash;
    const emCache = miniaturas.get(id);
    if (emCache && emCache.h === hash) {
      // A vista atual já está em cache: cancela pedidos/timers antigos deste modelo.
      if (st.timer) {
        clearTimeout(st.timer);
        st.timer = null;
      }
      st.pedido = null;
      return;
    }

    st.pedido = { vista, hash };
    if (st.emAndamento) return;

    if (st.timer) clearTimeout(st.timer);
    st.timer = setTimeout(() => {
      st.timer = null;
      processarPedidos(id, st).catch(() => { /* silencioso */ });
    }, ATRASO_MINIATURA);
  } catch (erro) {
    /* nunca lança */
  }
}

/**
 * Gera em segundo plano as miniaturas dos modelos salvos que ainda não têm foto.
 * Sequencial, com pausa entre modelos; falhas individuais são ignoradas.
 */
export async function gerarMiniaturasFaltantes() {
  if (faltantesEmAndamento) return;
  faltantesEmAndamento = true;
  try {
    garantirCarregado();
    const copia = Array.isArray(state.modelos) ? state.modelos.slice() : [];
    for (const modelo of copia) {
      try {
        if (!modelo || !modelo.id) continue;
        const id = String(modelo.id);
        const itens = modelo.estado && Array.isArray(modelo.estado.itens) ? modelo.estado.itens : [];
        if (!itens.length) continue;
        if (miniaturaDoModelo(id)) continue;
        if (state.modeloId === modelo.id || state.modeloId === id) continue;
        if (modelosExcluidos.has(id)) continue;
        if (state.importando) continue;
        // O modelo pode ter sido excluído/recarregado desde o início do loop.
        if (!state.modelos.some((m) => m && m.id === id)) continue;

        const snap = snapshotEstado(modelo);
        if (!snap.itens || !snap.itens.length) continue;

        const resp = await apiPost(`/api/modelos/${encodeURIComponent(id)}/preview`, {
          parametros: snap.parametros,
          item: snap.itens[0],
        });
        if (!resp || resp.ok !== true || !resp.preview || !resp.preview.vista3d) continue;

        const vista = resp.preview.vista3d;
        const hash = hashVista(vista);
        // Se uma miniatura já chegou por outro fluxo nesse meio-tempo, não sobrescreve.
        if (miniaturas.has(id)) continue;

        let dataUrl = '';
        try {
          dataUrl = await gerarMiniatura3D(vista);
        } catch (erro) {
          dataUrl = '';
        }
        if (!dataUrlValida(dataUrl)) continue;
        if (dataUrl.length > LIMITE_DATA_URL) {
          try {
            dataUrl = await gerarMiniatura3D(vista, { tamanho: TAMANHO_FALLBACK });
          } catch (erro) {
            dataUrl = '';
          }
          if (!dataUrlValida(dataUrl) || dataUrl.length > LIMITE_DATA_URL) continue;
        }

        // Reverifica antes de salvar: o modelo pode ter sido excluído/recarregado.
        if (modelosExcluidos.has(id)) continue;
        if (!state.modelos.some((m) => m && m.id === id)) continue;
        if (miniaturas.has(id)) continue;
        if (state.modeloId === id) continue;

        salvarMiniatura(id, dataUrl, hash);
      } catch (erro) {
        try { console.warn('Falha ao gerar miniatura do modelo:', erro); } catch (e) { /* ignora */ }
      } finally {
        try {
          await esperar(PAUSA_ENTRE_MODELOS);
        } catch (erro) { /* ignora */ }
      }
    }
  } finally {
    faltantesEmAndamento = false;
  }
}
