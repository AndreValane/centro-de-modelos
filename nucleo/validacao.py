# -*- coding: utf-8 -*-
"""Validacao estrutural de manifestos modelo.json."""
import os

from . import caminhos
from .erros import Validacao

TIPOS_CAMPO = ("texto", "numero", "checkbox", "select", "logo", "fonte")


def _validar_campos(manifesto, chave):
    if chave not in manifesto:
        return
    lista = manifesto.get(chave)
    if not isinstance(lista, list):
        raise Validacao("manifesto: '%s' deve ser uma lista de objetos." % chave)
    vistos = set()
    for indice, campo in enumerate(lista):
        if not isinstance(campo, dict):
            raise Validacao("manifesto: %s[%d] deve ser um objeto." % (chave, indice))
        fid = campo.get("id")
        if not isinstance(fid, str) or not caminhos.id_valido(fid):
            raise Validacao(
                "manifesto: %s[%d] tem id invalido: %r (use letras, numeros, '_' ou '-')."
                % (chave, indice, fid)
            )
        if fid in vistos:
            raise Validacao("manifesto: id repetido em '%s': %s" % (chave, fid))
        vistos.add(fid)
        tipo = campo.get("tipo")
        if tipo not in TIPOS_CAMPO:
            raise Validacao(
                "manifesto: campo '%s' em '%s' tem tipo invalido: %r (aceitos: %s)."
                % (fid, chave, tipo, ", ".join(TIPOS_CAMPO))
            )
        if tipo == "select":
            opcoes = campo.get("opcoes")
            if not isinstance(opcoes, list) or not opcoes:
                raise Validacao(
                    "manifesto: campo select '%s' em '%s' deve ter 'opcoes' como lista nao vazia."
                    % (fid, chave)
                )
            for j, opcao in enumerate(opcoes):
                if not isinstance(opcao, dict) or "valor" not in opcao:
                    raise Validacao(
                        "manifesto: opcao %d do campo select '%s' em '%s' deve ser um objeto com 'valor'."
                        % (j, fid, chave)
                    )


def validar_manifesto(manifesto, pasta=None):
    """Valida um dicionario de manifesto; levanta Validacao com mensagens claras."""
    if not isinstance(manifesto, dict):
        raise Validacao("manifesto: o conteudo deve ser um objeto JSON.")
    id_modelo = manifesto.get("id")
    if not isinstance(id_modelo, str) or not caminhos.id_valido(id_modelo):
        raise Validacao(
            "manifesto: id de modelo invalido: %r (use letras, numeros, '_' ou '-')."
            % (id_modelo,)
        )
    if pasta is not None:
        nome_pasta = os.path.basename(os.path.normpath(str(pasta)))
        if id_modelo != nome_pasta:
            raise Validacao(
                "manifesto: id '%s' difere do nome da pasta '%s'." % (id_modelo, nome_pasta)
            )
    for chave in ("nome", "descricao", "icone", "miniatura", "template",
                  "prefixo_arquivo", "estado"):
        if chave in manifesto and manifesto.get(chave) is not None:
            if not isinstance(manifesto.get(chave), str):
                raise Validacao("manifesto: '%s' deve ser texto." % chave)
    for chave in ("schema_modelo", "schema_importado"):
        if chave in manifesto and manifesto.get(chave) is not None:
            valor = manifesto.get(chave)
            if isinstance(valor, bool) or not isinstance(valor, int) or valor < 0:
                raise Validacao("manifesto: '%s' deve ser um inteiro nao negativo." % chave)
    _validar_campos(manifesto, "campos")
    _validar_campos(manifesto, "parametros")
    return manifesto
