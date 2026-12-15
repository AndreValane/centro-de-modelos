# -*- coding: utf-8 -*-
"""Servico de importacao de modelos STL/3MF."""
import base64

from nucleo.erros import ErroInterno, Validacao


def importar(cfg, corpo):
    corpo = corpo or {}
    nome_arquivo = str(corpo.get("nome_arquivo") or "").strip()
    nome = corpo.get("nome")
    conteudo = corpo.get("conteudo")
    if not nome_arquivo:
        raise Validacao("Informe o nome do arquivo (.stl ou .3mf).")
    if not isinstance(conteudo, str) or not conteudo.strip():
        raise Validacao("Arquivo vazio: envie o conteudo em base64.")
    texto = conteudo.strip()
    if texto.lower().startswith("data:") and "," in texto:
        texto = texto.split(",", 1)[1]
    texto = "".join(texto.split())  # tolera quebras de linha/espaços no base64
    if not texto:
        raise Validacao("Arquivo vazio: envie o conteudo em base64.")
    limite = int(cfg.limite_importacao)
    mb = limite / (1024.0 * 1024.0)
    # tamanho aproximado antes de decodificar (4 chars base64 ~ 3 bytes)
    if (len(texto) // 4) * 3 > limite + 3:
        raise Validacao("Arquivo muito grande (maximo de %.0f MB)." % mb)
    texto += "=" * (-len(texto) % 4)
    try:
        dados = base64.b64decode(texto, validate=True)
    except Exception as erro:
        raise Validacao("Conteudo do arquivo invalido (base64).") from erro
    if not dados:
        raise Validacao("Arquivo vazio.")
    if len(dados) > limite:
        raise Validacao("Arquivo muito grande (maximo de %.0f MB)." % mb)
    try:
        from nucleo import importar as imp
    except ImportError as erro:
        raise ErroInterno("Recurso de importacao indisponivel: %s" % erro) from erro
    try:
        return imp.importar_modelo(nome_arquivo, dados, nome_modelo=nome,
                                   modelos_dir=cfg.modelos_dir)
    except (ValueError, KeyError) as erro:
        raise Validacao(str(erro)) from erro


def atualizar_modelos_importados(cfg):
    from nucleo import importar as imp
    return imp.atualizar_modelos_importados(modelos_dir=cfg.modelos_dir)
