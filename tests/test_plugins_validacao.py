# -*- coding: utf-8 -*-
import json
import os

import pytest

from conftest import criar_modelo
from nucleo import caminhos, manifestos, plugins, validacao
from nucleo.erros import PluginInvalido, Validacao


def _tocar_mtime(caminho, delta_ns=1_000_000_000):
    st = os.stat(caminho)
    os.utime(caminho, ns=(st.st_atime_ns, st.st_mtime_ns + delta_ns))


def test_cache_plugin_nao_recarrega_sem_mudanca(cfg):
    criar_modelo(cfg, "plug1")
    m = manifestos.obter_manifesto("plug1", modelos_dir=cfg.modelos_dir)
    p1 = plugins.carregar_plugin(manifest=m, modelos_dir=cfg.modelos_dir)
    p2 = plugins.carregar_plugin(manifest=m, modelos_dir=cfg.modelos_dir)
    assert p1 is p2
    assert callable(p1.visualizar) and callable(p1.gerar)


def test_cache_plugin_recarrega_apos_alterar_arquivo(cfg):
    pasta = criar_modelo(cfg, "plug2")
    m = manifestos.obter_manifesto("plug2", modelos_dir=cfg.modelos_dir)
    p1 = plugins.carregar_plugin(manifest=m, modelos_dir=cfg.modelos_dir)
    assert p1.visualizar({}, {})["info"] == ["fake:"]

    arq = os.path.join(pasta, "gerador.py")
    with open(arq, encoding="utf-8") as fh:
        codigo = fh.read()
    with open(arq, "w", encoding="utf-8") as fh:
        fh.write(codigo.replace('"info": ["fake:"', '"info": ["fake_v2:"'))
    _tocar_mtime(arq)

    p2 = plugins.carregar_plugin(manifest=m, modelos_dir=cfg.modelos_dir)
    assert p2 is not p1
    assert p2.visualizar({}, {})["info"] == ["fake_v2:"]
    assert plugins.carregar_plugin(manifest=m, modelos_dir=cfg.modelos_dir) is p2


def test_plugin_sem_funcoes_obrigatorias(cfg):
    criar_modelo(cfg, "plug_ruim", plugin="def visualizar(p, i):\n    return {}\n")
    m = manifestos.obter_manifesto("plug_ruim", modelos_dir=cfg.modelos_dir)
    with pytest.raises(PluginInvalido) as info:
        plugins.carregar_plugin(manifest=m, modelos_dir=cfg.modelos_dir)
    assert "gerar" in str(info.value)


def test_plugin_com_funcao_nao_chamavel(cfg):
    criar_modelo(cfg, "plug_ruim2",
                 plugin="gerar = 1\ndef visualizar(p, i):\n    return {}\n")
    m = manifestos.obter_manifesto("plug_ruim2", modelos_dir=cfg.modelos_dir)
    with pytest.raises(PluginInvalido):
        plugins.carregar_plugin(manifest=m, modelos_dir=cfg.modelos_dir)


def test_plugin_sem_gerador_py(cfg):
    criar_modelo(cfg, "plug_sem")
    os.unlink(os.path.join(cfg.modelos_dir, "plug_sem", "gerador.py"))
    m = manifestos.obter_manifesto("plug_sem", modelos_dir=cfg.modelos_dir)
    with pytest.raises(FileNotFoundError):
        plugins.carregar_plugin(manifest=m, modelos_dir=cfg.modelos_dir)


def test_validar_manifestos_reais():
    raiz = caminhos.os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    pasta_modelos = os.path.join(raiz, "modelos")
    for nome in os.listdir(pasta_modelos):
        arq = os.path.join(pasta_modelos, nome, "modelo.json")
        if os.path.isfile(arq):
            with open(arq, encoding="utf-8-sig") as fh:
                m = json.load(fh)
            validacao.validar_manifesto(m, pasta=os.path.join(pasta_modelos, nome))


def _manifesto_valido():
    return {
        "id": "ok",
        "nome": "Ok",
        "campos": [{"id": "nome", "rotulo": "Nome", "tipo": "texto"}],
        "parametros": [{"id": "modo", "rotulo": "Modo", "tipo": "select",
                        "opcoes": [{"valor": "a", "rotulo": "A"}]}],
    }


def test_validar_manifesto_invalido():
    with pytest.raises(Validacao):
        validacao.validar_manifesto([])
    m = _manifesto_valido()
    m["id"] = "../x"
    with pytest.raises(Validacao):
        validacao.validar_manifesto(m)
    m = _manifesto_valido()
    with pytest.raises(Validacao):
        validacao.validar_manifesto(m, pasta="/tmp/outra_pasta")
    m = _manifesto_valido()
    m["campos"] = {"a": 1}
    with pytest.raises(Validacao):
        validacao.validar_manifesto(m)
    m = _manifesto_valido()
    m["campos"] = ["x"]
    with pytest.raises(Validacao):
        validacao.validar_manifesto(m)
    m = _manifesto_valido()
    m["campos"] = [{"id": "x", "tipo": "texto"}, {"id": "x", "tipo": "texto"}]
    with pytest.raises(Validacao) as info:
        validacao.validar_manifesto(m)
    assert "repetido" in str(info.value)
    m = _manifesto_valido()
    m["campos"] = [{"id": "x", "tipo": "desconhecido"}]
    with pytest.raises(Validacao):
        validacao.validar_manifesto(m)
    m = _manifesto_valido()
    m["parametros"] = [{"id": "modo", "tipo": "select"}]
    with pytest.raises(Validacao):
        validacao.validar_manifesto(m)


def test_listar_manifestos_preenche_defaults_e_ignora_invalido(cfg):
    criar_modelo(cfg, "sem_caps", manifest_extra={"motor": None, "layout": None})
    # remove schema_modelo para testar default
    arq = os.path.join(cfg.modelos_dir, "sem_caps", "modelo.json")
    with open(arq, encoding="utf-8") as fh:
        m = json.load(fh)
    m.pop("schema_modelo", None)
    m.pop("motor", None)
    m.pop("layout", None)
    with open(arq, "w", encoding="utf-8") as fh:
        json.dump(m, fh)
    # modelo com manifesto invalido e ignorado
    pasta_ruim = os.path.join(cfg.modelos_dir, "ruim")
    os.makedirs(pasta_ruim)
    with open(os.path.join(pasta_ruim, "modelo.json"), "w", encoding="utf-8") as fh:
        json.dump({"id": "id_errado", "campos": []}, fh)
    lista = manifestos.listar_manifestos(modelos_dir=cfg.modelos_dir)
    assert [x["id"] for x in lista] == ["sem_caps"]
    item = lista[0]
    assert item["schema_modelo"] == 1
    assert item["motor"] == "placa"
    assert item["layout"] == "fixo"
    assert item["_pasta"] == os.path.join(cfg.modelos_dir, "sem_caps")
