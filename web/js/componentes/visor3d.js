import {
  CHAVE_DESTINO_FACE,
  DESTINOS_FACE,
  DESTINO_FACE_PADRAO,
  LIMITE_CLIQUE_MS,
  LIMITE_CLIQUE_PX,
} from '../config.js';
import { eModeloAtual, gravarStorage, itemAtual, lerStorage, modeloAtual, uiDe } from '../estado.js';
import { criar, els, limpar } from '../dom.js';
import { mensagemErro, normalizarIdFace } from '../util.js';
import { mostrarToast } from './avisos.js';
import { aoEditarItem, renderizarFormularioItem } from './itens.js';

// O Three.js é carregado sob demanda com importação dinâmica, o que equivale a:
//   import * as THREE from 'three';
//   import { OrbitControls } from '/vendor/OrbitControls.js';
// A diferença é que uma falha no visualizador 3D não derruba a interface 2D.
let THREE = null;
let OrbitControls = null;
let promessaThree = null;
let erroThree = '';

/* --------------------------------------------------------------------------
   Visualizador 3D (Three.js vendorizado, carregado sob demanda)
   -------------------------------------------------------------------------- */

export const visor = {
  host: null,
  msg: null,
  dica: null,
  renderer: null,
  scene: null,
  camera: null,
  controls: null,
  grupo: null,
  malha: null,          // Mesh da malha atual (alvo do raycast de seleção de face)
  interacao: null,      // { facesPorIndice, idsPorTriangulo, totalFaces } quando há faces detectadas
  destaqueGrupo: null,  // Group com os meshes translúcidos das faces selecionadas
  destaqueAssinatura: '',
  destinoFace: DESTINO_FACE_PADRAO, // último destino escolhido (Nome/Logo/QR)
  modoSelecao: false,   // true somente no modo explícito "Selecionar face"
  ponteiro: null,       // { id, x, y, t, moveu, controlesMudaram, azimute, polar, distancia } do pointerdown em andamento no canvas
  raf: null,
  resizeObserver: null,
  largura: 0,
  altura: 0,
  token: null,
  versaoBuild: 0,
  construindo: false,
  pronto: false,
  centro: null,         // centro da última cena enquadrada (para preservar/restaurar a câmera)
  raio: 0,              // raio da última cena enquadrada
};

export function carregarThree() {
  if (THREE && OrbitControls) return Promise.resolve(true);
  if (!promessaThree) {
    promessaThree = Promise.all([import('three'), import('/vendor/OrbitControls.js')])
      .then(([moduloThree, moduloControles]) => {
        THREE = moduloThree;
        OrbitControls = moduloControles.OrbitControls;
        erroThree = '';
        return true;
      })
      .catch((erro) => {
        console.error('Falha ao carregar o visualizador 3D:', erro);
        THREE = null;
        OrbitControls = null;
        promessaThree = null;
        erroThree = 'Não foi possível carregar o Three.js. Verifique os arquivos locais em web/vendor e tente novamente.';
        return false;
      });
  }
  return promessaThree;
}

export function iniciarVisor() {
  if (visor.renderer) return true;
  if (!THREE || !OrbitControls) return false;
  const host = visor.host;
  if (!host) return false;

  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: 'high-performance' });
  } catch (erro) {
    console.error('Falha ao iniciar o WebGL:', erro);
    return false;
  }

  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.setClearColor(0x000000, 0);
  renderer.domElement.className = 'visor3d-canvas';
  host.insertBefore(renderer.domElement, host.firstChild);

  // Seleção de face por clique/toque: os listeners não interferem no OrbitControls
  // (que continua tratando arrastar, pinça e zoom normalmente). A seleção só
  // acontece no modo explícito "Selecionar face" (visor.modoSelecao).
  renderer.domElement.addEventListener('pointerdown', aoPointerDown3D);
  window.addEventListener('pointerdown', aoPointerDownJanela3D);
  window.addEventListener('pointermove', aoPointerMove3D);
  window.addEventListener('pointerup', aoPointerUp3D);
  window.addEventListener('pointercancel', aoPointerCancel3D);
  window.addEventListener('keydown', aoKeyDown3D);

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(36, 1, 0.1, 6000);
  camera.position.set(70, 80, 120);

  const controls = new OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true;
  controls.dampingFactor = 0.09;
  controls.enablePan = false;
  controls.rotateSpeed = 0.85;
  controls.zoomSpeed = 0.9;
  controls.target.set(0, 0, 0);
  controls.addEventListener('change', aoControlesChange3D);

  scene.add(new THREE.AmbientLight(0xffffff, 1.25));

  const luzPrincipal = new THREE.DirectionalLight(0xffffff, 2.3);
  luzPrincipal.position.set(45, 90, 70);
  scene.add(luzPrincipal);

  const luzPreenchimento = new THREE.DirectionalLight(0xffffff, 0.85);
  luzPreenchimento.position.set(-60, -45, -55);
  scene.add(luzPreenchimento);

  const luzTraseira = new THREE.DirectionalLight(0xffffff, 0.6);
  luzTraseira.position.set(-35, 40, -70);
  scene.add(luzTraseira);

  visor.renderer = renderer;
  visor.scene = scene;
  visor.camera = camera;
  visor.controls = controls;
  sincronizarModoSelecaoUI();

  if (typeof ResizeObserver === 'function') {
    visor.resizeObserver = new ResizeObserver(() => redimensionarVisor());
    visor.resizeObserver.observe(host);
  } else {
    window.addEventListener('resize', redimensionarVisor);
  }
  redimensionarVisor();
  return true;
}

function desenharQuadro() {
  if (!visor.renderer) return;
  visor.controls.update();
  visor.renderer.render(visor.scene, visor.camera);
}

export function redimensionarVisor() {
  if (!visor.renderer) return;
  const host = visor.host;
  const w = Math.floor(host.clientWidth);
  const h = Math.floor(host.clientHeight);
  if (w <= 0 || h <= 0) return;
  if (w === visor.largura && h === visor.altura) return;
  const aspectoAnterior = visor.camera.aspect || 0;
  const novoAspecto = w / h;
  const mudouAspecto = Math.abs(novoAspecto - aspectoAnterior) > 1e-4;
  // Ao expandir/recolher (ou girar a tela) o aspecto muda: guarda a pose relativa
  // atual (direção + zoom normalizado pelo enquadramento padrão) e reaplica com o
  // novo aspecto para o modelo continuar inteiro na tela sem perder o ângulo.
  const relativa = (mudouAspecto && visor.pronto && visor.grupo && visor.centro)
    ? capturarCameraRelativa()
    : null;
  visor.largura = w;
  visor.altura = h;
  visor.renderer.setSize(w, h, false);
  visor.camera.aspect = novoAspecto;
  visor.camera.updateProjectionMatrix();
  if (relativa && visor.centro) configurarCamera(visor.centro, visor.raio, relativa);
  desenharQuadro();
}

export function iniciarLoopVisor() {
  if (visor.raf || !visor.renderer) return;
  const passo = () => {
    visor.raf = null;
    if (!visor.renderer) return;
    desenharQuadro();
    visor.raf = window.requestAnimationFrame(passo);
  };
  visor.raf = window.requestAnimationFrame(passo);
}

export function pararLoopVisor() {
  if (visor.raf) {
    window.cancelAnimationFrame(visor.raf);
    visor.raf = null;
  }
}

function visorMostrarMensagem(tipo, titulo, texto, opcoes = {}) {
  const msg = visor.msg;
  if (!msg) return;
  limpar(msg);
  msg.hidden = false;
  msg.classList.toggle('erro', tipo === 'erro');
  if (titulo) msg.appendChild(criar('strong', '', titulo));
  if (texto) msg.appendChild(criar('span', '', texto));
  if (opcoes.acao) {
    const botao = criar('button', 'botao botao-secundario botao-pequeno', opcoes.acao.rotulo);
    botao.type = 'button';
    botao.addEventListener('click', opcoes.acao.aoClicar);
    msg.appendChild(botao);
  }
  if (visor.dica) visor.dica.hidden = true;
  atualizarBarra3D();
}

function visorOcultarMensagem() {
  const msg = visor.msg;
  if (msg) {
    msg.hidden = true;
    limpar(msg);
  }
  if (visor.dica) visor.dica.hidden = false;
  atualizarBarra3D();
}

function descartarMaterial(material) {
  if (!material) return;
  const materiais = Array.isArray(material) ? material : [material];
  for (const mat of materiais) {
    if (!mat) continue;
    for (const chave of ['map', 'alphaMap', 'aoMap', 'bumpMap', 'emissiveMap', 'envMap', 'lightMap', 'metalnessMap', 'normalMap', 'roughnessMap']) {
      const textura = mat[chave];
      if (textura && textura.isTexture && typeof textura.dispose === 'function') textura.dispose();
    }
    if (typeof mat.dispose === 'function') mat.dispose();
  }
}

function descartarObjeto(objeto) {
  if (!objeto) return;
  objeto.traverse((no) => {
    if (no.geometry && typeof no.geometry.dispose === 'function') no.geometry.dispose();
    if (no.material) descartarMaterial(no.material);
  });
}

export function limparCenaVisor() {
  visor.versaoBuild++;
  visor.token = null;
  visor.construindo = false;
  visor.pronto = false;
  visor.centro = null;
  visor.raio = 0;
  resetarModoSelecao();
  removerDestaque3D();
  if (visor.grupo && visor.scene) {
    visor.scene.remove(visor.grupo);
    descartarObjeto(visor.grupo);
    visor.grupo = null;
  }
  visor.malha = null;
  visor.interacao = null;
  if (els.visor3dBarba) els.visor3dBarba.hidden = true;
  if (els.visor3dModos) limpar(els.visor3dModos);
  if (visor.msg) {
    visor.msg.hidden = true;
    limpar(visor.msg);
  }
  if (visor.dica) visor.dica.hidden = true;
  if (visor.renderer) desenharQuadro();
  atualizarBarra3D();
}

/** Distância de enquadramento padrão para um raio e aspecto (telas estreitas afastam a câmera). */
function distanciaPadraoCamera(r, aspecto) {
  const camera = visor.camera;
  const fov = THREE.MathUtils.degToRad(camera.fov);
  const asp = Math.max(0.3, Number(aspecto) || 1);
  let distancia = (r / Math.sin(fov / 2)) * 0.94;
  if (asp < 1) distancia *= Math.min(2.4, 1 / asp);
  return distancia;
}

/**
 * Lê a câmera atual em coordenadas relativas ao último centro/raio enquadrados.
 * `fator` é normalizado pela distância padrão do aspecto ATUAL: 1 = enquadramento
 * padrão, <1 = aproximado pelo usuário, >1 = afastado. Assim a pose sobrevive a
 * mudanças de aspecto (expandir/recolher, redimensionar a janela).
 */
function capturarCameraRelativa() {
  const camera = visor.camera;
  const controls = visor.controls;
  if (!camera || !controls || !visor.centro || !(visor.raio > 0)) return null;
  const offset = camera.position.clone().sub(controls.target);
  const dist = offset.length();
  if (dist < 1e-6) return null;
  const distPadrao = distanciaPadraoCamera(visor.raio, camera.aspect);
  if (!(distPadrao > 0)) return null;
  return {
    direcao: offset.normalize().toArray(),
    fator: dist / distPadrao,
    alvoOffset: controls.target.clone().sub(visor.centro).multiplyScalar(1 / visor.raio).toArray(),
  };
}

function relativaValida(relativa) {
  if (!relativa || typeof relativa !== 'object') return false;
  const direcaoOk = Array.isArray(relativa.direcao)
    && relativa.direcao.length === 3
    && relativa.direcao.every((n) => Number.isFinite(Number(n)))
    && (Number(relativa.direcao[0]) ** 2 + Number(relativa.direcao[1]) ** 2 + Number(relativa.direcao[2]) ** 2) > 1e-12;
  const fatorOk = Number.isFinite(Number(relativa.fator)) && Number(relativa.fator) > 0;
  const alvoOk = Array.isArray(relativa.alvoOffset)
    && relativa.alvoOffset.length === 3
    && relativa.alvoOffset.every((n) => Number.isFinite(Number(n)));
  return direcaoOk && fatorOk && alvoOk;
}

function configurarCamera(centro, raio, relativa = null) {
  const camera = visor.camera;
  const controls = visor.controls;
  if (!camera || !controls || !THREE) return;
  const centroBase = centro || new THREE.Vector3();
  const r = Math.max(1, Number(raio) || 50);
  const distanciaPadrao = distanciaPadraoCamera(r, camera.aspect);

  const direcaoPadrao = new THREE.Vector3(0.42, 0.62, 0.9).normalize();
  const minDistance = Math.max(r * 0.5, distanciaPadrao * 0.22);
  const maxDistance = Math.max(distanciaPadrao * 4.5, r * 8);

  let direcao = direcaoPadrao;
  let distancia = distanciaPadrao;
  const alvo = centroBase.clone();

  if (relativaValida(relativa)) {
    distancia = Math.min(maxDistance, Math.max(minDistance, Number(relativa.fator) * distanciaPadrao));
    const direcaoRelativa = new THREE.Vector3(
      Number(relativa.direcao[0]),
      Number(relativa.direcao[1]),
      Number(relativa.direcao[2]),
    );
    if (direcaoRelativa.lengthSq() > 1e-12) direcao = direcaoRelativa.normalize();
    alvo.addScaledVector(
      new THREE.Vector3(
        Number(relativa.alvoOffset[0]),
        Number(relativa.alvoOffset[1]),
        Number(relativa.alvoOffset[2]),
      ),
      r,
    );
  }

  camera.position.copy(alvo).addScaledVector(direcao, distancia);
  camera.near = Math.max(0.05, Math.min(distancia, distanciaPadrao) / 200);
  camera.far = Math.max(distancia, distanciaPadrao) * 20 + r * 6;
  camera.updateProjectionMatrix();

  controls.target.copy(alvo);
  controls.minDistance = minDistance;
  controls.maxDistance = maxDistance;
  controls.update();

  visor.centro = centroBase.clone();
  visor.raio = r;
}

/** Volta a câmera à posição inicial padrão para a cena atual (sem alterar centro/raio). */
export function resetarVista3D() {
  if (!visor.pronto || !visor.grupo || !visor.centro || !THREE) return;
  if (!visor.camera || !visor.controls) return;
  configurarCamera(visor.centro, visor.raio, null);
  desenharQuadro();
}

/** Aproxima (fator < 1) ou afasta (fator > 1) a câmera mantendo direção e alvo. */
export function zoomCamera(fator) {
  const camera = visor.camera;
  const controls = visor.controls;
  if (!camera || !controls) return;
  const fatorNum = Number(fator);
  if (!Number.isFinite(fatorNum) || fatorNum <= 0) return;
  const dir = camera.position.clone().sub(controls.target);
  const dist = dir.length();
  if (dist < 1e-6) return;
  dir.multiplyScalar(1 / dist);
  const minDistance = Number.isFinite(controls.minDistance) ? controls.minDistance : 0;
  const maxDistance = Number.isFinite(controls.maxDistance) ? controls.maxDistance : Infinity;
  const novaDistancia = Math.min(maxDistance, Math.max(minDistance, dist * fatorNum));
  camera.position.copy(controls.target).addScaledVector(dir, novaDistancia);
  controls.update();
  desenharQuadro();
}

/** Converte o polígono da placa (mm, y a partir do topo) para coordenadas 3D centradas. */
function construirPlaca(dados, versao) {
  const largura = Math.max(0.001, Number(dados.largura) || 0);
  const altura = Math.max(0.001, Number(dados.altura) || 0);
  const espessura = Math.max(0.001, Number(dados.espessura) || 0);
  const contorno = Array.isArray(dados.contorno) ? dados.contorno : [];
  if (contorno.length < 3) return Promise.reject(new Error('Contorno da placa inválido.'));

  const paraX = (x) => (Number(x) || 0) - largura / 2;
  const paraY = (y) => altura / 2 - (Number(y) || 0);
  const coordenada = (ponto) => {
    if (Array.isArray(ponto)) return [paraX(ponto[0]), paraY(ponto[1])];
    if (ponto && typeof ponto === 'object') return [paraX(ponto.x), paraY(ponto.y)];
    return [0, 0];
  };

  const shape = new THREE.Shape();
  contorno.forEach((ponto, i) => {
    const [x, y] = coordenada(ponto);
    if (i === 0) shape.moveTo(x, y);
    else shape.lineTo(x, y);
  });
  shape.closePath();

  const furos = Array.isArray(dados.furos) ? dados.furos : [];
  for (const furo of furos) {
    if (!Array.isArray(furo) || furo.length < 3) continue;
    const caminho = new THREE.Path();
    furo.forEach((ponto, i) => {
      const [x, y] = coordenada(ponto);
      if (i === 0) caminho.moveTo(x, y);
      else caminho.lineTo(x, y);
    });
    caminho.closePath();
    shape.holes.push(caminho);
  }

  const grupo = new THREE.Group();
  grupo.name = 'Placa';

  // Corpo extrudado: laterais em cinza claro fosco
  const geometriaCorpo = new THREE.ExtrudeGeometry(shape, {
    depth: espessura,
    bevelEnabled: false,
    curveSegments: 12,
  });
  const materialLateral = new THREE.MeshStandardMaterial({
    color: 0xd8d8d2,
    roughness: 0.88,
    metalness: 0.0,
  });
  const corpo = new THREE.Mesh(geometriaCorpo, materialLateral);
  corpo.name = 'Corpo';
  grupo.add(corpo);

  // Texturas das faces (fundo transparente fora da silhueta)
  const carregador = new THREE.TextureLoader();
  const carregarTextura = async (url) => {
    if (!url || typeof url !== 'string') return null;
    try {
      const textura = await carregador.loadAsync(url);
      textura.colorSpace = THREE.SRGBColorSpace;
      try {
        textura.anisotropy = Math.min(8, visor.renderer.capabilities.getMaxAnisotropy());
      } catch (erro) {
        /* anisotropia é opcional */
      }
      textura.needsUpdate = true;
      return textura;
    } catch (erro) {
      console.warn('Textura 3D não pôde ser carregada:', erro);
      return null;
    }
  };

  const carregarTudo = async () => {
    const [texTopo, texBase] = await Promise.all([
      carregarTextura(dados.textura_topo),
      carregarTextura(dados.textura_base),
    ]);
    if (versao !== undefined && versao !== visor.versaoBuild) {
      if (texTopo) texTopo.dispose();
      if (texBase) texBase.dispose();
      descartarObjeto(grupo);
      return null;
    }

    if (texTopo) {
      const geoTelaTopo = new THREE.PlaneGeometry(largura, altura);
      const matTopo = new THREE.MeshBasicMaterial({
        map: texTopo,
        transparent: true,
        alphaTest: 0.05,
        side: THREE.FrontSide,
      });
      const malhaTopo = new THREE.Mesh(geoTelaTopo, matTopo);
      malhaTopo.position.z = espessura + 0.02;
      malhaTopo.name = 'Face superior';
      grupo.add(malhaTopo);
    }
    if (texBase) {
      const geoTelaBase = new THREE.PlaneGeometry(largura, altura);
      const matBase = new THREE.MeshBasicMaterial({
        map: texBase,
        transparent: true,
        alphaTest: 0.05,
        side: THREE.DoubleSide,
      });
      const malhaBase = new THREE.Mesh(geoTelaBase, matBase);
      malhaBase.position.z = -0.02;
      malhaBase.name = 'Face inferior';
      grupo.add(malhaBase);
    }

    // Espessura (eixo Z local) passa a ficar na vertical (Y para cima)
    grupo.rotation.x = -Math.PI / 2;

    // Depois da rotação, o centro do volume local (0, 0, espessura/2) fica em (0, espessura/2, 0)
    const centro = new THREE.Vector3(0, espessura / 2, 0);
    const raio = 0.5 * Math.sqrt(largura * largura + altura * altura + espessura * espessura);
    return { grupo, centro, raio };
  };

  return carregarTudo();
}

/** Malha genérica: triângulos com cor por triângulo (BufferGeometry não indexada). */
function construirMalha(dados) {
  const vertices = Array.isArray(dados.vertices) ? dados.vertices : [];
  const triangulos = Array.isArray(dados.triangulos) ? dados.triangulos : [];
  if (!vertices.length || !triangulos.length) throw new Error('Malha 3D vazia ou inválida.');
  const cores = Array.isArray(dados.cores) ? dados.cores : [];
  const facesBrutas = Array.isArray(dados.faces) ? dados.faces : [];
  const idsFacesBrutos = Array.isArray(dados.ids_faces) ? dados.ids_faces : [];

  // Mapa índice da face -> rótulo (ex.: "Face 1 — topo (+Z) · 2280 mm²").
  const facesPorIndice = new Map();
  for (const face of facesBrutas) {
    if (!face || typeof face !== 'object') continue;
    const indice = Number(face.indice);
    if (!Number.isInteger(indice) || indice < 0 || facesPorIndice.has(indice)) continue;
    facesPorIndice.set(indice, {
      indice,
      rotulo: String(face.rotulo || `Face ${indice + 1}`),
    });
  }

  const corPadrao = new THREE.Color('#c9ced6');
  const cacheCores = new Map();
  const corDoTriangulo = (indice) => {
    if (cacheCores.has(indice)) return cacheCores.get(indice);
    let cor = corPadrao;
    const bruta = cores[indice];
    if (typeof bruta === 'string' && bruta.trim()) {
      const convertida = new THREE.Color();
      try {
        convertida.setStyle(bruta.trim());
        cor = convertida;
      } catch (erro) {
        cor = corPadrao;
      }
    }
    cacheCores.set(indice, cor);
    return cor;
  };

  const posicoes = [];
  const coresAtributo = [];
  // idsPorTriangulo[k] é a face detectada do k-ésimo triângulo válido construído.
  // A geometria é não indexada (3 vértices por triângulo), então o faceIndex do
  // Raycaster do Three.js coincide com k.
  const idsPorTriangulo = [];
  for (let i = 0; i < triangulos.length; i++) {
    const tri = triangulos[i];
    if (!Array.isArray(tri) || tri.length < 3) continue;
    const pontos = [];
    let valido = true;
    for (let k = 0; k < 3; k++) {
      const v = vertices[tri[k]];
      if (!Array.isArray(v) || v.length < 3) {
        valido = false;
        break;
      }
      pontos.push(Number(v[0]) || 0, Number(v[1]) || 0, Number(v[2]) || 0);
    }
    if (!valido) continue;
    const cor = corDoTriangulo(i);
    posicoes.push(pontos[0], pontos[1], pontos[2], pontos[3], pontos[4], pontos[5], pontos[6], pontos[7], pontos[8]);
    for (let k = 0; k < 3; k++) coresAtributo.push(cor.r, cor.g, cor.b);
    idsPorTriangulo.push(idsFacesBrutos.length ? normalizarIdFace(idsFacesBrutos[i]) : -1);
  }
  if (!posicoes.length) throw new Error('A malha 3D não possui triângulos válidos.');

  const geometria = new THREE.BufferGeometry();
  geometria.setAttribute('position', new THREE.Float32BufferAttribute(posicoes, 3));
  geometria.setAttribute('color', new THREE.Float32BufferAttribute(coresAtributo, 3));
  geometria.computeVertexNormals();
  geometria.computeBoundingBox();
  const centro = new THREE.Vector3();
  if (geometria.boundingBox) {
    geometria.boundingBox.getCenter(centro);
    geometria.translate(-centro.x, -centro.y, -centro.z);
  }
  geometria.computeBoundingSphere();
  const raio = geometria.boundingSphere ? Math.max(1, geometria.boundingSphere.radius) : 50;

  const material = new THREE.MeshStandardMaterial({
    vertexColors: true,
    side: THREE.DoubleSide,
    roughness: 0.82,
    metalness: 0.0,
    flatShading: true,
  });
  const malha = new THREE.Mesh(geometria, material);
  malha.name = 'Malha';
  const grupo = new THREE.Group();
  grupo.name = 'Malha';
  grupo.add(malha);
  const interacao = (facesPorIndice.size > 0 && idsFacesBrutos.length > 0)
    ? { facesPorIndice, idsPorTriangulo, totalFaces: facesPorIndice.size }
    : null;
  return { grupo, centro: new THREE.Vector3(0, 0, 0), raio, malha, interacao };
}

/* --------------------------------------------------------------------------
   Seleção de face no 3D: barra de destinos, clique/toque (raycast) e destaque
   -------------------------------------------------------------------------- */

export function lerDestinoFace() {
  const salvo = lerStorage(CHAVE_DESTINO_FACE);
  return DESTINOS_FACE.some((d) => d.id === salvo) ? salvo : DESTINO_FACE_PADRAO;
}

/* --------------------------------------------------------------------------
   Modo explícito "Selecionar face"
   -------------------------------------------------------------------------- */

function sincronizarModoSelecaoUI() {
  const ativo = !!visor.modoSelecao;
  if (visor.host) visor.host.classList.toggle('modo-selecao', ativo);
  const canvas = visor.renderer && visor.renderer.domElement;
  if (!canvas) return;
  // O CSS também cobre o cursor; o estilo inline garante o crosshair mesmo sobre :active.
  canvas.style.cursor = ativo ? 'crosshair' : '';
  canvas.setAttribute('aria-label', ativo
    ? 'Visualização 3D interativa. Modo selecionar face ativo: clique em uma face para aplicá-la, arraste para girar e pressione Esc para cancelar.'
    : 'Visualização 3D interativa. Arraste para girar, use a roda do mouse para ampliar, pressione F para ampliar a visualização e ative “Selecionar face” para escolher uma face.');
}

function resetarModoSelecao() {
  visor.modoSelecao = false;
  visor.ponteiro = null;
  sincronizarModoSelecaoUI();
}

/** Liga/desliga o modo explícito de seleção de face (mantém botão, cursor, dica e aria-label em sincronia). */
export function definirModoSelecao(ativo) {
  const novo = !!ativo;
  visor.modoSelecao = novo;
  if (!novo) visor.ponteiro = null;
  sincronizarModoSelecaoUI();
  atualizarBarra3D();
}

export function alternarModoSelecao() {
  if (visor.modoSelecao) {
    definirModoSelecao(false);
    return;
  }
  if (!contextoInteracao3D()) {
    definirModoSelecao(false);
    return;
  }
  visor.ponteiro = null;
  definirModoSelecao(true);
}

export function aoKeyDown3D(ev) {
  if (ev.key !== 'Escape' && ev.key !== 'Esc') return;
  if (!visor.modoSelecao || ev.defaultPrevented) return;
  definirModoSelecao(false);
}

export function aoControlesChange3D() {
  if (visor.ponteiro) visor.ponteiro.controlesMudaram = true;
}

export function destinoEfetivo(destinos) {
  if (!destinos || !destinos.length) return null;
  return destinos.find((d) => d.id === visor.destinoFace) || destinos[0];
}

export function vistaTemFaces(vista) {
  return !!vista
    && vista.tipo === 'malha'
    && Array.isArray(vista.faces) && vista.faces.length > 0
    && Array.isArray(vista.ids_faces) && vista.ids_faces.length > 0;
}

export function destinosDisponiveis(modelo) {
  if (!modelo) return [];
  const campos = Array.isArray(modelo.campos) ? modelo.campos : [];
  return DESTINOS_FACE.filter((d) => campos.some((c) => c && c.id === d.campo));
}

/** Contexto de seleção de face: só existe quando a cena 3D atual corresponde ao preview atual, com faces detectadas. */
export function contextoInteracao3D() {
  const modelo = modeloAtual();
  if (!modelo) return null;
  const ui = uiDe(modelo);
  if (ui.excluindo || ui.excluido) return null;
  const dados = (modelo.estado.itens.length && ui.preview && ui.preview.dados) ? ui.preview.dados : null;
  const vista = dados && dados.vista3d;
  if (!vistaTemFaces(vista)) return null;
  const destinos = destinosDisponiveis(modelo);
  if (!destinos.length) return null;
  const item = itemAtual(modelo);
  if (!item) return null;
  if (!visor.pronto || !visor.grupo || !visor.malha || !visor.interacao) return null;
  if (visor.malha.parent !== visor.grupo) return null;
  if (visor.token !== `${modelo.id}:${ui.previewVersao}`) return null;
  return { modelo, ui, vista, destinos, item };
}

/** Atualiza a barra de destinos do 3D, a dica do painel 3D e a dica do formulário. */
export function atualizarBarra3D() {
  const modelo = modeloAtual();
  const barra = els.visor3dBarba;
  const barraTexto = els.visor3dBarbaTexto;
  const destinosBox = els.visor3dDestinos;
  const modosBox = els.visor3dModos;
  const dica = els.visor3dDica;
  const dicaForm = els.dicaFaceForm;

  let destinos = [];
  let temFaces = false;
  let temItem = false;
  if (modelo) {
    const ui = uiDe(modelo);
    const dados = (modelo.estado.itens.length && ui.preview && ui.preview.dados) ? ui.preview.dados : null;
    temFaces = !!(dados && vistaTemFaces(dados.vista3d));
    destinos = destinosDisponiveis(modelo);
    temItem = !!itemAtual(modelo);
  }

  const interativo = temFaces && destinos.length > 0;
  const mostrarBarra = interativo
    && !!visor.pronto
    && !!visor.msg && visor.msg.hidden
    && !!barra
    && !!destinosBox
    && !!modosBox;

  // Sem barra/destinos aplicáveis (cena limpa, modelo sem faces etc.):
  // o modo de seleção é sempre desligado.
  if (!mostrarBarra && visor.modoSelecao) {
    visor.modoSelecao = false;
    visor.ponteiro = null;
    sincronizarModoSelecaoUI();
  }

  if (barra) barra.hidden = !mostrarBarra;
  if (dica) {
    let texto;
    if (interativo && visor.modoSelecao) {
      texto = 'Clique em uma face para aplicar · arraste para girar · Esc cancela';
    } else if (interativo) {
      texto = 'Arraste para girar · role para ampliar · ative “Selecionar face” para escolher uma face';
    } else {
      texto = 'Arraste para girar · role para ampliar';
    }
    if (dica.textContent !== texto) dica.textContent = texto;
  }
  if (barraTexto) {
    const textoBarra = (interativo && visor.modoSelecao)
      ? 'Clique em uma face do modelo para aplicá-la a:'
      : 'Escolha o campo e ative “Selecionar face” para aplicar uma face a:';
    if (barraTexto.textContent !== textoBarra) barraTexto.textContent = textoBarra;
  }
  if (dicaForm) {
    const mostrarDica = interativo && temItem;
    dicaForm.hidden = !mostrarDica;
    if (mostrarDica) {
      const nomes = destinos.map((d) => d.nome);
      const lista = nomes.length <= 1
        ? (nomes[0] || '')
        : `${nomes.slice(0, -1).join(', ')} e ${nomes[nomes.length - 1]}`;
      const texto = `Dica: você pode escolher a face de ${lista} ativando “Selecionar face” e clicando no modelo na visualização 3D, ou pelos seletores de face acima.`;
      if (dicaForm.textContent !== texto) dicaForm.textContent = texto;
    } else if (dicaForm.textContent) {
      dicaForm.textContent = '';
    }
  }

  // Botão alternador do modo "Selecionar face": criado só quando a barra está visível
  // e removido ao esconder, evitando listeners duplicados ou estado inconsistente.
  if (modosBox) {
    modosBox.hidden = !mostrarBarra;
    if (mostrarBarra) {
      let botaoModo = modosBox.querySelector('.visor3d-modo-face');
      if (!botaoModo) {
        botaoModo = criar('button', 'visor3d-modo-face');
        botaoModo.type = 'button';
        botaoModo.id = 'visor3d-modo-face';
        botaoModo.addEventListener('click', alternarModoSelecao);
        modosBox.appendChild(botaoModo);
      }
      const ativo = !!visor.modoSelecao;
      const rotulo = ativo ? 'Selecionando face (Esc cancela)' : 'Selecionar face';
      if (botaoModo.textContent !== rotulo) botaoModo.textContent = rotulo;
      botaoModo.classList.toggle('ativa', ativo);
      botaoModo.setAttribute('aria-pressed', ativo ? 'true' : 'false');
      botaoModo.title = ativo
        ? 'Modo de seleção de face ativo. Clique em uma face do modelo ou pressione Esc para cancelar.'
        : 'Ative para escolher uma face do modelo com um clique.';
    } else {
      limpar(modosBox);
    }
  }

  if (mostrarBarra && destinosBox) {
    const ativo = destinoEfetivo(destinos);
    const assinatura = destinos.map((d) => d.id).join(',');
    if (destinosBox.dataset.destinos !== assinatura) {
      destinosBox.dataset.destinos = assinatura;
      limpar(destinosBox);
      for (const destino of destinos) {
        const botao = criar('button', 'visor3d-destino', destino.rotulo);
        botao.type = 'button';
        botao.dataset.destino = destino.id;
        botao.title = `Aplicar a face clicada em ${destino.nome}`;
        botao.addEventListener('click', () => escolherDestinoFace(destino.id));
        destinosBox.appendChild(botao);
      }
    }
    for (const botao of destinosBox.querySelectorAll('.visor3d-destino')) {
      const ativa = !!ativo && botao.dataset.destino === ativo.id;
      botao.classList.toggle('ativa', ativa);
      botao.setAttribute('aria-pressed', ativa ? 'true' : 'false');
    }
  }

  if (els.visor3dCamera) {
    els.visor3dCamera.hidden = !(visor.pronto && !!visor.grupo && !!visor.msg && visor.msg.hidden);
  }

  if (!interativo) removerDestaque3D();
}

export function escolherDestinoFace(id) {
  if (!DESTINOS_FACE.some((d) => d.id === id)) return;
  visor.destinoFace = id;
  gravarStorage(CHAVE_DESTINO_FACE, id);
  atualizarBarra3D();
  atualizarDestaque3D();
}

export function removerDestaque3D() {
  const grupo = visor.destaqueGrupo;
  if (!grupo) {
    visor.destaqueAssinatura = '';
    return;
  }
  if (grupo.parent) grupo.parent.remove(grupo);
  descartarObjeto(grupo);
  visor.destaqueGrupo = null;
  visor.destaqueAssinatura = '';
  if (visor.renderer && visor.controls && visor.scene) desenharQuadro();
}

/** Cria/atualiza os meshes translúcidos das faces atuais do item selecionado. */
export function atualizarDestaque3D() {
  const ctx = contextoInteracao3D();
  if (!ctx) {
    removerDestaque3D();
    return;
  }

  const interacao = visor.interacao;
  const ativo = destinoEfetivo(ctx.destinos);
  const selecao = [];
  for (const destino of ctx.destinos) {
    const faceId = normalizarIdFace(ctx.item[destino.campo]);
    if (faceId >= 0) selecao.push({ destino, faceId });
  }
  if (!selecao.length) {
    removerDestaque3D();
    return;
  }

  const assinatura = `${visor.token}|${ativo ? ativo.id : ''}|${selecao.map((s) => `${s.destino.id}=${s.faceId}`).join(',')}`;
  if (visor.destaqueGrupo && visor.destaqueAssinatura === assinatura && visor.destaqueGrupo.parent === visor.grupo) return;

  removerDestaque3D();
  const posAttr = (visor.malha && visor.malha.geometry) ? visor.malha.geometry.getAttribute('position') : null;
  if (!posAttr) return;

  const ids = interacao.idsPorTriangulo;
  const grupoDestaque = new THREE.Group();
  grupoDestaque.name = 'DestaqueFaces';

  for (const { destino, faceId } of selecao) {
    const coords = [];
    for (let k = 0; k < ids.length; k++) {
      if (ids[k] !== faceId) continue;
      const base = k * 3;
      for (let j = 0; j < 3; j++) {
        const vi = base + j;
        coords.push(posAttr.getX(vi), posAttr.getY(vi), posAttr.getZ(vi));
      }
    }
    if (!coords.length) continue;

    const geometria = new THREE.BufferGeometry();
    geometria.setAttribute('position', new THREE.Float32BufferAttribute(coords, 3));
    geometria.computeVertexNormals();
    const material = new THREE.MeshBasicMaterial({
      color: new THREE.Color(destino.cor),
      transparent: true,
      opacity: destino.id === (ativo && ativo.id) ? 0.5 : 0.18,
      side: THREE.DoubleSide,
      depthWrite: false,
      polygonOffset: true,
      polygonOffsetFactor: -2,
      polygonOffsetUnits: -2,
      toneMapped: false,
    });
    const mesh = new THREE.Mesh(geometria, material);
    mesh.name = `Destaque-${destino.id}`;
    mesh.renderOrder = 2;
    mesh.userData.faceId = faceId;
    mesh.userData.destino = destino.id;
    mesh.raycast = () => {}; // o destaque nunca interfere no raycast da malha
    grupoDestaque.add(mesh);
  }

  if (!grupoDestaque.children.length) {
    descartarObjeto(grupoDestaque);
    return;
  }
  visor.grupo.add(grupoDestaque);
  visor.destaqueGrupo = grupoDestaque;
  visor.destaqueAssinatura = assinatura;
  desenharQuadro();
}

export function sincronizarDestaque3D() {
  atualizarDestaque3D();
}

export function rotuloDaFace(faceId) {
  const info = (visor.interacao && visor.interacao.facesPorIndice)
    ? visor.interacao.facesPorIndice.get(faceId)
    : null;
  return info ? info.rotulo : `Face ${faceId + 1}`;
}

function pontoDentroDoCanvas(clientX, clientY) {
  const canvas = visor.renderer && visor.renderer.domElement;
  if (!canvas || typeof canvas.getBoundingClientRect !== 'function') return false;
  const rect = canvas.getBoundingClientRect();
  if (rect.width <= 0 || rect.height <= 0) return false;
  return clientX >= rect.left && clientX <= rect.right && clientY >= rect.top && clientY <= rect.bottom;
}

/** Verifica se o OrbitControls girou (ou deu zoom) entre o pointerdown e o pointerup. */
function controlesMudaramDesde(inicio) {
  if (!inicio) return true;
  if (inicio.controlesMudaram) return true;
  const controls = visor.controls;
  if (!controls) return false;
  const toleranciaAngulo = 0.001;
  if (inicio.azimute !== null && typeof controls.getAzimuthalAngle === 'function') {
    if (Math.abs(controls.getAzimuthalAngle() - inicio.azimute) > toleranciaAngulo) return true;
  }
  if (inicio.polar !== null && typeof controls.getPolarAngle === 'function') {
    if (Math.abs(controls.getPolarAngle() - inicio.polar) > toleranciaAngulo) return true;
  }
  if (inicio.distancia !== null && typeof controls.getDistance === 'function') {
    const atual = controls.getDistance();
    if (Math.abs(atual - inicio.distancia) > Math.max(0.001, Math.abs(inicio.distancia) * 0.001)) return true;
  }
  return false;
}

export function aoPointerDown3D(ev) {
  // Só o ponteiro primário (mouse botão esquerdo ou um dedo) inicia o acompanhamento.
  if (ev.pointerType === 'mouse' && ev.button !== 0) {
    visor.ponteiro = null;
    return;
  }
  if (ev.pointerType !== 'mouse' && ev.pointerType !== 'touch' && ev.button !== 0) {
    visor.ponteiro = null;
    return;
  }
  // Um segundo dedo/botão (ex.: pinça de zoom) cancela o clique em andamento.
  if (visor.ponteiro) {
    visor.ponteiro = null;
    return;
  }
  const controls = visor.controls;
  const temAngulos = !!controls && typeof controls.getAzimuthalAngle === 'function';
  visor.ponteiro = {
    id: ev.pointerId,
    pointerType: ev.pointerType || '',
    botao: ev.button,
    x: ev.clientX,
    y: ev.clientY,
    t: performance.now(),
    moveu: false,
    controlesMudaram: false,
    azimute: temAngulos ? controls.getAzimuthalAngle() : null,
    polar: temAngulos && typeof controls.getPolarAngle === 'function' ? controls.getPolarAngle() : null,
    distancia: controls && typeof controls.getDistance === 'function' ? controls.getDistance() : null,
  };
}

/** Qualquer segundo ponteiro/botão pressionado durante o clique cancela a seleção. */
export function aoPointerDownJanela3D(ev) {
  if (!visor.ponteiro) return;
  if (visor.ponteiro.id === ev.pointerId) return;
  visor.ponteiro = null;
}

export function aoPointerMove3D(ev) {
  const inicio = visor.ponteiro;
  if (!inicio || inicio.id !== ev.pointerId) return;
  if (inicio.moveu) return;
  if (Math.hypot(ev.clientX - inicio.x, ev.clientY - inicio.y) > LIMITE_CLIQUE_PX) inicio.moveu = true;
}

export function aoPointerUp3D(ev) {
  const inicio = visor.ponteiro;
  if (!inicio || inicio.id !== ev.pointerId) return;
  visor.ponteiro = null;
  if (ev.pointerType === 'mouse' && ev.button !== 0) return;
  // Modo padrão (girar): clicar/soltar nunca seleciona face.
  if (!visor.modoSelecao) return;
  if (inicio.botao !== 0 && inicio.pointerType !== 'touch') return;
  if (inicio.moveu || inicio.controlesMudaram) return;
  const distancia = Math.hypot(ev.clientX - inicio.x, ev.clientY - inicio.y);
  const duracao = performance.now() - inicio.t;
  // Arrastar (girar), pressionar por muito tempo ou soltar fora do canvas não conta como clique.
  if (distancia > LIMITE_CLIQUE_PX || duracao >= LIMITE_CLIQUE_MS) return;
  if (!pontoDentroDoCanvas(ev.clientX, ev.clientY)) return;
  if (controlesMudaramDesde(inicio)) return;
  const aplicou = tratarCliqueFace3D(ev.clientX, ev.clientY);
  // Seleção efetiva: volta ao modo girar. Se não acertou nenhuma face, mantém o modo ativo.
  if (aplicou) definirModoSelecao(false);
}

export function aoPointerCancel3D(ev) {
  if (visor.ponteiro && visor.ponteiro.id === ev.pointerId) visor.ponteiro = null;
}

export function tratarCliqueFace3D(clientX, clientY) {
  const ctx = contextoInteracao3D();
  if (!ctx || !THREE || !visor.renderer || !visor.camera || !visor.malha || !visor.interacao) return false;
  const canvas = visor.renderer.domElement;
  const rect = canvas.getBoundingClientRect();
  if (rect.width <= 0 || rect.height <= 0) return false;

  const nx = ((clientX - rect.left) / rect.width) * 2 - 1;
  const ny = -((clientY - rect.top) / rect.height) * 2 + 1;
  if (nx < -1 || nx > 1 || ny < -1 || ny > 1) return false;

  visor.grupo.updateMatrixWorld(true);
  const raycaster = new THREE.Raycaster();
  raycaster.setFromCamera(new THREE.Vector2(nx, ny), visor.camera);
  let intersects = [];
  try {
    intersects = raycaster.intersectObject(visor.malha, false);
  } catch (erro) {
    intersects = [];
  }
  if (!intersects.length) return false; // fora do modelo: não altera nada

  const acerto = intersects[0];
  const faceIndex = Number.isInteger(acerto.faceIndex) ? acerto.faceIndex : -1;
  const ids = visor.interacao.idsPorTriangulo;
  if (faceIndex < 0 || faceIndex >= ids.length) return false;

  const faceId = ids[faceIndex];
  if (!Number.isFinite(faceId) || faceId < 0) {
    mostrarToast('Nenhuma face detectada neste ponto.', 'info');
    return false;
  }
  const destino = destinoEfetivo(ctx.destinos);
  if (!destino) return false;
  return aplicarFaceNoItem(ctx, destino, faceId);
}

export function aplicarFaceNoItem(ctx, destino, faceId) {
  const { modelo, item } = ctx;
  const valor = String(faceId);
  const bruto = (item[destino.campo] === undefined || item[destino.campo] === null) ? '' : String(item[destino.campo]);
  const mudou = bruto !== valor;
  const rotulo = rotuloDaFace(faceId);

  if (mudou) {
    item[destino.campo] = valor;
    if (eModeloAtual(modelo)) {
      // Reflete o valor no seletor de face do formulário mantendo os demais campos.
      renderizarFormularioItem();
    }
    aoEditarItem(modelo); // agenda salvamento automático + atualização da pré-visualização
  }
  atualizarDestaque3D();
  mostrarToast(`${destino.nome}: ${rotulo}`, mudou ? 'sucesso' : 'info');
  return true;
}

export async function renderizar3DSeNecessario(forcar = false) {
  const modelo = modeloAtual();
  if (!modelo) return;
  const ui = uiDe(modelo);
  const dadosPreview = ui.preview && ui.preview.dados;
  const vista = dadosPreview && dadosPreview.vista3d;
  if (!vista || !modelo.estado.itens.length) return;

  const token = `${modelo.id}:${ui.previewVersao}`;
  if (!forcar && visor.token === token && (visor.construindo || visor.pronto)) return;

  // Preserva a direção/zoom relativos da câmera ao reconstruir a cena do mesmo item.
  const relativa = (visor.pronto && visor.grupo) ? capturarCameraRelativa() : null;

  visor.token = token;
  visor.pronto = false;
  visor.construindo = true;
  const versao = ++visor.versaoBuild;
  // Ao reconstruir a cena, o modo de seleção volta ao padrão (girar).
  resetarModoSelecao();
  atualizarBarra3D();
  if (!visor.grupo) visorMostrarMensagem('info', 'Carregando visualização 3D…', '');

  const carregou = await carregarThree();
  if (versao !== visor.versaoBuild) return;
  if (!carregou) {
    visor.construindo = false;
    visorMostrarMensagem(
      'erro',
      'Visualizador 3D indisponível',
      erroThree || 'Não foi possível carregar o Three.js. Verifique os arquivos locais em web/vendor e tente novamente.',
      { acao: { rotulo: 'Tentar novamente', aoClicar: () => { renderizar3DSeNecessario(true); } } }
    );
    return;
  }
  if (!iniciarVisor()) {
    visor.construindo = false;
    visorMostrarMensagem(
      'erro',
      'Visualizador 3D indisponível',
      'Não foi possível iniciar o WebGL neste navegador. Atualize o navegador ou habilite o WebGL.'
    );
    return;
  }

  let construcao = null;
  try {
    if (vista.tipo === 'placa') {
      construcao = await construirPlaca(vista, versao);
    } else if (vista.tipo === 'malha') {
      construcao = construirMalha(vista);
    } else {
      throw new Error(`Tipo de visualização 3D não suportado: ${vista.tipo || '(desconhecido)'}.`);
    }
  } catch (erro) {
    if (versao !== visor.versaoBuild) return;
    console.error('Erro ao montar a cena 3D:', erro);
    visor.construindo = false;
    visorMostrarMensagem(
      'erro',
      'Não foi possível montar a visualização 3D',
      mensagemErro(erro)
    );
    return;
  }
  if (versao !== visor.versaoBuild) {
    if (construcao) descartarObjeto(construcao.grupo);
    return;
  }
  if (!construcao) {
    visor.construindo = false;
    return;
  }

  removerDestaque3D();
  if (visor.grupo && visor.scene) {
    visor.scene.remove(visor.grupo);
    descartarObjeto(visor.grupo);
  }
  visor.grupo = construcao.grupo;
  visor.malha = construcao.malha || null;
  visor.interacao = construcao.interacao || null;
  visor.ponteiro = null;
  visor.scene.add(visor.grupo);
  visor.construindo = false;
  visor.pronto = true;

  visorOcultarMensagem();
  redimensionarVisor();
  configurarCamera(construcao.centro, construcao.raio, relativa);
  desenharQuadro();
  iniciarLoopVisor();
  atualizarBarra3D();
  atualizarDestaque3D();
}

/** Renderiza uma "foto" 3D da vista em um renderer offscreen e devolve um PNG (data URL) com fundo transparente. */
export async function gerarMiniatura3D(vista, opcoes = {}) {
  let construcao = null;
  let renderer = null;
  try {
    if (!vista || typeof vista !== 'object') return '';
    if (vista.tipo !== 'placa' && vista.tipo !== 'malha') return '';

    const carregou = await carregarThree();
    if (!carregou || !THREE) return '';

    const tamanho = Math.max(96, Math.min(512, Number(opcoes && opcoes.tamanho) || 224));

    renderer = new THREE.WebGLRenderer({
      antialias: true,
      alpha: true,
      preserveDrawingBuffer: true,
      powerPreference: 'low-power',
    });
    renderer.setPixelRatio(1);
    renderer.setSize(tamanho, tamanho, false);
    renderer.setClearColor(0x000000, 0);

    if (vista.tipo === 'placa') {
      construcao = await construirPlaca(vista, undefined);
    } else {
      construcao = construirMalha(vista);
    }
    if (!construcao || !construcao.grupo) return '';

    const cena = new THREE.Scene();
    cena.add(new THREE.AmbientLight(0xffffff, 1.35));

    const luzPrincipal = new THREE.DirectionalLight(0xffffff, 2.2);
    luzPrincipal.position.set(45, 90, 70);
    cena.add(luzPrincipal);

    const luzPreenchimento = new THREE.DirectionalLight(0xffffff, 0.9);
    luzPreenchimento.position.set(-60, -30, 55);
    cena.add(luzPreenchimento);

    const luzTraseira = new THREE.DirectionalLight(0xffffff, 0.7);
    luzTraseira.position.set(-35, 40, -70);
    cena.add(luzTraseira);

    cena.add(construcao.grupo);

    const camera = new THREE.PerspectiveCamera(32, 1, 0.1, 6000);
    const r = Math.max(1, Number(construcao.raio) || 1);
    const fov = THREE.MathUtils.degToRad(camera.fov);
    const distancia = (r / Math.sin(fov / 2)) * 0.86;
    const direcao = new THREE.Vector3(0.42, 0.62, 0.9).normalize();
    const centro = construcao.centro && typeof construcao.centro.clone === 'function'
      ? construcao.centro.clone()
      : new THREE.Vector3();
    camera.position.copy(centro).addScaledVector(direcao, distancia);
    camera.near = Math.max(0.05, distancia / 200);
    camera.far = distancia * 20 + r * 6;
    camera.lookAt(centro);
    camera.updateProjectionMatrix();

    renderer.render(cena, camera);

    let dataUrl = '';
    try {
      dataUrl = renderer.domElement.toDataURL('image/png');
    } catch (erro) {
      console.warn('Não foi possível exportar a miniatura 3D:', erro);
      return '';
    }
    return (typeof dataUrl === 'string' && dataUrl.startsWith('data:image/png')) ? dataUrl : '';
  } catch (erro) {
    console.warn('Não foi possível gerar a miniatura 3D:', erro);
    return '';
  } finally {
    if (construcao && construcao.grupo) {
      try {
        descartarObjeto(construcao.grupo);
      } catch (erro) {
        /* descarte opcional */
      }
    }
    if (renderer) {
      try {
        renderer.dispose();
      } catch (erro) {
        /* descarte opcional */
      }
      try {
        if (typeof renderer.forceContextLoss === 'function') renderer.forceContextLoss();
      } catch (erro) {
        /* descarte opcional */
      }
    }
  }
}

export function inicializarVisor3D() {
  visor.host = els.visor3d;
  visor.msg = els.visor3dMsg;
  visor.dica = els.visor3dDica;
  visor.destinoFace = lerDestinoFace();

  if (els.btnCameraZoomIn) {
    els.btnCameraZoomIn.addEventListener('click', () => zoomCamera(0.82));
  }
  if (els.btnCameraZoomOut) {
    els.btnCameraZoomOut.addEventListener('click', () => zoomCamera(1.22));
  }
  if (els.btnCameraReset) {
    els.btnCameraReset.addEventListener('click', () => resetarVista3D());
  }
  atualizarBarra3D();
}
