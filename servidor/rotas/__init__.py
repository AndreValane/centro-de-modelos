# -*- coding: utf-8 -*-
"""Tabela central de rotas: (metodo, regex compilada, view)."""
import re

from . import arquivos, fontes, importacao, logos, modelos, perfis

# Rotas com catch-all estatico (arquivos) ficam por ultimo.
_MODULOS = (modelos, perfis, logos, importacao, fontes, arquivos)

ROTAS = []
for _modulo in _MODULOS:
    for _metodo, _padrao, _view in getattr(_modulo, "ROTAS", ()):
        ROTAS.append((_metodo, re.compile(_padrao), _view))

__all__ = ["ROTAS"]
