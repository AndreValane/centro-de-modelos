# -*- coding: utf-8 -*-
"""Constantes compartilhadas do nucleo (sem dependencias de outros modulos)."""
import os

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODELOS_DIR = os.path.join(RAIZ, "modelos")
PERFIS_DIR = os.path.join(RAIZ, "perfis")
PERFIL_LIMPO = "limpo"
PERFIL_PADRAO = "abs_normal"
