# -*- coding: utf-8 -*-
"""Excecoes de dominio usadas pelos servicos e pelo nucleo.

As classes mantem compatibilidade com ValueError/KeyError onde o contrato
antigo dependia desses tipos, mas imprimem sempre a mensagem sem aspas.
"""


class ErroDominio(Exception):
    """Base de erros de dominio (mapeados para HTTP/JSON no servidor)."""

    def __init__(self, mensagem=""):
        self.mensagem = str(mensagem)
        super().__init__(self.mensagem)

    def __str__(self):
        return self.mensagem


class Validacao(ErroDominio, ValueError):
    """Dados de entrada invalidos (HTTP 400)."""


class NaoEncontrado(ErroDominio, KeyError):
    """Recurso inexistente (HTTP 404)."""


class Conflito(ErroDominio):
    """Operacao conflita com o estado atual (HTTP 409)."""


class AcessoNegado(ErroDominio):
    """Requisicao recusada por politica de seguranca (HTTP 403)."""


class HostInvalido(AcessoNegado):
    """Cabecalho Host ausente ou fora da lista permitida."""


class OrigemInvalida(AcessoNegado):
    """Cabecalho Origin de outra origem."""


class TipoMidiaInvalido(ErroDominio):
    """Content-Type incompativel com o endpoint (HTTP 415)."""


class PluginInvalido(ErroDominio, ValueError):
    """Plugin (gerador.py) invalido ou incompleto."""


class ErroInterno(ErroDominio):
    """Falha interna inesperada (HTTP 500)."""
