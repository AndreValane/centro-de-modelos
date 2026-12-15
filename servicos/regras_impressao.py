# -*- coding: utf-8 -*-
"""Contexto deterministico da peca para as regras de impressao (perfis/regras.json).

Sinais extraidos sem IA:
- tipo_peca: "chaveiro" (id chaveiro_qr, motor placa ou tipo_peca chaveiro)
  ou "importado" (motor malha).
- multicor: algum elemento e impresso no 2o filamento ("8"). No chaveiro o QR
  e o nome/logo com acabamento "filamento" pintam "8"; "vazado" e rebaixo no
  proprio filamento 1 e nao conta. Nos importados o QR sempre usa "8" e
  nome/logo usam "8" quando o acabamento nao e "vazado".
- dimensoes: chaveiro vem de largura/altura/espessura; importado de base.stl
  escalada por escala/100.
- overhang (importados): heuristica por area de triangulos com normal.z < -0.5
  (faces voltadas para baixo, ~overhang > 30 graus da vertical) cujo centroide
  esta mais de max(2 mm, 2% da altura) acima da base. E significativo quando a
  area e >= 1 mm2 e representa >= 1% da area total. A face inferior apoiada na
  mesa (z ~= 0) e ignorada.
- contato_mesa: triangulos com normal.z < -0.8 junto a base, usados para
  detectar pecas com apoio pequeno.
"""
import math
import os
import threading

import numpy as np

from nucleo import cache as cache_mod

try:
    import trimesh
except ImportError:  # pragma: no cover
    trimesh = None

OVERHANG_NORMAL_Z = -0.5
OVERHANG_MIN_Z_MM = 2.0
OVERHANG_MIN_Z_FRACAO_ALTURA = 0.02
OVERHANG_MIN_AREA_MM2 = 1.0
OVERHANG_MIN_RATIO = 0.01
CONTATO_NORMAL_Z = -0.8
CONTATO_TOL_MM = 0.2
CONTATO_TOL_FRACAO_ALTURA = 0.01

_CACHE = cache_mod.registrar_cache(cache_mod.CacheLRU(16))
_CACHE_LOCK = threading.Lock()


def _bool_item(valor, padrao=True):
    if valor is None:
        return padrao
    if isinstance(valor, str):
        return valor.strip().lower() in ("1", "true", "sim", "s", "yes", "on")
    return bool(valor)


def _normalizar_acabamento(valor):
    if isinstance(valor, str):
        texto = valor.strip().lower()
        if texto in ("vazado", "vazada"):
            return "vazado"
    return "filamento"


def _numero_positivo(valor):
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(numero) or numero <= 0:
        return None
    return numero


def _arredondar(valor, casas=4):
    if valor is None:
        return None
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(numero):
        return None
    return round(numero, casas)


def classificar_tipo_peca(manifest):
    manifest = manifest if isinstance(manifest, dict) else {}
    tipo = manifest.get("tipo_peca")
    if tipo in ("chaveiro", "importado"):
        return tipo
    if manifest.get("id") == "chaveiro_qr" or manifest.get("motor") == "placa":
        return "chaveiro"
    if manifest.get("motor") == "malha":
        return "importado"
    return "generico"


def _flags_e_conteudo(manifest, item, tipo):
    item = dict(item or {})
    if tipo == "chaveiro":
        incluir_nome = _bool_item(item.get("incluir_nome"), True)
        incluir_logo = _bool_item(item.get("incluir_logo"), True)
        incluir_qr = _bool_item(item.get("incluir_qr"), True)
        nome = item.get("nome")
        if not (isinstance(nome, str) and nome.strip()):
            nome = item.get("texto_nome")
        texto_nome = "" if nome is None else str(nome)
        acab_nome = _normalizar_acabamento(item.get("acabamento_nome"))
        acab_logo = _normalizar_acabamento(item.get("acabamento_logo"))
        return {
            "incluir_nome": incluir_nome, "incluir_logo": incluir_logo, "incluir_qr": incluir_qr,
            "texto_nome": texto_nome.strip(), "logo": str(item.get("logo") or "").strip(),
            "qr": str(item.get("qr") or "").strip(),
            "acabamento_nome": acab_nome, "acabamento_logo": acab_logo,
        }
    incluir_nome = _bool_item(item.get("incluir_nome"), False)
    incluir_logo = _bool_item(item.get("incluir_logo"), False)
    incluir_qr = _bool_item(item.get("incluir_qr"), False)
    return {
        "incluir_nome": incluir_nome, "incluir_logo": incluir_logo, "incluir_qr": incluir_qr,
        "texto_nome": str(item.get("texto_nome") or "").strip(),
        "logo": str(item.get("logo") or "").strip(),
        "qr": str(item.get("qr") or "").strip(),
        "acabamento_nome": _normalizar_acabamento(item.get("acabamento_nome")),
        "acabamento_logo": _normalizar_acabamento(item.get("acabamento_logo")),
    }


def _sinais_item(manifest, item, tipo):
    dados = _flags_e_conteudo(manifest, item, tipo)
    tem_nome = bool(dados["incluir_nome"] and dados["texto_nome"])
    tem_logo = bool(dados["incluir_logo"] and dados["logo"])
    tem_qr = bool(dados["incluir_qr"] and dados["qr"])
    nome_filamento = tem_nome and dados["acabamento_nome"] != "vazado"
    logo_filamento = tem_logo and dados["acabamento_logo"] != "vazado"
    nome_vazado = tem_nome and dados["acabamento_nome"] == "vazado"
    logo_vazado = tem_logo and dados["acabamento_logo"] == "vazado"
    return {
        "tem_qr": tem_qr,
        "tem_relevo": bool(tem_qr or nome_filamento or logo_filamento),
        "tem_vazado": bool(nome_vazado or logo_vazado),
    }


def e_multicor(manifest, item, tipo_peca=None):
    """True se o item pinta algum triangulo com o 2o filamento ("8")."""
    tipo = tipo_peca or classificar_tipo_peca(manifest)
    return _sinais_item(manifest, item, tipo)["tem_relevo"]


def tem_vazado(manifest, item, tipo_peca=None):
    """True se ha nome/logo com acabamento vazado (rebaixo no filamento 1)."""
    tipo = tipo_peca or classificar_tipo_peca(manifest)
    return _sinais_item(manifest, item, tipo)["tem_vazado"]


def _dimensoes_chaveiro(manifest, parametros):
    base = manifest.get("parametros_padrao") if isinstance(manifest, dict) else None
    params = dict(base or {})
    if isinstance(parametros, dict):
        params.update(parametros)
    largura = _numero_positivo(params.get("largura"))
    altura = _numero_positivo(params.get("altura"))
    espessura = _numero_positivo(params.get("espessura"))
    if largura is None or altura is None or espessura is None:
        return None
    return largura, altura, espessura


def _carregar_malha_base(caminho):
    if trimesh is None:
        return None
    try:
        st = os.stat(caminho)
        chave = (os.path.abspath(caminho), st.st_mtime_ns, st.st_size)
    except OSError:
        return None
    analise = _CACHE.get(chave)
    if analise is not None:
        return analise
    with _CACHE_LOCK:
        analise = _CACHE.get(chave)
        if analise is not None:
            return analise
        try:
            carregada = trimesh.load(caminho, file_type=os.path.splitext(caminho)[1][1:] or "stl")
            if isinstance(carregada, trimesh.Scene):
                try:
                    carregada = carregada.to_geometry()
                except Exception:
                    carregada = None
            if not isinstance(carregada, trimesh.Trimesh) or len(carregada.faces) == 0:
                return None
            vertices = np.asarray(carregada.vertices, dtype=float)
            faces = np.asarray(carregada.faces, dtype=int)
            if len(vertices) == 0 or len(faces) == 0 or not np.isfinite(vertices).all():
                return None
            triangulos = vertices[faces]
            cruz = np.cross(triangulos[:, 1] - triangulos[:, 0],
                            triangulos[:, 2] - triangulos[:, 0])
            dobro_area = np.linalg.norm(cruz, axis=1)
            areas = dobro_area * 0.5
            total = float(areas.sum())
            if not math.isfinite(total) or total <= 1e-12:
                return None
            normais = np.zeros_like(cruz)
            validos = dobro_area > 1e-12
            normais[validos] = cruz[validos] / dobro_area[validos][:, None]
            centroides = triangulos.mean(axis=1)
            lo = vertices.min(axis=0)
            hi = vertices.max(axis=0)
            extensoes = hi - lo
            dz = float(extensoes[2])
            lo_z = float(lo[2])
            tol_contato = max(CONTATO_TOL_MM, CONTATO_TOL_FRACAO_ALTURA * dz)
            contato = ((normais[:, 2] < CONTATO_NORMAL_Z)
                       & (centroides[:, 2] <= lo_z + tol_contato)
                       & validos)
            area_contato = float(areas[contato].sum())
            z_min_overhang = max(OVERHANG_MIN_Z_MM, OVERHANG_MIN_Z_FRACAO_ALTURA * dz)
            overhang = ((normais[:, 2] < OVERHANG_NORMAL_Z)
                        & (centroides[:, 2] > lo_z + z_min_overhang)
                        & validos)
            area_overhang = float(areas[overhang].sum())
            razao_overhang = area_overhang / total
            analise = {
                "dimensoes": (float(extensoes[0]), float(extensoes[1]), dz),
                "overhang": bool(area_overhang >= OVERHANG_MIN_AREA_MM2
                                 and razao_overhang >= OVERHANG_MIN_RATIO),
                "overhang_ratio": razao_overhang,
                "overhang_area": area_overhang,
                "contato_area": area_contato,
                "contato_ratio": area_contato / total,
            }
        except Exception:
            return None
        _CACHE.put(chave, analise)
        return analise


def _analise_importado(cfg, manifest, parametros):
    manifest = manifest if isinstance(manifest, dict) else {}
    pasta = manifest.get("_pasta")
    if not pasta:
        id_modelo = manifest.get("id")
        if not id_modelo:
            return None
        modelos_dir = getattr(cfg, "modelos_dir", None) or os.path.join(
            str(getattr(cfg, "raiz", "") or ""), "modelos")
        pasta = os.path.join(str(modelos_dir), str(id_modelo))
    caminho = os.path.join(str(pasta), "base.stl")
    if not os.path.isfile(caminho):
        return None
    params = parametros if isinstance(parametros, dict) else {}
    bruto_escala = params.get("escala", 100)
    if bruto_escala is None or (isinstance(bruto_escala, str) and not bruto_escala.strip()):
        bruto_escala = 100
    escala = _numero_positivo(bruto_escala)
    if escala is None:
        return None
    fator = escala / 100.0
    analise = _carregar_malha_base(caminho)
    if analise is None:
        return None
    dx, dy, dz = analise["dimensoes"]
    return {
        "dimensoes": (dx * fator, dy * fator, dz * fator),
        "overhang": analise["overhang"],
        "overhang_ratio": analise["overhang_ratio"],
        "overhang_area": analise["overhang_area"] * fator * fator,
        "contato_area": analise["contato_area"] * fator * fator,
        "contato_ratio": analise["contato_ratio"],
    }


def contexto_peca(cfg, manifest, parametros, item):
    """Monta o dicionario de contexto usado pelas regras declarativas."""
    manifest = manifest if isinstance(manifest, dict) else {}
    parametros = parametros if isinstance(parametros, dict) else {}
    tipo = classificar_tipo_peca(manifest)
    sinais = _sinais_item(manifest, item, tipo)
    contexto = {
        "tipo_peca": tipo,
        "multicor": bool(sinais["tem_relevo"]),
        "tem_relevo": bool(sinais["tem_relevo"]),
        "tem_vazado": bool(sinais["tem_vazado"]),
        "overhang": False,
        "overhang_ratio": 0.0,
        "overhang_area_mm2": 0.0,
        "x": None,
        "y": None,
        "z": None,
        "altura_mm": None,
        "dimensoes": None,
        "min_xy": None,
        "esbeltez": None,
        "contato_mesa_mm2": None,
        "contato_mesa_ratio": None,
    }
    dados = None
    if tipo == "chaveiro":
        dims = _dimensoes_chaveiro(manifest, parametros)
        if dims is not None:
            dados = {"dimensoes": dims}
    elif tipo == "importado":
        dados = _analise_importado(cfg, manifest, parametros)
    if dados:
        dimensoes = dados.get("dimensoes")
        if dimensoes:
            x, y, z = (float(v) for v in dimensoes)
            contexto["x"] = _arredondar(x)
            contexto["y"] = _arredondar(y)
            contexto["z"] = _arredondar(z)
            contexto["altura_mm"] = contexto["z"]
            contexto["dimensoes"] = {"x": contexto["x"], "y": contexto["y"], "z": contexto["z"]}
            menor = min(x, y)
            contexto["min_xy"] = _arredondar(menor)
            if menor > 1e-9:
                contexto["esbeltez"] = _arredondar(z / menor)
        if "overhang" in dados:
            contexto["overhang"] = bool(dados.get("overhang"))
            contexto["overhang_ratio"] = _arredondar(dados.get("overhang_ratio"), 6)
            contexto["overhang_area_mm2"] = _arredondar(dados.get("overhang_area"), 4)
        if "contato_ratio" in dados:
            contexto["contato_mesa_mm2"] = _arredondar(dados.get("contato_area"), 4)
            contexto["contato_mesa_ratio"] = _arredondar(dados.get("contato_ratio"), 6)
    return contexto
