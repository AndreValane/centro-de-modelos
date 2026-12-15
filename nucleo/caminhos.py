# -*- coding: utf-8 -*-
"""Utilitarios de caminho seguro, slug e validacao de identificadores."""
import os
import re
import unicodedata
from urllib.parse import unquote

from . import constantes
from .erros import Validacao

_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")
_DRIVE_RE = re.compile(r"^[A-Za-z]:")


def slug(texto, padrao="modelo"):
    """Nome de arquivo seguro (sem acentos e sem caracteres especiais)."""
    texto = unicodedata.normalize("NFKD", str(texto or ""))
    texto = texto.encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^A-Za-z0-9_-]+", "_", texto).strip("_") or padrao


def id_valido(valor):
    """True se o identificador casar com [A-Za-z0-9_-]+."""
    return isinstance(valor, str) and bool(_ID_RE.fullmatch(valor))


def validar_id(valor, rotulo="id"):
    """Valida um identificador seguro, levantando Validacao com mensagem clara."""
    if not id_valido(valor):
        raise Validacao("%s invalido: %r" % (rotulo, valor))
    return valor


def _decodificar(rel):
    texto = str(rel)
    # Decodifica percent-encoding repetido (ex.: %2e%2e, %252e%252e).
    for _ in range(3):
        novo = unquote(texto)
        if novo == texto:
            break
        texto = novo
    return texto


def esta_dentro(base, alvo):
    """True se `alvo` (absoluto ou nao) esta contido em `base`."""
    base_abs = os.path.abspath(str(base))
    alvo_abs = os.path.abspath(str(alvo))
    try:
        base_real = os.path.realpath(base_abs)
        alvo_real = os.path.realpath(alvo_abs)
        comum = os.path.commonpath([
            os.path.normcase(base_real),
            os.path.normcase(alvo_real),
        ])
    except (ValueError, OSError):
        return False
    return comum == os.path.normcase(base_real)


def safe_join(base, rel):
    """Resolve `rel` dentro de `base`, rejeitando qualquer tentativa de escape.

    Rejeita caminhos absolutos/drives, barras invertidas, segmentos '.', '..',
    NUL e percent-encoding que resulte em traversal (inclusive duplo).
    Retorna o caminho absoluto resultante (ainda dentro de `base`).
    """
    if not isinstance(rel, str):
        raise Validacao("Caminho invalido.")
    if "\x00" in rel:
        raise Validacao("Caminho invalido.")
    texto = _decodificar(rel)
    # Normaliza apenas para checagem; barras invertidas sao proibidas.
    if "\\" in texto:
        raise Validacao("Caminho invalido.")
    if texto.startswith("/") or _DRIVE_RE.match(texto) or os.path.isabs(texto):
        raise Validacao("Caminho invalido.")
    # No Windows, "C:foo" (drive relativo) tambem e rejeitado.
    if os.path.splitdrive(texto)[0]:
        raise Validacao("Caminho invalido.")

    partes = []
    for parte in texto.split("/"):
        if parte in ("", "."):
            continue
        if parte == "..":
            raise Validacao("Caminho invalido.")
        # Ninguem deve ter outro drive/dois-pontos em um segmento.
        if _DRIVE_RE.match(parte):
            raise Validacao("Caminho invalido.")
        partes.append(parte)

    base_abs = os.path.abspath(str(base))
    if not partes:
        return base_abs
    alvo = os.path.abspath(os.path.join(base_abs, *partes))
    if not esta_dentro(base_abs, alvo):
        raise Validacao("Caminho invalido.")
    return alvo


def caminho_logo(rel, logos_dir=None, raiz=None):
    """Resolve o caminho de uma logo sempre dentro da pasta de logos.

    Aceita ``logos/<arquivo>`` (relativo), ``<arquivo>`` relativo ou um
    caminho absoluto que esteja dentro de ``logos_dir``. Rejeita traversal
    (inclusive percent-encoded), caminhos absolutos externos, NUL e drives
    fora da pasta. Retorna "" quando o caminho nao e permitido.
    """
    texto = str(rel or "").strip()
    if not texto or "\x00" in texto:
        return ""
    base = os.path.abspath(str(logos_dir)) if logos_dir else os.path.join(
        str(raiz or constantes.RAIZ), "logos")
    base = os.path.abspath(base)
    texto = texto.replace("\\", "/")
    decodificado = _decodificar(texto)
    if "\x00" in decodificado:
        return ""
    if ".." in decodificado.split("/"):
        return ""
    eh_absoluto = (decodificado.startswith("/") or bool(_DRIVE_RE.match(decodificado))
                   or os.path.isabs(decodificado))
    if eh_absoluto:
        alvo = os.path.abspath(os.path.normpath(decodificado))
        if not esta_dentro(base, alvo):
            return ""
        return alvo
    partes = [p for p in decodificado.split("/") if p not in ("", ".")]
    if partes and partes[0].lower() == "logos":
        partes = partes[1:]
    if not partes:
        return ""
    try:
        alvo = safe_join(base, "/".join(partes))
    except (Validacao, ValueError):
        return ""
    if not esta_dentro(base, alvo):
        return ""
    return alvo


def caminho_relativo(base, alvo):
    """Retorna o caminho de `alvo` relativo a `base` (com '/').

    Levanta Validacao se `alvo` estiver fora de `base`.
    """
    base_abs = os.path.abspath(str(base))
    alvo_abs = os.path.abspath(str(alvo))
    if not esta_dentro(base_abs, alvo_abs):
        raise Validacao("Caminho fora da pasta base.")
    rel = os.path.relpath(alvo_abs, base_abs)
    return rel.replace("\\", "/")
