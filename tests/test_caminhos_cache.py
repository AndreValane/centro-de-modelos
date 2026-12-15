# -*- coding: utf-8 -*-
import os

import pytest

from nucleo import cache as cache_mod
from nucleo import caminhos
from nucleo.erros import Validacao


def test_slug_e_ids():
    assert caminhos.slug("Chaveiro QR — Ana") == "Chaveiro_QR_Ana"
    assert caminhos.slug("  ", "padrao") == "padrao"
    assert caminhos.id_valido("modelo_1-A")
    assert not caminhos.id_valido("../x")
    assert not caminhos.id_valido("a/b")
    assert not caminhos.id_valido(None)
    with pytest.raises(Validacao):
        caminhos.validar_id("..")


def test_safe_join_valido(tmp_path):
    base = tmp_path / "base"
    base.mkdir()
    assert caminhos.safe_join(str(base), "a.txt") == os.path.join(str(base), "a.txt")
    assert caminhos.safe_join(str(base), "sub/a.txt") == os.path.join(str(base), "sub", "a.txt")
    assert caminhos.safe_join(str(base), "a%20b.svg") == os.path.join(str(base), "a b.svg")


@pytest.mark.parametrize("rel", [
    "../fora.txt",
    "..\\fora.txt",
    "%2e%2e/fora.txt",
    "%2E%2E%2Ffora.txt",
    "%252e%252e/fora.txt",
    "./../fora.txt",
    "/etc/passwd",
    "C:/Windows/win.ini",
    "C:\\Windows\\win.ini",
    "//servidor/share/x",
    "a/../../fora.txt",
    "a\x00b",
    "..",
    "a\\b.txt",
])
def test_safe_join_rejeita_escape(tmp_path, rel):
    base = tmp_path / "base"
    base.mkdir()
    with pytest.raises(Validacao):
        caminhos.safe_join(str(base), rel)


def test_safe_join_nao_sai_por_symlink(tmp_path):
    base = tmp_path / "base"
    fora = tmp_path / "fora"
    base.mkdir()
    fora.mkdir()
    (fora / "segredo.txt").write_text("x", encoding="utf-8")
    alvo = base / "link"
    try:
        os.symlink(str(fora), str(alvo), target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlink indisponivel")
    with pytest.raises(Validacao):
        caminhos.safe_join(str(base), "link/segredo.txt")


def test_caminho_relativo(tmp_path):
    base = tmp_path / "base"
    base.mkdir()
    alvo = base / "sub" / "x.txt"
    assert caminhos.caminho_relativo(str(base), str(alvo)) == "sub/x.txt"
    with pytest.raises(Validacao):
        caminhos.caminho_relativo(str(base), str(tmp_path / "outro.txt"))


def test_cache_lru_evicao_e_thread_safety():
    c = cache_mod.CacheLRU(maxsize=3)
    c.put("a", 1)
    c.put("b", 2)
    c.put("c", 3)
    assert c.get("a") == 1  # a vira o mais recente
    c.put("d", 4)
    assert c.get("b") is None
    assert c.get("a") == 1 and c.get("d") == 4
    assert len(c) == 3
    c.put("a", 10)
    assert c.get("a") == 10
    assert c.pop("nao_existe", "padrao") == "padrao"
    c.clear()
    assert len(c) == 0

    import threading
    erros = []

    def trabalhador(n):
        try:
            for i in range(200):
                c.put(("k", n, i), i)
                c.get(("k", n, i))
                assert len(c) <= 3
        except Exception as exc:  # pragma: no cover
            erros.append(exc)

    threads = [threading.Thread(target=trabalhador, args=(i,)) for i in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert erros == []


def test_cache_invalida_por_prefixo(tmp_path):
    modelo = tmp_path / "modelos" / "m1"
    outro = tmp_path / "modelos" / "m2"
    c = cache_mod.CacheLRU(maxsize=10)
    c.put((str(modelo / "base.stl"), 1, 2), "m1-stl")
    c.put((str(modelo / "base.stl"), 3, 4, 100.0), "m1-faces")
    c.put((str(outro / "base.stl"), 1, 2), "m2-stl")
    removidas = c.invalidar_prefixo(str(modelo))
    assert removidas == 2
    assert c.get((str(outro / "base.stl"), 1, 2)) == "m2-stl"
    assert c.get((str(modelo / "base.stl"), 1, 2)) is None


def test_cache_global_registrada_invalida(tmp_path):
    c = cache_mod.registrar_cache(cache_mod.CacheLRU(maxsize=4))
    try:
        alvo = tmp_path / "modelo_x" / "base.stl"
        c.put((str(alvo), 1, 2), "v")
        assert cache_mod.invalidar_caminho(tmp_path / "modelo_x") == 1
        assert len(c) == 0
    finally:
        cache_mod._CACHES.remove(c)


def test_importado_invalidar_cache_caminho(tmp_path):
    from nucleo import importado
    pasta = tmp_path / "modelo_cache_teste"
    chave = (str(pasta / "base.stl"), 123, 456)
    importado._CACHE.put(chave, object())
    importado.invalidar_cache_caminho(str(pasta))
    assert importado._CACHE.get(chave) is None
