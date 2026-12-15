import { ABAS, CHAVE_ABA, CHAVE_PERFIL_IMPRESSAO } from './config.js';
import { apiBeaconEstado } from './api.js';
import { lerStorage, modeloAtual, snapshotEstado, state, uiDe } from './estado.js';
import { els } from './dom.js';
import { carregarModelos, excluirModelo } from './componentes/galeria.js';
import { importarModeloArquivo } from './componentes/importacao.js';
import { novoItem, renderizarCamposFonteAtuais } from './componentes/itens.js';
import { salvarEstado } from './componentes/persistencia.js';
import { atualizarAbasUI, atualizarPreview, mudarAba } from './componentes/preview.js';
import {
  carregarThree,
  iniciarLoopVisor,
  inicializarVisor3D,
  redimensionarVisor,
  renderizar3DSeNecessario,
} from './componentes/visor3d.js';
import { gerar } from './componentes/geracao.js';
import { carregarPerfis, inicializarEventosPerfis, renderizarSeletorPerfis } from './componentes/perfis.js';
import { mostrarToast } from './componentes/avisos.js';
import { carregarFontes } from './componentes/fontes.js';

/* --------------------------------------------------------------------------
   Eventos e inicialização
   -------------------------------------------------------------------------- */

function aoAntesDeSair() {
  for (const modelo of state.modelos) {
    const ui = uiDe(modelo);
    if (ui.sujo || ui.timerSalvar) {
      try {
        apiBeaconEstado(modelo.id, snapshotEstado(modelo));
      } catch (erro) {
        /* última tentativa de salvar ao fechar a página */
      }
    }
  }
}

function inicializar() {
  inicializarVisor3D();

  const abaSalva = lerStorage(CHAVE_ABA);
  if (ABAS.includes(abaSalva)) state.aba = abaSalva;
  atualizarAbasUI();

  // Perfis de impressão: fallback limpo já fica disponível enquanto /api/perfis carrega.
  state.perfilPreferido = lerStorage(CHAVE_PERFIL_IMPRESSAO);
  inicializarEventosPerfis();
  renderizarSeletorPerfis();

  els.btnTentarCarregar.addEventListener('click', () => carregarModelos());

  if (els.btnImportarModelo && els.inputImportarModelo) {
    els.btnImportarModelo.addEventListener('click', () => {
      if (!state.importando) els.inputImportarModelo.click();
    });
    els.inputImportarModelo.addEventListener('change', () => {
      const arquivo = els.inputImportarModelo.files && els.inputImportarModelo.files[0];
      els.inputImportarModelo.value = '';
      if (!arquivo) return;
      importarModeloArquivo(arquivo);
    });
  }

  els.btnNovoItem.addEventListener('click', () => {
    const modelo = modeloAtual();
    if (modelo) novoItem(modelo);
  });

  if (els.btnExcluirModelo) {
    els.btnExcluirModelo.addEventListener('click', () => {
      const modelo = modeloAtual();
      if (modelo) excluirModelo(modelo);
    });
  }

  els.btnAtualizarPreview.addEventListener('click', () => {
    const modelo = modeloAtual();
    if (modelo) atualizarPreview(modelo);
  });

  els.btnGerarEste.addEventListener('click', () => {
    const modelo = modeloAtual();
    if (!modelo) return;
    const ui = uiDe(modelo);
    if (ui.itemSelecionado < 0 || ui.itemSelecionado >= modelo.estado.itens.length) {
      mostrarToast('Selecione um item para gerar.', 'erro');
      return;
    }
    gerar(modelo, ui.itemSelecionado);
  });

  els.btnGerarTodos.addEventListener('click', () => {
    const modelo = modeloAtual();
    if (modelo) gerar(modelo, null);
  });

  els.estadoSalvamento.addEventListener('click', () => {
    const modelo = modeloAtual();
    if (!modelo) return;
    const ui = uiDe(modelo);
    if (ui.erroSalvar) salvarEstado(modelo);
  });

  els.abas.forEach((botao, indice) => {
    botao.addEventListener('click', () => mudarAba(botao.dataset.aba));
    botao.addEventListener('keydown', (ev) => {
      if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(ev.key)) return;
      ev.preventDefault();
      let novo = indice;
      if (ev.key === 'ArrowLeft') novo = (indice - 1 + els.abas.length) % els.abas.length;
      else if (ev.key === 'ArrowRight') novo = (indice + 1) % els.abas.length;
      else if (ev.key === 'Home') novo = 0;
      else if (ev.key === 'End') novo = els.abas.length - 1;
      const alvo = els.abas[novo];
      alvo.focus();
      mudarAba(alvo.dataset.aba);
    });
  });

  window.addEventListener('beforeunload', aoAntesDeSair);

  // Pré-carrega o Three.js em segundo plano para acelerar a primeira abertura da aba 3D.
  // Se falhar, a interface 2D continua funcionando normalmente.
  carregarThree().then((ok) => {
    if (!ok) return;
    const modelo = modeloAtual();
    if (modelo && state.aba === '3d') {
      const ui = uiDe(modelo);
      if (modelo.estado.itens.length && ui.preview && ui.preview.dados) {
        renderizar3DSeNecessario();
        redimensionarVisor();
        iniciarLoopVisor();
      }
    }
  });

  carregarModelos();
  carregarPerfis();
  // Fontes: carrega junto com perfis; ao terminar, atualiza campos `tipo: "fonte"` já renderizados.
  carregarFontes().then(() => renderizarCamposFonteAtuais());
}

inicializar();
