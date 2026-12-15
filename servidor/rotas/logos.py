# -*- coding: utf-8 -*-
"""Rotas de logos: listagem, upload e servico de arquivos."""
import os

from nucleo.erros import NaoEncontrado
from servicos import logos as logos_servico

from ..respostas import arquivo_resposta, json_resposta


def get_logos_api(req):
    return json_resposta(200, logos_servico.listar_logos(req.cfg))


def post_logo(req):
    corpo = req.ler_json()
    return json_resposta(200, logos_servico.salvar_logo(req.cfg, corpo))


def get_logo_arquivo(req):
    rel = req.grupo(1)
    try:
        alvo = logos_servico.resolver_logo(req.cfg, rel)
    except NaoEncontrado:
        raise NaoEncontrado("Arquivo nao encontrado.")
    headers = {}
    if os.path.splitext(alvo)[1].lower() == ".svg":
        headers["Content-Security-Policy"] = "sandbox"
    return arquivo_resposta(alvo, headers=headers)


ROTAS = [
    ("GET", r"^/api/logos$", get_logos_api),
    ("POST", r"^/api/logos$", post_logo),
    ("GET", r"^/logos/(.+)$", get_logo_arquivo),
]
