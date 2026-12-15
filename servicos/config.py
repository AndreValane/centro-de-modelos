# -*- coding: utf-8 -*-
"""Contexto de configuracao dos servicos (caminhos e limites)."""
import os
from dataclasses import dataclass
from typing import Optional

from nucleo import constantes

LIMITE_JSON = 90 * 1024 * 1024          # corpo JSON (comporta base64 de arquivo de ate 60 MB)
LIMITE_IMPORTACAO = 60 * 1024 * 1024    # bytes do arquivo STL/3MF enviado
LIMITE_LOGO = 10 * 1024 * 1024          # bytes decodificados da logo


@dataclass
class Configuracao:
    """Caminhos e limites usados pelos servicos (sem caminhos fixos internos).

    Todos os caminhos derivam de `raiz` quando nao informados explicitamente,
    permitindo testes com uma raiz temporaria.
    """

    raiz: str = constantes.RAIZ
    modelos_dir: Optional[str] = None
    perfis_dir: Optional[str] = None
    perfis_cache_dir: Optional[str] = None
    logos_dir: Optional[str] = None
    saida_dir: Optional[str] = None
    web_dir: Optional[str] = None
    fontes_dir: Optional[str] = None
    fontes_dirs_sistema: Optional[list] = None
    fontes_dirs_override: Optional[list] = None
    limite_json: int = LIMITE_JSON
    limite_importacao: int = LIMITE_IMPORTACAO
    limite_logo: int = LIMITE_LOGO

    def __post_init__(self):
        self.raiz = os.path.abspath(str(self.raiz))
        base = self.raiz
        if self.modelos_dir is None:
            self.modelos_dir = os.path.join(base, "modelos")
        if self.perfis_dir is None:
            self.perfis_dir = os.path.join(base, "perfis")
        if self.logos_dir is None:
            self.logos_dir = os.path.join(base, "logos")
        if self.saida_dir is None:
            self.saida_dir = os.path.join(base, "saida")
        self.saida_dir = os.path.abspath(str(self.saida_dir))
        if self.perfis_cache_dir is None:
            self.perfis_cache_dir = os.path.join(self.saida_dir, ".cache_perfis")
        if self.web_dir is None:
            self.web_dir = os.path.join(base, "web")
        if self.fontes_dir is None:
            self.fontes_dir = os.path.join(base, "fontes")
        self.modelos_dir = os.path.abspath(str(self.modelos_dir))
        self.perfis_dir = os.path.abspath(str(self.perfis_dir))
        self.perfis_cache_dir = os.path.abspath(str(self.perfis_cache_dir))
        self.logos_dir = os.path.abspath(str(self.logos_dir))
        self.web_dir = os.path.abspath(str(self.web_dir))
        self.fontes_dir = os.path.abspath(str(self.fontes_dir))
        # None = usa padroes do SO / variavel de ambiente; lista (mesmo vazia)
        # permite configurar diretorios alternativos em testes.
        if self.fontes_dirs_sistema is not None:
            if isinstance(self.fontes_dirs_sistema, str):
                self.fontes_dirs_sistema = [self.fontes_dirs_sistema]
            self.fontes_dirs_sistema = [
                os.path.abspath(str(d)) for d in self.fontes_dirs_sistema if str(d).strip()
            ]
        if self.fontes_dirs_override is not None:
            if isinstance(self.fontes_dirs_override, str):
                self.fontes_dirs_override = [self.fontes_dirs_override]
            self.fontes_dirs_override = [
                os.path.abspath(str(d)) for d in self.fontes_dirs_override if str(d).strip()
            ]
        self.limite_json = int(self.limite_json)
        self.limite_importacao = int(self.limite_importacao)
        self.limite_logo = int(self.limite_logo)


def configuracao_padrao():
    return Configuracao()
