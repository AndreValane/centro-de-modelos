# -*- coding: utf-8 -*-
"""Rotas de modelos: galeria, estado, preview, gerar e excluir."""
from servicos import catalogo, estado as estado_servico, geracao

from ..respostas import json_resposta


def get_modelos(req):
    return json_resposta(200, {"ok": True, "modelos": catalogo.listar_modelos(req.cfg)})


def post_estado(req):
    id_modelo = req.grupo(1)
    corpo = req.ler_json()
    return json_resposta(200, estado_servico.salvar_estado_modelo(req.cfg, id_modelo, corpo))


def post_preview(req):
    id_modelo = req.grupo(1)
    corpo = req.ler_json()
    preview = geracao.previsualizar(req.cfg, id_modelo, corpo.get("parametros") or {},
                                    corpo.get("item") or {})
    return json_resposta(200, {"ok": True, "preview": preview})


def post_gerar(req):
    id_modelo = req.grupo(1)
    corpo = req.ler_json()
    return json_resposta(200, geracao.gerar_modelos(req.cfg, id_modelo, corpo))


def delete_modelo(req):
    id_modelo = req.grupo(1)
    return json_resposta(200, catalogo.excluir_modelo(req.cfg, id_modelo))


ROTAS = [
    ("GET", r"^/api/modelos$", get_modelos),
    ("POST", r"^/api/modelos/([A-Za-z0-9_-]+)/estado$", post_estado),
    ("POST", r"^/api/modelos/([A-Za-z0-9_-]+)/preview$", post_preview),
    ("POST", r"^/api/modelos/([A-Za-z0-9_-]+)/gerar$", post_gerar),
    ("DELETE", r"^/api/modelos/([A-Za-z0-9_-]+)$", delete_modelo),
    # qualquer outro id/caminho invalido cai na validacao do servico (400 "Modelo inválido.")
    ("DELETE", r"^/api/modelos/(.+)$", delete_modelo),
]
