# -*- coding: utf-8 -*-
"""Rotas de importacao de STL/3MF."""
from servicos import importacao as importacao_servico

from ..respostas import json_resposta


def post_importar(req):
    corpo = req.ler_json()
    return json_resposta(200, importacao_servico.importar(req.cfg, corpo))


ROTAS = [
    ("POST", r"^/api/importar$", post_importar),
]
