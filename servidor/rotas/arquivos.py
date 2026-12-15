# -*- coding: utf-8 -*-
"""Rotas de arquivos: interface web, download de saida e ZIP."""
from nucleo.erros import NaoEncontrado
from servicos import arquivos as arquivos_servico

from ..respostas import Resposta, arquivo_resposta


def get_index(req):
    try:
        alvo = arquivos_servico.resolver_estatico(req.cfg, "index.html")
    except NaoEncontrado:
        raise NaoEncontrado("Arquivo nao encontrado.")
    return arquivo_resposta(alvo)


def get_saida(req):
    rel = req.grupo(1)
    alvo = arquivos_servico.resolver_saida(req.cfg, rel)
    return arquivo_resposta(alvo, download=True)


def post_zip(req):
    corpo = req.ler_json()
    caminho, _tamanho = arquivos_servico.criar_zip(req.cfg, corpo.get("arquivos"))
    return Resposta(status=200, arquivo=caminho, content_type="application/zip",
                    headers={"Content-Disposition": 'attachment; filename="arquivos.zip"'},
                    limpar_arquivo=caminho)


def get_estatico(req):
    caminho = req.caminho
    rel = caminho.lstrip("/")
    if not rel:
        rel = "index.html"
    try:
        alvo = arquivos_servico.resolver_estatico(req.cfg, rel)
    except NaoEncontrado:
        raise NaoEncontrado("Rota nao encontrada: " + caminho)
    return arquivo_resposta(alvo)


ROTAS = [
    ("GET", r"^/$", get_index),
    ("GET", r"^/index\.html$", get_index),
    ("GET", r"^/saida/(.+)$", get_saida),
    ("POST", r"^/api/zip$", post_zip),
    # catch-all dos arquivos estaticos da interface (sempre por ultimo)
    ("GET", r"^/.+$", get_estatico),
]
