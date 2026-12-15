# -*- coding: utf-8 -*-
"""Servico de perfis de impressao (material x qualidade + regras por peca)."""
import os

from nucleo import perfis as perfis_nucleo
from nucleo import perfis_impressao as pi
from nucleo.constantes import PERFIL_PADRAO


def _cache_dir(cfg):
    cache = getattr(cfg, "perfis_cache_dir", None)
    if cache:
        return cache
    return os.path.join(cfg.saida_dir, pi._CACHE_DIR_PADRAO)


def listar_perfis(cfg):
    catalogo = pi.listar_catalogo_publico(cfg.perfis_dir)
    return {
        "ok": True,
        "padrao": PERFIL_PADRAO,
        "materiais": catalogo["materiais"],
        "qualidades": catalogo["qualidades"],
        "perfis": catalogo["perfis"],
    }


def obter_perfil(cfg, id_perfil):
    return perfis_nucleo.obter_perfil(id_perfil, perfis_dir=cfg.perfis_dir)


def caminho_template(cfg, id_perfil):
    """Template neutro (contexto vazio) do perfil; None para 'limpo'."""
    return perfis_nucleo.caminho_perfil_template(
        id_perfil, perfis_dir=cfg.perfis_dir, cache_dir=_cache_dir(cfg), contexto={})


def template_para_geracao(cfg, id_perfil, contexto=None):
    """Template 3MF final do perfil para o contexto da peca; None para 'limpo'."""
    pid = str(id_perfil or "").strip()
    perfil = perfis_nucleo.obter_perfil(pid, perfis_dir=cfg.perfis_dir)
    if perfil["id"] == pi.PERFIL_LIMPO:
        return None
    return pi.gerar_template_cache(
        cfg.perfis_dir, _cache_dir(cfg), perfil["id"], contexto or {})
