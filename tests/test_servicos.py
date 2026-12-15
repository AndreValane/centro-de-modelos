# -*- coding: utf-8 -*-
import base64
import json
import os
import zipfile

import pytest

import gerar_chaveiro
from conftest import PLUGIN_FAKE, b64, criar_modelo
from nucleo import estado as estado_nucleo, manifestos
from nucleo.erros import NaoEncontrado, Validacao
from servicos import arquivos, catalogo, estado as estado_servico, geracao, importacao
from servicos import logos, perfis


def test_catalogo_listar_obter_excluir(cfg):
    criar_modelo(cfg, "m1", estado_texto=json.dumps({"parametros": {"valor": "abc"},
                                                     "itens": [{"nome": "Ana"}]}))
    lista = catalogo.listar_modelos(cfg)
    assert len(lista) == 1
    item = lista[0]
    assert item["id"] == "m1"
    assert item["estado"]["parametros"]["valor"] == "abc"
    assert item["erro"] is None
    assert "_pasta" not in item
    assert catalogo.obter_manifesto(cfg, "m1")["id"] == "m1"


def test_catalogo_protege_chaveiro_e_remove_modelo(cfg):
    pasta_base = criar_modelo(cfg, "chaveiro_qr")
    with pytest.raises(Validacao) as info:
        catalogo.excluir_modelo(cfg, "chaveiro_qr")
    assert str(info.value) == "O modelo base Chaveiro QR não pode ser excluído."
    assert os.path.isdir(pasta_base)

    pasta = criar_modelo(cfg, "m_excluir")
    fora = os.path.join(cfg.raiz, "arquivo_externo.txt")
    with open(fora, "w", encoding="utf-8") as fh:
        fh.write("manter")
    res = catalogo.excluir_modelo(cfg, "m_excluir")
    assert res == {"ok": True, "id": "m_excluir"}
    assert not os.path.exists(pasta)
    assert os.path.isfile(fora)
    with pytest.raises(NaoEncontrado) as info:
        catalogo.excluir_modelo(cfg, "m_excluir")
    assert str(info.value) == "Modelo não encontrado."
    with pytest.raises(Validacao):
        catalogo.excluir_modelo(cfg, "id invalido")


def test_servico_perfis(cfg):
    dados = perfis.listar_perfis(cfg)
    assert dados["ok"] is True and dados["padrao"] == "abs_normal"
    assert [m["id"] for m in dados["materiais"]] == ["abs", "petg", "pla"]
    assert [q["id"] for q in dados["qualidades"]] == ["rapido", "normal", "qualidade"]
    assert [p["id"] for p in dados["perfis"]] == [
        "abs_rapido", "abs_normal", "abs_qualidade",
        "petg_rapido", "petg_normal", "petg_qualidade",
        "pla_rapido", "pla_normal", "pla_qualidade",
    ]
    assert all(p["id"] != "limpo" for p in dados["perfis"])
    assert perfis.obter_perfil(cfg, "abs_normal")["nome"] == "ABS — Normal"
    assert perfis.obter_perfil(cfg, "limpo")["id"] == "limpo"
    assert perfis.caminho_template(cfg, "limpo") is None
    template = perfis.caminho_template(cfg, "abs_normal")
    assert template and os.path.isfile(template) and template.endswith(".3mf")
    with pytest.raises(Validacao):
        perfis.obter_perfil(cfg, "../x")
    with pytest.raises(NaoEncontrado):
        perfis.obter_perfil(cfg, "nao_existe")
    with pytest.raises(NaoEncontrado):
        perfis.obter_perfil(cfg, "k2pro_abs_v2")


def test_servico_perfis_json_invalido_e_ignorado(cfg, capsys):
    pasta = os.path.join(cfg.perfis_dir, "materiais")
    with open(os.path.join(pasta, "quebrado.json"), "w", encoding="utf-8") as fh:
        fh.write("{invalido")
    with open(os.path.join(pasta, "mau.json"), "w", encoding="utf-8") as fh:
        json.dump({"id": "../fora", "nome": "Mau", "ajustes": {}}, fh)
    dados = perfis.listar_perfis(cfg)
    assert [m["id"] for m in dados["materiais"]] == ["abs", "petg", "pla"]
    assert len(dados["perfis"]) == 9
    assert "AVISO" in capsys.readouterr().out


def test_servico_logos(cfg):
    os.makedirs(cfg.logos_dir, exist_ok=True)
    res = logos.salvar_logo(cfg, {"nome": "../../Marca Teste.SVG",
                                  "conteudo": "data:image/svg+xml;base64," + b64("<svg/>")})
    assert res["ok"] and res["nome"] == "Marca_Teste.svg"
    assert res["caminho"] == "logos/Marca_Teste.svg"
    assert res["url"] == "/logos/Marca_Teste.svg"
    assert os.path.isfile(os.path.join(cfg.logos_dir, "Marca_Teste.svg"))
    assert not os.path.exists(os.path.join(cfg.raiz, "Marca_Teste.svg"))
    lista = logos.listar_logos(cfg)
    assert [x["nome"] for x in lista["logos"]] == ["Marca_Teste.svg"]
    with open(os.path.join(cfg.logos_dir, "ignorar.txt"), "w") as fh:
        fh.write("x")
    assert [x["nome"] for x in logos.listar_logos(cfg)["logos"]] == ["Marca_Teste.svg"]
    with pytest.raises(Validacao):
        logos.salvar_logo(cfg, {"nome": "x.exe", "conteudo": b64("abc")})
    with pytest.raises(Validacao):
        logos.salvar_logo(cfg, {"nome": "x.svg", "conteudo": ""})


def test_servico_logos_limite(cfg):
    cfg.limite_logo = 100
    with pytest.raises(Validacao) as info:
        logos.salvar_logo(cfg, {"nome": "grande.png", "conteudo": b64(b"x" * 101)})
    assert "grande" in str(info.value)
    res = logos.salvar_logo(cfg, {"nome": "ok.png", "conteudo": b64(b"x" * 100)})
    assert res["ok"]


def test_servico_arquivos_zip(cfg):
    os.makedirs(cfg.saida_dir, exist_ok=True)
    for nome in ("a.3mf", "b.3mf"):
        with open(os.path.join(cfg.saida_dir, nome), "wb") as fh:
            fh.write(b"conteudo-" + nome.encode())
    caminho, tamanho = arquivos.criar_zip(cfg, ["a.3mf", "b.3mf", "a.3mf", "nao_existe.3mf"])
    try:
        assert tamanho == os.path.getsize(caminho) and tamanho > 0
        with zipfile.ZipFile(caminho) as zf:
            assert sorted(zf.namelist()) == ["a.3mf", "b.3mf"]
            assert zf.read("a.3mf") == b"conteudo-a.3mf"
    finally:
        os.unlink(caminho)

    for invalidos in (["../a.3mf"], ["sub/a.3mf"], ["a\\b.3mf"], ["a.3mf", "../x"],
                      [123], []):
        with pytest.raises(Validacao) as info:
            arquivos.criar_zip(cfg, invalidos)
        assert str(info.value)
    with pytest.raises(Validacao) as info:
        arquivos.criar_zip(cfg, ["nao_existe.3mf"])
    assert "Nenhum arquivo encontrado" in str(info.value)
    with pytest.raises(Validacao) as info:
        arquivos.criar_zip(cfg, ["a.3mf", "../x.3mf"])
    assert "invalido" in str(info.value)


def test_servico_importacao_validacoes(cfg):
    with pytest.raises(Validacao) as info:
        importacao.importar(cfg, {"nome_arquivo": "", "conteudo": "x"})
    assert "Informe o nome" in str(info.value)
    with pytest.raises(Validacao):
        importacao.importar(cfg, {"nome_arquivo": "a.stl", "conteudo": ""})
    with pytest.raises(Validacao) as info:
        importacao.importar(cfg, {"nome_arquivo": "a.stl", "conteudo": "!!!!"})
    assert "base64" in str(info.value)
    cfg.limite_importacao = 10
    with pytest.raises(Validacao) as info:
        importacao.importar(cfg, {"nome_arquivo": "a.stl",
                                  "conteudo": base64.b64encode(b"x" * 100).decode()})
    assert "muito grande" in str(info.value)


def test_servico_estado_salvar(cfg):
    criar_modelo(cfg, "m_estado")
    res = estado_servico.salvar_estado_modelo(cfg, "m_estado",
                                             {"parametros": {"valor": "v"},
                                              "itens": [{"nome": "Ana"}]})
    assert res["ok"] is True
    assert res["estado"]["parametros"]["valor"] == "v"
    lido = estado_servico.carregar_estado_modelo(cfg, "m_estado")
    assert lido["itens"] == [{"nome": "Ana"}]


def test_servico_geracao_preview_gerar(cfg):
    criar_modelo(cfg, "m_gerar")
    prev = geracao.previsualizar(cfg, "m_gerar", {"valor": "z"}, {"nome": "Ana"})
    assert prev["eco_parametros"] == {"valor": "z"}
    assert prev["eco_item"] == {"nome": "Ana"}

    res = geracao.gerar_modelos(cfg, "m_gerar", {
        "parametros": {"valor": "p"},
        "itens": [{"nome": "Ana"}, {"nome": "Ana"}],
    })
    assert res["ok"] is True
    assert res["perfil"] == "abs_normal"
    assert res["perfil_nome"] == "ABS — Normal"
    assert res["erros"] == []
    assert [r["arquivo"] for r in res["resultados"]] == ["teste_Ana.3mf", "teste_Ana_2.3mf"]
    assert [r["indice"] for r in res["resultados"]] == [0, 1]
    assert res["resultados"][0]["url"] == "/saida/teste_Ana.3mf"
    assert res["resultados"][0]["perfil"] == "abs_normal"
    for r in res["resultados"]:
        assert os.path.isfile(os.path.join(cfg.saida_dir, r["arquivo"]))
        with open(os.path.join(cfg.saida_dir, r["arquivo"]), encoding="utf-8") as fh:
            dados_fake = json.loads(fh.read().split("fake-3mf:", 1)[1])
        assert dados_fake["t"] and os.path.isfile(dados_fake["t"])
        assert os.path.dirname(dados_fake["t"]) == cfg.perfis_cache_dir
    # estado salvo antes de gerar
    m = manifestos.obter_manifesto("m_gerar", modelos_dir=cfg.modelos_dir)
    salvo = estado_nucleo.carregar_estado(m, raiz=cfg.raiz, modelos_dir=cfg.modelos_dir)
    assert salvo["parametros"] == {"valor": "p"}
    assert len(salvo["itens"]) == 2

    # perfil limpo continua aceito internamente (template None)
    res_limpo = geracao.gerar_modelos(cfg, "m_gerar", {
        "parametros": {}, "itens": [{"nome": "Limpo"}], "perfil": "limpo"})
    assert res_limpo["ok"] is True and res_limpo["perfil"] == "limpo"
    assert res_limpo["perfil_nome"] == "Sem perfil (limpo)"
    with open(os.path.join(cfg.saida_dir, res_limpo["resultados"][0]["arquivo"]),
              encoding="utf-8") as fh:
        assert json.loads(fh.read().split("fake-3mf:", 1)[1])["t"] is None

    # apenas indice
    res2 = geracao.gerar_modelos(cfg, "m_gerar", {
        "parametros": {}, "itens": [{"nome": "A"}, {"nome": "B"}], "indice": 1})
    assert [r["indice"] for r in res2["resultados"]] == [1]

    with pytest.raises(Validacao) as info:
        geracao.gerar_modelos(cfg, "m_gerar", {"parametros": {}, "itens": []})
    assert str(info.value) == "Nenhum item para gerar."
    for perfil_invalido in ("nao_existe", "k2pro_abs_v2", "k2pro_abs_v1"):
        with pytest.raises(Validacao) as info:
            geracao.gerar_modelos(cfg, "m_gerar",
                                  {"itens": [{"nome": "A"}], "perfil": perfil_invalido})
        assert str(info.value).startswith("Perfil de impressão inválido:")
    with pytest.raises(Validacao) as info:
        geracao.gerar_modelos(cfg, "m_gerar", {"itens": [{"nome": "A"}], "indice": 5})
    assert "nao existe" in str(info.value)
    with pytest.raises(Validacao):
        geracao.gerar_modelos(cfg, "m_gerar", {"itens": [{"nome": "A"}], "indice": "x"})


def test_servico_geracao_erro_por_item(cfg):
    plugin = PLUGIN_FAKE.replace(
        'def gerar(parametros, item, dir_saida, caminho_template, nome_arquivo=None):',
        'def gerar(parametros, item, dir_saida, caminho_template, nome_arquivo=None):\n'
        '    if (item or {}).get("nome") == "ruim":\n'
        '        raise ValueError("falha proposital")')
    criar_modelo(cfg, "m_erro", plugin=plugin)
    res = geracao.gerar_modelos(cfg, "m_erro", {"parametros": {},
                                                "itens": [{"nome": "bom"}, {"nome": "ruim"}]})
    assert res["ok"] is False
    assert len(res["resultados"]) == 1
    assert res["erros"][0]["indice"] == 1
    assert res["erros"][0]["nome"] == "ruim"
    assert res["erros"][0]["erro"] == "falha proposital"
    assert res["erros"][0]["perfil"] == "abs_normal"


def test_cli_gerar_chaveiro_com_plugin_fake(cfg, capsys):
    criar_modelo(cfg, "chaveiro_qr",
                 estado_texto=json.dumps({"parametros": {"valor": "cli"},
                                          "itens": [{"nome": "Ana"}]}))
    gerar_chaveiro.main([], cfg=cfg)
    saida = capsys.readouterr().out
    assert "Perfil de impressao: abs_normal - ABS — Normal" in saida
    assert "chaveiro_Ana.3mf" not in saida  # prefixo do manifesto fake e 'teste'
    assert "teste_Ana.3mf" in saida
    assert os.path.isfile(os.path.join(cfg.saida_dir, "teste_Ana.3mf"))
    assert cfg.saida_dir == os.path.join(cfg.raiz, "saida")

    gerar_chaveiro.main(["--perfil", "limpo"], cfg=cfg)
    saida_limpo = capsys.readouterr().out
    assert "Perfil de impressao: limpo" in saida_limpo

    gerar_chaveiro.main(["--perfil", "pla_qualidade"], cfg=cfg)
    assert "Perfil de impressao: pla_qualidade - PLA — Qualidade" in capsys.readouterr().out


def test_cli_gerar_chaveiro_perfil_invalido(cfg):
    criar_modelo(cfg, "chaveiro_qr")
    for perfil in ("../mau", "k2pro_abs_v2"):
        with pytest.raises(SystemExit) as info:
            gerar_chaveiro.main(["--perfil", perfil], cfg=cfg)
        assert "Perfil de impressao invalido" in str(info.value)


def test_cli_gerar_chaveiro_erro_variante(cfg):
    plugin = PLUGIN_FAKE.replace(
        'def gerar(parametros, item, dir_saida, caminho_template, nome_arquivo=None):',
        'def gerar(parametros, item, dir_saida, caminho_template, nome_arquivo=None):\n'
        '    raise ValueError("erro cli")')
    criar_modelo(cfg, "chaveiro_qr", plugin=plugin,
                 estado_texto=json.dumps({"parametros": {}, "itens": [{"nome": "Ana"}]}))
    with pytest.raises(SystemExit) as info:
        gerar_chaveiro.main(["--perfil", "limpo"], cfg=cfg)
    assert "Erro na variante #1" in str(info.value)
    assert "erro cli" in str(info.value)
