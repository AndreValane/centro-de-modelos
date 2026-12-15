# -*- coding: utf-8 -*-
"""Servico de logos: listar, salvar (com limite e whitelist) e resolver."""
import base64
import os
import tempfile

from nucleo import caminhos
from nucleo.erros import NaoEncontrado, Validacao

EXT_LOGO = {".svg", ".png", ".jpg", ".jpeg", ".webp"}


def nome_logo_seguro(nome):
    nome = os.path.basename(str(nome or "logo").replace("\\", "/"))
    base, ext = os.path.splitext(nome)
    ext = ext.lower()
    if ext not in EXT_LOGO:
        raise Validacao("Formato de logo nao suportado (use SVG ou PNG).")
    base = caminhos.slug(base, "logo")
    return base + ext


# Alias historico usado por app.py.
_slug_arquivo_logo = nome_logo_seguro


def listar_logos(cfg):
    os.makedirs(cfg.logos_dir, exist_ok=True)
    logos = []
    for nome in sorted(os.listdir(cfg.logos_dir)):
        if os.path.splitext(nome)[1].lower() in EXT_LOGO:
            logos.append({"nome": nome, "url": "/logos/" + nome})
    return {"ok": True, "logos": logos}


def salvar_logo(cfg, corpo):
    corpo = corpo or {}
    nome = str(corpo.get("nome") or "logo.svg")
    conteudo = str(corpo.get("conteudo") or "")
    texto = conteudo.strip()
    if texto.lower().startswith("data:") and "," in texto:
        texto = texto.split(",", 1)[1]
    limite = int(cfg.limite_logo)
    # Estimativa antes de decodificar (4 chars base64 ~ 3 bytes).
    compacto = "".join(texto.split())
    if (len(compacto) // 4) * 3 > limite + 3:
        raise Validacao("Arquivo de logo muito grande (maximo de %.0f MB)."
                        % (limite / (1024.0 * 1024.0)))
    try:
        dados = base64.b64decode(texto, validate=False)
    except Exception as erro:
        raise Validacao("Conteudo da logo invalido.") from erro
    if not dados:
        raise Validacao("Arquivo de logo vazio.")
    if len(dados) > limite:
        raise Validacao("Arquivo de logo muito grande (maximo de %.0f MB)."
                        % (limite / (1024.0 * 1024.0)))
    arq = nome_logo_seguro(nome)
    os.makedirs(cfg.logos_dir, exist_ok=True)
    alvo = caminhos.safe_join(cfg.logos_dir, arq)
    # Escrita atomica no mesmo diretorio.
    fd, temporario = tempfile.mkstemp(prefix=".tmp_logo_", suffix=os.path.splitext(arq)[1],
                                      dir=cfg.logos_dir)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(dados)
        os.replace(temporario, alvo)
    except BaseException:
        try:
            os.unlink(temporario)
        except OSError:
            pass
        raise
    return {"ok": True, "nome": arq, "caminho": "logos/" + arq,
            "url": "/logos/" + arq}


def resolver_logo(cfg, rel):
    try:
        alvo = caminhos.safe_join(cfg.logos_dir, rel)
    except (Validacao, ValueError):
        raise NaoEncontrado("Arquivo nao encontrado.")
    if not os.path.isfile(alvo):
        raise NaoEncontrado("Arquivo nao encontrado.")
    return alvo
