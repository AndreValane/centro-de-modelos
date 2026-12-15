# -*- coding: utf-8 -*-
"""Fachada de perfis de impressao (estrutura materiais/qualidades + regras).

As implementacoes puras vivem em `nucleo.perfis_impressao`. O perfil "limpo"
continua aceito internamente (template None), mas nao aparece em listar_perfis.
"""
import os

from . import caminhos, constantes
from . import perfis_impressao as pi
from .erros import Validacao


def listar_perfis(perfis_dir=None):
    """Lista os perfis combinados (material_qualidade) na ordem do catalogo."""
    return pi.listar_catalogo_publico(perfis_dir)["perfis"]


def listar_catalogo(perfis_dir=None):
    """Catalogo publico completo: materiais, qualidades e perfis."""
    return pi.listar_catalogo_publico(perfis_dir)


def obter_perfil(id_perfil, perfis_dir=None):
    """Retorna o perfil combinado (ou o perfil interno 'limpo')."""
    pid = str(id_perfil or "").strip()
    if pid == pi.PERFIL_LIMPO:
        return dict(pi.PERFIL_LIMPO_INFO)
    if not caminhos.id_valido(pid):
        raise Validacao("id de perfil invalido: %r" % (id_perfil,))
    definicao = pi.obter_definicao(pid, perfis_dir)
    return dict(definicao["perfil"])


def caminho_perfil_template(id_perfil, perfis_dir=None, cache_dir=None, contexto=None):
    """Caminho do template 3MF do perfil (neutro por padrao); None para 'limpo'."""
    pid = str(id_perfil or "").strip()
    perfil = obter_perfil(pid, perfis_dir=perfis_dir)
    if perfil["id"] == pi.PERFIL_LIMPO:
        return None
    base = os.path.abspath(str(perfis_dir or constantes.PERFIS_DIR))
    if not cache_dir:
        cache_dir = os.path.join(os.path.dirname(base), "saida", pi._CACHE_DIR_PADRAO)
    return pi.gerar_template_cache(base, cache_dir, perfil["id"], contexto or {})


__all__ = [
    "listar_perfis",
    "listar_catalogo",
    "obter_perfil",
    "caminho_perfil_template",
]
