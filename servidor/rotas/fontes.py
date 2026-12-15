# -*- coding: utf-8 -*-
"""Rota de fontes disponiveis para o seletor de fonte."""
from servicos import fontes as fontes_servico

from ..respostas import json_resposta


def get_fontes(req):
    return json_resposta(200, fontes_servico.listar_fontes(req.cfg))


ROTAS = [
    ("GET", r"^/api/fontes$", get_fontes),
]
