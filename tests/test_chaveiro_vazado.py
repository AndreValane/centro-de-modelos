# -*- coding: utf-8 -*-
import base64
import io
import importlib.util
import os
import re
import zipfile

import numpy as np
import pytest
import trimesh
from PIL import Image

from nucleo import fontes, malha as malha_mod, preview

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GERADOR = os.path.join(RAIZ, "modelos", "chaveiro_qr", "gerador.py")


def _carregar_gerador():
    spec = importlib.util.spec_from_file_location("chaveiro_gerador_testes", GERADOR)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def gerador():
    return _carregar_gerador()


def _params():
    return {
        "largura": 40,
        "altura": 57,
        "espessura": 4,
        "raio_canto": 4,
        "corte_x": 10,
        "corte_y": 17,
        "raio_chanfro": 4,
        "furo_diam": 5,
        "furo_x": 6,
        "furo_y": 6,
        "qr_mm": 14,
        "qr_y": "auto",
        "logo_mm": 10,
        "logo_y": 40,
        "nome_mm": 6,
        "nome_y": 48,
        "nome_largura_max": 30,
        "nome_espacamento": 1.05,
        "fonte": "",
        "espelhar_base": True,
        "resolucao_px_por_mm": 4,
    }


def _item_nome(**extra):
    item = {
        "nome": "Ana",
        "qr": "https://exemplo.test/",
        "logo": "",
        "incluir_nome": True,
        "incluir_logo": False,
        "incluir_qr": True,
        "acabamento_nome": "filamento",
        "acabamento_logo": "filamento",
    }
    item.update(extra)
    return item


def _item_logo(**extra):
    item = {
        "nome": "",
        "qr": "",
        "logo": "logos/instagram.svg",
        "incluir_nome": False,
        "incluir_logo": True,
        "incluir_qr": False,
        "acabamento_nome": "filamento",
        "acabamento_logo": "filamento",
    }
    item.update(extra)
    return item


def _pinturas_3mf(caminho):
    with zipfile.ZipFile(caminho) as zf:
        xml = zf.read("3D/3dmodel.model").decode("utf-8")
    vertices = re.findall(r"<vertex\s", xml)
    triangulos = re.findall(r"<triangle\s", xml)
    pinturas = re.findall(r'paint_color="([^"]+)"', xml)
    return len(vertices), len(triangulos), pinturas


def _malha_3mf(caminho):
    with zipfile.ZipFile(caminho) as zf:
        xml = zf.read("3D/3dmodel.model").decode("utf-8")
    verts = re.findall(r'<vertex x="([^"]+)" y="([^"]+)" z="([^"]+)"/>', xml)
    tris = re.findall(
        r'<triangle v1="(\d+)" v2="(\d+)" v3="(\d+)" paint_color="([^"]+)"/>', xml)
    V = np.array([[float(a), float(b), float(c)] for a, b, c in verts], dtype=float)
    F = np.array([[int(a), int(b), int(c)] for a, b, c, _p in tris], dtype=int)
    pinturas = [p for *_abc, p in tris]
    return V, F, pinturas


def _decodificar_png(data_url):
    bruto = data_url.split(",", 1)[1]
    return np.array(Image.open(io.BytesIO(base64.b64decode(bruto))).convert("RGBA"))


def test_normalizar_acabamento_tolerante(gerador):
    assert gerador._normalizar_item({"acabamento_nome": "vazado"})["acabamento_nome"] == "vazado"
    assert gerador._normalizar_item({"acabamento_nome": "VAZADA"})["acabamento_nome"] == "vazado"
    assert gerador._normalizar_item({"acabamento_logo": "desconhecido"})["acabamento_logo"] == "filamento"
    assert gerador._normalizar_item({})["acabamento_nome"] == "filamento"
    assert gerador._normalizar_item({})["acabamento_logo"] == "filamento"


def test_chaveiro_filamento_padrao_continua_igual(gerador):
    p = _params()
    item = _item_nome()
    (placa, topo, base, _outline, _hole, avisos,
     rebaixo, profundidade) = gerador._desenhar(p, item, 4)
    assert placa.any() and topo.any() and base.any()
    assert not rebaixo.any() and profundidade == 0.0
    assert not any("vazado" in a for a in avisos)

    (p2, t2, b2, _o2, _h2, _a2, reb2, prof2) = gerador._desenhar(
        p, _item_nome(acabamento_nome="filamento", acabamento_logo="filamento"), 4)
    assert np.array_equal(placa, p2)
    assert np.array_equal(topo, t2)
    assert np.array_equal(base, b2)
    assert not reb2.any() and prof2 == 0.0

    # ausente/desconhecido equivale a filamento
    (p3, t3, b3, _o3, _h3, _a3, reb3, prof3) = gerador._desenhar(
        p, _item_nome(acabamento_nome="ilol"), 4)
    assert np.array_equal(placa, p3)
    assert np.array_equal(base, b3)
    assert not reb3.any() and prof3 == 0.0
    assert any(x.startswith("Nome") for x in gerador.visualizar(p, item)["info"])
    assert not any("(vazado)" in x for x in gerador.visualizar(p, item)["info"])


def test_chaveiro_nome_vazado_gera_rebaixo_sem_furar_placa(gerador):
    p = _params()
    item_fil = _item_nome(acabamento_nome="filamento")
    item_vaz = _item_nome(acabamento_nome="vazado")
    (placa_fil, topo_fil, base_fil, _o, _h, _af,
     reb_fil, prof_fil) = gerador._desenhar(p, item_fil, 4)
    (placa_vaz, topo_vaz, base_vaz, _o2, _h2, _av,
     reb_vaz, prof_vaz) = gerador._desenhar(p, item_vaz, 4)

    # a placa continua inteira (sem furo passante) e o QR do topo fica intacto
    assert np.array_equal(placa_vaz, placa_fil)
    assert np.array_equal(topo_vaz, topo_fil)
    assert topo_vaz.any()
    assert not reb_fil.any() and prof_fil == 0.0

    # o rebaixo cobre exatamente a regiao do nome e nao pinta base
    assert reb_vaz.any()
    assert prof_vaz == pytest.approx(0.8)
    assert np.array_equal(reb_vaz, base_fil & placa_fil)
    assert base_vaz.sum() == 0
    assert not (base_vaz & reb_vaz).any()
    assert not (reb_vaz & ~placa_vaz).any()

    # sem o antigo aviso de QR cortado pelo recorte vazado
    prev = gerador.visualizar(p, item_vaz)
    assert not any("QR foi cortada pelo recorte vazado" in a for a in prev["avisos"])
    info = "\n".join(prev["info"])
    assert "(vazado 0,8 mm — rebaixo)" in info
    assert "Acabamento do nome: vazado (rebaixo raso de 0,8 mm; não atravessa a placa)" in info
    assert "recorte passante" not in info
    assert prev["frente"] and prev["verso"] and prev["vista3d"]["tipo"] == "placa"

    # compatibilidade de desenhar(): 5 campos
    compat = gerador.desenhar(p, item_vaz, 4)
    assert len(compat) == 5
    assert np.array_equal(compat[0], placa_vaz)
    assert np.array_equal(compat[2], base_vaz)


def test_chaveiro_preview_e_textura_mostram_rebaixo_sutil(gerador):
    p = _params()
    item = _item_nome(acabamento_nome="vazado")
    placa, topo, base, _o, _h, _a, reb, _prof = gerador._desenhar(p, item, 4)
    assert reb.any() and base.sum() == 0

    verso_sem = preview.preview_verso(placa, base)
    assert preview.preview_verso(placa, base, rebaixo=None) == verso_sem
    verso_com = preview.preview_verso(placa, base, rebaixo=reb)
    assert verso_com != verso_sem

    arr_sem = _decodificar_png(verso_sem)
    arr_com = _decodificar_png(verso_com)
    assert not np.array_equal(arr_sem, arr_com)
    # preview_verso desfaz o espelhamento do rebaixo/base
    mascara_verso = reb[:, ::-1] & placa
    ys, xs = np.nonzero(mascara_verso)
    assert len(ys) > 0
    cores = arr_com[ys, xs, :3]
    assert np.all(cores == np.array(preview.COR_REBAIXO, dtype=np.uint8))
    assert tuple(preview.COR_REBAIXO) != preview.COR_TINTA
    # continua sendo um cinza proximo da placa (sutil)
    assert all(abs(a - b) <= 32 for a, b in zip(preview.COR_REBAIXO, preview.COR_PLACA))

    # textura 3D da base (sem desfazer o espelhamento)
    textura_sem = preview.textura_base_data_url(placa, base)
    textura_com = preview.textura_base_data_url(placa, base, rebaixo=reb)
    assert textura_com != textura_sem
    arr_tb = _decodificar_png(textura_com)
    ys, xs = np.nonzero(reb & placa)
    assert len(ys) > 0
    assert np.all(arr_tb[ys, xs, :3] == np.array(preview.COR_REBAIXO, dtype=np.uint8))

    # frente e textura do topo nao mudam
    assert preview.preview_frente(placa, topo) == gerador.visualizar(p, item)["frente"]
    vista = gerador.visualizar(p, item)["vista3d"]
    assert preview.textura_topo_data_url(placa, topo) == vista["textura_topo"]
    assert vista["textura_base"] == textura_com


def test_chaveiro_logo_vazada_gera_rebaixo_e_aceita_logo_relativa(gerador):
    p = _params()
    item_fil = _item_logo(acabamento_logo="filamento")
    item_vaz = _item_logo(acabamento_logo="vazado")
    (placa_fil, topo_fil, base_fil, _o, _h, av_fil,
     reb_fil, prof_fil) = gerador._desenhar(p, item_fil, 4)
    (placa_vaz, topo_vaz, base_vaz, _o2, _h2, av_vaz,
     reb_vaz, prof_vaz) = gerador._desenhar(p, item_vaz, 4)
    assert not any("fora da pasta de logos" in a for a in av_fil)
    assert base_fil.any() and not topo_fil.any()
    assert np.array_equal(placa_vaz, placa_fil)
    assert not reb_fil.any() and prof_fil == 0.0
    assert base_vaz.sum() == 0
    assert reb_vaz.any() and prof_vaz == pytest.approx(0.8)
    assert np.array_equal(reb_vaz, base_fil & placa_fil)
    assert not (topo_vaz & reb_vaz).any()

    prev = gerador.visualizar(p, item_vaz)
    info = "\n".join(prev["info"])
    assert "(vazado 0,8 mm — rebaixo)" in info
    assert "Acabamento da logo: vazado (rebaixo raso de 0,8 mm; não atravessa a placa)" in info


def test_chaveiro_nome_e_logo_vazados_juntos(gerador):
    p = _params()
    item = _item_nome(acabamento_nome="vazado", incluir_logo=True,
                      logo="logos/instagram.svg", logo_y=20,
                      acabamento_logo="vazado")
    item["qr"] = ""
    item["incluir_qr"] = False
    placa, topo, base, _o, _h, _a, reb, prof = gerador._desenhar(p, item, 4)
    assert placa.any()
    assert base.sum() == 0 and topo.sum() == 0
    assert reb.any() and prof == pytest.approx(0.8)
    assert (reb & ~placa).sum() == 0
    (placa_fil, _t, base_fil, _o2, _h2, _a2,
     reb_fil, _prof2) = gerador._desenhar(
        p, dict(item, acabamento_nome="filamento", acabamento_logo="filamento"), 4)
    assert np.array_equal(placa, placa_fil)
    assert not reb_fil.any()
    assert base_fil.sum() > 0
    assert (base_fil & ~placa_fil).sum() == 0


def test_chaveiro_gerar_3mf_nome_vazado_sem_pintura_do_nome(gerador, tmp_path):
    p = _params()
    item = _item_nome(acabamento_nome="vazado")
    res = gerador.gerar(p, item, str(tmp_path), None)
    assert res["verts"] > 0 and res["tris"] > 0
    nv, nt, pinturas = _pinturas_3mf(res["caminho"])
    assert nv > 0 and nt > 0
    assert len(pinturas) == nt
    (placa, topo, base, _o, _h, _a,
     reb, prof) = gerador._desenhar(p, item, 4)
    assert base.sum() == 0
    assert reb.any() and prof == pytest.approx(0.8)
    # o unico "8" e o QR no topo (2 triangulos por celula do topo)
    assert pinturas.count("8") == 2 * int(topo.sum())

    V, F, pinturas_3mf = _malha_3mf(res["caminho"])
    assert len(pinturas_3mf) == len(F)
    malha3mf = trimesh.Trimesh(V, F, process=False)
    assert malha3mf.is_watertight
    assert malha3mf.is_winding_consistent
    assert malha3mf.volume > 0

    # volume entre a placa cheia e um furo passante; face superior intacta
    res_mm = float(p["resolucao_px_por_mm"])
    espessura = float(p["espessura"])
    Vf, Tf, _pf = malha_mod.malha_extrusada(
        placa, topo, np.zeros_like(base), res_mm, espessura, _o, _h)
    malha_cheia = trimesh.Trimesh(Vf, Tf, process=False)
    assert malha_cheia.is_watertight
    area_reb = float(reb.sum()) / (res_mm * res_mm)
    volume_furo_passante = malha_cheia.volume - area_reb * espessura
    volume_esperado = malha_cheia.volume - area_reb * prof
    assert volume_furo_passante < malha3mf.volume < malha_cheia.volume
    assert abs(malha3mf.volume - volume_esperado) < max(0.05, 0.01 * area_reb)
    assert V[:, 2].max() == pytest.approx(espessura, abs=1e-4)
    # no rebaixo o z minimo local e a profundidade (nao z=0)
    assert V[:, 2].min() == pytest.approx(0.0, abs=1e-4)
    assert np.any(np.isclose(V[:, 2], prof, atol=1e-4))

    # comparacao: com filamento, o nome tambem e pintado com "8"
    res_fil = gerador.gerar(p, _item_nome(acabamento_nome="filamento"),
                            str(tmp_path / "fil"), None)
    _nv2, _nt2, pinturas_fil = _pinturas_3mf(res_fil["caminho"])
    assert pinturas_fil.count("8") > pinturas.count("8")


def test_chaveiro_logo_fora_de_logos_dir_e_rejeitada(gerador, tmp_path, monkeypatch):
    externa = tmp_path / "logo_externa.svg"
    externa.write_text(
        "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 10 10'>"
        "<rect width='10' height='10' fill='black'/></svg>", encoding="utf-8")
    p = _params()
    lidas = []
    original = gerador.imagem.mascara_logo

    def espiao(caminho, w, h):
        lidas.append(caminho)
        return original(caminho, w, h)

    monkeypatch.setattr(gerador.imagem, "mascara_logo", espiao)
    item = _item_logo(logo=str(externa), acabamento_logo="filamento")
    _p, _t, base, _o, _h, avisos, reb, prof = gerador._desenhar(p, item, 4)
    assert base.sum() == 0
    assert not reb.any() and prof == 0.0
    assert any("fora da pasta de logos" in a for a in avisos)
    assert not lidas
    assert not any(os.path.normcase(x) == os.path.normcase(str(externa)) for x in lidas)

    # traversal explicito tambem e rejeitado
    item_trav = _item_logo(logo="logos/../segredo.svg", acabamento_logo="filamento")
    _p, _t, base_trav, _o2, _h2, avisos_trav, _r2, _p2 = gerador._desenhar(p, item_trav, 4)
    assert base_trav.sum() == 0
    assert any("fora da pasta de logos" in a for a in avisos_trav)

    # logo relativa valida dentro de LOGOS_DIR e aceita
    item_ok = _item_logo(logo="logos/instagram.svg", acabamento_logo="filamento")
    _p3, _t3, base_ok, _o3, _h3, avisos_ok, _r3, _p3b = gerador._desenhar(p, item_ok, 4)
    assert base_ok.any()
    assert not any("fora da pasta de logos" in a for a in avisos_ok)
    assert lidas


def test_chaveiro_rebaixo_grande_avisa_e_nao_fura_placa(gerador, tmp_path, monkeypatch):
    logos = tmp_path / "logos_tmp"
    logos.mkdir()
    (logos / "cheia.svg").write_text(
        "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 10 10'>"
        "<rect width='10' height='10' fill='black'/></svg>", encoding="utf-8")
    monkeypatch.setattr(gerador, "LOGOS_DIR", str(logos))
    p = _params()
    p["logo_mm"] = 120
    p["logo_y"] = 28
    item = _item_logo(logo="logos/cheia.svg", acabamento_logo="vazado")
    (placa, topo, base, _o, _h, avisos,
     reb, prof) = gerador._desenhar(p, item, 4)
    assert placa.any()
    assert base.sum() == 0 and topo.sum() == 0
    assert reb.any() and prof == pytest.approx(0.8)
    assert (reb & ~placa).sum() == 0
    assert reb.sum() / float(placa.sum()) > 0.60
    assert any("rebaixo vazado ocupa" in a for a in avisos)
    assert any("ultrapassa a borda ou o furo" in a for a in avisos)
    assert not any("removeu toda a placa" in a for a in avisos)


def test_chaveiro_profundidade_limitada_pela_espessura(gerador):
    p = _params()
    p["espessura"] = 1.0
    p["vazado_profundidade_mm"] = 2.0
    item = _item_nome(acabamento_nome="vazado")
    (placa, topo, base, _o, _h, avisos,
     reb, prof) = gerador._desenhar(p, item, 4)
    assert placa.any() and reb.any()
    assert prof == pytest.approx(0.6)
    assert any("limitada a 0,6 mm" in a and "0,4 mm de parede" in a for a in avisos)

    prev = gerador.visualizar(p, item)
    info = "\n".join(prev["info"])
    assert "(vazado 0,6 mm — rebaixo)" in info
    assert "rebaixo raso de 0,6 mm" in info


def test_chaveiro_espessura_insuficiente_gera_erro_claro(gerador):
    p = _params()
    p["espessura"] = 0.5
    item = _item_nome(acabamento_nome="vazado")
    with pytest.raises(ValueError, match="espessura insuficiente para rebaixo vazado"):
        gerador._desenhar(p, item, 4)


@pytest.mark.parametrize("valor", [None, "", "abc", float("nan"), -1, 0])
def test_chaveiro_profundidade_invalida_usa_padrao_com_aviso(gerador, valor):
    p = _params()
    p["vazado_profundidade_mm"] = valor
    item = _item_nome(acabamento_nome="vazado")
    (placa, topo, base, _o, _h, avisos,
     reb, prof) = gerador._desenhar(p, item, 4)
    assert placa.any() and reb.any()
    assert prof == pytest.approx(0.8)
    assert any("profundidade do vazado" in a and "padrão de 0,8 mm" in a for a in avisos)


def test_chaveiro_profundidade_abaixo_do_minimo_e_ajustada(gerador):
    p = _params()
    p["vazado_profundidade_mm"] = 0.05
    item = _item_nome(acabamento_nome="vazado")
    (_p, _t, _b, _o, _h, avisos,
     reb, prof) = gerador._desenhar(p, item, 4)
    assert reb.any()
    assert prof == pytest.approx(0.2)
    assert any("mínimo de 0,2 mm" in a for a in avisos)


def test_chaveiro_fonte_parametro_auto_valida_e_invalida(gerador, tmp_path, monkeypatch):
    p = _params()
    item = _item_nome()
    prev = gerador.visualizar(p, item)
    assert prev["avisos"] == [] or not any("fonte" in a for a in prev["avisos"])

    # caminho externo arbitrario e rejeitado com aviso e fallback
    externa = tmp_path / "externa.ttf"
    externa.write_bytes(b"nao e fonte")
    p_inv = dict(p, fonte=str(externa))
    r_inv = gerador.visualizar(p_inv, item)
    assert any("fonte" in a and "externa" in a for a in r_inv["avisos"])

    # fonte valida em diretorio extra permitido (override por ambiente)
    real = None
    for base in fontes.dirs_sistema():
        if not os.path.isdir(base):
            continue
        for raiz, _sub, nomes in os.walk(base):
            for nome in sorted(nomes):
                if nome.lower().endswith((".ttf", ".otf")):
                    cand = os.path.join(raiz, nome)
                    try:
                        from PIL import ImageFont
                        ImageFont.truetype(cand, 12)
                    except Exception:
                        continue
                    real = cand
                    break
            if real:
                break
        if real:
            break
    if not real:
        pytest.skip("nenhuma fonte real do sistema disponivel")
    dir_ok = tmp_path / "fontes_ok"
    dir_ok.mkdir()
    copia = dir_ok / "ok.ttf"
    with open(real, "rb") as origem, open(copia, "wb") as destino:
        destino.write(origem.read())
    monkeypatch.setenv("CENTRO_MODELOS_FONTES_DIRS", str(dir_ok))
    fontes.limpar_cache_fontes()
    p_ok = dict(p, fonte=str(copia).replace("\\", "/"))
    r_ok = gerador.visualizar(p_ok, item)
    assert not any("fonte" in a and ("usando" in a or "nao encontrada" in a)
                   for a in r_ok["avisos"])
    assert r_ok["frente"]
