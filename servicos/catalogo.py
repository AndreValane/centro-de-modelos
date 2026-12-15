# -*- coding: utf-8 -*-
"""Catalogo de modelos: listar, obter e excluir (com protecao do modelo base)."""
import os
import shutil

from nucleo import cache as cache_nucleo
from nucleo import caminhos, estado, manifestos, plugins
from nucleo.erros import NaoEncontrado, Validacao

MODELO_BASE = "chaveiro_qr"


def listar_modelos(cfg):
    """Lista manifestos sem chaves privadas, com estado carregado."""
    saida = []
    for manifest in manifestos.listar_manifestos(modelos_dir=cfg.modelos_dir):
        item = {k: v for k, v in manifest.items() if not k.startswith("_")}
        try:
            item["estado"] = estado.carregar_estado(manifest, raiz=cfg.raiz,
                                                    modelos_dir=cfg.modelos_dir)
            item["erro"] = None
        except Exception as erro:
            item["estado"] = {"parametros": {}, "itens": []}
            item["erro"] = str(erro)
        saida.append(item)
    return saida


def obter_manifesto(cfg, id_modelo):
    return manifestos.obter_manifesto(id_modelo, modelos_dir=cfg.modelos_dir)


def excluir_modelo(cfg, id_modelo):
    """Exclui modelos/<id>/ (somente a pasta do modelo) e libera caches."""
    if id_modelo == MODELO_BASE:
        raise Validacao("O modelo base Chaveiro QR não pode ser excluído.")
    if not caminhos.id_valido(id_modelo):
        raise Validacao("Modelo inválido.")
    try:
        pasta = caminhos.safe_join(cfg.modelos_dir, id_modelo)
    except (Validacao, ValueError):
        raise Validacao("Modelo inválido.")
    if os.path.normcase(os.path.abspath(pasta)) == os.path.normcase(os.path.abspath(cfg.modelos_dir)):
        raise Validacao("Modelo inválido.")
    if not os.path.isdir(pasta):
        raise NaoEncontrado("Modelo não encontrado.")
    try:
        manifest = manifestos.obter_manifesto(id_modelo, modelos_dir=cfg.modelos_dir)
    except Exception:
        manifest = None
    if isinstance(manifest, dict) and manifest.get("protegido") is True:
        raise Validacao("Este modelo é protegido e não pode ser excluído.")
    lock = estado.obter_lock(pasta)
    with lock:
        if not os.path.isdir(pasta):
            raise NaoEncontrado("Modelo não encontrado.")
        shutil.rmtree(pasta)
    # libera modulos e caches de malha do modelo excluido
    plugins.invalidar_cache_plugins(pasta)
    cache_nucleo.invalidar_caminho(pasta)
    return {"ok": True, "id": id_modelo}
