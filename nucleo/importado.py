# -*- coding: utf-8 -*-
"""Plugin compartilhado dos modelos importados (STL/3MF).

Cada modelo importado tem apenas um gerador.py fino que chama:
    visualizar_importado(__file__, parametros, item)
    gerar_importado(__file__, parametros, item, dir_saida, caminho_template, nome_arquivo)
A malha base fica em modelos/<id>/base.stl (mm, centrada em X/Y, base em z=0).
"""
import io
import json
import math
import os
from xml.sax.saxutils import escape as _xml_escape

import numpy as np

from . import cache as cache_mod
from . import modelos as reg
from . import preview, relevo, tresmf
from .util import fmt as _fmt

try:
    import trimesh
except ImportError:  # pragma: no cover
    trimesh = None

try:
    _CACHE_MAX = max(1, int(os.environ.get("CENTRO_MODELOS_CACHE_MAX", "12")))
except (TypeError, ValueError):
    _CACHE_MAX = 12
_CACHE = cache_mod.registrar_cache(cache_mod.CacheLRU(_CACHE_MAX))
_CACHE_FACES = cache_mod.registrar_cache(cache_mod.CacheLRU(_CACHE_MAX))
_CACHE_CORPOS = cache_mod.registrar_cache(cache_mod.CacheLRU(_CACHE_MAX))
_COR_MALHA = "#c9ced6"
_COR_MALHA_RGB = (201 / 255.0, 206 / 255.0, 214 / 255.0)
_COR_RELEVO = "#243447"
_COR_RELEVO_RGB = (36 / 255.0, 52 / 255.0, 71 / 255.0)
_LIMITE_PREVIEW = 8000
_LIMITE_RELEVO_PREVIEW = 10000
_LIMITE_SEM_SIMPLIFICAR = 20000
_LIMITE_MESA_MM = 350.0
_TOL_PLANO_IDS = 0.15          # mm: distância do centróide ao plano da face
_DESLOC_INLAY_PREVIEW = 0.02   # mm: afasta o inlay para fora só no preview


# ------------------------------------------------------------------ utilidades
def invalidar_cache_caminho(prefixo):
    """Libera entradas dos caches de malhas/faces/corpos sob o caminho/prefixo."""
    return cache_mod.invalidar_caminho(prefixo)


invalidar_por_prefixo = invalidar_cache_caminho


def _ler_manifesto(pasta_modelo):
    caminho = os.path.join(pasta_modelo, "modelo.json")
    try:
        with open(caminho, encoding="utf-8-sig") as fh:
            dados = json.load(fh)
        if isinstance(dados, dict):
            return dados
    except Exception:
        pass
    return {}


def _normalizar_origem(malha):
    lo, hi = malha.bounds
    lo = np.asarray(lo, dtype=float)
    hi = np.asarray(hi, dtype=float)
    centro = (lo + hi) / 2.0
    malha.apply_translation([-float(centro[0]), -float(centro[1]), -float(lo[2])])


def _escala(parametros):
    bruto = (parametros or {}).get("escala", 100)
    if bruto is None or (isinstance(bruto, str) and not bruto.strip()):
        bruto = 100
    try:
        escala = float(bruto)
    except (TypeError, ValueError):
        raise ValueError("Escala inválida: use um número maior que zero (ex.: 100).")
    if not math.isfinite(escala) or escala <= 0:
        raise ValueError("Escala inválida: use um número maior que zero (ex.: 100).")
    return escala


# ------------------------------------------------------------------ carga
def _carregar_malha(pasta_modelo, parametros):
    """Carrega base.stl (com cache por caminho+mtime) e aplica a escala percentual."""
    if trimesh is None:  # pragma: no cover
        raise ValueError("Recurso de importação indisponível: instale o pacote 'trimesh'.")
    caminho = os.path.abspath(os.path.join(pasta_modelo, "base.stl"))
    if not os.path.isfile(caminho):
        raise ValueError("Arquivo base do modelo importado não encontrado: %s" % caminho)
    escala = _escala(parametros)

    try:
        st = os.stat(caminho)
        chave = (caminho, st.st_mtime_ns, st.st_size)
    except OSError as erro:
        raise ValueError("Não foi possível acessar a malha base: %s" % erro)
    base = _CACHE.get(chave)
    if base is None:
        try:
            carregada = trimesh.load(caminho, file_type="stl")
        except Exception as erro:
            raise ValueError("Não foi possível ler a malha base do modelo: %s" % erro)
        if isinstance(carregada, trimesh.Scene):
            try:
                carregada = carregada.to_geometry()
            except Exception:
                carregada = None
        if not isinstance(carregada, trimesh.Trimesh) or len(carregada.faces) == 0:
            raise ValueError("A malha base do modelo está vazia ou inválida.")
        _CACHE.put(chave, carregada)
        base = carregada

    malha = base.copy()
    if abs(escala - 100.0) > 1e-9:
        malha.apply_scale(escala / 100.0)
        _normalizar_origem(malha)
    return malha


# ------------------------------------------------------------------ diagnostico
def _info_avisos(malha, escala):
    lo, hi = malha.bounds
    ext = np.asarray(hi, dtype=float) - np.asarray(lo, dtype=float)
    dx, dy, dz = float(ext[0]), float(ext[1]), float(ext[2])
    try:
        watertight = bool(malha.is_watertight)
    except Exception:
        watertight = False
    try:
        winding = bool(malha.is_winding_consistent)
    except Exception:
        winding = False
    try:
        volume_mm3 = float(abs(malha.volume))
        if not math.isfinite(volume_mm3):
            volume_mm3 = 0.0
    except Exception:
        volume_mm3 = 0.0
    n_faces = int(len(malha.faces))
    n_verts = int(len(malha.vertices))

    info = [
        "Dimensões: %s × %s × %s mm" % (_fmt(dx), _fmt(dy), _fmt(dz)),
        "Volume: %s cm³%s" % (_fmt(volume_mm3 / 1000.0, 2), "" if watertight else " (estimado)"),
        "%d triângulos · %d vértices" % (n_faces, n_verts),
        "Malha fechada (watertight)" if watertight
        else "Malha não fechada (watertight): pode exigir reparos no fatiador",
        "Escala atual: %s%%" % _fmt(escala, 2),
    ]

    avisos = []
    if not watertight:
        avisos.append("A malha não é fechada (watertight); o fatiador pode precisar de reparos.")
    elif not winding:
        avisos.append("As normais dos triângulos estão inconsistentes.")
    maior = max(dx, dy, dz)
    menor = min(dx, dy, dz)
    if maior > 300.0:
        avisos.append("A peça tem %s mm na maior dimensão (acima de 300 mm); verifique a escala."
                      % _fmt(maior, 1))
    if menor < 5.0:
        avisos.append("A peça tem apenas %s mm na menor dimensão (abaixo de 5 mm); "
                      "verifique a escala." % _fmt(menor, 1))
    if escala < 10.0 or escala > 500.0:
        avisos.append("Escala de %s%% fora da faixa usual (10%% a 500%%)." % _fmt(escala, 1))
    return info, avisos, (dx, dy, dz), watertight


# ------------------------------------------------------------------ preview 3D
def _malha_preview(malha, limite=_LIMITE_PREVIEW):
    n_faces = int(len(malha.faces))
    if n_faces <= limite:
        return malha
    try:
        simples = malha.simplify_quadric_decimation(face_count=limite)
        if simples is not None and len(simples.faces) > 0 and len(simples.vertices) > 0:
            return simples
        erro = "resultado vazio"
    except Exception as exc:
        erro = exc
    if n_faces <= _LIMITE_SEM_SIMPLIFICAR:
        return malha
    raise ValueError("Malha muito grande para pré-visualizar (%d triângulos) e a simplificação "
                     "falhou (%s). Instale 'fast-simplification' ou use uma malha menor."
                     % (n_faces, erro))


def _quer_relevo(item):
    for chave in ("incluir_nome", "incluir_logo", "incluir_qr"):
        valor = item.get(chave)
        if isinstance(valor, str):
            valor = valor.strip().lower() in ("1", "true", "sim", "s", "yes", "on")
        if valor:
            return True
    return False


def _faces_da_malha(pasta, malha, escala):
    caminho = os.path.abspath(os.path.join(pasta, "base.stl"))
    try:
        st = os.stat(caminho)
        chave = (caminho, st.st_mtime_ns, st.st_size, round(float(escala), 6))
    except OSError:
        chave = (caminho, round(float(escala), 6))
    faces = _CACHE_FACES.get(chave)
    if faces is None:
        faces = relevo.detectar_faces_planas(malha)
        _CACHE_FACES.put(chave, faces)
    return faces


def _partes_preview(partes, orcamento=_LIMITE_RELEVO_PREVIEW):
    """Reduz o relevo de preview e afasta inlays 0,02 mm para fora (anti z-fighting)."""
    if not partes:
        return []
    total = sum(int(len(p["malha"].faces)) for p in partes)
    precisa_reduzir = total > orcamento
    saida = []
    for parte in partes:
        malha = parte["malha"]
        if precisa_reduzir:
            proporcao = len(malha.faces) / float(total) if total else 0.0
            alvo = max(200, int(orcamento * proporcao))
            if len(malha.faces) > alvo:
                try:
                    simples = malha.simplify_quadric_decimation(face_count=alvo)
                    if simples is not None and len(simples.faces) > 0 and len(simples.vertices) > 0:
                        malha = simples
                except Exception:
                    pass
        if parte.get("modo") == "inlay":
            face = parte.get("face")
            if face is not None:
                copia = malha.copy()
                normal = np.asarray(face["normal"], dtype=float)
                copia.apply_translation(normal * _DESLOC_INLAY_PREVIEW)
                malha = copia
        nova = dict(parte)
        nova["malha"] = malha
        saida.append(nova)
    return saida


def _meta_faces(faces):
    """Metadados leves das faces detectadas para o frontend."""
    saida = []
    for f in faces or []:
        try:
            saida.append({
                "indice": int(f["indice"]),
                "rotulo": str(f.get("rotulo", "")),
                "normal": [round(float(x), 4) for x in f["normal"]],
                "centro": [round(float(x), 4) for x in f["origem"]],
                "area": round(float(f["area"]), 2),
            })
        except Exception:
            continue
    return saida


def _classificar_triangulos_base(malha_prev, faces, malha_original,
                                 tol_plano=_TOL_PLANO_IDS):
    """Atribui a cada triângulo da base de preview o índice da face detectada.

    Um triângulo pertence à face se o centróide está a até tol_plano mm do
    plano, dentro dos limites (u,v) e dentro da área coberta pelos triângulos
    do cluster original. Sem correspondência fica -1.
    """
    tri = np.asarray(malha_prev.triangles, dtype=float)
    n = len(tri)
    ids = np.full(n, -1, dtype=int)
    if n == 0 or not faces:
        return ids
    cent = tri.mean(axis=1)
    tol_uv = 1e-4
    for f in faces:
        livres = ids < 0
        if not np.any(livres):
            break
        idx = int(f["indice"])
        normal = np.asarray(f["normal"], dtype=float)
        origem = np.asarray(f["origem"], dtype=float)
        u = np.asarray(f["u"], dtype=float)
        v = np.asarray(f["v"], dtype=float)
        rel = cent - origem
        dist = rel @ normal
        cand = livres & (np.abs(dist) <= tol_plano)
        if not np.any(cand):
            continue
        pos = np.nonzero(cand)[0]
        a = rel[pos] @ u
        b = rel[pos] @ v
        dentro_caixa = ((a >= f["u_min"] - tol_uv) & (a <= f["u_max"] + tol_uv) &
                        (b >= f["v_min"] - tol_uv) & (b <= f["v_max"] + tol_uv))
        if not np.any(dentro_caixa):
            continue
        pos = pos[dentro_caixa]
        a = a[dentro_caixa]
        b = b[dentro_caixa]
        try:
            tris2d = relevo._tris_face_2d(malha_original, f)
        except Exception:
            tris2d = None
        if tris2d is not None and len(tris2d):
            dentro = relevo.pontos_em_triangulos(np.column_stack([a, b]), tris2d)
            pos = pos[dentro]
        ids[pos] = idx
    return ids


def _combinar_preview(malha_base, partes, faces=None):
    """Concatena base simplificada + relevo com cores e ids_faces por triângulo."""
    malha_prev = _malha_preview(malha_base)
    partes_prev = _partes_preview(partes)
    cortadores = [
        p["malha"] for p in partes_prev
        if p.get("modo") == "vazado" and p.get("malha") is not None
        and len(p["malha"].faces) > 0
    ]
    if cortadores:
        try:
            resultado = trimesh.boolean.difference(
                [malha_prev] + cortadores, engine="manifold")
            if isinstance(resultado, trimesh.Scene):
                resultado = trimesh.util.concatenate(list(resultado.geometry.values()))
            if isinstance(resultado, trimesh.Trimesh) and len(resultado.faces) > 0:
                malha_prev = resultado
            else:
                print("AVISO: rebaixo vazado ignorado no preview (resultado vazio).")
        except Exception as erro:
            print("AVISO: rebaixo vazado ignorado no preview (%s)." % erro)
    vertices = [np.asarray(malha_prev.vertices, dtype=float)]
    blocos_f = [np.asarray(malha_prev.faces, dtype=int)]
    cores = [_COR_MALHA] * int(len(malha_prev.faces))
    ids = _classificar_triangulos_base(malha_prev, faces or [], malha_base).tolist()
    deslocamento = int(len(malha_prev.vertices))
    for parte in partes_prev:
        if parte.get("modo") == "vazado":
            continue
        malha = parte.get("malha")
        if malha is None or len(malha.faces) == 0:
            continue
        vertices.append(np.asarray(malha.vertices, dtype=float))
        blocos_f.append(np.asarray(malha.faces, dtype=int) + deslocamento)
        nf = int(len(malha.faces))
        cores.extend([_COR_RELEVO] * nf)
        ids.extend([int(parte.get("face_indice", -1))] * nf)
        deslocamento += int(len(malha.vertices))
    combinada = trimesh.Trimesh(vertices=np.vstack(vertices), faces=np.vstack(blocos_f),
                                process=False)
    if len(cores) != len(combinada.faces):
        cores = [_COR_MALHA] * int(len(combinada.faces))
    if len(ids) != len(combinada.faces):
        ids = [-1] * int(len(combinada.faces))
    return combinada, cores, ids


def _cores_rgb(cores, n_faces):
    try:
        from matplotlib.colors import to_rgb
    except Exception:
        return np.tile(np.asarray(_COR_MALHA_RGB), (n_faces, 1))
    if not cores:
        return np.tile(np.asarray(_COR_MALHA_RGB), (n_faces, 1))
    tabela = {}
    saida = np.empty((n_faces, 3), dtype=float)
    for i in range(n_faces):
        cor = cores[i] if i < len(cores) else _COR_MALHA
        rgb = tabela.get(cor)
        if rgb is None:
            try:
                rgb = np.asarray(to_rgb(cor), dtype=float)
            except Exception:
                rgb = np.asarray(_COR_MALHA_RGB)
            tabela[cor] = rgb
        saida[i] = rgb
    return saida


def _render_isometrico(malha, cores=None, azim=-58.0, elev=32.0):
    """Render PNG (matplotlib Agg) como data URL; None em caso de falha."""
    try:
        import matplotlib
        matplotlib.use("Agg", force=True)
        import matplotlib.pyplot as plt
        from mpl_toolkits.mplot3d.art3d import Poly3DCollection
        from PIL import Image
    except Exception:
        return None
    fig = None
    try:
        vertices = np.asarray(malha.vertices, dtype=float)
        faces = np.asarray(malha.faces, dtype=int)
        if len(faces) == 0:
            return None
        triangulos = vertices[faces]
        try:
            normais = np.asarray(malha.face_normals, dtype=float)
        except Exception:
            normais = np.cross(triangulos[:, 1] - triangulos[:, 0],
                               triangulos[:, 2] - triangulos[:, 0])
            tam = np.linalg.norm(normais, axis=1, keepdims=True)
            tam[tam == 0] = 1.0
            normais = normais / tam
        luz = np.array([0.35, -0.55, 0.76], dtype=float)
        luz = luz / np.linalg.norm(luz)
        dif = np.abs(normais @ luz)
        intens = 0.38 + 0.62 * np.clip(dif, 0.0, 1.0)
        base_rgb = _cores_rgb(cores, len(faces))
        cores_arr = np.empty((len(faces), 4), dtype=float)
        cores_arr[:, :3] = base_rgb * intens[:, None]
        cores_arr[:, 3] = 1.0
        np.clip(cores_arr, 0.0, 1.0, out=cores_arr)

        fig = plt.figure(figsize=(4.2, 4.2), dpi=150)
        fig.patch.set_alpha(0.0)
        ax = fig.add_subplot(111, projection="3d")
        try:
            ax.set_proj_type("ortho")
        except Exception:
            pass
        colecao = Poly3DCollection(triangulos, facecolors=cores_arr, edgecolors="none", linewidths=0)
        ax.add_collection3d(colecao)

        lo = vertices.min(axis=0)
        hi = vertices.max(axis=0)
        tam = hi - lo
        max_tam = float(np.max(tam))
        if not math.isfinite(max_tam) or max_tam <= 0:
            return None
        margem = max_tam * 0.02
        ax.set_xlim(lo[0] - margem, hi[0] + margem)
        ax.set_ylim(lo[1] - margem, hi[1] + margem)
        ax.set_zlim(lo[2] - margem, hi[2] + margem)
        aspecto = [max(float(tam[i]), max_tam * 0.02) for i in range(3)]
        try:
            ax.set_box_aspect(aspecto)
        except Exception:
            pass
        ax.view_init(elev=float(elev), azim=float(azim))
        ax.set_axis_off()
        try:
            ax.set_facecolor((0, 0, 0, 0))
            for eixo in (ax.xaxis, ax.yaxis, ax.zaxis):
                eixo.pane.set_facecolor((0, 0, 0, 0))
                eixo.pane.set_edgecolor((0, 0, 0, 0))
        except Exception:
            pass

        buf = io.BytesIO()
        fig.savefig(buf, format="png", transparent=True, bbox_inches="tight", pad_inches=0.04)
        plt.close(fig)
        fig = None
        buf.seek(0)
        img = Image.open(buf).convert("RGBA")
        return preview.imagem_data_url(img, max_lado=640)
    except Exception:
        return None
    finally:
        if fig is not None:
            try:
                import matplotlib.pyplot as plt
                plt.close(fig)
            except Exception:
                pass


def _vista3d(malha, cores=None, faces=None, ids_faces=None):
    vertices = np.asarray(malha.vertices, dtype=float)
    faces_arr = np.asarray(malha.faces, dtype=int)
    # padrao Y-up do Three.js no frontend: (x, z, -y)
    conv = np.column_stack([vertices[:, 0], vertices[:, 2], -vertices[:, 1]])
    conv = np.round(conv, 4)
    if not cores or len(cores) != len(faces_arr):
        cores = [_COR_MALHA] * len(faces_arr)
    n = int(len(faces_arr))
    if ids_faces is None or len(ids_faces) != n:
        ids = [-1] * n
    else:
        ids = [int(x) for x in ids_faces]
    return {
        "tipo": "malha",
        "vertices": conv.tolist(),
        "triangulos": faces_arr.tolist(),
        "cores": list(cores),
        "faces": _meta_faces(faces or []),
        "ids_faces": ids,
    }


# ------------------------------------------------------------------ API
def _linhas_personalizacao(resultado):
    partes = (resultado or {}).get("partes") or []
    linhas = []
    if partes:
        nomes = {"nome": "nome", "logo": "logo", "qr": "QR Code"}
        rotulos_usados = []
        itens = []
        vistos = set()
        for parte in partes:
            elem = parte.get("elemento")
            if elem in vistos:
                continue
            vistos.add(elem)
            face = parte.get("face") or {}
            rotulo = str(face.get("rotulo") or "Face")
            curto = rotulo.split(" · ")[0]
            modo = parte.get("modo")
            if modo == "inlay":
                sufixo = " (rente)"
            elif modo == "vazado":
                profundidade = parte.get("profundidade_mm")
                sufixo = (" (vazado %s mm)" % _fmt(profundidade, 2)
                          if profundidade is not None else " (vazado)")
            else:
                sufixo = ""
            itens.append("%s%s (%s)" % (nomes.get(elem, elem), sufixo, curto))
            if rotulo not in rotulos_usados:
                rotulos_usados.append(rotulo)
        for rotulo in rotulos_usados:
            linhas.append("Face selecionada: %s" % rotulo)
        if itens:
            linhas.append("Personalização: " + ", ".join(itens))
    else:
        face = (resultado or {}).get("face")
        if face:
            linhas.append("Face selecionada: %s" % face.get("rotulo", "Face 1"))
    return linhas


def visualizar_importado(caminho_gerador, parametros, item):
    pasta = os.path.dirname(os.path.abspath(caminho_gerador))
    item = dict(item or {})
    escala = _escala(parametros)
    malha = _carregar_malha(pasta, parametros)
    info, avisos, _dims, _wt = _info_avisos(malha, escala)
    faces = _faces_da_malha(pasta, malha, escala)

    if _quer_relevo(item):
        resultado = relevo.construir_relevo(malha, parametros, item, faces=faces,
                                            para_preview=True)
    else:
        resultado = {"partes": [], "avisos": [], "face": None, "resumo": []}

    avisos.extend(resultado.get("avisos") or [])
    info.extend(_linhas_personalizacao(resultado))

    malha_prev, cores, ids_faces = _combinar_preview(
        malha, resultado.get("partes") or [], faces=faces)
    vista3d = _vista3d(malha_prev, cores, faces=faces, ids_faces=ids_faces)
    frente = _render_isometrico(malha_prev, cores, azim=-58.0, elev=32.0)
    # verso = peça vista por baixo/do lado oposto (mostra relevo/inlay da base)
    verso = _render_isometrico(malha_prev, cores, azim=122.0, elev=-32.0)

    manifesto = _ler_manifesto(pasta)
    prefixo = str(manifesto.get("prefixo_arquivo") or "modelo")
    nome = (item.get("arquivo") or item.get("nome") or manifesto.get("nome") or "modelo")
    arquivo_sugerido = "%s_%s.3mf" % (prefixo, reg.slug(nome, "modelo"))

    return {
        "frente": frente,
        "verso": verso,
        "vista3d": vista3d,
        "info": info,
        "avisos": avisos,
        "arquivo_sugerido": arquivo_sugerido,
    }


def _nome_objeto_xml(nome):
    texto = " ".join(str(nome or "Modelo").split())
    return _xml_escape(texto[:80] or "Modelo", {'"': "&quot;"})


def _separar_vertices_coincidentes(V, eps=1e-3):
    """Separa vértices com a mesma posição (até 5 casas) sem mudar a topologia.

    O visualizador/leitor de 3MF costuma unir vértices coincidentes ao carregar;
    isso transformaria contatos de cascas distintas em arestas não-manifold.
    Deslocar cada repetição em X/Y por ~0,001 mm mantém a geometria imprimível
    e evita que o arquivo salvo deixe de ser watertight após a leitura.
    """
    V = np.asarray(V, dtype=float).copy()
    if len(V) == 0:
        return V
    chaves = np.round(V, 5)
    _, inv, contagens = np.unique(chaves, axis=0, return_inverse=True,
                                  return_counts=True)
    if not np.any(contagens > 1):
        return V
    ordem = np.argsort(inv, kind="stable")
    inv_ord = inv[ordem]
    inicio = np.searchsorted(inv_ord, np.arange(len(contagens)))
    rank = np.empty(len(V), dtype=int)
    rank[ordem] = np.arange(len(V), dtype=int) - inicio[inv_ord]
    repetidos = rank > 0
    deslocamento = eps * rank[repetidos].astype(float)
    V[repetidos, 0] += deslocamento
    V[repetidos, 1] += 0.5 * deslocamento
    return V


def _pintar_relevo(V, F, partes):
    """Marca com "8" os triângulos dos relevos salientes; o restante fica "4"."""
    paint = np.full(len(F), "4", dtype=object)
    if not partes:
        return paint.tolist()
    centroides = V[F].mean(axis=1)
    for parte in partes:
        if parte.get("modo") in ("inlay", "vazado"):
            continue
        face = parte.get("face")
        fp = parte.get("footprint")
        if face is None or fp is None:
            continue
        mask = fp["mask"]
        linhas, colunas = mask.shape
        celula = float(fp["cell_mm"])
        if celula <= 0:
            continue
        origem = np.asarray(face["origem"], dtype=float)
        u = np.asarray(face["u"], dtype=float)
        v = np.asarray(face["v"], dtype=float)
        normal = np.asarray(face["normal"], dtype=float)
        rel = centroides - origem
        t = rel @ normal
        selecao = (t > 0.005) & (t <= float(fp["h"]) + 0.05)
        if not np.any(selecao):
            continue
        indices = np.nonzero(selecao)[0]
        a = rel[indices] @ u
        b = rel[indices] @ v
        col = np.floor((a - fp["u0"]) / celula).astype(int)
        lin = np.floor((fp["v_top"] - b) / celula).astype(int)
        dentro_grade = (lin >= 0) & (lin < linhas) & (col >= 0) & (col < colunas)
        if not np.any(dentro_grade):
            continue
        alvo = indices[dentro_grade]
        marcados = mask[lin[dentro_grade], col[dentro_grade]]
        paint[alvo[marcados]] = "8"
    return paint.tolist()


def _contar_corpos(malha):
    """Conta componentes conexos de faces (manifold C++; fallback trimesh/manual)."""
    n = int(len(malha.faces))
    if n == 0:
        return 0
    try:
        from manifold3d import Manifold, Mesh
        man = Manifold(mesh=Mesh(
            vert_properties=np.asarray(malha.vertices, dtype=np.float32),
            tri_verts=np.asarray(malha.faces, dtype=np.uint32)))
        return len(man.decompose())
    except Exception:
        pass
    try:
        arestas = np.asarray(malha.face_adjacency, dtype=int)
    except Exception:
        return 1
    if len(arestas):
        try:
            return len(trimesh.graph.connected_components(arestas))
        except Exception:
            pass
    pai = np.arange(n, dtype=int)

    def raiz(i):
        while pai[i] != i:
            pai[i] = pai[pai[i]]
            i = pai[i]
        return i

    for a, b in arestas:
        ra, rb = raiz(int(a)), raiz(int(b))
        if ra != rb:
            pai[rb] = ra
    raizes = set()
    for i in range(n):
        raizes.add(raiz(i))
    return len(raizes)


def _corpos_base(pasta, malha, escala):
    caminho = os.path.abspath(os.path.join(pasta, "base.stl"))
    try:
        st = os.stat(caminho)
        chave = (caminho, st.st_mtime_ns, st.st_size, round(float(escala), 6))
    except OSError:
        chave = (caminho, round(float(escala), 6))
    valor = _CACHE_CORPOS.get(chave)
    if valor is None:
        valor = _contar_corpos(malha)
        _CACHE_CORPOS.put(chave, valor)
    return valor


def gerar_importado(caminho_gerador, parametros, item, dir_saida, caminho_template,
                    nome_arquivo=None):
    pasta = os.path.dirname(os.path.abspath(caminho_gerador))
    item = dict(item or {})
    escala = _escala(parametros)
    malha = _carregar_malha(pasta, parametros)
    info, avisos, (dx, dy, dz), watertight = _info_avisos(malha, escala)
    if max(dx, dy, dz) > _LIMITE_MESA_MM:
        avisos.append("A peça tem %s mm na maior dimensão e pode não caber na mesa de impressão "
                      "(~350 mm). Ainda assim o arquivo foi gerado; reduza a escala se preciso."
                      % _fmt(max(dx, dy, dz), 1))

    V = np.asarray(malha.vertices, dtype=float)
    F = np.asarray(malha.faces, dtype=int)
    if len(V) == 0 or len(F) == 0:
        raise ValueError("A malha do modelo está vazia; nada para gerar.")
    if not np.isfinite(V).all():
        raise ValueError("A malha contém coordenadas inválidas; não é possível gerar o 3MF.")

    # garante orientacao com volume positivo
    try:
        vol = float(np.einsum("ij,ij->i", V[F[:, 0]], np.cross(V[F[:, 1]], V[F[:, 2]])).sum() / 6.0)
        if vol < 0:
            F = F[:, [0, 2, 1]]
    except Exception:
        pass

    resultado = {"partes": [], "avisos": [], "face": None, "resumo": []}
    if _quer_relevo(item):
        faces = _faces_da_malha(pasta, malha, escala)
        resultado = relevo.construir_relevo(malha, parametros, item, faces=faces)
    partes = resultado.get("partes") or []
    avisos.extend(resultado.get("avisos") or [])

    if partes:
        base = malha.copy()
        try:
            if float(base.volume) < 0:
                base.invert()
        except Exception:
            pass
        vazados = [p for p in partes if p.get("modo") == "vazado"]
        salientes = [p for p in partes if p.get("modo") not in ("inlay", "vazado")]
        inlays = [p for p in partes if p.get("modo") == "inlay"]
        trabalho = base

        if salientes:
            try:
                trabalho = trimesh.boolean.union(
                    [base] + [p["malha"] for p in salientes], engine="manifold")
            except Exception as erro:
                raise ValueError("Não foi possível unir o relevo à peça: %s" % erro) from erro
            if isinstance(trabalho, trimesh.Scene):
                try:
                    trabalho = trimesh.util.concatenate(list(trabalho.geometry.values()))
                except Exception:
                    trabalho = None
            if not isinstance(trabalho, trimesh.Trimesh) or len(trabalho.faces) == 0:
                raise ValueError("A união do relevo com a peça não gerou uma malha válida.")
            try:
                if float(trabalho.volume) < 0:
                    trabalho.invert()
            except Exception:
                pass

        if vazados:
            try:
                trabalho = trimesh.boolean.difference(
                    [trabalho] + [p["malha"] for p in vazados], engine="manifold")
            except Exception as erro:
                raise ValueError("Não foi possível rebaixar o vazado na peça: %s"
                                 % erro) from erro
            if isinstance(trabalho, trimesh.Scene):
                try:
                    trabalho = trimesh.util.concatenate(list(trabalho.geometry.values()))
                except Exception:
                    trabalho = None
            if not isinstance(trabalho, trimesh.Trimesh) or len(trabalho.faces) == 0:
                raise ValueError("Não foi possível rebaixar o vazado na peça: "
                                 "a operação não gerou uma malha válida.")
            try:
                if float(trabalho.volume) < 0:
                    trabalho.invert()
            except Exception:
                pass

        if inlays:
            # abre os bolsões do relevo rebaixado (rente); os prismas preenchem
            # exatamente os bolsões e entram separados na concatenação final
            try:
                trabalho = trimesh.boolean.difference(
                    [trabalho] + [p["malha"] for p in inlays], engine="manifold")
            except Exception as erro:
                raise ValueError("Não foi possível rebaixar o relevo (inlay) na peça: %s"
                                 % erro) from erro
            if isinstance(trabalho, trimesh.Scene):
                try:
                    trabalho = trimesh.util.concatenate(list(trabalho.geometry.values()))
                except Exception:
                    trabalho = None
            if not isinstance(trabalho, trimesh.Trimesh) or len(trabalho.faces) == 0:
                raise ValueError("O rebaixo do relevo (inlay) não gerou uma malha válida.")
            try:
                if float(trabalho.volume) < 0:
                    trabalho.invert()
            except Exception:
                pass

        Vt = np.asarray(trabalho.vertices, dtype=float)
        Ft = np.asarray(trabalho.faces, dtype=int)
        paint_base = _pintar_relevo(Vt, Ft, salientes)

        if inlays:
            blocos_v = [Vt]
            blocos_f = [Ft]
            paint = list(paint_base)
            desloc = int(len(Vt))
            for parte in inlays:
                mi = parte["malha"]
                Vi = np.asarray(mi.vertices, dtype=float)
                Fi = np.asarray(mi.faces, dtype=int)
                blocos_v.append(Vi)
                blocos_f.append(Fi + desloc)
                paint.extend(["8"] * int(len(Fi)))
                desloc += int(len(Vi))
            V = np.vstack(blocos_v)
            F = np.vstack(blocos_f)
            V = _separar_vertices_coincidentes(V)
        else:
            V = _separar_vertices_coincidentes(Vt)
            F = Ft
            paint = paint_base

        try:
            malha_final = trimesh.Trimesh(vertices=V, faces=F, process=False)
            info, _avisos_uniao, _, _wt = _info_avisos(malha_final, escala)
        except Exception:
            pass
        info.extend(_linhas_personalizacao(resultado))
    else:
        V = _separar_vertices_coincidentes(V)
        paint = ["4"] * len(F)
        info.extend(_linhas_personalizacao(resultado))

    if caminho_template:
        caminho_template = os.fspath(caminho_template)
        if not os.path.isfile(caminho_template):
            raise ValueError("Template 3MF não encontrado: %s" % caminho_template)

    manifesto = _ler_manifesto(pasta)
    prefixo = str(manifesto.get("prefixo_arquivo") or "modelo")
    nome_modelo = str(manifesto.get("nome") or "Modelo")
    if nome_arquivo:
        nome_arquivo = os.path.basename(str(nome_arquivo).replace("\\", "/"))
    else:
        base_txt = (item.get("arquivo") or item.get("nome") or manifesto.get("nome") or "modelo")
        nome_arquivo = "%s_%s.3mf" % (prefixo, reg.slug(base_txt, "modelo"))
    if not nome_arquivo.lower().endswith(".3mf"):
        nome_arquivo += ".3mf"

    try:
        os.makedirs(dir_saida, exist_ok=True)
    except OSError as erro:
        raise ValueError("Não foi possível criar a pasta de saída: %s" % erro)
    destino = os.path.join(dir_saida, nome_arquivo)

    try:
        nv, nt = tresmf.escrever_3mf_generico(
            destino, V, F, paint, caminho_template,
            nome_objeto=nome_modelo)
    except ValueError:
        raise
    except Exception as erro:
        raise ValueError("Falha ao gravar o 3MF: %s" % erro) from erro

    return {
        "arquivo": nome_arquivo,
        "caminho": destino,
        "verts": int(nv),
        "tris": int(nt),
        "tamanho_mb": round(os.path.getsize(destino) / 1e6, 2),
        "avisos": avisos,
        "info": info,
    }
