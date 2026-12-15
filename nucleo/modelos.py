# -*- coding: utf-8 -*-
"""Fachada de compatibilidade do registro de modelos, perfis e estado.

As implementacoes vivem em modulos menores do pacote `nucleo`
(caminhos, perfis, manifestos, validacao, plugins, estado). Todos os nomes
publicos historicos continuam exportados aqui; os wrappers usam os valores
atuais de RAIZ/MODELOS_DIR/PERFIS_DIR (permitindo monkeypatch em testes).
"""
from . import estado as _estado
from . import manifestos as _manifestos
from . import perfis as _perfis
from . import plugins as _plugins
from .caminhos import id_valido as _id_valido, slug
from .constantes import MODELOS_DIR, PERFIL_PADRAO, PERFIS_DIR, RAIZ
from .estado import normalizar_estado
from .estado import normalizar_estado as _normalizar_estado


def listar_perfis():
    return _perfis.listar_perfis(perfis_dir=PERFIS_DIR)


def obter_perfil(id_perfil):
    return _perfis.obter_perfil(id_perfil, perfis_dir=PERFIS_DIR)


def caminho_perfil_template(id_perfil):
    return _perfis.caminho_perfil_template(id_perfil, perfis_dir=PERFIS_DIR)


def listar_manifestos():
    return _manifestos.listar_manifestos(modelos_dir=MODELOS_DIR)


def obter_manifesto(id_modelo):
    return _manifestos.obter_manifesto(id_modelo, modelos_dir=MODELOS_DIR)


def carregar_plugin(id_modelo=None, manifest=None):
    return _plugins.carregar_plugin(id_modelo=id_modelo, manifest=manifest,
                                    modelos_dir=MODELOS_DIR)


def _pasta_modelo(manifest):
    return _manifestos.pasta_modelo(manifest, modelos_dir=MODELOS_DIR)


def caminho_estado(manifest):
    return _estado.caminho_estado(manifest, raiz=RAIZ, modelos_dir=MODELOS_DIR)


def carregar_estado(manifest):
    return _estado.carregar_estado(manifest, raiz=RAIZ, modelos_dir=MODELOS_DIR)


def salvar_estado(manifest, estado):
    return _estado.salvar_estado(manifest, estado, raiz=RAIZ, modelos_dir=MODELOS_DIR)


def _candidatos_estado_legado(manifest, caminho):
    return _estado._candidatos_estado_legado(manifest, caminho, raiz=RAIZ,
                                             modelos_dir=MODELOS_DIR)


def nomes_arquivos(manifest, itens):
    return _manifestos.nomes_arquivos(manifest, itens)


def caminho_template(manifest):
    return _manifestos.caminho_template(manifest, raiz=RAIZ)


__all__ = [
    "RAIZ", "MODELOS_DIR", "PERFIS_DIR", "PERFIL_PADRAO",
    "slug", "_id_valido",
    "listar_perfis", "obter_perfil", "caminho_perfil_template",
    "listar_manifestos", "obter_manifesto", "carregar_plugin",
    "caminho_estado", "carregar_estado", "salvar_estado",
    "nomes_arquivos", "caminho_template",
    "normalizar_estado", "_normalizar_estado",
    "_pasta_modelo", "_candidatos_estado_legado",
]
