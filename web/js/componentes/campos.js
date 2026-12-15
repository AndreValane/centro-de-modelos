import { TIPOS_LOGO_PERMITIDOS } from '../config.js';
import { apiPost } from '../api.js';
import { eModeloAtual, itemAtual } from '../estado.js';
import { criar } from '../dom.js';
import { lerArquivoComoDataURL, mensagemErro, nomeBaseArquivo, urlParaLogo } from '../util.js';
import { mostrarToast } from './avisos.js';
import { carregarLogos } from './logos.js';
import { montarOpcoesFonte } from './fontes.js';

/* --------------------------------------------------------------------------
   Campos de formulário (itens e parâmetros)
   -------------------------------------------------------------------------- */

let contadorIds = 0;
export function proximoId(prefixo) {
  contadorIds += 1;
  return `${prefixo}-${contadorIds}`;
}

export function criarCampoFormulario(campo, valorAtual, aoMudar, opcoes = {}) {
  const tipo = String(campo.tipo || 'texto').toLowerCase();
  const id = proximoId('campo');
  let largo = !!opcoes.grande;
  if (tipo === 'logo' || (tipo === 'texto' && campo.multilinha) || tipo === 'checkbox' || tipo === 'select' || tipo === 'fonte') largo = true;
  if (campo.ajuda && String(campo.ajuda).length > 40) largo = true;

  const envolto = criar('div', 'campo' + (largo ? ' largo' : '') + (tipo === 'checkbox' ? ' campo-checkbox' : ''));
  envolto.dataset.campo = String(campo.id);
  const ajuda = campo.ajuda ? criar('p', 'ajuda', campo.ajuda) : null;
  if (ajuda) ajuda.id = id + '-ajuda';

  // --- checkbox ---
  if (tipo === 'checkbox') {
    const rotulo = criar('label', 'check-rotulo');
    rotulo.htmlFor = id;
    const input = document.createElement('input');
    input.type = 'checkbox';
    input.id = id;
    input.checked = !!valorAtual;
    if (ajuda) input.setAttribute('aria-describedby', ajuda.id);
    rotulo.append(input, criar('span', '', campo.rotulo || campo.id));
    envolto.appendChild(rotulo);
    if (ajuda) envolto.appendChild(ajuda);
    input.addEventListener('change', () => aoMudar(input.checked));
    return envolto;
  }

  // --- rótulo dos demais tipos ---
  const rotulo = criar('label', 'campo-rotulo');
  rotulo.htmlFor = id;
  rotulo.appendChild(criar('span', '', campo.rotulo || campo.id));
  if (campo.obrigatorio) {
    const req = criar('span', 'obrigatorio', '*');
    req.title = 'Campo obrigatório';
    req.setAttribute('aria-label', 'obrigatório');
    rotulo.appendChild(req);
  }
  envolto.appendChild(rotulo);

  // --- select ---
  if (tipo === 'select') {
    const env = criar('div', 'select-envolto');
    const select = document.createElement('select');
    select.className = 'entrada';
    select.id = id;
    if (ajuda) select.setAttribute('aria-describedby', ajuda.id);

    const opcoesCampo = Array.isArray(campo.opcoes)
      ? campo.opcoes.filter((o) => o && typeof o === 'object').map((o) => ({ valor: o.valor, rotulo: String(o.rotulo !== undefined ? o.rotulo : o.valor) }))
      : [];

    let idx = opcoesCampo.findIndex((o) => String(o.valor) === String(valorAtual));
    if (idx < 0 && valorAtual !== undefined && valorAtual !== null && valorAtual !== '') {
      // valor atual desconhecido: mantém uma opção provisória para não perder o dado
      opcoesCampo.push({ valor: valorAtual, rotulo: String(valorAtual) });
      idx = opcoesCampo.length - 1;
    }
    if (idx < 0 && opcoesCampo.length) idx = 0;

    opcoesCampo.forEach((opcao, i) => {
      const el = document.createElement('option');
      el.value = String(i);
      el.textContent = opcao.rotulo;
      select.appendChild(el);
    });
    select.selectedIndex = idx >= 0 ? idx : 0;
    select.addEventListener('change', () => {
      const escolhida = opcoesCampo[select.selectedIndex];
      aoMudar(escolhida ? escolhida.valor : '');
    });
    env.appendChild(select);
    envolto.appendChild(env);
    if (ajuda) envolto.appendChild(ajuda);
    return envolto;
  }

  // --- fonte (lista da API /api/fontes, com fallback para texto) ---
  if (tipo === 'fonte') {
    const { opcoes: opcoesFonte, selecionado, semOpcoes } = montarOpcoesFonte(campo, valorAtual);
    if (!semOpcoes) {
      const env = criar('div', 'select-envolto');
      const select = document.createElement('select');
      select.className = 'entrada';
      select.id = id;
      select.dataset.tipo = 'fonte';
      if (ajuda) select.setAttribute('aria-describedby', ajuda.id);
      if (campo.placeholder !== undefined && campo.placeholder !== null && String(campo.placeholder) !== '') {
        select.title = String(campo.placeholder);
      }
      opcoesFonte.forEach((opcao) => {
        const el = document.createElement('option');
        el.value = opcao.valor;
        el.textContent = opcao.rotulo;
        if (opcao.provisoria) el.dataset.provisoria = 'true';
        select.appendChild(el);
      });
      select.selectedIndex = selecionado >= 0 ? selecionado : 0;
      select.addEventListener('change', () => {
        const escolhida = opcoesFonte[select.selectedIndex];
        aoMudar(escolhida ? escolhida.valor : '');
      });
      env.appendChild(select);
      envolto.appendChild(env);
      if (ajuda) envolto.appendChild(ajuda);
      return envolto;
    }

    // Sem lista de fontes (endpoint indisponível e sem opcoes no manifesto):
    // cai para input de texto comum, sem quebrar a tela.
    const input = document.createElement('input');
    input.type = 'text';
    input.className = 'entrada';
    input.id = id;
    input.dataset.tipo = 'fonte';
    if (campo.placeholder) input.placeholder = String(campo.placeholder);
    input.value = (valorAtual === undefined || valorAtual === null) ? '' : String(valorAtual);
    input.autocomplete = 'off';
    input.spellcheck = false;
    if (ajuda) input.setAttribute('aria-describedby', ajuda.id);
    input.addEventListener('input', () => aoMudar(input.value));
    envolto.appendChild(input);
    if (ajuda) envolto.appendChild(ajuda);
    return envolto;
  }

  // --- número ---
  if (tipo === 'numero') {
    const input = document.createElement('input');
    input.type = 'number';
    input.className = 'entrada';
    input.id = id;
    input.inputMode = 'decimal';
    if (campo.placeholder !== undefined && campo.placeholder !== null) input.placeholder = String(campo.placeholder);
    const min = campo.min !== undefined ? campo.min : campo.minimo;
    const max = campo.max !== undefined ? campo.max : campo.maximo;
    const passo = campo.passo !== undefined ? campo.passo : campo.step;
    if (min !== undefined && min !== null && min !== '') input.min = String(min);
    if (max !== undefined && max !== null && max !== '') input.max = String(max);
    input.step = (passo !== undefined && passo !== null && passo !== '') ? String(passo) : 'any';
    input.value = (valorAtual === undefined || valorAtual === null) ? '' : String(valorAtual);
    if (ajuda) input.setAttribute('aria-describedby', ajuda.id);
    input.addEventListener('input', () => {
      const bruto = input.value.trim().replace(',', '.');
      if (bruto === '') {
        aoMudar('');
        return;
      }
      const numero = Number(bruto);
      aoMudar(Number.isFinite(numero) ? numero : bruto);
    });
    envolto.appendChild(input);
    if (ajuda) envolto.appendChild(ajuda);
    return envolto;
  }

  // --- logo ---
  if (tipo === 'logo') {
    envolto.appendChild(criarCampoLogo({ id, campo, valorAtual, ajudaId: ajuda ? ajuda.id : null, modelo: opcoes.modelo, item: opcoes.item, aoMudar }));
    if (ajuda) envolto.appendChild(ajuda);
    return envolto;
  }

  // --- texto (com multilinha opcional) ---
  if (tipo === 'texto' && campo.multilinha) {
    const area = document.createElement('textarea');
    area.className = 'entrada';
    area.id = id;
    area.rows = 2;
    if (campo.placeholder) area.placeholder = String(campo.placeholder);
    area.value = (valorAtual === undefined || valorAtual === null) ? '' : String(valorAtual);
    if (ajuda) area.setAttribute('aria-describedby', ajuda.id);
    area.addEventListener('input', () => aoMudar(area.value));
    envolto.appendChild(area);
  } else {
    const input = document.createElement('input');
    input.type = 'text';
    input.className = 'entrada';
    input.id = id;
    if (campo.placeholder) input.placeholder = String(campo.placeholder);
    input.value = (valorAtual === undefined || valorAtual === null) ? '' : String(valorAtual);
    input.autocomplete = 'off';
    input.spellcheck = false;
    if (ajuda) input.setAttribute('aria-describedby', ajuda.id);
    input.addEventListener('input', () => aoMudar(input.value));
    envolto.appendChild(input);
  }
  if (ajuda) envolto.appendChild(ajuda);
  return envolto;
}

export function criarCampoLogo({ id, campo, valorAtual, ajudaId, modelo, item, aoMudar }) {
  const env = criar('div', 'campo-logo');
  const linha = criar('div', 'logo-linha');

  const input = document.createElement('input');
  input.type = 'text';
  input.className = 'entrada';
  input.id = id;
  input.placeholder = campo.placeholder ? String(campo.placeholder) : 'logos/arquivo.svg ou caminho do arquivo';
  input.setAttribute('list', 'lista-logos');
  input.setAttribute('autocomplete', 'off');
  input.spellcheck = false;
  input.value = (valorAtual === undefined || valorAtual === null) ? '' : String(valorAtual);
  if (ajudaId) input.setAttribute('aria-describedby', ajudaId);
  input.setAttribute('aria-label', (campo.rotulo || campo.id) + ' — digite o caminho ou escolha na lista');

  const btnArquivo = criar('button', 'botao botao-secundario botao-pequeno', 'Escolher arquivo…');
  btnArquivo.type = 'button';
  btnArquivo.title = 'Enviar uma logo SVG ou PNG do computador';

  const fileInput = document.createElement('input');
  fileInput.type = 'file';
  fileInput.accept = '.svg,.png,image/svg+xml,image/png';
  fileInput.hidden = true;
  fileInput.tabIndex = -1;

  const status = criar('div', 'logo-status');
  status.hidden = true;
  const mini = criar('div', 'logo-mini');
  const img = document.createElement('img');
  img.alt = '';
  img.hidden = true;
  const fallback = criar('span', 'logo-fallback', '📁');
  fallback.hidden = true;
  fallback.setAttribute('aria-hidden', 'true');
  mini.append(img, fallback);

  const info = criar('div', 'logo-info');
  const nomeEl = criar('span', 'logo-nome');
  const notaEl = criar('span', 'logo-nota');
  info.append(nomeEl, notaEl);
  status.append(mini, info);

  const erroEl = criar('p', 'logo-erro');
  erroEl.hidden = true;
  erroEl.setAttribute('role', 'alert');

  linha.append(input, btnArquivo, fileInput);
  env.append(linha, status, erroEl);

  let urlAtual = '';

  img.addEventListener('load', () => {
    if (urlAtual && img.dataset.url === urlAtual) {
      img.hidden = false;
      fallback.hidden = true;
    }
  });
  img.addEventListener('error', () => {
    if (img.dataset.url === urlAtual) {
      img.hidden = true;
      fallback.hidden = false;
    }
  });

  function atualizarPreviaLogo() {
    const valor = input.value.trim();
    const url = urlParaLogo(valor);
    urlAtual = url || '';
    if (!valor) {
      status.hidden = true;
      img.hidden = true;
      fallback.hidden = true;
      img.removeAttribute('src');
      delete img.dataset.url;
      return;
    }
    status.hidden = false;
    nomeEl.textContent = nomeBaseArquivo(valor);
    if (!url) {
      notaEl.textContent = 'Caminho local (sem prévia)';
      delete img.dataset.url;
      img.hidden = true;
      fallback.hidden = false;
      return;
    }
    if (/^logos\//i.test(valor) || valor.startsWith('/')) notaEl.textContent = 'Logo do projeto';
    else if (/^data:/i.test(valor)) notaEl.textContent = 'Imagem incorporada';
    else notaEl.textContent = 'Endereço externo';
    img.dataset.url = url;
    img.hidden = true;
    fallback.hidden = false;
    img.src = url;
    if (img.complete && img.naturalWidth > 0 && img.dataset.url === urlAtual) {
      img.hidden = false;
      fallback.hidden = true;
    }
  }

  input.addEventListener('input', () => {
    erroEl.hidden = true;
    atualizarPreviaLogo();
    aoMudar(input.value);
  });

  btnArquivo.addEventListener('click', () => {
    if (!btnArquivo.disabled) fileInput.click();
  });

  fileInput.addEventListener('change', async () => {
    const arquivo = fileInput.files && fileInput.files[0];
    fileInput.value = '';
    if (!arquivo) return;
    erroEl.hidden = true;

    const nomeOriginal = arquivo.name || 'logo.svg';
    const ext = (nomeOriginal.match(/\.[^.]+$/) || [''])[0].toLowerCase();
    if (!TIPOS_LOGO_PERMITIDOS.includes(ext)) {
      erroEl.textContent = 'Formato não suportado. Escolha um arquivo SVG ou PNG.';
      erroEl.hidden = false;
      return;
    }

    const textoOriginal = btnArquivo.textContent;
    btnArquivo.disabled = true;
    btnArquivo.textContent = 'Enviando…';
    try {
      const dataUrl = await lerArquivoComoDataURL(arquivo);
      const resp = await apiPost('/api/logos', { nome: nomeOriginal, conteudo: dataUrl });
      if (!resp || resp.ok !== true || !resp.caminho) {
        throw new Error((resp && resp.erro) || 'Não foi possível enviar a logo.');
      }
      const caminho = String(resp.caminho);
      aoMudar(caminho);
      if (eModeloAtual(modelo) && itemAtual(modelo) === item) {
        input.value = caminho;
        atualizarPreviaLogo();
      }
      carregarLogos();
      mostrarToast(`Logo "${resp.nome || nomeOriginal}" enviada.`, 'sucesso');
    } catch (erro) {
      erroEl.textContent = mensagemErro(erro);
      erroEl.hidden = false;
    } finally {
      btnArquivo.disabled = false;
      btnArquivo.textContent = textoOriginal;
    }
  });

  atualizarPreviaLogo();
  return env;
}

/** Renderiza campos em sequência, inserindo um subtítulo sempre que campo.grupo mudar. */
export function anexarCamposAgrupados(container, campos, criarCampo) {
  let grupoAnterior = '';
  for (const campo of campos) {
    const grupo = typeof campo.grupo === 'string' ? campo.grupo.trim() : '';
    if (grupo && grupo !== grupoAnterior) {
      container.appendChild(criar('h4', 'grupo-campos', grupo));
    }
    grupoAnterior = grupo;
    container.appendChild(criarCampo(campo));
  }
}
