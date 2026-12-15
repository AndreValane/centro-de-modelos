/* ==========================================================================
   Cliente HTTP único para a API local.
   Todo `fetch` da aplicação passa por este módulo.
   ========================================================================== */

const ERRO_CONEXAO = 'Não foi possível conectar ao servidor local. Verifique se o Centro de Modelos (app.py) ainda está em execução.';

async function interpretarResposta(resp) {
  let dados = null;
  try {
    dados = await resp.json();
  } catch (erro) {
    dados = null;
  }
  if (!resp.ok) {
    const msg = (dados && dados.erro)
      ? String(dados.erro)
      : `O servidor respondeu com erro (HTTP ${resp.status}).`;
    const erro = new Error(msg);
    erro.status = resp.status;
    erro.dados = dados;
    throw erro;
  }
  if (!dados || typeof dados !== 'object') {
    throw new Error('Resposta inválida do servidor.');
  }
  return dados;
}

export async function apiGet(url) {
  let resp;
  try {
    resp = await fetch(url, { cache: 'no-store' });
  } catch (erro) {
    throw new Error(ERRO_CONEXAO);
  }
  return interpretarResposta(resp);
}

export async function apiPost(url, corpo) {
  let resp;
  try {
    resp = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(corpo),
    });
  } catch (erro) {
    throw new Error(ERRO_CONEXAO);
  }
  return interpretarResposta(resp);
}

export async function apiDelete(url) {
  let resp;
  try {
    resp = await fetch(url, { method: 'DELETE' });
  } catch (erro) {
    throw new Error(ERRO_CONEXAO);
  }
  return interpretarResposta(resp);
}

/**
 * POST que devolve um Blob (ex.: download de ZIP).
 * Mantém o mesmo tratamento de erro dos demais métodos, inclusive quando o
 * servidor responde 200 com JSON de erro em vez do arquivo.
 */
export async function apiPostBlob(url, corpo, opcoes = {}) {
  const mensagemJson = opcoes.mensagemJson || 'O servidor não retornou um arquivo.';
  const mensagemVazia = opcoes.mensagemVazia || 'O servidor retornou um arquivo vazio.';

  let resp;
  try {
    resp = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(corpo),
    });
  } catch (erro) {
    throw new Error(ERRO_CONEXAO);
  }

  if (!resp.ok) {
    let msg = '';
    try {
      const dados = await resp.json();
      if (dados && dados.erro) msg = String(dados.erro);
    } catch (erroJson) {
      /* resposta de erro sem JSON */
    }
    throw new Error(msg || `O servidor respondeu com erro (HTTP ${resp.status}).`);
  }

  const tipo = String(resp.headers.get('content-type') || '').toLowerCase();
  if (tipo.includes('application/json')) {
    // Servidor pode responder 200 com {"ok": false, "erro": "..."} em vez do arquivo.
    let dados = null;
    try { dados = await resp.json(); } catch (erroJson) { dados = null; }
    throw new Error((dados && dados.erro) ? String(dados.erro) : mensagemJson);
  }

  const blob = await resp.blob();
  if (!blob || !blob.size) throw new Error(mensagemVazia);
  return blob;
}

/** Envia o estado via sendBeacon ao fechar a página (última tentativa de salvar). */
export function apiBeaconEstado(idModelo, payload) {
  const blob = new Blob([JSON.stringify(payload)], { type: 'application/json' });
  return navigator.sendBeacon(`/api/modelos/${encodeURIComponent(idModelo)}/estado`, blob);
}
