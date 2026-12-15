# -*- coding: utf-8 -*-
"""Servico de estado de um modelo."""
from nucleo import estado as estado_nucleo

from . import catalogo


def salvar_estado_modelo(cfg, id_modelo, corpo):
    manifest = catalogo.obter_manifesto(cfg, id_modelo)
    estado = estado_nucleo.salvar_estado(manifest, {
        "parametros": (corpo or {}).get("parametros") or {},
        "itens": (corpo or {}).get("itens") or [],
    }, raiz=cfg.raiz, modelos_dir=cfg.modelos_dir)
    return {"ok": True, "estado": estado}


def carregar_estado_modelo(cfg, id_modelo):
    manifest = catalogo.obter_manifesto(cfg, id_modelo)
    return estado_nucleo.carregar_estado(manifest, raiz=cfg.raiz,
                                         modelos_dir=cfg.modelos_dir)
