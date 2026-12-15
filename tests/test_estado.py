# -*- coding: utf-8 -*-
import json
import os
import threading

import pytest

from conftest import PLUGIN_COM_HOOKS, criar_modelo
from nucleo import estado, manifestos
from nucleo.erros import Validacao
from servicos.config import Configuracao


def test_caminho_estado_padrao_e_legado_importado(cfg):
    criar_modelo(cfg, "m1")
    m = manifestos.obter_manifesto("m1", modelos_dir=cfg.modelos_dir)
    assert estado.caminho_estado(m) == os.path.join(cfg.modelos_dir, "m1", "dados.json")

    m["estado"] = "modelos/m1/dados.json"
    assert estado.caminho_estado(m) == os.path.join(cfg.modelos_dir, "m1", "dados.json")

    m["estado"] = "sub/estado.json"
    assert estado.caminho_estado(m) == os.path.join(cfg.modelos_dir, "m1", "sub", "estado.json")


def test_caminho_estado_mapeia_legado_mesmo_com_modelos_dir_alternativo(tmp_path):
    raiz = tmp_path / "raiz"
    modelos_dir = tmp_path / "outra_pasta" / "modelos"
    cfg = Configuracao(raiz=str(raiz), modelos_dir=str(modelos_dir))
    criar_modelo(cfg, "imp")
    m = manifestos.obter_manifesto("imp", modelos_dir=cfg.modelos_dir)
    m["estado"] = "modelos/imp/dados.json"
    assert estado.caminho_estado(m, raiz=cfg.raiz) == os.path.join(cfg.modelos_dir, "imp", "dados.json")


@pytest.mark.parametrize("rel", [
    "../fora.json",
    "sub/../../fora.json",
    "/etc/estado.json",
    "C:/temp/estado.json",
    "C:\\temp\\estado.json",
])
def test_caminho_estado_rejeita_escape(cfg, rel):
    criar_modelo(cfg, "m2")
    m = manifestos.obter_manifesto("m2", modelos_dir=cfg.modelos_dir)
    m["estado"] = rel
    with pytest.raises(Validacao):
        estado.caminho_estado(m)


def test_salvar_e_carregar_atomico_e_hooks(cfg):
    criar_modelo(cfg, "hooks", plugin=PLUGIN_COM_HOOKS)
    m = manifestos.obter_manifesto("hooks", modelos_dir=cfg.modelos_dir)
    salvo = estado.salvar_estado(m, {"parametros": {"a": 1}, "itens": [{"nome": "Ana"}]},
                                 raiz=cfg.raiz, modelos_dir=cfg.modelos_dir)
    assert salvo == {"parametros": {"a": 1}, "itens": [{"nome": "Ana"}]}
    carregado = estado.carregar_estado(m, raiz=cfg.raiz, modelos_dir=cfg.modelos_dir)
    assert carregado["parametros"]["salvo_por_hook"] is True
    assert carregado["parametros"]["lido_por_hook"] is True
    assert carregado["itens"] == [{"nome": "Ana"}]
    # sem temporarios sobrando
    nomes = os.listdir(os.path.join(cfg.modelos_dir, "hooks"))
    assert not [n for n in nomes if n.startswith(".tmp_")]


def test_salvar_concorrente_nao_corrompe(cfg):
    criar_modelo(cfg, "conc")
    m = manifestos.obter_manifesto("conc", modelos_dir=cfg.modelos_dir)
    erros = []

    def escritor(n):
        try:
            for i in range(15):
                estado.salvar_estado(
                    m,
                    {"parametros": {"thread": n, "iter": i}, "itens": [{"n": n, "i": i}]},
                    raiz=cfg.raiz, modelos_dir=cfg.modelos_dir)
        except Exception as exc:  # pragma: no cover
            erros.append(exc)

    def leitor():
        try:
            for _ in range(60):
                dados = estado.carregar_estado(m, raiz=cfg.raiz, modelos_dir=cfg.modelos_dir)
                assert isinstance(dados, dict)
                assert "parametros" in dados and "itens" in dados
        except Exception as exc:  # pragma: no cover
            erros.append(exc)

    threads = [threading.Thread(target=escritor, args=(i,)) for i in range(6)]
    threads += [threading.Thread(target=leitor) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert erros == []
    caminho = os.path.join(cfg.modelos_dir, "conc", "dados.json")
    with open(caminho, encoding="utf-8") as fh:
        final = json.load(fh)
    assert "parametros" in final and "itens" in final
    nomes = os.listdir(os.path.join(cfg.modelos_dir, "conc"))
    assert not [n for n in nomes if n.startswith(".tmp_")]


def test_migracao_legada_chaveiro_na_raiz(cfg):
    criar_modelo(cfg, "chaveiro_qr")
    legado = {"largura": 40, "altura": 50, "variantes": [{"nome": "Ana"}, {"nome": "Bia"}]}
    with open(os.path.join(cfg.raiz, "variantes_backup_v1.json"), "w", encoding="utf-8") as fh:
        json.dump(legado, fh)
    m = manifestos.obter_manifesto("chaveiro_qr", modelos_dir=cfg.modelos_dir)
    dados = estado.carregar_estado(m, raiz=cfg.raiz, modelos_dir=cfg.modelos_dir)
    assert dados["parametros"]["largura"] == 40
    assert dados["parametros"]["altura"] == 50
    assert dados["itens"] == [{"nome": "Ana"}, {"nome": "Bia"}]
    caminho = os.path.join(cfg.modelos_dir, "chaveiro_qr", "dados.json")
    assert os.path.isfile(caminho)
    with open(caminho, encoding="utf-8") as fh:
        salvo = json.load(fh)
    assert salvo["parametros"]["largura"] == 40
    assert salvo["itens"] == [{"nome": "Ana"}, {"nome": "Bia"}]


def test_outro_modelo_nao_usa_backup_do_chaveiro(cfg):
    criar_modelo(cfg, "outro")
    with open(os.path.join(cfg.raiz, "variantes_backup_v1.json"), "w", encoding="utf-8") as fh:
        json.dump({"variantes": [{"nome": "X"}]}, fh)
    m = manifestos.obter_manifesto("outro", modelos_dir=cfg.modelos_dir)
    dados = estado.carregar_estado(m, raiz=cfg.raiz, modelos_dir=cfg.modelos_dir)
    # o default documentado no manifesto ("valor": "x") e mesclado
    assert dados == {"parametros": {"valor": "x"}, "itens": []}


def test_carregar_estado_mescla_defaults_do_manifesto_sem_sobrescrever(cfg):
    criar_modelo(cfg, "m_def", manifest_extra={
        "parametros_padrao": {"largura": 40, "altura": 57, "vazado_profundidade_mm": 0.8},
        "parametros": [
            {"id": "largura", "rotulo": "Largura", "tipo": "numero", "default": 40},
            {"id": "vazado_profundidade_mm", "rotulo": "Profundidade", "tipo": "numero",
             "min": 0.2, "max": 5, "passo": 0.1, "default": 0.8, "padrao": 0.8},
            {"id": "fonte", "rotulo": "Fonte", "tipo": "fonte", "default": "", "padrao": ""},
        ],
    })
    m = manifestos.obter_manifesto("m_def", modelos_dir=cfg.modelos_dir)
    # sem dados.json: todos os defaults do manifesto estao presentes
    dados = estado.carregar_estado(m, raiz=cfg.raiz, modelos_dir=cfg.modelos_dir)
    assert dados["parametros"]["largura"] == 40
    assert dados["parametros"]["altura"] == 57
    assert dados["parametros"]["vazado_profundidade_mm"] == 0.8
    assert dados["parametros"]["fonte"] == ""
    assert dados["itens"] == []

    # dados.json antigo sem o novo parametro: mescla defaults sem sobrescrever salvos
    caminho = os.path.join(cfg.modelos_dir, "m_def", "dados.json")
    antigo = {"parametros": {"largura": 60, "altura": 70},
              "itens": [{"nome": "Ana"}]}
    texto = json.dumps(antigo, ensure_ascii=False, indent=2) + "\n"
    with open(caminho, "w", encoding="utf-8") as fh:
        fh.write(texto)
    dados = estado.carregar_estado(m, raiz=cfg.raiz, modelos_dir=cfg.modelos_dir)
    assert dados["parametros"]["largura"] == 60
    assert dados["parametros"]["altura"] == 70
    assert dados["parametros"]["vazado_profundidade_mm"] == 0.8
    assert dados["parametros"]["fonte"] == ""
    assert dados["itens"] == [{"nome": "Ana"}]
    # carregar nao grava em disco so para mesclar defaults
    with open(caminho, encoding="utf-8") as fh:
        assert fh.read() == texto
