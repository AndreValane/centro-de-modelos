# -*- coding: utf-8 -*-
"""Descoberta e resolucao segura de fontes .ttf/.otf (nucleo puro).

Fontes permitidas:
- diretorio empacotado do projeto (`fontes/` ou `cfg.fontes_dir`);
- diretorios de sistema do SO (Windows/Linux/macOS);
- diretorios extras definidos em `cfg.fontes_dirs_override` ou na variavel
  de ambiente CENTRO_MODELOS_FONTES_DIRS (separados por os.pathsep).

Qualquer caminho fora desses diretorios e rejeitado por `resolver_fonte`.
"""
import os
import re
import sys
import threading
from urllib.parse import unquote

from PIL import ImageFont

from . import caminhos, constantes

EXTENSOES_FONTE = (".ttf", ".otf")
LIMITE_FONTES = 1000
_LIMITE_CACHE = 16
_DRIVE_RE = re.compile(r"^[A-Za-z]:")

_CACHE = {}
_CACHE_LOCK = threading.RLock()


def _abs(caminho):
    return os.path.abspath(os.path.expanduser(os.path.expandvars(str(caminho))))


def normalizar_caminho(caminho):
    """Caminho absoluto normalizado do SO."""
    return os.path.normpath(_abs(caminho))


def valor_fonte(caminho):
    """Valor publico da fonte: caminho absoluto com barras '/'.

    Mantem compatibilidade com os valores ja gravados no estado
    (ex.: ``C:/Windows/Fonts/arialbd.ttf``).
    """
    return normalizar_caminho(caminho).replace("\\", "/")


def dirs_sistema():
    """Diretorios de fontes do sistema operacional atual."""
    dirs = []
    if sys.platform.startswith("win"):
        win = os.environ.get("WINDIR") or os.environ.get("SystemRoot") or r"C:\Windows"
        dirs.append(os.path.join(win, "Fonts"))
        local = os.environ.get("LOCALAPPDATA")
        if local:
            dirs.append(os.path.join(local, "Microsoft", "Windows", "Fonts"))
    elif sys.platform == "darwin":
        dirs.extend([
            "/System/Library/Fonts",
            "/Library/Fonts",
            os.path.expanduser("~/Library/Fonts"),
        ])
    else:
        dirs.extend([
            "/usr/share/fonts",
            "/usr/local/share/fonts",
            os.path.expanduser("~/.fonts"),
            os.path.expanduser("~/.local/share/fonts"),
        ])
    return [d for d in dirs if d]


def dirs_override_env():
    bruto = os.environ.get("CENTRO_MODELOS_FONTES_DIRS") or ""
    return [p.strip() for p in bruto.split(os.pathsep) if p.strip()]


def _cfg_valor(cfg, nome, padrao=None):
    if cfg is None:
        return padrao
    if isinstance(cfg, dict):
        return cfg.get(nome, padrao)
    return getattr(cfg, nome, padrao)


def _cfg_tem(cfg, nome):
    if cfg is None:
        return False
    if isinstance(cfg, dict):
        return nome in cfg
    return hasattr(cfg, nome)


def _dir_empacotado(cfg_fontes):
    informado = _cfg_valor(cfg_fontes, "fontes_dir")
    if informado:
        return normalizar_caminho(informado)
    raiz = _cfg_valor(cfg_fontes, "raiz") or constantes.RAIZ
    return normalizar_caminho(os.path.join(str(raiz), "fontes"))


def coletar_dirs(cfg_fontes=None):
    """Diretorios permitidos (empacotado primeiro, depois sistema/override).

    `cfg_fontes` pode ser uma Configuracao, um dict ou None (contexto de
    plugin). Listas vazias em `fontes_dirs_sistema`/`fontes_dirs_override`
    desligam os diretorios correspondentes (util em testes).
    """
    if _cfg_tem(cfg_fontes, "fontes_dirs_sistema"):
        sistema = _cfg_valor(cfg_fontes, "fontes_dirs_sistema")
        if sistema is None:
            sistema = dirs_sistema()
        elif isinstance(sistema, str):
            sistema = [sistema]
        else:
            sistema = list(sistema)
    else:
        sistema = dirs_sistema()

    if _cfg_tem(cfg_fontes, "fontes_dirs_override"):
        extras = _cfg_valor(cfg_fontes, "fontes_dirs_override")
        if extras is None:
            extras = dirs_override_env()
        elif isinstance(extras, str):
            extras = [extras]
        else:
            extras = list(extras)
    else:
        extras = dirs_override_env()

    ordenados = [_dir_empacotado(cfg_fontes)]
    ordenados.extend(sistema or [])
    ordenados.extend(extras or [])
    saida = []
    vistos = set()
    for d in ordenados:
        if not d:
            continue
        caminho = normalizar_caminho(d)
        chave = os.path.normcase(caminho)
        if chave in vistos:
            continue
        vistos.add(chave)
        saida.append(caminho)
    return saida


def _arquivos_fontes(dirs):
    """Lista (caminho, mtime_ns, tamanho) de .ttf/.otf deduplicados por caminho."""
    vistos = set()
    arquivos = []
    for base in dirs:
        if not os.path.isdir(base):
            continue
        for raiz, subdirs, nomes in os.walk(base, followlinks=False):
            subdirs.sort()
            for nome in sorted(nomes):
                if os.path.splitext(nome)[1].lower() not in EXTENSOES_FONTE:
                    continue
                caminho = normalizar_caminho(os.path.join(raiz, nome))
                chave = os.path.normcase(caminho)
                if chave in vistos:
                    continue
                try:
                    st = os.stat(caminho)
                except OSError:
                    continue
                if not os.path.isfile(caminho):
                    continue
                vistos.add(chave)
                arquivos.append((caminho, int(st.st_mtime_ns), int(st.st_size)))
    arquivos.sort(key=lambda item: (os.path.normcase(item[0]), item[1], item[2]))
    return arquivos


def _nome_fonte(caminho):
    """Nome legivel da fonte via Pillow; None se o arquivo for invalido."""
    try:
        fonte = ImageFont.truetype(caminho, 12)
        nome = fonte.getname()
    except Exception:
        return None
    if not isinstance(nome, (tuple, list)):
        return None
    familia = str(nome[0] or "").strip() if len(nome) > 0 else ""
    estilo = str(nome[1] or "").strip() if len(nome) > 1 else ""
    if familia and estilo:
        return "%s — %s" % (familia, estilo)
    if familia or estilo:
        return familia or estilo
    return os.path.splitext(os.path.basename(caminho))[0] or None


def _calcular_padrao(fontes, dir_empacotado):
    if not fontes:
        return ""
    empacotadas = [f for f in fontes if f.get("_pacote")]
    if empacotadas:
        return empacotadas[0]["valor"]
    for f in fontes:
        if f.get("_arquivo") == "arialbd.ttf":
            return f["valor"]
    for f in fontes:
        rotulo = f["rotulo"].casefold()
        if "arial" in rotulo and "bold" in rotulo:
            return f["valor"]
    for alvo in ("dejavusans-bold.ttf", "liberationsans-bold.ttf"):
        for f in fontes:
            if f.get("_arquivo") == alvo:
                return f["valor"]
    for f in fontes:
        rotulo = f["rotulo"].casefold()
        if ("dejavu sans" in rotulo or "liberation sans" in rotulo) and "bold" in rotulo:
            return f["valor"]
    return fontes[0]["valor"]


def limpar_cache_fontes():
    with _CACHE_LOCK:
        _CACHE.clear()


def _descobrir_interno(cfg_fontes=None, limite=LIMITE_FONTES, usar_cache=True):
    dirs = coletar_dirs(cfg_fontes)
    dir_empacotado = dirs[0] if dirs else _dir_empacotado(cfg_fontes)
    arquivos = _arquivos_fontes(dirs)
    chave_cache = tuple(os.path.normcase(d) for d in dirs)
    assinatura = (tuple(
        (os.path.normcase(caminho), mtime, tamanho)
        for caminho, mtime, tamanho in arquivos
    ), int(limite))
    if usar_cache:
        with _CACHE_LOCK:
            entrada = _CACHE.get(chave_cache)
            if entrada is not None and entrada[0] == assinatura:
                return entrada[1], entrada[2]

    encontradas = []
    for caminho, _mtime, _tamanho in arquivos:
        if len(encontradas) >= limite:
            break
        rotulo = _nome_fonte(caminho)
        if not rotulo:
            continue
        encontradas.append({
            "valor": valor_fonte(caminho),
            "rotulo": rotulo,
            "_arquivo": os.path.basename(caminho).casefold(),
            "_pacote": caminhos.esta_dentro(dir_empacotado, caminho),
        })
    encontradas.sort(key=lambda f: (f["rotulo"].casefold(), f["valor"].casefold()))
    padrao = _calcular_padrao(encontradas, dir_empacotado)

    if usar_cache:
        with _CACHE_LOCK:
            if len(_CACHE) >= _LIMITE_CACHE and chave_cache not in _CACHE:
                _CACHE.clear()
            _CACHE[chave_cache] = (assinatura, encontradas, padrao)
    return encontradas, padrao


def descobrir_fontes(cfg_fontes=None, limite=LIMITE_FONTES, usar_cache=True):
    """Lista interna de fontes descobertas (com metadados privados)."""
    encontradas, _padrao = _descobrir_interno(cfg_fontes, limite=limite,
                                              usar_cache=usar_cache)
    return [dict(f) for f in encontradas]


def listar_fontes(cfg_fontes=None, limite=LIMITE_FONTES):
    """Lista publica [{"valor", "rotulo"}] ordenada por rotulo."""
    encontradas, _padrao = _descobrir_interno(cfg_fontes, limite=limite)
    return [{"valor": f["valor"], "rotulo": f["rotulo"]} for f in encontradas]


def fonte_padrao(cfg_fontes=None, limite=LIMITE_FONTES):
    """Valor da fonte padrao (ou '' se nenhuma fonte valida existir)."""
    _encontradas, padrao = _descobrir_interno(cfg_fontes, limite=limite)
    return padrao


def listar_com_padrao(cfg_fontes=None, limite=LIMITE_FONTES):
    """Retorna (lista publica, valor_padrao)."""
    encontradas, padrao = _descobrir_interno(cfg_fontes, limite=limite)
    return [{"valor": f["valor"], "rotulo": f["rotulo"]} for f in encontradas], padrao


def _decodificar_repetido(texto):
    for _ in range(3):
        novo = unquote(texto)
        if novo == texto:
            break
        texto = novo
    return texto


def resolver_fonte(valor, cfg_fontes=None):
    """Resolve o valor de fonte para um caminho seguro, ou None se invalido.

    Aceita "", None e "auto" (usa a fonte padrao). Aceita somente arquivos
    .ttf/.otf existentes dentro dos diretorios permitidos; rejeita caminhos
    relativos, traversal ('..') e qualquer arquivo externo.
    """
    texto = "" if valor is None else str(valor).strip()
    if texto == "" or texto.casefold() == "auto":
        padrao = fonte_padrao(cfg_fontes)
        if not padrao:
            return None
        texto = padrao
    if "\x00" in texto:
        return None
    texto = _decodificar_repetido(texto).replace("\\", "/")
    if "\x00" in texto:
        return None
    for parte in texto.split("/"):
        if parte == "..":
            return None
    if _DRIVE_RE.match(texto) and not os.path.isabs(texto):
        return None
    if not os.path.isabs(texto):
        return None
    if os.path.splitext(texto)[1].lower() not in EXTENSOES_FONTE:
        return None
    caminho = normalizar_caminho(texto)
    if not any(caminhos.esta_dentro(d, caminho) for d in coletar_dirs(cfg_fontes)):
        return None
    if not os.path.isfile(caminho):
        return None
    return caminho
