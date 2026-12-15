# -*- coding: utf-8 -*-
"""Garante que o chaveiro QR funciona em um clone novo, sem dados.json."""
import os
import shutil

from servicos import catalogo, geracao
from servicos.config import Configuracao

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _copiar_chaveiro(raiz):
    origem = os.path.join(RAIZ, "modelos", "chaveiro_qr")
    destino = os.path.join(raiz, "modelos", "chaveiro_qr")
    os.makedirs(destino, exist_ok=True)
    for nome in ("modelo.json", "gerador.py"):
        shutil.copy2(os.path.join(origem, nome), os.path.join(destino, nome))


def test_chaveiro_sem_dados_json_usa_parametros_padrao(tmp_path):
    raiz = tmp_path / "gerador"
    _copiar_chaveiro(str(raiz))
    cfg = Configuracao(raiz=str(raiz))
    os.makedirs(cfg.saida_dir, exist_ok=True)

    modelos = catalogo.listar_modelos(cfg)
    assert len(modelos) == 1
    chaveiro = modelos[0]
    assert chaveiro["erro"] is None
    assert chaveiro["protegido"] is True
    assert chaveiro["estado"]["itens"] == []
    params = chaveiro["estado"]["parametros"]
    assert params["largura"] == 40
    assert params["altura"] == 57
    assert params["nome_mm"] == 7
    assert params["fonte"] == ""
    assert params["vazado_profundidade_mm"] == 0.8

    item = {"nome": "Ana", "qr": "https://exemplo.test/",
            "acabamento_nome": "vazado", "acabamento_logo": "vazado"}
    prev = geracao.previsualizar(cfg, "chaveiro_qr", params, item)
    assert prev["vista3d"]["tipo"] == "placa"
    assert any("vazado" in linha.lower() for linha in prev["info"])

    params_rapidos = dict(params, resolucao_px_por_mm=4)
    resposta = geracao.gerar_modelos(cfg, "chaveiro_qr", {
        "parametros": params_rapidos,
        "itens": [item],
        "perfil": "limpo",
    })
    assert resposta["ok"] is True
    assert resposta["erros"] == []
    assert len(resposta["resultados"]) == 1
    arquivo = os.path.join(cfg.saida_dir, resposta["resultados"][0]["arquivo"])
    assert os.path.isfile(arquivo)
    assert os.path.getsize(arquivo) > 0
