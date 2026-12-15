# -*- coding: utf-8 -*-
"""Contrato/validacao do manifesto modelo.json (reexporta nucleo.validacao).

Tipos de campo aceitos em `campos` e `parametros`:
    texto, numero, checkbox, select, logo, fonte

Campos/parametros com tipo "fonte" sao renderizados como seletor de fontes
alimentado por GET /api/fontes (e o valor enviado e um caminho resolvido por
nucleo.fontes.resolver_fonte).
"""
from .validacao import TIPOS_CAMPO, validar_manifesto

__all__ = ["TIPOS_CAMPO", "validar_manifesto"]
