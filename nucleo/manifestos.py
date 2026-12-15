# -*- coding: utf-8 -*-
"""Leitura e validacao de manifestos modelos/<id>/modelo.json."""
import json
import os

from . import caminhos, constantes
from .erros import NaoEncontrado, Validacao
from .validacao import validar_manifesto


def pasta_modelo(manifest, modelos_dir=None):
    """Pasta absoluta do modelo (usa _pasta quando presente)."""
    pasta = manifest.get("_pasta") if isinstance(manifest, dict) else None
    if pasta:
        return os.path.abspath(str(pasta))
    base = os.path.abspath(str(modelos_dir or constantes.MODELOS_DIR))
    id_modelo = manifest.get("id") if isinstance(manifest, dict) else None
    if not caminhos.id_valido(id_modelo):
        raise Validacao("id de modelo invalido: %r" % (id_modelo,))
    return os.path.join(base, id_modelo)


def listar_manifestos(modelos_dir=None):
    """Le todos os modelos/modelo.json da pasta modelos/.

    Preenche os defaults de capacidade (schema_modelo, motor, layout) para
    manifestos antigos, sem alterar os arquivos, e valida o manifesto.
    Modelos com manifesto invalido sao ignorados com AVISO.
    """
    base = os.path.abspath(str(modelos_dir or constantes.MODELOS_DIR))
    modelos = []
    if not os.path.isdir(base):
        return modelos
    for nome_dir in sorted(os.listdir(base)):
        pasta = os.path.join(base, nome_dir)
        arq = os.path.join(pasta, "modelo.json")
        if not os.path.isfile(arq):
            continue
        try:
            with open(arq, encoding="utf-8-sig") as fh:
                m = json.load(fh)
        except Exception as erro:
            print("AVISO: modelo.json invalido em %s (%s)" % (arq, erro))
            continue
        if not isinstance(m, dict):
            print("AVISO: modelo.json invalido em %s (conteudo nao e objeto)" % arq)
            continue
        m.setdefault("id", nome_dir)
        m.setdefault("schema_modelo", 1)
        if not m.get("motor"):
            m["motor"] = "malha" if os.path.isfile(os.path.join(pasta, "base.stl")) else "placa"
        if not m.get("layout"):
            m["layout"] = "flexivel" if m.get("motor") == "malha" else "fixo"
        m["_pasta"] = pasta
        try:
            validar_manifesto(m, pasta=pasta)
        except Validacao as erro:
            print("AVISO: manifesto invalido em %s (%s)" % (arq, erro))
            continue
        modelos.append(m)
    return modelos


def obter_manifesto(id_modelo, modelos_dir=None):
    if not caminhos.id_valido(id_modelo):
        raise Validacao("id de modelo invalido: %r" % (id_modelo,))
    for m in listar_manifestos(modelos_dir=modelos_dir):
        if m.get("id") == id_modelo:
            return m
    raise NaoEncontrado("Modelo nao encontrado: %s" % id_modelo)


def nomes_arquivos(manifest, itens):
    """Calcula nomes .3mf unicos (prefixo_Nome.3mf, prefixo_Nome_2.3mf, ...)."""
    prefixo = manifest.get("prefixo_arquivo") or manifest.get("id") or "modelo"
    usados = set()
    nomes = []
    for item in itens:
        if not isinstance(item, dict):
            item = {}
        base_txt = item.get("arquivo") or item.get("nome") or manifest.get("nome") or prefixo
        base = "%s_%s" % (prefixo, caminhos.slug(base_txt, prefixo))
        nome = base + ".3mf"
        n = 2
        while nome.lower() in usados:
            nome = "%s_%d.3mf" % (base, n)
            n += 1
        usados.add(nome.lower())
        nomes.append(nome)
    return nomes


def caminho_template(manifest, raiz=None):
    t = manifest.get("template") or "template.3mf"
    if os.path.isabs(t):
        return t
    return os.path.join(raiz or constantes.RAIZ, t)
