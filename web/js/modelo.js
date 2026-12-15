import { MODELO_BASE_ID, PREFIXO_CONTROLE_INCLUSAO } from './config.js';
import { encurtar, obterTexto } from './util.js';

/* --------------------------------------------------------------------------
   Normalização de modelos e funções puras do domínio
   -------------------------------------------------------------------------- */

export function normalizarModelo(bruto) {
  const campos = Array.isArray(bruto.campos) ? bruto.campos.filter((c) => c && c.id) : [];
  const parametros = Array.isArray(bruto.parametros) ? bruto.parametros.filter((p) => p && p.id) : [];
  const estadoBruto = (bruto.estado && typeof bruto.estado === 'object') ? bruto.estado : {};
  const itens = Array.isArray(estadoBruto.itens)
    ? estadoBruto.itens.map((it) => (it && typeof it === 'object' && !Array.isArray(it) ? { ...it } : {}))
    : [];
  const params = (estadoBruto.parametros && typeof estadoBruto.parametros === 'object' && !Array.isArray(estadoBruto.parametros))
    ? { ...estadoBruto.parametros }
    : {};
  return {
    id: String(bruto.id),
    nome: String(bruto.nome || bruto.id || 'Modelo'),
    descricao: String(bruto.descricao || ''),
    icone: bruto.icone ? String(bruto.icone) : '',
    miniatura: bruto.miniatura ? String(bruto.miniatura).trim() : '',
    campos,
    parametros,
    estado: { parametros: params, itens },
    erro: bruto.erro ? String(bruto.erro) : null,
    protegido: bruto.protegido === true ? true : (bruto.protegido === false ? false : null),
  };
}

/**
 * Um modelo é protegido quando o manifesto/backend informa `protegido: true`.
 * Sem o campo (undefined/null), mantém o fallback histórico do modelo base.
 */
export function modeloProtegido(modelo) {
  if (!modelo) return false;
  if (typeof modelo.protegido === 'boolean') return modelo.protegido;
  return String(modelo.id) === MODELO_BASE_ID;
}

/** Checkbox "Incluir ..." (id começa com `incluir_`) que controla o grupo condicional. */
export function eControleInclusao(campo) {
  return !!campo
    && String(campo.tipo || '').toLowerCase() === 'checkbox'
    && String(campo.id || '').startsWith(PREFIXO_CONTROLE_INCLUSAO);
}

export function resumoItem(modelo, item, indice) {
  const nome = obterTexto(item.nome) || obterTexto(item.titulo) || obterTexto(item.arquivo) || `Item ${indice + 1}`;
  let detalhe = '';
  const qr = obterTexto(item.qr);
  if (qr) {
    detalhe = 'QR: ' + encurtar(qr.replace(/^https?:\/\//i, '').replace(/\/+$/, ''), 46);
  }
  if (!detalhe) {
    const arq = obterTexto(item.arquivo);
    if (arq && arq !== nome) detalhe = 'Arquivo: ' + encurtar(arq, 46);
  }
  if (!detalhe) {
    for (const campo of modelo.campos) {
      if (campo.id === 'nome' || campo.id === 'arquivo') continue;
      const valor = obterTexto(item[campo.id]);
      if (valor && valor !== nome) {
        detalhe = `${campo.rotulo || campo.id}: ${encurtar(valor, 46)}`;
        break;
      }
    }
  }
  return { nome, detalhe };
}

export function itemPadrao(modelo) {
  const item = {};
  for (const campo of modelo.campos) {
    const padrao = campo.padrao !== undefined ? campo.padrao : campo.valor_padrao;
    if (campo.tipo === 'checkbox') {
      item[campo.id] = padrao === true;
    } else if (campo.tipo === 'select') {
      const opcoes = Array.isArray(campo.opcoes) ? campo.opcoes.filter((o) => o && typeof o === 'object') : [];
      let escolhida = null;
      if (padrao !== undefined) escolhida = opcoes.find((o) => String(o.valor) === String(padrao)) || null;
      item[campo.id] = escolhida ? escolhida.valor : (opcoes.length ? opcoes[0].valor : '');
    } else if (campo.tipo === 'numero') {
      item[campo.id] = (typeof padrao === 'number' && Number.isFinite(padrao)) ? padrao : '';
    } else if (campo.tipo === 'fonte') {
      // Vazio representa "usar o padrão" (a seleção visual não grava nada até o usuário mudar).
      item[campo.id] = padrao !== undefined && padrao !== null ? String(padrao) : '';
    } else {
      item[campo.id] = padrao !== undefined && padrao !== null ? String(padrao) : '';
    }
  }
  return item;
}

/**
 * Mapeia os grupos condicionais do modelo: cada checkbox "incluir_*" controla a
 * visibilidade dos demais campos do mesmo grupo.
 */
export function gruposCondicionais(modelo) {
  const mapa = new Map(); // grupo -> { controle, dependentes: [ids] }
  const campos = (modelo && Array.isArray(modelo.campos)) ? modelo.campos : [];
  for (const controle of campos) {
    if (!eControleInclusao(controle)) continue;
    const grupo = typeof controle.grupo === 'string' ? controle.grupo.trim() : '';
    if (!grupo) continue;
    const dependentes = campos
      .filter((c) => c && c.id !== controle.id && typeof c.grupo === 'string' && c.grupo.trim() === grupo)
      .map((c) => String(c.id));
    if (dependentes.length) mapa.set(grupo, { controle, dependentes });
  }
  return mapa;
}

function textoPerfil(valor) {
  return (valor === undefined || valor === null) ? '' : String(valor).trim();
}

/** Normaliza uma lista de opções de perfil (materiais ou qualidades): [{ id, nome, descricao }]. */
export function normalizarOpcoesPerfil(brutos) {
  const lista = [];
  const vistos = new Set();
  if (!Array.isArray(brutos)) return lista;
  for (const bruto of brutos) {
    if (!bruto || typeof bruto !== 'object') continue;
    const id = textoPerfil(bruto.id);
    if (!id || vistos.has(id)) continue;
    vistos.add(id);
    lista.push({
      id,
      nome: textoPerfil(bruto.nome) || id,
      descricao: textoPerfil(bruto.descricao),
    });
  }
  return lista;
}

export function normalizarMateriais(brutos) {
  return normalizarOpcoesPerfil(brutos);
}

export function normalizarQualidades(brutos) {
  return normalizarOpcoesPerfil(brutos);
}

/** Deriva opções (material/qualidade) a partir dos campos dos perfis quando a API não manda as listas. */
export function derivarOpcoesDosPerfis(perfis, campo) {
  const lista = [];
  const vistos = new Set();
  if (!Array.isArray(perfis)) return lista;
  for (const perfil of perfis) {
    if (!perfil || typeof perfil !== 'object') continue;
    const id = textoPerfil(perfil[campo]);
    if (!id || vistos.has(id)) continue;
    vistos.add(id);
    lista.push({ id, nome: id, descricao: '' });
  }
  return lista;
}

export function normalizarPerfis(brutos) {
  const lista = [];
  const vistos = new Set();
  if (!Array.isArray(brutos)) return lista;
  for (const bruto of brutos) {
    if (!bruto || typeof bruto !== 'object') continue;
    const id = textoPerfil(bruto.id);
    if (!id || vistos.has(id)) continue;
    vistos.add(id);
    lista.push({
      id,
      nome: textoPerfil(bruto.nome) || id,
      descricao: textoPerfil(bruto.descricao),
      material: textoPerfil(bruto.material),
      qualidade: textoPerfil(bruto.qualidade),
    });
  }
  return lista;
}

/**
 * Normaliza a resposta de GET /api/perfis no contrato material × qualidade.
 * Aceita também respostas antigas/parciais: se `materiais`/`qualidades` não vierem,
 * deriva as listas dos próprios perfis; se os perfis não tiverem os campos, tenta
 * extrair do id combinado `${material}_${qualidade}`.
 */
export function normalizarCatalogoPerfis(dados) {
  const entrada = (dados && typeof dados === 'object') ? dados : {};
  const perfis = normalizarPerfis(entrada.perfis);
  let materiais = normalizarMateriais(entrada.materiais);
  let qualidades = normalizarQualidades(entrada.qualidades);

  if (!materiais.length) materiais = derivarOpcoesDosPerfis(perfis, 'material');
  if (!qualidades.length) qualidades = derivarOpcoesDosPerfis(perfis, 'qualidade');

  if (materiais.length && qualidades.length) {
    for (const perfil of perfis) {
      if (perfil.material && perfil.qualidade) continue;
      for (const material of materiais) {
        if (perfil.material && perfil.material !== material.id) continue;
        const prefixo = `${material.id}_`;
        if (!perfil.id.startsWith(prefixo)) continue;
        const resto = perfil.id.slice(prefixo.length);
        if (perfil.qualidade && perfil.qualidade !== resto) continue;
        const qualidade = qualidades.find((q) => q.id === resto);
        if (qualidade) {
          perfil.material = material.id;
          perfil.qualidade = qualidade.id;
          break;
        }
      }
    }
  }

  const padraoInformado = textoPerfil(entrada.padrao);
  const padrao = perfis.some((p) => p.id === padraoInformado) ? padraoInformado : '';
  return { perfis, materiais, qualidades, padrao };
}
