# -*- coding: utf-8 -*-
"""Rotas de perfis de impressao."""
from servicos import perfis as perfis_servico

from ..respostas import json_resposta


def get_perfis(req):
    return json_resposta(200, perfis_servico.listar_perfis(req.cfg))


ROTAS = [
    ("GET", r"^/api/perfis$", get_perfis),
]
