# -*- coding: utf-8 -*-
"""Contrato e registry de plugins (modelos/<id>/gerador.py).

Contrato obrigatorio:
    visualizar(parametros: dict, item: dict) -> dict
    gerar(parametros, item, dir_saida, caminho_template, nome_arquivo=None) -> dict

Hooks opcionais de estado:
    carregar_estado(caminho: str) -> dict
    salvar_estado(caminho: str, estado: dict) -> None

Os modulos ficam em cache por (caminho absoluto, mtime_ns, tamanho) e sao
recarregados automaticamente quando o arquivo muda.
"""
import importlib.util
import os
import re
import sys
import threading
from typing import Optional, Protocol, runtime_checkable

from . import constantes, manifestos
from .erros import PluginInvalido


@runtime_checkable
class Plugin(Protocol):
    """Contrato de um gerador.py de modelo."""

    def visualizar(self, parametros: dict, item: dict) -> dict: ...

    def gerar(self, parametros, item, dir_saida, caminho_template,
              nome_arquivo: Optional[str] = None) -> dict: ...


@runtime_checkable
class PluginComEstado(Protocol):
    """Hooks opcionais de estado que um plugin pode implementar."""

    def carregar_estado(self, caminho: str) -> dict: ...

    def salvar_estado(self, caminho: str, estado: dict) -> None: ...


# caminho_absoluto -> ((caminho_absoluto, mtime_ns, tamanho), modulo)
_CACHE = {}
_CACHE_LOCK = threading.RLock()


def _nome_modulo(manifest, caminho):
    base = re.sub(r"[^A-Za-z0-9_]", "_", str(manifest.get("id") or "plugin"))
    return "modelo_plugin_%s" % base


def _validar_modulo(mod, caminho):
    faltando = [nome for nome in ("visualizar", "gerar")
                if not callable(getattr(mod, nome, None))]
    if faltando:
        raise PluginInvalido(
            "Plugin invalido (%s): funcoes obrigatorias ausentes ou nao chamaveis: %s"
            % (caminho, ", ".join(faltando))
        )
    return mod


def carregar_plugin(id_modelo=None, manifest=None, modelos_dir=None):
    """Carrega (e cacheia) o gerador.py do modelo.

    O modulo so e reexecutado quando o caminho/mtime/tamanho do arquivo muda.
    Valida que visualizar e gerar existem e sao chamaveis.
    """
    if manifest is None:
        manifest = manifestos.obter_manifesto(id_modelo, modelos_dir=modelos_dir)
    pasta = manifestos.pasta_modelo(manifest, modelos_dir=modelos_dir)
    arq = os.path.abspath(os.path.join(pasta, "gerador.py"))
    if not os.path.isfile(arq):
        raise FileNotFoundError("Plugin sem gerador.py: %s" % arq)
    if constantes.RAIZ not in sys.path:
        sys.path.insert(0, constantes.RAIZ)

    with _CACHE_LOCK:
        try:
            st = os.stat(arq)
        except OSError as erro:
            raise FileNotFoundError("Plugin sem gerador.py: %s (%s)" % (arq, erro)) from erro
        assinatura = (arq, st.st_mtime_ns, st.st_size)
        entrada = _CACHE.get(arq)
        if entrada is not None and entrada[0] == assinatura:
            return entrada[1]

        spec = importlib.util.spec_from_file_location(_nome_modulo(manifest, arq), arq)
        if spec is None or spec.loader is None:
            raise PluginInvalido("Nao foi possivel carregar o plugin: %s" % arq)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _validar_modulo(mod, arq)
        _CACHE[arq] = (assinatura, mod)
        return mod


def invalidar_cache_plugins(prefixo=None):
    """Remove do cache os plugins sob o caminho/prefixo informado (ou todos)."""
    with _CACHE_LOCK:
        if prefixo is None:
            total = len(_CACHE)
            _CACHE.clear()
            return total
        alvo = os.path.normcase(os.path.abspath(str(prefixo))).rstrip("\\/")
        removidos = 0
        for chave in list(_CACHE.keys()):
            normal = os.path.normcase(os.path.abspath(chave))
            if normal == alvo or normal.startswith(alvo + os.sep):
                _CACHE.pop(chave, None)
                removidos += 1
        return removidos


def limpar_cache_plugins():
    return invalidar_cache_plugins(None)

