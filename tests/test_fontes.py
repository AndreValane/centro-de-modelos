# -*- coding: utf-8 -*-
import os
import shutil

import pytest
from PIL import ImageFont

from conftest import json_resposta, requisitar, rodar_servidor
from nucleo import fontes, imagem
from servicos.config import Configuracao


def _fonte_real():
    """Localiza uma fonte .ttf/.otf real e valida do sistema (ou None)."""
    for base in fontes.dirs_sistema():
        if not os.path.isdir(base):
            continue
        for raiz, _subdirs, nomes in os.walk(base):
            for nome in sorted(nomes):
                if os.path.splitext(nome)[1].lower() not in (".ttf", ".otf"):
                    continue
                caminho = os.path.join(raiz, nome)
                try:
                    ImageFont.truetype(caminho, 12)
                except Exception:
                    continue
                return caminho
    return None


@pytest.fixture
def fonte_real(tmp_path):
    caminho = _fonte_real()
    if not caminho:
        pytest.skip("nenhuma fonte real do sistema disponivel")
    return caminho


def test_api_fontes_formato_ordenacao_e_cache(tmp_path, monkeypatch, fonte_real):
    fontes_dir = tmp_path / "fontes"
    fontes_dir.mkdir()
    copia = fontes_dir / "zz_copia.ttf"
    shutil.copyfile(fonte_real, str(copia))
    # arquivo invalido na pasta permitida deve ser ignorado sem quebrar
    (fontes_dir / "quebrada.ttf").write_bytes(b"isto nao e uma fonte")
    externa = tmp_path / "externa.ttf"
    shutil.copyfile(fonte_real, str(externa))

    cfg = Configuracao(
        raiz=str(tmp_path / "raiz"),
        fontes_dir=str(fontes_dir),
        fontes_dirs_sistema=[],
        fontes_dirs_override=[],
    )
    fontes.limpar_cache_fontes()
    contagem = {"n": 0}
    original = fontes._nome_fonte

    def contar(caminho):
        contagem["n"] += 1
        return original(caminho)

    monkeypatch.setattr(fontes, "_nome_fonte", contar)

    with rodar_servidor(cfg) as (_srv, porta):
        st, _headers, corpo = requisitar(porta, "GET", "/api/fontes")
        dados = json_resposta(corpo)
        assert st == 200
        assert dados["ok"] is True
        assert set(dados.keys()) == {"ok", "padrao", "fontes"}
        assert isinstance(dados["fontes"], list) and len(dados["fontes"]) == 1
        item = dados["fontes"][0]
        assert set(item.keys()) == {"valor", "rotulo"}
        assert isinstance(item["valor"], str) and isinstance(item["rotulo"], str)
        assert item["rotulo"]
        assert os.path.normcase(item["valor"]) == os.path.normcase(
            str(copia).replace("\\", "/"))
        assert dados["padrao"] == item["valor"]
        assert os.path.isfile(dados["padrao"])
        rotulos = [f["rotulo"].casefold() for f in dados["fontes"]]
        assert rotulos == sorted(rotulos)
        chamadas = contagem["n"]
        assert chamadas >= 1

        # segunda chamada usa o cache (nao rele os nomes via Pillow)
        st2, _h2, corpo2 = requisitar(porta, "GET", "/api/fontes")
        assert st2 == 200
        assert json_resposta(corpo2) == dados
        assert contagem["n"] == chamadas

    # resolver_fonte: default vazio/auto, externo e traversal rejeitados
    assert os.path.normcase(fontes.resolver_fonte("", cfg)) == os.path.normcase(str(copia))
    assert os.path.normcase(fontes.resolver_fonte("auto", cfg)) == os.path.normcase(str(copia))
    assert fontes.resolver_fonte(str(externa), cfg) is None
    assert fontes.resolver_fonte(str(fontes_dir / ".." / "externa.ttf"), cfg) is None
    assert fontes.resolver_fonte(str(copia).replace(".ttf", ".ttf.txt"), cfg) is None
    assert fontes.resolver_fonte("zz_copia.ttf", cfg) is None
    # sem cfg, o arquivo de tmp tambem nao esta nos diretorios permitidos
    assert fontes.resolver_fonte(str(externa)) is None


def test_resolver_fonte_override_env_e_cfg(tmp_path, monkeypatch, fonte_real):
    permitida = tmp_path / "permitidas"
    permitida.mkdir()
    ok = permitida / "ok.ttf"
    shutil.copyfile(fonte_real, str(ok))
    externa = tmp_path / "fora.ttf"
    shutil.copyfile(fonte_real, str(externa))

    monkeypatch.setenv("CENTRO_MODELOS_FONTES_DIRS", str(permitida))
    fontes.limpar_cache_fontes()

    # com env override (sem cfg), o arquivo dentro do diretorio extra e aceito
    resolvido = fontes.resolver_fonte(str(ok))
    assert resolvido is not None
    assert os.path.normcase(resolvido) == os.path.normcase(str(ok))
    assert fontes.resolver_fonte(str(externa)) is None
    assert fontes.resolver_fonte(str(permitida / ".." / "fora.ttf")) is None

    # cfg com listas explicitas tem prioridade sobre o ambiente
    cfg = {
        "fontes_dir": str(tmp_path / "vazio"),
        "fontes_dirs_sistema": [],
        "fontes_dirs_override": [str(permitida)],
    }
    assert os.path.normcase(fontes.resolver_fonte("auto", cfg)) == os.path.normcase(str(ok))
    assert fontes.resolver_fonte(str(externa), cfg) is None

    cfg_sem = {
        "fontes_dir": str(tmp_path / "vazio"),
        "fontes_dirs_sistema": [],
        "fontes_dirs_override": [],
    }
    assert fontes.resolver_fonte("", cfg_sem) is None
    assert fontes.resolver_fonte(str(ok), cfg_sem) is None


def test_cache_fontes_invalida_quando_arquivo_muda(tmp_path, monkeypatch, fonte_real):
    fontes_dir = tmp_path / "fontes"
    fontes_dir.mkdir()
    copia = fontes_dir / "a.ttf"
    shutil.copyfile(fonte_real, str(copia))
    cfg = {
        "fontes_dir": str(fontes_dir),
        "fontes_dirs_sistema": [],
        "fontes_dirs_override": [],
    }
    fontes.limpar_cache_fontes()
    contagem = {"n": 0}
    original = fontes._nome_fonte

    def contar(caminho):
        contagem["n"] += 1
        return original(caminho)

    monkeypatch.setattr(fontes, "_nome_fonte", contar)
    lista1, padrao1 = fontes.listar_com_padrao(cfg)
    assert len(lista1) == 1 and padrao1
    n1 = contagem["n"]
    lista2, padrao2 = fontes.listar_com_padrao(cfg)
    assert lista2 == lista1 and padrao2 == padrao1
    assert contagem["n"] == n1

    # nova fonte (outro arquivo valido) invalida a assinatura do cache
    shutil.copyfile(fonte_real, str(fontes_dir / "b.ttf"))
    lista3, _padrao3 = fontes.listar_com_padrao(cfg)
    assert len(lista3) == 2
    assert contagem["n"] > n1


def test_carregar_fonte_rejeita_externo_e_usa_fallback_com_aviso(tmp_path, monkeypatch, fonte_real):
    permitida = tmp_path / "permitidas"
    permitida.mkdir()
    ok = permitida / "ok.ttf"
    shutil.copyfile(fonte_real, str(ok))
    externa = tmp_path / "externa.ttf"
    shutil.copyfile(fonte_real, str(externa))

    monkeypatch.setenv("CENTRO_MODELOS_FONTES_DIRS", str(permitida))
    monkeypatch.setattr(fontes, "dirs_sistema", lambda: [])
    monkeypatch.setattr(fontes.constantes, "RAIZ", str(tmp_path / "raiz_sem_fontes"))
    fontes.limpar_cache_fontes()

    # caminho externo arbitrario e rejeitado (nao e aberto) e cai no padrao
    avisos = []
    fonte = imagem.carregar_fonte({"fonte": str(externa)}, 20, avisos)
    assert fonte is not None
    assert hasattr(fonte, "getlength")
    assert avisos
    assert any("externa" in a for a in avisos)
    assert any(("permitid" in a or "nao encontrada" in a or "inválida" in a
                or "invalida" in a) for a in avisos)
    assert not any("usando %s" % os.path.normpath(str(externa)) in a for a in avisos)

    # fonte valida dentro do diretorio permitido carrega sem aviso
    avisos_ok = []
    fonte_ok = imagem.carregar_fonte({"fonte": str(ok)}, 20, avisos_ok)
    assert fonte_ok is not None and not avisos_ok

    # vazio/auto tambem carrega sem aviso
    avisos_auto = []
    assert imagem.carregar_fonte({"fonte": ""}, 20, avisos_auto) is not None
    assert not avisos_auto
