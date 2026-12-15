# -*- coding: utf-8 -*-
"""Importacao de arquivos STL/3MF: valida, normaliza e cria um modelo da galeria.

O modelo criado vive em modelos/importado_<slug>/ com:
    base.stl     malha normalizada (mm, centrada em X/Y, base em z=0)
    modelo.json  manifesto (campos/parametros)
    dados.json   estado inicial
    gerador.py   wrapper fino para nucleo.importado
"""
import io
import json
import os
import re
import shutil
import threading

import numpy as np

from . import modelos as reg
from .util import fmt as _fmt

try:
    import trimesh
except ImportError:  # pragma: no cover
    trimesh = None

EXTENSOES = {".stl": "STL", ".3mf": "3MF"}
_LOCK_CRIACAO = threading.Lock()
LIMITE_AVISO_GRANDE = 300.0   # mm
LIMITE_AVISO_PEQUENO = 5.0    # mm

GERADOR_WRAPPER = '''# -*- coding: utf-8 -*-
"""Modelo importado: wrapper fino para nucleo.importado."""
import os
import sys

_RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _RAIZ not in sys.path:
    sys.path.insert(0, _RAIZ)

from nucleo.importado import visualizar_importado, gerar_importado


def visualizar(parametros, item):
    return visualizar_importado(__file__, parametros, item)


def gerar(parametros, item, dir_saida, caminho_template, nome_arquivo=None):
    return gerar_importado(__file__, parametros, item, dir_saida, caminho_template,
                           nome_arquivo=nome_arquivo)
'''

CAMPOS_PADRAO = [
    {
        "id": "nome",
        "rotulo": "Nome da peça",
        "tipo": "texto",
        "obrigatorio": False,
        "placeholder": "Opcional — usado no nome do arquivo e na identificação",
    },
    {
        "id": "arquivo",
        "rotulo": "Nome do arquivo (opcional)",
        "tipo": "texto",
        "obrigatorio": False,
        "placeholder": "Automático",
    },
]

PARAMETROS_PADRAO = [
    {"id": "escala", "rotulo": "Escala (%)", "tipo": "numero", "min": 10, "max": 500, "passo": 1},
]

SCHEMA_IMPORTADO = 6
FONTE_PADRAO = ""  # vazio = fonte padrao automatica (nucleo.fontes)


def _campo_acabamento_nome():
    return {
        "id": "acabamento_nome",
        "rotulo": "Acabamento do nome",
        "tipo": "select",
        "grupo": "Nome",
        "opcoes": [
            {"valor": "filamento", "rotulo": "Preenchido com outro filamento (colorido)"},
            {"valor": "vazado", "rotulo": "Vazado (rebaixo raso)"},
        ],
        "default": "filamento",
        "padrao": "filamento",
        "ajuda": "Vazado faz um rebaixo raso na face (não é furo passante): o nome fica no "
                 "próprio filamento da peça, com profundidade definida em "
                 "'Profundidade do vazado (mm)'. Filamento preenche o nome com outro filamento.",
    }


def _campo_acabamento_logo():
    return {
        "id": "acabamento_logo",
        "rotulo": "Acabamento da logo",
        "tipo": "select",
        "grupo": "Logo",
        "opcoes": [
            {"valor": "filamento", "rotulo": "Preenchido com outro filamento (colorido)"},
            {"valor": "vazado", "rotulo": "Vazado (rebaixo raso)"},
        ],
        "default": "filamento",
        "padrao": "filamento",
        "ajuda": "Vazado faz um rebaixo raso na face (não é furo passante): a logo fica no "
                 "próprio filamento da peça, com profundidade definida em "
                 "'Profundidade do vazado (mm)'. Filamento preenche a logo com outro filamento.",
    }


def _parametro_fonte_padrao():
    return {
        "id": "fonte",
        "rotulo": "Fonte do texto",
        "tipo": "fonte",
        "ajuda": "Fonte usada para desenhar o nome.",
        "default": "",
        "padrao": "",
    }


def _parametro_vazado_profundidade():
    return {
        "id": "vazado_profundidade_mm",
        "rotulo": "Profundidade do vazado (mm)",
        "tipo": "numero",
        "min": 0.2,
        "max": 5,
        "passo": 0.1,
        "default": 0.8,
        "padrao": 0.8,
        "ajuda": "Profundidade do rebaixo para nome/logo com acabamento vazado. "
                 "É limitada automaticamente pela espessura da peça para sobrar parede "
                 "(mínimo 0,4 mm).",
    }


def _opcoes_superficie(faces):
    if not faces:
        return [{"valor": "0", "rotulo": "Superfície automática (nenhuma face plana detectada)"}]
    return [{"valor": str(f["indice"]), "rotulo": f["rotulo"]} for f in faces]


def _padroes_item(faces):
    """Defaults numéricos derivados da primeira face detectada."""
    from . import relevo
    face = faces[0] if faces else None
    return relevo._defaults_para_face(face)


def _campos_importado(faces, padroes):
    opcoes = _opcoes_superficie(faces)
    campos = [
        {
            "id": "nome",
            "rotulo": "Nome da peça (identificação)",
            "tipo": "texto",
            "grupo": "Peça",
            "obrigatorio": False,
            "placeholder": "Opcional — usado na identificação e no nome do arquivo",
            "default": "",
            "padrao": "",
        },
        {
            "id": "arquivo",
            "rotulo": "Nome do arquivo (opcional)",
            "tipo": "texto",
            "grupo": "Peça",
            "obrigatorio": False,
            "placeholder": "Automático",
            "default": "",
            "padrao": "",
        },
        {
            "id": "superficie_nome",
            "rotulo": "Face do nome",
            "tipo": "select",
            "grupo": "Nome",
            "opcoes": opcoes,
            "ajuda": "Onde o nome será aplicado. Clique na face no 3D para escolher.",
            "default": opcoes[0]["valor"],
            "padrao": opcoes[0]["valor"],
        },
        {
            "id": "incluir_nome",
            "rotulo": "Incluir nome na peça",
            "tipo": "checkbox",
            "grupo": "Nome",
            "default": False,
            "padrao": False,
        },
        {
            "id": "texto_nome",
            "rotulo": "Texto do nome",
            "tipo": "texto",
            "multilinha": True,
            "grupo": "Nome",
            "placeholder": "Ex.: Ricardo Maroquio (use \\n para quebrar linha)",
            "default": "",
            "padrao": "",
        },
        {
            "id": "nome_mm",
            "rotulo": "Tamanho do texto (mm)",
            "tipo": "numero",
            "grupo": "Nome",
            "min": 1,
            "max": 50,
            "passo": 0.5,
            "ajuda": "Altura da fonte usada para desenhar o nome.",
            "default": padroes["nome_mm"],
            "padrao": padroes["nome_mm"],
        },
        {
            "id": "nome_x",
            "rotulo": "Nome: posição X (mm)",
            "tipo": "numero",
            "grupo": "Nome",
            "min": -500,
            "max": 500,
            "passo": 0.5,
            "ajuda": "0 = centro da face; X positivo = direita, Y positivo = cima (vistos de fora).",
            "default": 0,
            "padrao": 0,
        },
        {
            "id": "nome_y",
            "rotulo": "Nome: posição Y (mm)",
            "tipo": "numero",
            "grupo": "Nome",
            "min": -500,
            "max": 500,
            "passo": 0.5,
            "ajuda": "0 = centro da face; X positivo = direita, Y positivo = cima (vistos de fora).",
            "default": 0,
            "padrao": 0,
        },
        _campo_acabamento_nome(),
        {
            "id": "superficie_logo",
            "rotulo": "Face da logo",
            "tipo": "select",
            "grupo": "Logo",
            "opcoes": opcoes,
            "ajuda": "Onde a logo será aplicada. Clique na face no 3D para escolher.",
            "default": opcoes[0]["valor"],
            "padrao": opcoes[0]["valor"],
        },
        {
            "id": "incluir_logo",
            "rotulo": "Incluir logo na peça",
            "tipo": "checkbox",
            "grupo": "Logo",
            "default": False,
            "padrao": False,
        },
        {
            "id": "logo",
            "rotulo": "Logo",
            "tipo": "logo",
            "grupo": "Logo",
            "ajuda": "SVG ou PNG. Deixe vazio para gerar sem logo.",
            "default": "",
            "padrao": "",
        },
        {
            "id": "logo_mm",
            "rotulo": "Tamanho da logo (mm)",
            "tipo": "numero",
            "grupo": "Logo",
            "min": 2,
            "max": 150,
            "passo": 0.5,
            "default": padroes["logo_mm"],
            "padrao": padroes["logo_mm"],
        },
        {
            "id": "logo_x",
            "rotulo": "Logo: posição X (mm)",
            "tipo": "numero",
            "grupo": "Logo",
            "min": -500,
            "max": 500,
            "passo": 0.5,
            "default": 0,
            "padrao": 0,
        },
        {
            "id": "logo_y",
            "rotulo": "Logo: posição Y (mm)",
            "tipo": "numero",
            "grupo": "Logo",
            "min": -500,
            "max": 500,
            "passo": 0.5,
            "default": 0,
            "padrao": 0,
        },
        _campo_acabamento_logo(),
        {
            "id": "superficie_qr",
            "rotulo": "Face do QR Code",
            "tipo": "select",
            "grupo": "QR Code",
            "opcoes": opcoes,
            "ajuda": "Onde o QR Code será aplicado. Clique na face no 3D para escolher.",
            "default": opcoes[0]["valor"],
            "padrao": opcoes[0]["valor"],
        },
        {
            "id": "incluir_qr",
            "rotulo": "Incluir QR Code na peça",
            "tipo": "checkbox",
            "grupo": "QR Code",
            "default": False,
            "padrao": False,
        },
        {
            "id": "qr",
            "rotulo": "Link do QR Code",
            "tipo": "texto",
            "grupo": "QR Code",
            "placeholder": "https://...",
            "default": "",
            "padrao": "",
        },
        {
            "id": "qr_mm",
            "rotulo": "Tamanho alvo do QR (mm)",
            "tipo": "numero",
            "grupo": "QR Code",
            "min": 5,
            "max": 150,
            "passo": 0.5,
            "default": padroes["qr_mm"],
            "padrao": padroes["qr_mm"],
        },
        {
            "id": "qr_x",
            "rotulo": "QR Code: posição X (mm)",
            "tipo": "numero",
            "grupo": "QR Code",
            "min": -500,
            "max": 500,
            "passo": 0.5,
            "default": 0,
            "padrao": 0,
        },
        {
            "id": "qr_y",
            "rotulo": "QR Code: posição Y (mm)",
            "tipo": "numero",
            "grupo": "QR Code",
            "min": -500,
            "max": 500,
            "passo": 0.5,
            "default": 0,
            "padrao": 0,
        },
    ]
    return campos


def _parametros_importado():
    return [
        {
            "id": "escala",
            "rotulo": "Escala (%)",
            "tipo": "numero",
            "min": 10,
            "max": 500,
            "passo": 1,
            "default": 100,
            "padrao": 100,
        },
        {
            "id": "relevo_mm",
            "rotulo": "Altura do relevo (mm)",
            "tipo": "numero",
            "min": 0.2,
            "max": 2,
            "passo": 0.1,
            "default": 0.6,
            "padrao": 0.6,
        },
        _parametro_vazado_profundidade(),
        _parametro_fonte_padrao(),
        {
            "id": "resolucao_relevo_px_por_mm",
            "rotulo": "Resolução do relevo",
            "tipo": "select",
            "opcoes": [
                {"valor": 4, "rotulo": "4 px/mm — arquivo menor"},
                {"valor": 6, "rotulo": "6 px/mm — padrão"},
                {"valor": 8, "rotulo": "8 px/mm — mais detalhe (arquivo maior)"},
            ],
            "default": 6,
            "padrao": 6,
        },
    ]


def _parametros_iniciais():
    return {
        "escala": 100,
        "relevo_mm": 0.6,
        "vazado_profundidade_mm": 0.8,
        "fonte": "",
        "resolucao_relevo_px_por_mm": 6,
    }


def _item_inicial(faces):
    padroes = _padroes_item(faces)
    return {
        "nome": "",
        "arquivo": "",
        "superficie_nome": "0",
        "superficie_logo": "0",
        "superficie_qr": "0",
        "incluir_nome": False,
        "texto_nome": "",
        "nome_mm": padroes["nome_mm"],
        "nome_x": 0,
        "nome_y": 0,
        "acabamento_nome": "filamento",
        "incluir_logo": False,
        "logo": "",
        "logo_mm": padroes["logo_mm"],
        "logo_x": 0,
        "logo_y": 0,
        "acabamento_logo": "filamento",
        "incluir_qr": False,
        "qr": "",
        "qr_mm": padroes["qr_mm"],
        "qr_x": 0,
        "qr_y": 0,
    }


# ------------------------------------------------------------------ utilidades
def _nome_amigavel(stem):
    texto = re.sub(r"[_\-]+", " ", str(stem or "")).strip()
    texto = re.sub(r"\s+", " ", texto)
    if not texto:
        return "Modelo importado"
    return texto[0].upper() + texto[1:]


def _id_unico(id_base, modelos_dir=None):
    pasta_modelos = os.path.abspath(modelos_dir or reg.MODELOS_DIR)
    candidato = id_base
    n = 2
    while os.path.exists(os.path.join(pasta_modelos, candidato)):
        candidato = "%s_%d" % (id_base, n)
        n += 1
    return candidato


# ------------------------------------------------------------------ carga
def _para_malha_unica(resultado):
    """Converte o resultado do trimesh.load em uma unica Trimesh."""
    if resultado is None:
        raise ValueError("O arquivo não contém geometria.")
    if isinstance(resultado, trimesh.Trimesh):
        return resultado
    if isinstance(resultado, trimesh.Scene):
        # Scene com varios objetos/componentes/transformacoes -> malha unica
        try:
            malha = resultado.to_geometry()
        except Exception:
            malha = None
        if not isinstance(malha, trimesh.Trimesh) or len(malha.faces) == 0:
            # fallback: concatena manualmente com as transformacoes da cena
            partes = []
            for nome in resultado.graph.nodes_geometry:
                try:
                    mat, geom = resultado.graph[nome]
                    if geom is None or len(geom.faces) == 0:
                        continue
                    copia = geom.copy()
                    copia.apply_transform(mat)
                    partes.append(copia)
                except Exception:
                    continue
            if not partes:
                raise ValueError("O arquivo não contém geometria utilizável.")
            malha = trimesh.util.concatenate(partes)
        if isinstance(malha, trimesh.Trimesh):
            return malha
    raise ValueError("Formato de malha não reconhecido.")


def _carregar_trimesh(nome_arquivo, dados):
    if trimesh is None:  # pragma: no cover
        raise ValueError("Recurso de importação indisponível: instale o pacote 'trimesh' "
                         "(python -m pip install trimesh).")
    ext = os.path.splitext(nome_arquivo)[1].lower()
    unidade = None
    try:
        bruto = trimesh.load(io.BytesIO(dados), file_type=ext[1:])
    except Exception as erro:
        raise ValueError("Não foi possível ler o arquivo %s (%s). Verifique se está íntegro. "
                         "Detalhe: %s" % (nome_arquivo, EXTENSOES[ext], erro)) from erro
    if isinstance(bruto, trimesh.Scene):
        try:
            unidade = bruto.metadata.get("units")
        except Exception:
            unidade = None
    try:
        malha = _para_malha_unica(bruto)
    except ValueError as erro:
        raise ValueError("Não foi possível ler o arquivo %s (%s): %s"
                         % (nome_arquivo, EXTENSOES[ext], erro)) from erro
    return malha, unidade


def _reparar_malha(malha):
    """Tenta reparos leves (merge de vertices, winding e normais)."""
    if malha.is_watertight and malha.is_winding_consistent:
        return malha
    try:
        malha.merge_vertices()
    except Exception:
        pass
    try:
        malha.process(validate=True)
    except Exception:
        pass
    try:
        trimesh.repair.fix_winding(malha)
    except Exception:
        pass
    try:
        trimesh.repair.fix_normals(malha)
    except Exception:
        pass
    try:
        malha.process(validate=True)
    except Exception:
        pass
    return malha


# ------------------------------------------------------------------ principal
def importar_modelo(nome_arquivo, dados, nome_modelo=None, modelos_dir=None):
    """Importa um STL/3MF e cria automaticamente um modelo na galeria.

    Retorna {"ok", "id", "info", "avisos", "dimensoes", "faces", "vertices"}.
    `modelos_dir` permite usar uma pasta de modelos alternativa (testes).
    """
    nome_limpo = os.path.basename(str(nome_arquivo or "").replace("\\", "/")).strip()
    if not nome_limpo:
        raise ValueError("Informe o nome do arquivo (com extensão .stl ou .3mf).")
    stem, ext = os.path.splitext(nome_limpo)
    ext = ext.lower()
    if ext not in EXTENSOES:
        raise ValueError("Formato não suportado: '%s'. Envie um arquivo .stl ou .3mf."
                         % (ext or nome_limpo))
    if dados is None:
        raise ValueError("Arquivo vazio.")
    if not isinstance(dados, (bytes, bytearray, memoryview)):
        raise ValueError("Conteúdo do arquivo inválido.")
    dados = bytes(dados)
    if len(dados) == 0:
        raise ValueError("Arquivo vazio: %s" % nome_limpo)
    if len(dados) < 15:
        raise ValueError("Arquivo %s inválido ou corrompido (muito pequeno)." % nome_limpo)

    formato = EXTENSOES[ext]
    avisos = []
    malha, unidade = _carregar_trimesh(nome_limpo, dados)

    if not isinstance(malha, trimesh.Trimesh) or len(malha.faces) == 0:
        raise ValueError("O arquivo %s não contém faces (malha vazia)." % nome_limpo)
    if len(malha.vertices) == 0:
        raise ValueError("O arquivo %s não contém vértices (malha vazia)." % nome_limpo)

    try:
        malha = malha.copy()
        # remove faces degeneradas/vertices soltos e valores invalidos
        malha.update_faces(malha.nondegenerate_faces())
        malha.remove_unreferenced_vertices()
    except Exception:
        pass
    if len(malha.faces) == 0 or len(malha.vertices) == 0:
        raise ValueError("O arquivo %s não contém uma malha válida." % nome_limpo)

    vertices = np.asarray(malha.vertices, dtype=float)
    if not np.isfinite(vertices).all():
        raise ValueError("O arquivo %s contém coordenadas inválidas (NaN/infinito)." % nome_limpo)

    malha = _reparar_malha(malha)

    # ---- analise
    watertight = bool(malha.is_watertight)
    winding = bool(malha.is_winding_consistent)
    try:
        volume_mm3 = float(abs(malha.volume)) if watertight else float(abs(malha.volume))
    except Exception:
        volume_mm3 = 0.0
    if not np.isfinite(volume_mm3):
        volume_mm3 = 0.0
    try:
        area_mm2 = float(malha.area)
    except Exception:
        area_mm2 = 0.0

    lo, hi = malha.bounds
    extents = np.asarray(hi, dtype=float) - np.asarray(lo, dtype=float)

    # ---- normalizacao: unidades em mm, centrado em X/Y, base em z=0
    centro = (np.asarray(lo, dtype=float) + np.asarray(hi, dtype=float)) / 2.0
    malha.apply_translation([-float(centro[0]), -float(centro[1]), -float(lo[2])])
    lo, hi = malha.bounds
    extents = np.asarray(hi, dtype=float) - np.asarray(lo, dtype=float)
    dx, dy, dz = float(extents[0]), float(extents[1]), float(extents[2])

    # ---- avisos
    if not watertight:
        avisos.append("A malha não está fechada (watertight); o fatiador pode pedir reparos. "
                      "A importação foi mantida mesmo assim.")
    elif not winding:
        avisos.append("As normais dos triângulos estão inconsistentes; verifique a orientação "
                      "antes de imprimir.")
    if volume_mm3 <= 1e-9:
        avisos.append("O volume calculado é zero; a malha pode estar aberta ou ter espessura nula.")
    maior = max(dx, dy, dz)
    menor = min(dx, dy, dz)
    if maior > LIMITE_AVISO_GRANDE:
        avisos.append("A peça tem %.1f mm na maior dimensão (acima de %.0f mm). Se o arquivo estiver "
                      "em outra unidade (cm, polegadas), ajuste a escala após importar."
                      % (maior, LIMITE_AVISO_GRANDE))
    if menor < LIMITE_AVISO_PEQUENO:
        avisos.append("A peça tem apenas %.2f mm na menor dimensão (abaixo de %.0f mm). "
                      "Confirme a escala antes de imprimir." % (menor, LIMITE_AVISO_PEQUENO))
    if unidade and str(unidade).strip().lower() not in ("millimeter", "millimeters", "mm"):
        avisos.append("O 3MF declara unidades '%s', mas as coordenadas foram tratadas como "
                      "milímetros. Se necessário, ajuste a escala após importar." % unidade)

    n_vertices = int(len(malha.vertices))
    n_faces = int(len(malha.faces))

    # ---- nome / id / prefixo
    if nome_modelo is not None and str(nome_modelo).strip():
        nome = str(nome_modelo).strip()
        base_slug_txt = nome
    else:
        nome = _nome_amigavel(stem)
        base_slug_txt = stem or "modelo"
    slug_modelo = reg.slug(base_slug_txt, "modelo")
    if slug_modelo.lower().startswith("importado_"):
        id_base = slug_modelo[:64].rstrip("_-") or "importado_modelo"
    else:
        id_base = ("importado_" + slug_modelo)[:64].rstrip("_-")
    prefixo = "modelo_" + slug_modelo[:24].rstrip("_")
    if prefixo == "modelo_":
        prefixo = "modelo_importado"

    descricao = ("Modelo importado de %s (%s). Dimensões: %s × %s × %s mm."
                 % (nome_limpo, formato, _fmt(dx), _fmt(dy), _fmt(dz)))
    try:
        from . import relevo as _relevo
        faces_planas = _relevo.detectar_faces_planas(malha)
    except Exception:
        faces_planas = []
    padroes = _padroes_item(faces_planas)
    info = [
        "Arquivo: %s (%s)" % (nome_limpo, formato),
        "Dimensões: %s × %s × %s mm" % (_fmt(dx), _fmt(dy), _fmt(dz)),
        "Volume: %s cm³" % _fmt(volume_mm3 / 1000.0, 2),
        "Área da superfície: %s cm²" % _fmt(area_mm2 / 100.0, 2),
        "%d triângulos · %d vértices" % (n_faces, n_vertices),
        "Malha fechada (watertight)" if watertight
        else "Malha não fechada (watertight): pode exigir reparos",
    ]

    # ---- cria pasta do modelo e grava arquivos
    pasta_modelos = os.path.abspath(modelos_dir or reg.MODELOS_DIR)
    os.makedirs(pasta_modelos, exist_ok=True)
    with _LOCK_CRIACAO:
        id_modelo = _id_unico(id_base, pasta_modelos)
        pasta = os.path.join(pasta_modelos, id_modelo)
        os.makedirs(pasta, exist_ok=False)

    try:
        # base.stl binario
        try:
            stl_bytes = trimesh.exchange.stl.export_stl(malha)
        except Exception:
            stl_bytes = malha.export(file_type="stl")
        with open(os.path.join(pasta, "base.stl"), "wb") as fh:
            fh.write(stl_bytes)

        manifesto = {
            "id": id_modelo,
            "nome": nome,
            "descricao": descricao,
            "icone": "📦",
            # caminho_estado() resolve relativos a partir da raiz do Gerador;
            # sem o campo o padrao cairia em <RAIZ>/<id>/dados.json (fora da pasta do modelo)
            "estado": "modelos/%s/dados.json" % id_modelo,
            "tipo_peca": "importado",
            "prefixo_arquivo": prefixo,
            "schema_modelo": 1,
            "motor": "malha",
            "layout": "flexivel",
            "schema_importado": SCHEMA_IMPORTADO,
            "campos": _campos_importado(faces_planas, padroes),
            "parametros": _parametros_importado(),
        }
        with open(os.path.join(pasta, "modelo.json"), "w", encoding="utf-8") as fh:
            json.dump(manifesto, fh, ensure_ascii=False, indent=2)
            fh.write("\n")

        estado = {"parametros": _parametros_iniciais(),
                  "itens": [_item_inicial(faces_planas)]}
        with open(os.path.join(pasta, "dados.json"), "w", encoding="utf-8") as fh:
            json.dump(estado, fh, ensure_ascii=False, indent=2)
            fh.write("\n")

        with open(os.path.join(pasta, "gerador.py"), "w", encoding="utf-8") as fh:
            fh.write(GERADOR_WRAPPER)
    except Exception as erro:
        shutil.rmtree(pasta, ignore_errors=True)
        raise ValueError("Não foi possível gravar o modelo importado: %s" % erro) from erro

    return {
        "ok": True,
        "id": id_modelo,
        "info": info,
        "avisos": avisos,
        "dimensoes": {"x": round(dx, 4), "y": round(dy, 4), "z": round(dz, 4)},
        "faces": n_faces,
        "vertices": n_vertices,
    }


# ------------------------------------------------------------------ migracao
def _igual_ao_default(valor, padrao):
    """Compara um valor do item com o default antigo (tolerando tipos)."""
    if isinstance(padrao, bool):
        if isinstance(valor, str):
            return (valor.strip().lower() in ("1", "true", "sim", "s", "yes", "on")) == padrao
        return bool(valor) == padrao
    if isinstance(valor, bool):
        return False
    if isinstance(padrao, (int, float)) and isinstance(valor, (int, float)):
        return abs(float(valor) - float(padrao)) < 1e-9
    if isinstance(padrao, (int, float)) and isinstance(valor, str):
        try:
            return abs(float(valor.strip().replace(",", ".")) - float(padrao)) < 1e-9
        except ValueError:
            return False
    return str(valor).strip() == str(padrao).strip()


def _defaults_antigos(manifesto, schema):
    """Extrai os defaults documentados no manifesto antigo (schema 2)."""
    defaults = {}
    if schema != 2:
        return defaults
    campos = manifesto.get("campos")
    if not isinstance(campos, list):
        return defaults
    for campo in campos:
        if not isinstance(campo, dict):
            continue
        chave = campo.get("id")
        if not chave:
            continue
        if "default" in campo:
            defaults[chave] = campo["default"]
        elif "padrao" in campo:
            defaults[chave] = campo["padrao"]
    return defaults


def _manifesto_sem_privados(manifesto):
    return {k: v for k, v in manifesto.items() if not str(k).startswith("_")}


def _garantir_capacidades(novo):
    novo["schema_modelo"] = 1
    novo["motor"] = "malha"
    novo["layout"] = "flexivel"
    return novo


def _inserir_campo_no_grupo(campos, campo, grupo):
    """Acrescenta o campo ao fim do grupo (ou no fim da lista se ausente)."""
    for existente in campos:
        if isinstance(existente, dict) and existente.get("id") == campo["id"]:
            return False
    ultimo = -1
    for i, existente in enumerate(campos):
        if isinstance(existente, dict) and existente.get("grupo") == grupo:
            ultimo = i
    if ultimo >= 0:
        campos.insert(ultimo + 1, dict(campo))
    else:
        campos.append(dict(campo))
    return True


def _migrar_manifesto_4_para_5(manifesto):
    """Schema 5: campos de acabamento (filamento/vazado), fonte select e rotulos."""
    novo = _manifesto_sem_privados(manifesto)
    campos = novo.get("campos")
    if not isinstance(campos, list):
        campos = []
    _inserir_campo_no_grupo(campos, _campo_acabamento_nome(), "Nome")
    _inserir_campo_no_grupo(campos, _campo_acabamento_logo(), "Logo")
    for campo in campos:
        if not isinstance(campo, dict):
            continue
        if campo.get("id") == "nome_mm":
            campo["rotulo"] = "Tamanho do texto (mm)"
            campo.setdefault("ajuda", "Altura da fonte usada para desenhar o nome.")
    novo["campos"] = campos

    parametros = novo.get("parametros")
    if not isinstance(parametros, list):
        parametros = []
    fonte_encontrada = False
    for parametro in parametros:
        if not isinstance(parametro, dict) or parametro.get("id") != "fonte":
            continue
        parametro.pop("placeholder", None)
        padrao = _parametro_fonte_padrao()
        for chave, valor in padrao.items():
            if chave != "id":
                parametro[chave] = valor
        fonte_encontrada = True
    if not fonte_encontrada:
        parametros.append(_parametro_fonte_padrao())
    novo["parametros"] = parametros
    _garantir_capacidades(novo)
    novo["schema_importado"] = 5
    return novo


def _migrar_manifesto_5_para_6(manifesto):
    """Schema 6: acrescenta vazado_profundidade_mm e atualiza acabamentos."""
    novo = _manifesto_sem_privados(manifesto)
    parametros = novo.get("parametros")
    if not isinstance(parametros, list):
        parametros = []
    padrao = _parametro_vazado_profundidade()
    existente = None
    for parametro in parametros:
        if isinstance(parametro, dict) and parametro.get("id") == padrao["id"]:
            existente = parametro
            break
    if existente is None:
        parametros.append(dict(padrao))
    else:
        for chave, valor in padrao.items():
            if chave != "id":
                existente[chave] = valor
    novo["parametros"] = parametros

    campos = novo.get("campos")
    if isinstance(campos, list):
        for campo in campos:
            if not isinstance(campo, dict):
                continue
            if campo.get("id") == "acabamento_nome":
                for chave, valor in _campo_acabamento_nome().items():
                    if chave != "id":
                        campo[chave] = valor
            elif campo.get("id") == "acabamento_logo":
                for chave, valor in _campo_acabamento_logo().items():
                    if chave != "id":
                        campo[chave] = valor
        novo["campos"] = campos

    _garantir_capacidades(novo)
    novo["schema_importado"] = 6
    return novo


def _migrar_legado_ate_4(pasta, nome_dir, manifesto, schema):
    """Schema < 4 -> 4: recalcula faces/campos e integra o estado antigo."""
    from . import relevo as _relevo

    caminho_base = os.path.join(pasta, "base.stl")
    caminho_dados = os.path.join(pasta, "dados.json")
    defaults_antigos = _defaults_antigos(manifesto, schema)

    faces = []
    try:
        carregada = trimesh.load(caminho_base, file_type="stl")
        if isinstance(carregada, trimesh.Scene):
            carregada = carregada.to_geometry()
        if isinstance(carregada, trimesh.Trimesh) and len(carregada.faces):
            faces = _relevo.detectar_faces_planas(carregada)
    except Exception as erro:
        print("AVISO: faces não detectadas em %s (%s)" % (nome_dir, erro))

    padroes = _padroes_item(faces)
    novo = _manifesto_sem_privados(manifesto)
    _garantir_capacidades(novo)
    novo["schema_importado"] = 4
    novo["campos"] = _campos_importado(faces, padroes)
    novo["parametros"] = _parametros_importado()

    estado = {}
    try:
        if os.path.isfile(caminho_dados):
            with open(caminho_dados, encoding="utf-8-sig") as fh:
                carregado = json.load(fh)
            if isinstance(carregado, dict):
                estado = carregado
    except Exception as erro:
        print("AVISO: não foi possível ler %s (%s)" % (caminho_dados, erro))

    parametros = _parametros_iniciais()
    existentes = estado.get("parametros")
    if isinstance(existentes, dict):
        parametros.update(existentes)
    item_padrao = _item_inicial(faces)
    itens = estado.get("itens")
    novos_itens = []
    # o modelo 15cm (schema antigo) é o caso de referência da migração:
    # nenhuma personalização precisa ser preservada além de nome/arquivo
    forcar_reset = (nome_dir == "importado_15cm" and schema < 3)
    if isinstance(itens, list):
        for item in itens:
            if isinstance(item, dict):
                if forcar_reset:
                    combinado = dict(item_padrao)
                    for chave in ("nome", "arquivo"):
                        if chave in item:
                            combinado[chave] = item[chave]
                    for chave, valor in item.items():
                        if chave not in item_padrao:
                            combinado[chave] = valor
                    novos_itens.append(combinado)
                    continue
                combinado = dict(item_padrao)
                combinado.update(item)
                if schema == 2:
                    # campos de personalização ainda nos defaults antigos
                    # passam a usar os novos defaults; o resto é preservado
                    for chave, novo_valor in item_padrao.items():
                        if chave in ("nome", "arquivo") or chave.startswith("superficie"):
                            continue
                        if chave in item and chave in defaults_antigos:
                            if _igual_ao_default(item[chave], defaults_antigos[chave]):
                                combinado[chave] = novo_valor
                # schema 3 -> 4 (ou anterior): cada elemento herda a antiga
                # face única; se a chave nova já existir, é preservada
                sup_antiga = item.get("superficie")
                if sup_antiga is None or (isinstance(sup_antiga, str) and not sup_antiga.strip()):
                    sup_antiga = "0"
                for chave in ("superficie_nome", "superficie_logo", "superficie_qr"):
                    if chave not in item:
                        combinado[chave] = str(sup_antiga)
                novos_itens.append(combinado)
    if not novos_itens:
        novos_itens = [item_padrao]
    with open(caminho_dados, "w", encoding="utf-8") as fh:
        json.dump({"parametros": parametros, "itens": novos_itens}, fh,
                  ensure_ascii=False, indent=2)
        fh.write("\n")
    return novo


def _migrar_4_para_5(pasta, nome_dir, manifesto, schema):
    """Schema 4 -> 5: apenas o manifesto; dados.json e preservado intacto."""
    del pasta, nome_dir, schema
    return _migrar_manifesto_4_para_5(manifesto)


def _migrar_5_para_6(pasta, nome_dir, manifesto, schema):
    """Schema 5 -> 6: acrescenta vazado_profundidade_mm; dados.json intacto."""
    del pasta, nome_dir, schema
    return _migrar_manifesto_5_para_6(manifesto)


# Passos versionados aplicados em sequencia ate SCHEMA_IMPORTADO.
_PASSOS_MIGRACAO = {
    0: _migrar_legado_ate_4,
    1: _migrar_legado_ate_4,
    2: _migrar_legado_ate_4,
    3: _migrar_legado_ate_4,
    4: _migrar_4_para_5,
    5: _migrar_5_para_6,
}


def atualizar_modelos_importados(modelos_dir=None):
    """Migra manifestos de modelos importados até o schema SCHEMA_IMPORTADO.

    Percorre modelos/*/ que tenham base.stl e manifesto com schema_importado
    menor que SCHEMA_IMPORTADO. Preserva id/nome/descrição/ícone/prefixo/
    template/estado e TODOS os valores existentes de parametros e itens.
    - schema < 3: recalcula opções/defaults das faces (ordenação por área) e
      atualiza campos de personalização que ainda estavam nos defaults antigos.
    - schema 3 -> 4: troca o campo único "superficie" pelos seletores por
      elemento (superficie_nome/logo/qr), herdando o valor antigo de
      "superficie" nas chaves novas ausentes.
    - schema 4 -> 5: acrescenta acabamento_nome/acabamento_logo, atualiza
      nome_mm e transforma "fonte" em tipo "fonte" (sem tocar em dados.json).
    - schema 5 -> 6: acrescenta o parametro vazado_profundidade_mm e atualiza
      a descricao dos acabamentos vazados (rebaixo raso; sem tocar em dados.json).
    - capacidades: garante schema_modelo=1, motor="malha" e layout="flexivel".
    É idempotente: modelos já no schema atual e com capacidades não são tocados.
    Retorna a lista de ids migrados.
    """
    migrados = []
    base = os.path.abspath(modelos_dir or reg.MODELOS_DIR)
    if trimesh is None or not os.path.isdir(base):
        return migrados

    for nome_dir in sorted(os.listdir(base)):
        pasta = os.path.join(base, nome_dir)
        caminho_manifesto = os.path.join(pasta, "modelo.json")
        caminho_base = os.path.join(pasta, "base.stl")
        if not (os.path.isfile(caminho_manifesto) and os.path.isfile(caminho_base)):
            continue
        try:
            with open(caminho_manifesto, encoding="utf-8-sig") as fh:
                manifesto = json.load(fh)
        except Exception as erro:
            print("AVISO: não foi possível ler %s (%s)" % (caminho_manifesto, erro))
            continue
        if not isinstance(manifesto, dict):
            continue
        try:
            schema = int(manifesto.get("schema_importado") or 0)
        except (TypeError, ValueError):
            schema = 0
        capacidades_ok = (manifesto.get("schema_modelo") == 1 and
                          manifesto.get("motor") == "malha" and
                          manifesto.get("layout") == "flexivel")
        if schema >= SCHEMA_IMPORTADO:
            if capacidades_ok:
                continue
            novo = _manifesto_sem_privados(manifesto)
            _garantir_capacidades(novo)
            try:
                with open(caminho_manifesto, "w", encoding="utf-8") as fh:
                    json.dump(novo, fh, ensure_ascii=False, indent=2)
                    fh.write("\n")
            except OSError as erro:
                print("AVISO: não foi possível gravar %s (%s)" % (caminho_manifesto, erro))
                continue
            migrados.append(nome_dir)
            continue

        novo = manifesto
        atual = schema
        falhou = False
        while atual < SCHEMA_IMPORTADO:
            passo = _PASSOS_MIGRACAO.get(atual)
            if passo is None:
                break
            try:
                novo = passo(pasta, nome_dir, novo, atual)
            except OSError as erro:
                print("AVISO: não foi possível migrar %s (%s)" % (nome_dir, erro))
                falhou = True
                break
            try:
                proximo = int(novo.get("schema_importado") or 0)
            except (TypeError, ValueError):
                proximo = atual + 1
            if proximo <= atual:
                break
            atual = proximo
        if falhou:
            continue
        if atual < SCHEMA_IMPORTADO:
            continue
        novo = _manifesto_sem_privados(novo)
        _garantir_capacidades(novo)
        novo["schema_importado"] = SCHEMA_IMPORTADO
        try:
            with open(caminho_manifesto, "w", encoding="utf-8") as fh:
                json.dump(novo, fh, ensure_ascii=False, indent=2)
                fh.write("\n")
        except OSError as erro:
            print("AVISO: não foi possível gravar %s (%s)" % (caminho_manifesto, erro))
            continue
        migrados.append(nome_dir)
    return migrados
