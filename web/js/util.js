/* Funções utilitárias puras (e alguns helpers de navegador sem dependências). */

export function mensagemErro(erro) {
  if (erro && erro.message) return String(erro.message);
  if (typeof erro === 'string' && erro.trim()) return erro.trim();
  return 'Ocorreu um erro inesperado.';
}

export function encurtar(texto, max) {
  const t = String(texto || '');
  return t.length > max ? t.slice(0, Math.max(1, max - 1)) + '…' : t;
}

export function formatarInteiro(valor) {
  const n = Number(valor);
  if (!Number.isFinite(n)) return String(valor);
  return n.toLocaleString('pt-BR');
}

export function formatarDecimal(valor, casas) {
  const n = Number(valor);
  if (!Number.isFinite(n)) return String(valor);
  return n.toLocaleString('pt-BR', { minimumFractionDigits: casas, maximumFractionDigits: casas });
}

export function urlSegura(url, fallback) {
  const texto = String(url || '').trim();
  if (/^(\/(?!\/)|https?:\/\/)/i.test(texto)) return texto;
  return fallback;
}

export function obterTexto(valor) {
  if (typeof valor === 'string') return valor.trim();
  if (typeof valor === 'number' && Number.isFinite(valor)) return String(valor);
  return '';
}

export function inicialDe(nome) {
  const texto = String(nome || '').trim();
  return texto ? texto.charAt(0).toUpperCase() : '◆';
}

export function extensaoDoArquivo(nome) {
  const achado = String(nome || '').match(/\.[^.]+$/);
  return achado ? achado[0].toLowerCase() : '';
}

export function formatarTamanhoArquivo(bytes) {
  const n = Number(bytes);
  if (!Number.isFinite(n) || n < 0) return 'tamanho desconhecido';
  if (n < 1024) return `${formatarInteiro(n)} B`;
  if (n < 1024 * 1024) return `${formatarDecimal(n / 1024, 1)} KB`;
  return `${formatarDecimal(n / (1024 * 1024), 1)} MB`;
}

export function descreverDimensoes(dimensoes) {
  if (!dimensoes || typeof dimensoes !== 'object') return '';
  const valores = ['x', 'y', 'z'].map((chave) => Number(dimensoes[chave]));
  if (!valores.every((v) => Number.isFinite(v))) return '';
  return valores.map((v) => formatarDecimal(v, 1)).join(' × ') + ' mm';
}

export function urlParaLogo(valor) {
  const v = String(valor || '').trim();
  if (!v) return null;
  if (/^logos\//i.test(v)) return '/' + v.replace(/^\/+/, '');
  if (v.startsWith('/')) return v;
  if (/^https?:\/\//i.test(v) || /^data:image\//i.test(v)) return v;
  return null;
}

export function nomeBaseArquivo(caminho) {
  const limpo = String(caminho || '').replace(/\\/g, '/').replace(/[?#].*$/, '').replace(/\/+$/, '');
  const partes = limpo.split('/');
  return partes[partes.length - 1] || limpo;
}

export function lerArquivoComoDataURL(arquivo) {
  return new Promise((resolve, reject) => {
    const leitor = new FileReader();
    leitor.onload = () => resolve(String(leitor.result || ''));
    leitor.onerror = () => reject(new Error('Não foi possível ler o arquivo selecionado.'));
    leitor.readAsDataURL(arquivo);
  });
}

export function normalizarIdFace(valor) {
  if (valor === undefined || valor === null || valor === '') return -1;
  const n = Number(valor);
  return Number.isInteger(n) && n >= 0 ? n : -1;
}

export function dispararDownload(blob, nomeArquivo) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = nomeArquivo;
  link.rel = 'noopener';
  link.style.display = 'none';
  document.body.appendChild(link);
  try {
    link.click();
  } finally {
    link.remove();
  }
  // Mantém o object URL vivo tempo suficiente para o navegador iniciar o download.
  window.setTimeout(() => {
    try { URL.revokeObjectURL(url); } catch (erro) { /* ignora */ }
  }, 30000);
}
