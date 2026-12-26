import { CHAVE_PERFIL_IMPRESSAO } from './config.js';
import { apiBeaconEstado } from './api.js';
import { lerStorage, modeloAtual, snapshotEstado, state, uiDe } from './estado.js';
import { els } from './dom.js';
import { carregarModelos, excluirModelo, inicializarEventosGaleria } from './componentes/galeria.js';
import { importarModeloArquivo } from './componentes/importacao.js';
import { novoItem, renderizarCamposFonteAtuais } from './componentes/itens.js';
import { salvarEstado } from './componentes/persistencia.js';
import { inicializarEventosPreview } from './componentes/preview.js';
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
import { carregarMiniaturas, gerarMiniaturasFaltantes } from './componentes/miniaturas.js';
import { inicializarTema } from './tema.js';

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
  inicializarTema();
  inicializarVisor3D();
  carregarMiniaturas();

  // Expansão do 3D, atalhos de câmera e drawer da galeria.
  inicializarEventosPreview();
  inicializarEventosGaleria();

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

  window.addEventListener('beforeunload', aoAntesDeSair);

  // Pré-carrega o Three.js em segundo plano para acelerar a primeira renderização do 3D.
  carregarThree().then((ok) => {
    if (!ok) return;
    const modelo = modeloAtual();
    if (!modelo) return;
    const ui = uiDe(modelo);
    if (modelo.estado.itens.length && ui.preview && ui.preview.dados) {
      renderizar3DSeNecessario();
      redimensionarVisor();
      iniciarLoopVisor();
    }
  });

  carregarModelos().then(() => {
    // Gera em segundo plano as "fotos" 3D dos modelos que ainda não têm miniatura salva.
    gerarMiniaturasFaltantes();
  });
  carregarPerfis();
  // Fontes: carrega junto com perfis; ao terminar, atualiza campos `tipo: "fonte"` já renderizados.
  carregarFontes().then(() => renderizarCamposFonteAtuais());
}

inicializar();
