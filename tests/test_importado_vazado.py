# -*- coding: utf-8 -*-
import copy
import json
import re
import zipfile

import numpy as np
import pytest
import trimesh

from nucleo import importar, importado, relevo, validacao


def _stl_cubo(altura=10.0):
    box = trimesh.creation.box(extents=(20.0, 20.0, float(altura)))
    box.apply_translation([0.0, 0.0, float(altura) / 2.0])
    return trimesh.exchange.stl.export_stl(box)


@pytest.fixture
def modelo_cubo(tmp_path):
    modelos_dir = tmp_path / "modelos"
    modelos_dir.mkdir()
    res = importar.importar_modelo("cubo.stl", _stl_cubo(), nome_modelo="Cubo",
                                   modelos_dir=str(modelos_dir))
    pasta = modelos_dir / res["id"]
    return {
        "tmp": tmp_path,
        "modelos_dir": modelos_dir,
        "pasta": pasta,
        "id": res["id"],
        "gerador": pasta / "gerador.py",
    }


def _params(**extra):
    p = {
        "escala": 100,
        "relevo_mm": 0.6,
        "fonte": "",
        "resolucao_relevo_px_por_mm": 4,
        "vazado_profundidade_mm": 0.8,
    }
    p.update(extra)
    return p


def _item_nome(acabamento="vazado", **extra):
    item = {
        "incluir_nome": True,
        "texto_nome": "Ana",
        "superficie_nome": "0",
        "nome_mm": 6.0,
        "nome_x": 0,
        "nome_y": 0,
        "acabamento_nome": acabamento,
        "incluir_logo": False,
        "logo": "",
        "incluir_qr": False,
        "qr": "",
    }
    item.update(extra)
    return item


def _malha_e_faces(pasta):
    params = _params()
    malha = importado._carregar_malha(str(pasta), params)
    faces = relevo.detectar_faces_planas(malha)
    return malha, faces


def _ler_3mf(caminho):
    with zipfile.ZipFile(caminho) as zf:
        xml = zf.read("3D/3dmodel.model").decode("utf-8")
    verts = re.findall(r'<vertex x="([^"]+)" y="([^"]+)" z="([^"]+)"', xml)
    tris = re.findall(
        r'<triangle v1="(\d+)" v2="(\d+)" v3="(\d+)" paint_color="([^"]+)"', xml)
    V = np.array([[float(a), float(b), float(c)] for a, b, c in verts], dtype=float)
    F = np.array([[int(a), int(b), int(c)] for a, b, c, _p in tris], dtype=int)
    pinturas = [p for *_a, p in tris]
    if len(F):
        volume = abs(float(np.sum(np.einsum(
            "ij,ij->i", V[F[:, 0]], np.cross(V[F[:, 1]], V[F[:, 2]]))))) / 6.0
    else:
        volume = 0.0
    return V, F, pinturas, volume


def test_manifesto_importado_schema_6_campos_e_defaults(modelo_cubo):
    pasta = modelo_cubo["pasta"]
    with open(pasta / "modelo.json", encoding="utf-8") as fh:
        manifesto = json.load(fh)
    assert manifesto["schema_importado"] == 6
    validacao.validar_manifesto(manifesto, pasta=str(pasta))
    campos = {c["id"]: c for c in manifesto["campos"]}
    for cid, grupo in (("acabamento_nome", "Nome"), ("acabamento_logo", "Logo")):
        campo = campos[cid]
        assert campo["tipo"] == "select"
        assert campo["grupo"] == grupo
        assert campo["default"] == "filamento" and campo["padrao"] == "filamento"
        assert [o["valor"] for o in campo["opcoes"]] == ["filamento", "vazado"]
        assert any("rebaixo raso" in o["rotulo"].lower() for o in campo["opcoes"])
        assert "rebaixo raso" in campo["ajuda"].lower()
        assert "furo passante" in campo["ajuda"].lower()
    assert campos["nome_mm"]["rotulo"] == "Tamanho do texto (mm)"
    params = {p["id"]: p for p in manifesto["parametros"]}
    fonte = params["fonte"]
    assert fonte["tipo"] == "fonte"
    assert fonte["rotulo"] == "Fonte do texto"
    assert fonte["default"] == "" and fonte["padrao"] == ""
    assert "placeholder" not in fonte

    vaz = params["vazado_profundidade_mm"]
    assert vaz["tipo"] == "numero"
    assert vaz["rotulo"] == "Profundidade do vazado (mm)"
    assert vaz["min"] == 0.2
    assert vaz["max"] == 5
    assert vaz["passo"] == 0.1
    assert vaz["default"] == 0.8 and vaz["padrao"] == 0.8
    assert "rebaixo" in vaz["ajuda"].lower() and "parede" in vaz["ajuda"].lower()

    with open(pasta / "dados.json", encoding="utf-8") as fh:
        estado = json.load(fh)
    assert estado["parametros"]["fonte"] == ""
    assert estado["parametros"]["vazado_profundidade_mm"] == 0.8
    item = estado["itens"][0]
    assert item["acabamento_nome"] == "filamento"
    assert item["acabamento_logo"] == "filamento"


def test_construir_relevo_vazado_raso_e_filamento(modelo_cubo):
    malha, faces = _malha_e_faces(modelo_cubo["pasta"])
    params = _params()
    saida = relevo.construir_relevo(malha, params, _item_nome("vazado"), faces=faces)
    partes = saida["partes"]
    assert len(partes) == 1
    parte = partes[0]
    assert parte["modo"] == "vazado"
    assert parte["elemento"] == "nome"
    assert parte["footprint"]["modo"] == "vazado"
    assert parte["profundidade_mm"] == pytest.approx(0.8)
    assert parte["altura_mm"] == pytest.approx(0.5 + 0.8)
    assert any("(vazado 0,8 mm)" in linha for linha in saida["resumo"])

    # rebaixo raso: comeca acima do topo (z=10.5) e termina dentro da peca (z=9.2)
    bounds = parte["malha"].bounds
    assert bounds[1][2] == pytest.approx(10.5, abs=1e-6)
    assert bounds[0][2] == pytest.approx(9.2, abs=1e-6)
    assert bounds[0][2] > 0.0
    extensao = float(bounds[1][2] - bounds[0][2])
    assert extensao == pytest.approx(1.3, abs=1e-6)
    assert extensao < 10.0  # nao atravessa a peca
    assert parte["malha"].is_watertight
    assert not saida["avisos"]

    # tolerante a maiusculas/acentos
    saida_upper = relevo.construir_relevo(
        malha, params, _item_nome("VAZADO"), faces=faces)
    assert saida_upper["partes"][0]["modo"] == "vazado"

    # acabamento filamento mantem o modo saliente (face de topo)
    saida_fil = relevo.construir_relevo(
        malha, params, _item_nome("filamento"), faces=faces)
    parte_fil = saida_fil["partes"][0]
    assert parte_fil["modo"] == "saliente"
    assert not any("(vazado" in linha for linha in saida_fil["resumo"])
    assert parte_fil["malha"].bounds[1][2] > 10.0


def test_construir_relevo_vazado_limita_pela_espessura_e_rejeita_fina(modelo_cubo):
    malha, faces = _malha_e_faces(modelo_cubo["pasta"])
    params = _params(vazado_profundidade_mm=20.0)
    saida = relevo.construir_relevo(malha, params, _item_nome("vazado"), faces=faces)
    parte = saida["partes"][0]
    # espessura local 10 mm -> max_depth = 9.6 mm (mantem 0.4 mm de parede)
    assert parte["profundidade_mm"] == pytest.approx(9.6)
    assert parte["altura_mm"] == pytest.approx(0.5 + 9.6)
    assert parte["malha"].bounds[0][2] == pytest.approx(0.4, abs=1e-6)
    assert any("Profundidade do vazado limitada a 9,6 mm" in a for a in saida["avisos"])

    # profundidade negativa/invalida e limitada ao minimo de 0.2 mm
    saida_min = relevo.construir_relevo(
        malha, _params(vazado_profundidade_mm=-3), _item_nome("vazado"), faces=faces)
    assert saida_min["partes"][0]["profundidade_mm"] == pytest.approx(0.2)

    # peca fina (0.5 mm): nao cabe nem 0.2 mm de rebaixo com 0.4 mm de parede
    fina = trimesh.load(
        trimesh.util.wrap_as_stream(_stl_cubo(0.5)), file_type="stl")
    faces_fina = relevo.detectar_faces_planas(fina)
    assert faces_fina
    with pytest.raises(ValueError, match="Espessura insuficiente na face para rebaixo vazado"):
        relevo.construir_relevo(fina, _params(), _item_nome("vazado"), faces=faces_fina)


def test_relevo_face_inferior_filamento_continua_inlay(modelo_cubo):
    malha, faces = _malha_e_faces(modelo_cubo["pasta"])
    face_base = None
    for f in faces:
        if float(f["normal"][2]) < -0.9:
            face_base = f
            break
    if face_base is None:
        pytest.skip("cubo sem face inferior detectada")
    item = _item_nome("filamento", superficie_nome=str(face_base["indice"]))
    saida = relevo.construir_relevo(malha, _params(), item, faces=faces)
    assert saida["partes"][0]["modo"] == "inlay"

    # vazado nao vira inlay mesmo em face cujo saliente iria para z<0
    item_vaz = _item_nome("vazado", superficie_nome=str(face_base["indice"]))
    saida_vaz = relevo.construir_relevo(malha, _params(), item_vaz, faces=faces)
    assert saida_vaz["partes"][0]["modo"] == "vazado"
    # vazado na face inferior tambem e raso (nao atravessa a peca)
    bounds = saida_vaz["partes"][0]["malha"].bounds
    assert bounds[0][2] == pytest.approx(-0.5, abs=1e-6)
    assert bounds[1][2] == pytest.approx(0.8, abs=1e-6)


def test_visualizar_e_gerar_importado_vazado(modelo_cubo):
    params = _params()
    item_vaz = _item_nome("vazado")

    prev = importado.visualizar_importado(str(modelo_cubo["gerador"]), params, item_vaz)
    vista = prev["vista3d"]
    n = len(vista["triangulos"])
    assert n > 0
    assert len(vista["cores"]) == n
    assert len(vista["ids_faces"]) == n
    assert any("vazado 0,8 mm" in linha for linha in prev["info"])

    saida = modelo_cubo["tmp"] / "saida_vazado"
    res = importado.gerar_importado(
        str(modelo_cubo["gerador"]), params, item_vaz, str(saida), None)
    assert res["verts"] > 0 and res["tris"] > 0
    V, F, pinturas, volume_vaz = _ler_3mf(res["caminho"])
    assert volume_vaz > 0
    assert pinturas and all(p == "4" for p in pinturas)
    assert any("vazado 0,8 mm" in linha for linha in res["info"])
    assert not res["avisos"]
    malha_final = trimesh.Trimesh(V, F, process=False)
    assert malha_final.is_watertight
    assert malha_final.is_winding_consistent

    # volume final entre a base cheia (4000 mm3) e uma peca furada passante
    malha, faces = _malha_e_faces(modelo_cubo["pasta"])
    vol_cheia = float(malha.volume)
    assert vol_cheia == pytest.approx(4000.0, rel=1e-6)
    parte = relevo.construir_relevo(malha, params, item_vaz, faces=faces)["partes"][0]
    fp = parte["footprint"]
    area_reb = int(fp["mask"].sum()) * float(fp["cell_mm"]) ** 2
    assert area_reb > 0
    vol_furada = vol_cheia - area_reb * 10.0
    assert vol_furada < volume_vaz < vol_cheia - 1e-3
    assert volume_vaz == pytest.approx(vol_cheia - area_reb * 0.8, rel=0.02)

    # filamento: volume maior (relevo saliente) e pintura "8" para o nome
    saida_fil = modelo_cubo["tmp"] / "saida_filamento"
    res_fil = importado.gerar_importado(
        str(modelo_cubo["gerador"]), params, _item_nome("filamento"),
        str(saida_fil), None)
    _V2, _F2, pinturas_fil, volume_fil = _ler_3mf(res_fil["caminho"])
    assert volume_fil > vol_cheia > volume_vaz
    assert "8" in pinturas_fil
    assert not any("vazado" in linha for linha in res_fil["info"])


def _manifesto_schema4(faces, padroes):
    campos = copy.deepcopy(importar._campos_importado(faces, padroes))
    campos = [c for c in campos if c.get("id") not in ("acabamento_nome", "acabamento_logo")]
    for campo in campos:
        if campo.get("id") == "nome_mm":
            campo["rotulo"] = "Altura do nome (mm)"
            campo.pop("ajuda", None)
    parametros = []
    for param in importar._parametros_importado():
        cid = param.get("id")
        if cid == "vazado_profundidade_mm":
            continue
        if cid == "fonte":
            parametros.append({
                "id": "fonte",
                "rotulo": "Fonte (caminho .ttf)",
                "tipo": "texto",
                "placeholder": "C:/Windows/Fonts/arialbd.ttf",
                "default": "C:/Windows/Fonts/arialbd.ttf",
                "padrao": "C:/Windows/Fonts/arialbd.ttf",
            })
        else:
            parametros.append(copy.deepcopy(param))
    return {
        "id": "importado_legado",
        "nome": "Legado",
        "descricao": "modelo schema 4",
        "icone": "📦",
        "estado": "modelos/importado_legado/dados.json",
        "template": "template.3mf",
        "prefixo_arquivo": "modelo_legado",
        "schema_modelo": 1,
        "motor": "malha",
        "layout": "flexivel",
        "schema_importado": 4,
        "campos": campos,
        "parametros": parametros,
    }


def test_migracao_schema_4_ate_6_preserva_dados(tmp_path):
    modelos_dir = tmp_path / "modelos"
    pasta = modelos_dir / "importado_legado"
    pasta.mkdir(parents=True)
    (pasta / "base.stl").write_bytes(_stl_cubo())
    base_para_faces = trimesh.load(str(pasta / "base.stl"), file_type="stl")
    faces = relevo.detectar_faces_planas(base_para_faces)
    padroes = importar._padroes_item(faces)
    manifesto = _manifesto_schema4(faces, padroes)
    (pasta / "modelo.json").write_text(
        json.dumps(manifesto, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    dados = {
        "parametros": {
            "escala": 150,
            "relevo_mm": 0.8,
            "fonte": "C:/Windows/Fonts/arialbd.ttf",
            "resolucao_relevo_px_por_mm": 8,
            "extra_preservado": "sim",
        },
        "itens": [
            {
                "nome": "Cliente",
                "incluir_nome": True,
                "texto_nome": "Ana",
                "nome_x": 1.5,
                "campo_futuro": "x",
            }
        ],
    }
    dados_texto = json.dumps(dados, ensure_ascii=False, indent=2) + "\n"
    caminho_dados = pasta / "dados.json"
    caminho_dados.write_text(dados_texto, encoding="utf-8")
    caminho_manifesto = pasta / "modelo.json"

    # garante que o ambiente de teste nao aponta para os modelos reais
    migrados = importar.atualizar_modelos_importados(modelos_dir=str(modelos_dir))
    assert migrados == ["importado_legado"]
    # dados.json nao pode ser reescrito/alterado
    assert caminho_dados.read_text(encoding="utf-8") == dados_texto

    depois = json.loads(caminho_manifesto.read_text(encoding="utf-8"))
    assert depois["schema_importado"] == 6
    assert depois["schema_modelo"] == 1 and depois["motor"] == "malha"
    assert depois["layout"] == "flexivel"
    campos = depois["campos"]
    ids = [c["id"] for c in campos]
    assert "acabamento_nome" in ids and "acabamento_logo" in ids
    por_id = {c["id"]: c for c in campos}
    assert por_id["acabamento_nome"]["grupo"] == "Nome"
    assert por_id["acabamento_logo"]["grupo"] == "Logo"
    # inseridos no fim dos respectivos grupos
    idx_an = ids.index("acabamento_nome")
    assert campos[idx_an - 1]["grupo"] == "Nome"
    idx_al = ids.index("acabamento_logo")
    assert campos[idx_al - 1]["grupo"] == "Logo"
    assert por_id["nome_mm"]["rotulo"] == "Tamanho do texto (mm)"
    assert "rebaixo raso" in por_id["acabamento_nome"]["ajuda"].lower()
    params = {p["id"]: p for p in depois["parametros"]}
    assert params["fonte"]["tipo"] == "fonte"
    assert params["fonte"]["rotulo"] == "Fonte do texto"
    assert params["fonte"]["default"] == "" and params["fonte"]["padrao"] == ""
    assert "placeholder" not in params["fonte"]
    assert params["vazado_profundidade_mm"]["tipo"] == "numero"
    assert params["vazado_profundidade_mm"]["default"] == 0.8
    # opcoes das faces existentes continuam no manifesto migrado
    assert por_id["superficie_nome"]["opcoes"][0]["rotulo"].startswith("Face 1")

    # idempotente: segunda execucao nao altera nada
    texto_apos = caminho_manifesto.read_text(encoding="utf-8")
    assert importar.atualizar_modelos_importados(modelos_dir=str(modelos_dir)) == []
    assert caminho_manifesto.read_text(encoding="utf-8") == texto_apos
    assert caminho_dados.read_text(encoding="utf-8") == dados_texto


def test_migracao_schema_5_para_6_acrescenta_parametro(tmp_path):
    modelos_dir = tmp_path / "modelos"
    pasta = modelos_dir / "importado_schema5"
    pasta.mkdir(parents=True)
    (pasta / "base.stl").write_bytes(_stl_cubo())
    base_para_faces = trimesh.load(str(pasta / "base.stl"), file_type="stl")
    faces = relevo.detectar_faces_planas(base_para_faces)
    padroes = importar._padroes_item(faces)
    manifesto = {
        "id": "importado_schema5",
        "nome": "Schema 5",
        "descricao": "modelo schema 5",
        "icone": "📦",
        "estado": "modelos/importado_schema5/dados.json",
        "template": "template.3mf",
        "prefixo_arquivo": "modelo_s5",
        "schema_modelo": 1,
        "motor": "malha",
        "layout": "flexivel",
        "schema_importado": 5,
        "campos": copy.deepcopy(importar._campos_importado(faces, padroes)),
        "parametros": [
            copy.deepcopy(p) for p in importar._parametros_importado()
            if p.get("id") != "vazado_profundidade_mm"
        ],
    }
    for campo in manifesto["campos"]:
        if campo.get("id") == "acabamento_nome":
            campo["opcoes"][1]["rotulo"] = "Vazado (recorte passante)"
            campo["ajuda"] = "Vazado corta a peça deixando o nome como furo passante."
    caminho_manifesto = pasta / "modelo.json"
    caminho_manifesto.write_text(
        json.dumps(manifesto, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    dados_texto = json.dumps(
        {"parametros": {"escala": 120, "relevo_mm": 0.7}, "itens": []},
        ensure_ascii=False, indent=2) + "\n"
    caminho_dados = pasta / "dados.json"
    caminho_dados.write_text(dados_texto, encoding="utf-8")

    assert importar.atualizar_modelos_importados(modelos_dir=str(modelos_dir)) == [
        "importado_schema5"]
    assert caminho_dados.read_text(encoding="utf-8") == dados_texto
    depois = json.loads(caminho_manifesto.read_text(encoding="utf-8"))
    assert depois["schema_importado"] == 6
    params = {p["id"]: p for p in depois["parametros"]}
    vaz = params["vazado_profundidade_mm"]
    assert vaz["rotulo"] == "Profundidade do vazado (mm)"
    assert vaz["tipo"] == "numero"
    assert vaz["min"] == 0.2 and vaz["max"] == 5 and vaz["passo"] == 0.1
    assert vaz["default"] == 0.8 and vaz["padrao"] == 0.8
    assert "rebaixo" in vaz["ajuda"].lower()
    campos = {c["id"]: c for c in depois["campos"]}
    assert "rebaixo raso" in campos["acabamento_nome"]["ajuda"].lower()
    assert "rebaixo raso" in campos["acabamento_logo"]["ajuda"].lower()
    texto = caminho_manifesto.read_text(encoding="utf-8")
    assert importar.atualizar_modelos_importados(modelos_dir=str(modelos_dir)) == []
    assert caminho_manifesto.read_text(encoding="utf-8") == texto
    assert caminho_dados.read_text(encoding="utf-8") == dados_texto


def test_relevo_logo_fora_de_logos_dir_e_rejeitada(modelo_cubo, tmp_path, monkeypatch):
    malha, faces = _malha_e_faces(modelo_cubo["pasta"])
    logos_dir = tmp_path / "logos_permitidos"
    logos_dir.mkdir()
    (logos_dir / "ok.svg").write_text(
        "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 10 10'>"
        "<rect width='10' height='10' fill='black'/></svg>", encoding="utf-8")
    externa = tmp_path / "fora.svg"
    externa.write_text(
        "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 10 10'>"
        "<rect width='10' height='10' fill='black'/></svg>", encoding="utf-8")
    monkeypatch.setattr(relevo, "LOGOS_DIR", str(logos_dir))

    lidas = []
    original = relevo.img.mascara_logo

    def espiao(caminho, w, h):
        lidas.append(caminho)
        return original(caminho, w, h)

    monkeypatch.setattr(relevo.img, "mascara_logo", espiao)

    item = {
        "incluir_nome": False,
        "incluir_logo": True,
        "logo": str(externa),
        "superficie_logo": "0",
        "logo_mm": 6.0,
        "logo_x": 0,
        "logo_y": 0,
        "acabamento_logo": "filamento",
        "incluir_qr": False,
        "qr": "",
    }
    saida = relevo.construir_relevo(malha, _params(), item, faces=faces)
    assert saida["partes"] == []
    assert any("fora da pasta de logos" in a or "não encontrada" in a
               for a in saida["avisos"])
    assert not lidas

    # traversal relativo tambem e rejeitado
    item_trav = dict(item, logo="logos/../../fora.svg")
    saida_trav = relevo.construir_relevo(malha, _params(), item_trav, faces=faces)
    assert saida_trav["partes"] == []
    assert not lidas

    # logo relativa valida dentro de LOGIN_DIR e aceita
    item_ok = dict(item, logo="logos/ok.svg", acabamento_logo="vazado")
    saida_ok = relevo.construir_relevo(malha, _params(), item_ok, faces=faces)
    assert len(saida_ok["partes"]) == 1
    assert saida_ok["partes"][0]["modo"] == "vazado"
    assert any("(vazado 0,8 mm)" in linha for linha in saida_ok["resumo"])
    assert lidas

    # caminho absoluto dentro de LOGOS_DIR tambem e aceito
    item_abs = dict(item, logo=str(logos_dir / "ok.svg"), acabamento_logo="filamento")
    saida_abs = relevo.construir_relevo(malha, _params(), item_abs, faces=faces)
    assert len(saida_abs["partes"]) == 1
    assert saida_abs["partes"][0]["modo"] in ("saliente", "inlay")
