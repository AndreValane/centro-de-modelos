# -*- coding: utf-8 -*-
"""Servico de fontes disponiveis (GET /api/fontes)."""
from nucleo import fontes as fontes_nucleo


def listar_fontes(cfg):
    """Resposta da API: {ok, padrao, fontes:[{valor, rotulo}]}."""
    fontes, padrao = fontes_nucleo.listar_com_padrao(cfg)
    return {"ok": True, "padrao": padrao, "fontes": fontes}
