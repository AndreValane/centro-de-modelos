# -*- coding: utf-8 -*-
"""Escrita de arquivos 3MF: limpo (sem perfil) ou com perfil embutido via template.

As cores são pintadas por triângulo (paint_color, "4" = filamento 1,
"8" = filamento 2).
"""
import json
import math
import os
import re
import zipfile
from xml.sax.saxutils import escape as _xml_escape

import numpy as np

from .malha import malha_extrusada

_CONFIG_3MF = "Metadata/project_settings.config"
_MESA_PADRAO = (0.0, 0.0, 300.0, 300.0, 300.0)


def _num_3mf(valor):
    """Formata coordenada para o atributo transform (sem -0 e sem lixo)."""
    if abs(valor) < 5e-7:
        valor = 0.0
    texto = ("%.6f" % float(valor)).rstrip("0").rstrip(".")
    return "0" if texto in ("", "-0") else texto


def _ler_mesa_template(blobs):
    """Le (min_x, min_y, largura, altura, altura_max) da mesa do template.

    Usa 'printable_area' (ex.: ['0x0','300x0','300x300','0x300']) e
    'printable_height' de Metadata/project_settings.config. Sem config (ou
    invalida), assume mesa 300x300 a partir de (0,0).
    """
    dados = blobs.get(_CONFIG_3MF) if isinstance(blobs, dict) else None
    if not dados:
        return _MESA_PADRAO
    try:
        config = json.loads(dados.decode("utf-8-sig"))
    except Exception:
        return _MESA_PADRAO
    if not isinstance(config, dict):
        return _MESA_PADRAO
    min_x, min_y, largura, altura = 0.0, 0.0, 300.0, 300.0
    pontos = []
    area = config.get("printable_area")
    if isinstance(area, list):
        for item in area:
            if isinstance(item, str):
                m = re.match(r"^\s*(-?\d+(?:\.\d+)?)\s*[xX]\s*(-?\d+(?:\.\d+)?)\s*$", item)
                if m:
                    pontos.append((float(m.group(1)), float(m.group(2))))
            elif isinstance(item, (list, tuple)) and len(item) >= 2:
                try:
                    pontos.append((float(item[0]), float(item[1])))
                except (TypeError, ValueError):
                    continue
    if len(pontos) >= 2:
        xs = [p[0] for p in pontos]
        ys = [p[1] for p in pontos]
        lx, ly = max(xs) - min(xs), max(ys) - min(ys)
        if lx > 0 and ly > 0:
            min_x, min_y, largura, altura = min(xs), min(ys), lx, ly
    altura_max = 300.0
    try:
        valor = float(config.get("printable_height"))
        if math.isfinite(valor) and valor > 0:
            altura_max = valor
    except (TypeError, ValueError):
        pass
    return min_x, min_y, largura, altura, altura_max


def _transform_build(V, blobs):
    """Transform do build: centraliza a peca na mesa e apoia a base em Z=0.

    Mantem rotacao identidade; a translacao fica nos 3 ultimos numeros do
    transform (mesma convencao row-major do 3MF).
    """
    identidade = "1 0 0 0 1 0 0 0 1 0 0 0"
    try:
        arr = np.asarray(V, dtype=float)
        if arr.size == 0 or arr.ndim != 2 or arr.shape[1] < 3:
            return identidade
        pontos = arr[:, :3]
        if not np.isfinite(pontos).all():
            return identidade
        minimo = pontos.min(axis=0)
        maximo = pontos.max(axis=0)
    except Exception:
        return identidade
    min_x_bed, min_y_bed, mesa_x, mesa_y, _altura_max = _ler_mesa_template(blobs)
    peca_x = float(maximo[0] - minimo[0])
    peca_y = float(maximo[1] - minimo[1])
    tx = min_x_bed + (mesa_x - peca_x) / 2.0 - float(minimo[0])
    ty = min_y_bed + (mesa_y - peca_y) / 2.0 - float(minimo[1])
    tz = -float(minimo[2])
    return "1 0 0 0 1 0 0 0 1 %s %s %s" % (_num_3mf(tx), _num_3mf(ty), _num_3mf(tz))

_CONTENT_TYPES = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">\n'
    ' <Default Extension="rels" '
    'ContentType="application/vnd.openxmlformats-package.relationships+xml"/>\n'
    ' <Default Extension="model" '
    'ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>\n'
    '</Types>\n'
)

_RELS = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">\n'
    ' <Relationship Target="/3D/3dmodel.model" Id="rel0" '
    'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>\n'
    '</Relationships>\n'
)


def _nome_objeto_xml(nome):
    """Nome seguro para atributo XML (escapa &, <, > e aspas)."""
    texto = " ".join(str(nome or "Modelo").split())
    return _xml_escape(texto[:80] or "Modelo", {'"': "&quot;"})


def _xml_malha(V, T, paint):
    lv = "\n".join('<vertex x="%.5f" y="%.5f" z="%.5f"/>' % tuple(v) for v in V)
    lt = "\n".join('<triangle v1="%d" v2="%d" v3="%d" paint_color="%s"/>'
                   % (int(a), int(b), int(c), str(p))
                   for (a, b, c), p in zip(T, paint))
    return lv, lt


def _blobs_3mf_limpo(V, T, paint, nome_obj):
    """Pacote 3MF mínimo e válido: sem template, sem configurações de fatiador."""
    lv, lt = _xml_malha(V, T, paint)
    obj = ('<?xml version="1.0" encoding="UTF-8"?>\n'
           '<model unit="millimeter" xml:lang="en-US" '
           'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">\n'
           ' <resources>\n'
           '  <object id="1" type="model" name="%s">\n'
           '   <mesh>\n    <vertices>\n' % nome_obj
           + lv + '\n    </vertices>\n    <triangles>\n' + lt +
           '\n    </triangles>\n   </mesh>\n  </object>\n </resources>\n'
           ' <build>\n'
           '  <item objectid="1" transform="1 0 0 0 1 0 0 0 1 0 0 0" printable="1"/>\n'
           ' </build>\n</model>\n')
    return {
        "[Content_Types].xml": _CONTENT_TYPES.encode("utf-8"),
        "_rels/.rels": _RELS.encode("utf-8"),
        "3D/3dmodel.model": obj.encode("utf-8"),
    }


def escrever_3mf_generico(destino, V, T, paint, template=None, nome_objeto="Modelo"):
    """Grava um 3MF com a malha fornecida.

    V: vértices (N,3) em mm; T: triângulos (M,3); paint: lista de strings
    "4" (filamento 1) ou "8" (filamento 2) por triângulo.

    Se template for None/""/False, gera um 3MF limpo do zero (somente
    geometria, cores e estrutura OPC/3MF; sem configurações de impressora).
    Caso contrário, copia os blobs do template .3mf e injeta a malha,
    preservando o perfil embutido.
    """
    nome_obj = _nome_objeto_xml(nome_objeto)

    if not template:
        blobs = _blobs_3mf_limpo(V, T, paint, nome_obj)
        with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as z:
            for n, d in blobs.items():
                z.writestr(n, d)
        return len(V), len(T)

    template = os.fspath(template)
    if not os.path.isfile(template):
        raise ValueError("Template 3MF não encontrado: %s" % template)

    try:
        with zipfile.ZipFile(template) as z:
            blobs = {n: z.read(n) for n in z.namelist()}
    except (zipfile.BadZipFile, OSError) as erro:
        raise ValueError("Template 3MF inválido ou ilegível (%s): %s" % (template, erro)) from erro
    if "3D/3dmodel.model" not in blobs:
        raise ValueError("Template 3MF inválido: 3D/3dmodel.model ausente (%s)." % template)

    lv, lt = _xml_malha(V, T, paint)
    obj = ('<?xml version="1.0" encoding="UTF-8"?>\n'
           '<model unit="millimeter" xml:lang="en-US" '
           'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">\n'
           ' <resources>\n  <object id="1" type="model" name="%s">\n   <mesh>\n    <vertices>\n'
           % nome_obj
           + lv + '\n    </vertices>\n    <triangles>\n' + lt +
           '\n    </triangles>\n   </mesh>\n  </object>\n </resources>\n'
           ' <build/>\n</model>\n')
    blobs["3D/Objects/object_3.model"] = obj.encode("utf-8")

    try:
        dm = blobs["3D/3dmodel.model"].decode("utf-8-sig")
    except UnicodeDecodeError as erro:
        raise ValueError("Template 3MF inválido: 3D/3dmodel.model não é UTF-8 (%s)." % erro) from erro
    novo_resources = (
        '<resources>\n  <object id="3" type="model" name="%s">\n'
        '   <components>\n    <component p:path="/3D/Objects/object_3.model" objectid="1" transform="1 0 0 0 1 0 0 0 1 0 0 0"/>\n'
        '   </components>\n  </object>\n </resources>' % nome_obj)
    transform_build = _transform_build(V, blobs)
    novo_build = ('<build>\n  <item objectid="3" transform="%s" printable="1"/>\n </build>'
                  % transform_build)
    dm, n_res = re.subn(r"<resources(?:\s[^>]*)?>.*?</resources>",
                        lambda _m: novo_resources, dm, count=1, flags=re.S)
    if n_res != 1:
        raise ValueError("Template 3MF inválido: bloco <resources> ausente em 3D/3dmodel.model.")
    dm, n_build = re.subn(
        r"<build(?:\s[^>]*)?/>|<build(?:\s[^>]*)?>.*?</build>",
        lambda _m: novo_build, dm, count=1, flags=re.S)
    if n_build != 1:
        raise ValueError("Template 3MF inválido: bloco <build> ausente em 3D/3dmodel.model.")
    try:
        import xml.etree.ElementTree as _ET
        _ET.fromstring(dm)
    except Exception as erro:
        raise ValueError("Template 3MF inválido: 3D/3dmodel.model mal formado (%s)." % erro) from erro
    blobs["3D/3dmodel.model"] = dm.encode("utf-8")

    ms = ('<?xml version="1.0" encoding="UTF-8"?>\n<config>\n  <object id="3">\n'
          '    <metadata key="name" value="%s"/>\n'
          '    <metadata key="extruder" value="1"/>\n'
          '    <part id="1" subtype="normal_part">\n'
          '      <metadata key="name" value="%s"/>\n'
          '      <metadata key="matrix" value="1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1"/>\n'
          '    </part>\n  </object>\n</config>\n') % (nome_obj, nome_obj)
    blobs["Metadata/model_settings.config"] = ms.encode("utf-8")

    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as z:
        for n, d in blobs.items():
            z.writestr(n, d)
    return len(V), len(T)


def escrever_3mf(destino, placa, topo, base, res, espessura, outline, hole, template=None,
                 nome_objeto="Modelo", rebaixo_base=None, profundidade_rebaixo=0.0):
    """Gera a malha extrudada a partir das mascaras e grava o 3MF.

    ``rebaixo_base``/``profundidade_rebaixo`` (opcionais) criam um rebaixo raso
    na face inferior das celulas marcadas, sem atravessar a placa.
    """
    V, T, paint = malha_extrusada(
        placa, topo, base, res, espessura, outline, hole,
        rebaixo_base=rebaixo_base, profundidade_rebaixo=profundidade_rebaixo)
    return escrever_3mf_generico(destino, V, T, paint, template, nome_objeto=nome_objeto)
