# -*- coding: utf-8 -*-
"""Mapeamento centralizado de erros de dominio para HTTP/JSON."""
from nucleo.erros import (
    Conflito,
    ErroDominio,
    ErroInterno,
    HostInvalido,
    NaoEncontrado,
    OrigemInvalida,
    PluginInvalido,
    TipoMidiaInvalido,
    Validacao,
)

from .respostas import erro_resposta


def status_para_erro(erro):
    if isinstance(erro, (HostInvalido, OrigemInvalida)):
        return 403
    if isinstance(erro, TipoMidiaInvalido):
        return 415
    if isinstance(erro, PluginInvalido):
        return 500
    if isinstance(erro, Validacao):
        return 400
    if isinstance(erro, NaoEncontrado):
        return 404
    if isinstance(erro, Conflito):
        return 409
    if isinstance(erro, ErroInterno):
        return 500
    if isinstance(erro, ErroDominio):
        return 400
    return 500


def resposta_erro(erro):
    return erro_resposta(status_para_erro(erro), erro)
