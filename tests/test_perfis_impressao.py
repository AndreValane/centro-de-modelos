# -*- coding: utf-8 -*-
import json
import os
import threading
import zipfile
import xml.etree.ElementTree as ET

import numpy as np
import pytest
import trimesh

from nucleo import perfis_impressao as pi
from nucleo import tresmf
from nucleo.erros import NaoEncontrado, Validacao
from servicos import perfis as perfis_servico
from servicos import regras_impressao

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_3MF = "Metadata/project_settings.config"
NS_MODELO = {"m": "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"}

PERFIS_ESPERADOS = [
    "abs_rapido", "abs_normal", "abs_qualidade",
    "petg_rapido", "petg_normal", "petg_qualidade",
    "pla_rapido", "pla_normal", "pla_qualidade",
]


def _config_do_3mf(caminho):
    with zipfile.ZipFile(caminho) as zf:
        bruto = zf.read(CONFIG_3MF)
    assert not bruto.startswith(b"\xef\xbb\xbf")
    config = json.loads(bruto.decode("utf-8"))
    assert isinstance(config, dict)
    return config


def _escrever_zip(caminho, blobs):
    with zipfile.ZipFile(caminho, "w", zipfile.ZIP_DEFLATED) as zf:
        for nome, dados in blobs.items():
            zf.writestr(nome, dados)


def _malha_caixa(x, y, z, deslocamento=(0.0, 0.0, 0.0)):
    caixa = trimesh.creation.box(extents=(float(x), float(y), float(z)))
    caixa.apply_translation([deslocamento[0], deslocamento[1], deslocamento[2] + z / 2.0])
    return caixa


def _criar_modelo_malha(cfg, id_modelo, malha):
    pasta = os.path.join(cfg.modelos_dir, id_modelo)
    os.makedirs(pasta, exist_ok=True)
    with open(os.path.join(pasta, "base.stl"), "wb") as fh:
        fh.write(trimesh.exchange.stl.export_stl(malha))
    manifesto = {
        "id": id_modelo,
        "nome": id_modelo,
        "descricao": "modelo de teste",
        "icone": "📦",
        "prefixo_arquivo": id_modelo,
        "schema_modelo": 1,
        "motor": "malha",
        "layout": "flexivel",
        "tipo_peca": "importado",
        "campos": [],
        "parametros": [],
    }
    with open(os.path.join(pasta, "modelo.json"), "w", encoding="utf-8") as fh:
        json.dump(manifesto, fh, ensure_ascii=False, indent=2)
    return manifesto


def _transform_build(caminho):
    with zipfile.ZipFile(caminho) as zf:
        xml = zf.read("3D/3dmodel.model").decode("utf-8")
    raiz = ET.fromstring(xml)
    build = raiz.find("m:build", NS_MODELO)
    assert build is not None
    item = build.find("m:item", NS_MODELO)
    assert item is not None
    valores = [float(v) for v in item.attrib["transform"].split()]
    assert len(valores) == 12
    return valores


def _manifesto_chaveiro():
    with open(os.path.join(RAIZ, "modelos", "chaveiro_qr", "modelo.json"),
              encoding="utf-8") as fh:
        return json.load(fh)


# --------------------------------------------------------------- listagem
def test_listagem_contrato_ordem_e_nomes(cfg):
    dados = perfis_servico.listar_perfis(cfg)
    assert dados["ok"] is True
    assert dados["padrao"] == "abs_normal"
    assert [(m["id"], m["nome"]) for m in dados["materiais"]] == [
        ("abs", "ABS"), ("petg", "PETG"), ("pla", "PLA")]
    assert [(q["id"], q["nome"]) for q in dados["qualidades"]] == [
        ("rapido", "Rápido"), ("normal", "Normal"), ("qualidade", "Qualidade")]
    assert all(m["descricao"] for m in dados["materiais"])
    assert all(q["descricao"] for q in dados["qualidades"])
    assert all(set(m) == {"id", "nome", "descricao"} for m in dados["materiais"])
    assert all(set(q) == {"id", "nome", "descricao"} for q in dados["qualidades"])
    assert [p["id"] for p in dados["perfis"]] == PERFIS_ESPERADOS
    por_id = {p["id"]: p for p in dados["perfis"]}
    for pid in PERFIS_ESPERADOS:
        material, qualidade = pid.split("_", 1)
        perfil = por_id[pid]
        assert perfil["material"] == material and perfil["qualidade"] == qualidade
        assert set(perfil) == {"id", "nome", "descricao", "material", "qualidade"}
    assert por_id["abs_normal"]["nome"] == "ABS — Normal"
    assert por_id["petg_rapido"]["nome"] == "PETG — Rápido"
    assert por_id["pla_qualidade"]["nome"] == "PLA — Qualidade"
    assert all(p["descricao"] for p in dados["perfis"])
    assert perfis_servico.obter_perfil(cfg, "abs_normal")["nome"] == "ABS — Normal"
    assert perfis_servico.obter_perfil(cfg, "limpo")["id"] == "limpo"
    with pytest.raises(Validacao):
        perfis_servico.obter_perfil(cfg, "id invalido")
    with pytest.raises(NaoEncontrado):
        perfis_servico.obter_perfil(cfg, "k2pro_abs_v2")


def test_novo_material_json_aparece_sem_mudar_codigo(cfg):
    pasta = os.path.join(cfg.perfis_dir, "materiais")
    with open(os.path.join(pasta, "nylon.json"), "w", encoding="utf-8") as fh:
        json.dump({
            "id": "nylon",
            "nome": "Nylon",
            "descricao": "Material de teste adicionado só com JSON.",
            "ordem": 4,
            "ajustes": {
                "filament_type": ["PA", "PA"],
                "nozzle_temperature": ["260", "260"],
                "hot_plate_temp": ["80", "80"],
            },
        }, fh, ensure_ascii=False)
    dados = perfis_servico.listar_perfis(cfg)
    assert [m["id"] for m in dados["materiais"]] == ["abs", "petg", "pla", "nylon"]
    assert [p["id"] for p in dados["perfis"]] == PERFIS_ESPERADOS + [
        "nylon_rapido", "nylon_normal", "nylon_qualidade"]
    assert perfis_servico.obter_perfil(cfg, "nylon_normal")["nome"] == "Nylon — Normal"
    template = perfis_servico.template_para_geracao(cfg, "nylon_normal", {})
    config = _config_do_3mf(template)
    assert config["filament_type"] == ["PA", "PA"]
    assert config["nozzle_temperature"] == ["260", "260"]


# ------------------------------------------------------- configuracao pura
def test_ordem_base_material_qualidade_regras():
    base = {"origem": "base", "x": "base", "y": "base", "z": "base"}
    material = {"ajustes": {"x": "material", "y": "material", "z": "material"}}
    qualidade = {"ajustes": {"y": "qualidade", "z": "qualidade"}}
    regras = [{
        "id": "regra",
        "quando": {"tipo_peca": "chaveiro", "multicor": False},
        "ajustes": {"z": "regra"},
    }]
    config = pi.montar_configuracao(
        base, material, qualidade, regras, {"tipo_peca": "chaveiro", "multicor": False})
    assert config == {"origem": "base", "x": "material", "y": "qualidade", "z": "regra"}
    # contexto vazio nao quebra e nao dispara regra de tipo/material
    vazio = pi.montar_configuracao(base, material, qualidade, regras, {})
    assert vazio == {"origem": "base", "x": "material", "y": "qualidade", "z": "qualidade"}
    assert pi.montar_configuracao(base, None, None, [], {}) == base
    assert base["x"] == "base"  # nao muta a base


def test_condicoes_regras_operadores():
    assert pi.condicao_corresponde({}, {})
    assert pi.condicao_corresponde({}, {"multicor": False})
    assert not pi.condicao_corresponde({}, {"multicor": True})
    assert pi.condicao_corresponde({"z": 100, "esbeltez": 4.0},
                                   {"z": {"gt": 80}, "esbeltez": {"gte": 3}})
    assert not pi.condicao_corresponde({"z": 80}, {"z": {"gt": 80}})
    assert pi.condicao_corresponde({"tipo_peca": "importado"},
                                   {"tipo_peca": {"in": ["importado", "chaveiro"]}})
    assert pi.condicao_corresponde({"x": None}, {"x": {"existe": False}})
    assert pi.condicao_corresponde({"z": 25}, {"z": {"entre": [20, 30]}})


# --------------------------------------------------------------- config 9
def test_nove_perfis_config_valida_e_coerente(cfg):
    base = pi.ler_settings_de_blobs(pi.ler_blobs_3mf(
        os.path.join(cfg.perfis_dir, "k2pro", "base.3mf")))
    configs = {}
    for pid in PERFIS_ESPERADOS:
        template = perfis_servico.template_para_geracao(cfg, pid, {})
        assert template and os.path.isfile(template)
        with zipfile.ZipFile(template) as zf:
            assert zf.testzip() is None
        config = _config_do_3mf(template)
        assert len(config) >= len(base)
        configs[pid] = config
    # qualidades: altura de camada rapido > normal > qualidade
    alturas = [float(configs["abs_%s" % q]["layer_height"])
               for q in ("rapido", "normal", "qualidade")]
    assert alturas[0] > alturas[1] > alturas[2]
    assert configs["abs_rapido"]["wall_loops"] == "2"
    assert configs["abs_normal"]["wall_loops"] == "3"
    assert configs["abs_qualidade"]["wall_loops"] == "4"
    assert configs["abs_rapido"]["sparse_infill_density"] == "15%"
    assert configs["abs_normal"]["sparse_infill_density"] == "20%"
    assert configs["abs_qualidade"]["sparse_infill_density"] == "25%"
    assert configs["abs_qualidade"]["ironing_type"] == "top"
    assert configs["abs_rapido"]["ironing_type"] == "no ironing"
    assert float(configs["abs_rapido"]["outer_wall_speed"][0]) > \
        float(configs["abs_normal"]["outer_wall_speed"][0]) > \
        float(configs["abs_qualidade"]["outer_wall_speed"][0])
    # materiais: tipo, temperaturas, mesa, camara e ventoinha coerentes
    esperado = {
        "abs": {"type": "ABS", "nozzle": "240", "bed": "105", "chamber": "50",
                "chamber_on": "1", "fan_max": "50"},
        "petg": {"type": "PETG", "nozzle": "235", "bed": "80", "chamber": "0",
                 "chamber_on": "0", "fan_max": "70"},
        "pla": {"type": "PLA", "nozzle": "210", "bed": "60", "chamber": "0",
                "chamber_on": "0", "fan_max": "100"},
    }
    for material, exp in esperado.items():
        for qualidade in ("rapido", "normal", "qualidade"):
            config = configs["%s_%s" % (material, qualidade)]
            assert config["filament_type"] == [exp["type"], exp["type"]]
            assert config["nozzle_temperature"] == [exp["nozzle"], exp["nozzle"]]
            assert config["hot_plate_temp"] == [exp["bed"], exp["bed"]]
            assert config["cool_plate_temp"] == [exp["bed"], exp["bed"]]
            assert config["textured_plate_temp"] == [exp["bed"], exp["bed"]]
            assert config["chamber_temperature"] == [exp["chamber"], exp["chamber"]]
            assert config["activate_chamber_temp_control"] == [exp["chamber_on"]] * 2
            assert config["fan_max_speed"] == [exp["fan_max"], exp["fan_max"]]
            assert config["filament_flow_ratio"] == ["1", "1"]
            assert config["filament_settings_id"][0].startswith("Generic ")
    # ABS, PETG e PLA realmente distintos
    assert configs["abs_normal"]["hot_plate_temp"][0] == "105"
    assert configs["petg_normal"]["hot_plate_temp"][0] == "80"
    assert configs["pla_normal"]["hot_plate_temp"][0] == "60"
    assert configs["pla_normal"]["nozzle_temperature"][0] != configs["abs_normal"]["nozzle_temperature"][0]
    assert int(configs["pla_normal"]["fan_max_speed"][0]) > int(configs["abs_normal"]["fan_max_speed"][0])


# ------------------------------------------------------------- template
def test_template_cache_blobs_e_invalidacao(cfg):
    contexto_mono = {"tipo_peca": "chaveiro", "multicor": False, "overhang": False,
                     "z": 4.0}
    caminho1 = perfis_servico.template_para_geracao(cfg, "abs_normal", contexto_mono)
    caminho2 = perfis_servico.template_para_geracao(cfg, "abs_normal", contexto_mono)
    assert caminho1 == caminho2 and os.path.isfile(caminho1)
    assert os.path.dirname(caminho1) == cfg.perfis_cache_dir
    # nada temporario poluindo saida/ fora do cache
    assert os.listdir(cfg.saida_dir) == [".cache_perfis"]
    assert not [n for n in os.listdir(cfg.perfis_cache_dir) if n.endswith(".tmp")]
    # mesmo perfil, contexto diferente -> arquivo e config diferentes
    contexto_multi = dict(contexto_mono, multicor=True)
    caminho3 = perfis_servico.template_para_geracao(cfg, "abs_normal", contexto_multi)
    assert caminho3 != caminho1
    cfg_mono = _config_do_3mf(caminho1)
    cfg_multi = _config_do_3mf(caminho3)
    assert cfg_mono["enable_prime_tower"] == "0"
    assert cfg_multi["enable_prime_tower"] == "1"
    assert cfg_mono["sparse_infill_density"] == "100%"
    assert cfg_multi["sparse_infill_density"] == "100%"
    # blobs do base preservados; apenas project_settings.config muda
    base_blobs = pi.ler_blobs_3mf(os.path.join(cfg.perfis_dir, "k2pro", "base.3mf"))
    with zipfile.ZipFile(caminho1) as zf:
        assert zf.testzip() is None
        nomes = zf.namelist()
        assert set(nomes) == set(base_blobs)
        for nome in nomes:
            if nome == CONFIG_3MF:
                assert zf.read(nome) != base_blobs[nome]
            else:
                assert zf.read(nome) == base_blobs[nome]
    # alterar JSON do material invalida o cache (hash de conteudo)
    arq_abs = os.path.join(cfg.perfis_dir, "materiais", "abs.json")
    with open(arq_abs, encoding="utf-8") as fh:
        dados_abs = json.load(fh)
    dados_abs["ajustes"]["nozzle_temperature"] = ["241", "241"]
    with open(arq_abs, "w", encoding="utf-8") as fh:
        json.dump(dados_abs, fh, ensure_ascii=False, indent=2)
    caminho4 = perfis_servico.template_para_geracao(cfg, "abs_normal", contexto_mono)
    assert caminho4 != caminho1
    assert _config_do_3mf(caminho4)["nozzle_temperature"] == ["241", "241"]


def test_template_cache_thread_safe(cfg):
    contextos = [{"tipo_peca": "chaveiro", "multicor": True, "overhang": False}] * 6
    saidas = []
    erros = []
    lock = threading.Lock()

    def tarefa(ctx):
        try:
            resultado = perfis_servico.template_para_geracao(cfg, "petg_rapido", ctx)
            with lock:
                saidas.append(resultado)
        except Exception as erro:  # pragma: no cover
            with lock:
                erros.append(erro)

    threads = [threading.Thread(target=tarefa, args=(ctx,)) for ctx in contextos]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=15)
    assert not erros
    assert len(saidas) == 6 and len(set(saidas)) == 1
    assert os.path.isfile(saidas[0])
    with zipfile.ZipFile(saidas[0]) as zf:
        assert zf.testzip() is None
    assert not [n for n in os.listdir(cfg.perfis_cache_dir) if n.endswith(".tmp")]


# ---------------------------------------------------------------- regras
def test_regras_chaveiro_monocor_vs_multicor(cfg):
    manifest = _manifesto_chaveiro()
    assert regras_impressao.classificar_tipo_peca(manifest) == "chaveiro"
    params = dict(manifest["parametros_padrao"])
    item_mono = {
        "incluir_qr": False,
        "incluir_nome": True,
        "nome": "Ana",
        "acabamento_nome": "vazado",
        "incluir_logo": True,
        "logo": "logos/instagram.svg",
        "acabamento_logo": "vazado",
    }
    ctx_mono = regras_impressao.contexto_peca(cfg, manifest, params, item_mono)
    assert ctx_mono["tipo_peca"] == "chaveiro"
    assert ctx_mono["multicor"] is False
    assert ctx_mono["tem_vazado"] is True
    assert ctx_mono["overhang"] is False
    assert (ctx_mono["x"], ctx_mono["y"], ctx_mono["z"]) == (40.0, 57.0, 4.0)
    assert ctx_mono["esbeltez"] == pytest.approx(4.0 / 40.0)
    config_mono = _config_do_3mf(
        perfis_servico.template_para_geracao(cfg, "abs_normal", ctx_mono))
    assert config_mono["enable_prime_tower"] == "0"
    assert config_mono["sparse_infill_density"] == "100%"
    assert config_mono["enable_support"] == "0"

    # item minimo: incluir_* ausentes valem True; QR preenchido pinta "8"
    ctx_qr = regras_impressao.contexto_peca(
        cfg, manifest, params, {"qr": "https://exemplo.test"})
    assert ctx_qr["multicor"] is True
    ctx_nome = regras_impressao.contexto_peca(
        cfg, manifest, params, {"incluir_qr": False, "nome": "Ana"})
    assert ctx_nome["multicor"] is True  # nome default filamento
    config_multi = _config_do_3mf(
        perfis_servico.template_para_geracao(cfg, "abs_normal", ctx_qr))
    assert config_multi["enable_prime_tower"] == "1"
    assert config_multi["purge_in_prime_tower"] == "1"
    assert config_multi["sparse_infill_density"] == "100%"
    assert config_multi["enable_support"] == "0"

    ctx_logo_vazado = regras_impressao.contexto_peca(
        cfg, manifest, params,
        {"incluir_qr": False, "incluir_nome": False, "incluir_logo": True,
         "logo": "logos/instagram.svg", "acabamento_logo": "vazado"})
    assert ctx_logo_vazado["multicor"] is False
    assert ctx_logo_vazado["tem_vazado"] is True


def test_e_multicor_importado(cfg):
    manifest = {"id": "imp", "motor": "malha", "tipo_peca": "importado"}
    assert regras_impressao.e_multicor(manifest, {}) is False
    assert regras_impressao.e_multicor(
        manifest, {"nome": "Identificacao", "incluir_nome": False}) is False
    item_saliente = {"incluir_nome": True, "texto_nome": "Ana",
                     "acabamento_nome": "filamento"}
    assert regras_impressao.e_multicor(manifest, item_saliente) is True
    assert regras_impressao.e_multicor(
        manifest, dict(item_saliente, acabamento_nome="vazado")) is False
    assert regras_impressao.e_multicor(
        manifest, {"incluir_logo": True, "logo": "logos/x.svg",
                   "acabamento_logo": "vazado"}) is False
    assert regras_impressao.e_multicor(
        manifest, {"incluir_logo": True, "logo": "logos/x.svg",
                   "acabamento_logo": "filamento"}) is True
    assert regras_impressao.e_multicor(
        manifest, {"incluir_qr": True, "qr": "https://x"}) is True
    assert regras_impressao.e_multicor(
        manifest, {"incluir_qr": True, "qr": ""}) is False
    ctx = regras_impressao.contexto_peca(
        cfg, manifest, {"escala": 100}, {"incluir_qr": True, "qr": "https://x"})
    assert ctx["multicor"] is True and ctx["tem_relevo"] is True
    assert ctx["tipo_peca"] == "importado"


def test_regras_importado_cubo_pendurado_e_ponte(cfg):
    cubo = _malha_caixa(20, 20, 10)
    manifest_cubo = _criar_modelo_malha(cfg, "cubo", cubo)
    ctx_cubo = regras_impressao.contexto_peca(cfg, manifest_cubo, {}, {})
    assert ctx_cubo["tipo_peca"] == "importado"
    assert ctx_cubo["overhang"] is False
    assert ctx_cubo["x"] == 20.0 and ctx_cubo["y"] == 20.0 and ctx_cubo["z"] == 10.0
    assert ctx_cubo["contato_mesa_ratio"] == pytest.approx(0.25, rel=1e-3)
    assert ctx_cubo["esbeltez"] == pytest.approx(0.5)
    config_cubo = _config_do_3mf(
        perfis_servico.template_para_geracao(cfg, "abs_normal", ctx_cubo))
    assert config_cubo["enable_support"] == "0"
    assert config_cubo["sparse_infill_density"] == "20%"
    assert config_cubo["brim_width"] == "6"
    assert config_cubo["enable_prime_tower"] == "0"

    esquerda = trimesh.creation.box(extents=(10, 10, 20))
    esquerda.apply_translation([-15, 0, 10])
    direita = trimesh.creation.box(extents=(10, 10, 20))
    direita.apply_translation([15, 0, 10])
    barra = trimesh.creation.box(extents=(40, 10, 5))
    barra.apply_translation([0, 0, 22.5])
    ponte = trimesh.util.concatenate([esquerda, direita, barra])
    manifest_ponte = _criar_modelo_malha(cfg, "ponte", ponte)
    ctx_ponte = regras_impressao.contexto_peca(cfg, manifest_ponte, {}, {})
    assert ctx_ponte["tipo_peca"] == "importado"
    assert ctx_ponte["overhang"] is True
    assert ctx_ponte["overhang_ratio"] > 0.01
    assert ctx_ponte["overhang_area_mm2"] > 1.0
    assert ctx_ponte["z"] == pytest.approx(25.0)
    config_ponte = _config_do_3mf(
        perfis_servico.template_para_geracao(cfg, "abs_normal", ctx_ponte))
    assert config_ponte["enable_support"] == "1"
    assert config_ponte["support_type"] == "normal(auto)"
    assert config_ponte["support_style"] == "default"
    assert config_ponte["support_threshold_angle"] == "35"
    assert config_ponte["support_top_z_distance"] == "0.2"

    # escala altera dimensoes/areas mas nao a classificacao de overhang
    ctx_ponte_50 = regras_impressao.contexto_peca(
        cfg, manifest_ponte, {"escala": 50}, {})
    assert ctx_ponte_50["overhang"] is True
    assert ctx_ponte_50["x"] == pytest.approx(20.0)
    assert ctx_ponte_50["z"] == pytest.approx(12.5)


def test_regras_peca_alta_brim(cfg):
    alta = _malha_caixa(20, 20, 100)
    manifest_alta = _criar_modelo_malha(cfg, "alta", alta)
    ctx_alta = regras_impressao.contexto_peca(cfg, manifest_alta, {}, {})
    assert ctx_alta["z"] == 100.0
    assert ctx_alta["esbeltez"] == 5.0
    config_alta = _config_do_3mf(
        perfis_servico.template_para_geracao(cfg, "abs_normal", ctx_alta))
    assert config_alta["brim_type"] == "auto_brim"
    assert int(config_alta["brim_width"]) >= 6
    assert config_alta["brim_width"] == "8"

    larga = _malha_caixa(100, 100, 20)
    manifest_larga = _criar_modelo_malha(cfg, "larga", larga)
    ctx_larga = regras_impressao.contexto_peca(cfg, manifest_larga, {}, {})
    assert ctx_larga["z"] == 20.0 and ctx_larga["esbeltez"] < 3
    config_larga = _config_do_3mf(
        perfis_servico.template_para_geracao(cfg, "abs_normal", ctx_larga))
    assert config_larga["brim_type"] == "auto_brim"
    assert config_larga["brim_width"] == "6"

    # regra de altura tambem dispara sozinha (z > 80, sem esbeltez)
    cfg_alta_larga = pi.montar_configuracao(
        {"brim_type": "auto_brim", "brim_width": "6"},
        None, None, pi.ler_regras(cfg.perfis_dir),
        {"tipo_peca": "importado", "overhang": False, "z": 90, "esbeltez": 1.0})
    assert cfg_alta_larga["brim_width"] == "8"


def test_contexto_vazio_nao_quebra(cfg):
    ctx = regras_impressao.contexto_peca(cfg, {}, {}, {})
    assert ctx["tipo_peca"] == "generico"
    assert ctx["multicor"] is False and ctx["overhang"] is False
    assert ctx["dimensoes"] is None and ctx["x"] is None
    template = perfis_servico.template_para_geracao(cfg, "abs_normal", {})
    config = _config_do_3mf(template)
    assert config["enable_prime_tower"] == "0"
    assert config["enable_support"] == "0"
    assert config["sparse_infill_density"] == "20%"
    # chaveiro sem parametros validos nao quebra
    ctx_sem_params = regras_impressao.contexto_peca(
        cfg, {"id": "x", "motor": "placa"}, {}, {"qr": "https://x"})
    assert ctx_sem_params["tipo_peca"] == "chaveiro"
    assert ctx_sem_params["dimensoes"] is None


def test_fachada_nucleo_modelos(cfg, monkeypatch):
    from nucleo import modelos
    monkeypatch.setattr(modelos, "PERFIS_DIR", cfg.perfis_dir)
    assert [p["id"] for p in modelos.listar_perfis()] == PERFIS_ESPERADOS
    assert modelos.obter_perfil("abs_normal")["nome"] == "ABS — Normal"
    assert modelos.caminho_perfil_template("limpo") is None
    template = modelos.caminho_perfil_template("pla_rapido")
    assert template and os.path.isfile(template)
    assert _config_do_3mf(template)["layer_height"] == "0.24"


# ------------------------------------------------------------ posicionamento
def test_posicionamento_automatico_cubo_e_chaveiro(cfg):
    template = perfis_servico.template_para_geracao(cfg, "abs_normal", {})
    casos = [
        ("cubo", _malha_caixa(20, 20, 10, deslocamento=(35.0, -12.0, 4.0))),
        ("chaveiro", _malha_caixa(40, 57, 4, deslocamento=(-20.0, -28.5, 0.0))),
    ]
    for nome, malha in casos:
        V = np.asarray(malha.vertices, dtype=float)
        F = np.asarray(malha.faces, dtype=int)
        paint = ["4"] * len(F)
        destino = os.path.join(cfg.saida_dir, "pos_%s.3mf" % nome)
        nv, nt = tresmf.escrever_3mf_generico(destino, V, F, paint, template,
                                              nome_objeto=nome)
        assert nv == len(V) and nt == len(F)
        transform = _transform_build(destino)
        assert transform[:9] == [1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0]
        tx, ty, tz = transform[9], transform[10], transform[11]
        Vt = V + np.array([tx, ty, tz])
        centro = (Vt.min(axis=0) + Vt.max(axis=0)) / 2.0
        assert centro[0] == pytest.approx(150.0, abs=1e-4)
        assert centro[1] == pytest.approx(150.0, abs=1e-4)
        assert Vt[:, 2].min() == pytest.approx(0.0, abs=1e-4)
        assert Vt.min(axis=0)[0] >= -1e-6 and Vt.max(axis=0)[0] <= 300.0 + 1e-6
        assert Vt.min(axis=0)[1] >= -1e-6 and Vt.max(axis=0)[1] <= 300.0 + 1e-6
        assert Vt[:, 2].max() <= 300.0


def test_posicionamento_template_sem_config_fallback_e_area_custom(cfg):
    base = os.path.join(cfg.perfis_dir, "k2pro", "base.3mf")
    blobs = pi.ler_blobs_3mf(base)
    sem_config = dict(blobs)
    sem_config.pop(CONFIG_3MF)
    template_sem = os.path.join(cfg.raiz, "sem_config.3mf")
    _escrever_zip(template_sem, sem_config)
    malha = _malha_caixa(20, 20, 10)
    V = np.asarray(malha.vertices, dtype=float)
    F = np.asarray(malha.faces, dtype=int)
    paint = ["4"] * len(F)

    destino = os.path.join(cfg.saida_dir, "sem_config.3mf")
    tresmf.escrever_3mf_generico(destino, V, F, paint, template_sem)
    tx, ty, tz = _transform_build(destino)[9:12]
    assert (V[:, 0].min() + V[:, 0].max()) / 2.0 + tx == pytest.approx(150.0, abs=1e-4)
    assert (V[:, 1].min() + V[:, 1].max()) / 2.0 + ty == pytest.approx(150.0, abs=1e-4)
    assert V[:, 2].min() + tz == pytest.approx(0.0, abs=1e-4)

    # area imprimivel customizada no config (250 x 220) muda o centro
    settings = pi.ler_settings_de_blobs(blobs)
    settings["printable_area"] = ["0x0", "250x0", "250x220", "0x220"]
    blobs_custom = pi.substituir_config_3mf(blobs, settings)
    template_custom = os.path.join(cfg.raiz, "custom_area.3mf")
    _escrever_zip(template_custom, blobs_custom)
    destino2 = os.path.join(cfg.saida_dir, "custom_area.3mf")
    tresmf.escrever_3mf_generico(destino2, V, F, paint, template_custom)
    tx, ty, tz = _transform_build(destino2)[9:12]
    assert (V[:, 0].min() + V[:, 0].max()) / 2.0 + tx == pytest.approx(125.0, abs=1e-4)
    assert (V[:, 1].min() + V[:, 1].max()) / 2.0 + ty == pytest.approx(110.0, abs=1e-4)


def test_template_limpo_mantem_build_identity(cfg):
    malha = _malha_caixa(20, 20, 10)
    V = np.asarray(malha.vertices, dtype=float)
    F = np.asarray(malha.faces, dtype=int)
    paint = ["4"] * len(F)
    destino = os.path.join(cfg.saida_dir, "limpo_identity.3mf")
    tresmf.escrever_3mf_generico(destino, V, F, paint, None)
    with zipfile.ZipFile(destino) as zf:
        nomes = set(zf.namelist())
        assert "Metadata/project_settings.config" not in nomes
        xml = zf.read("3D/3dmodel.model").decode("utf-8")
    raiz = ET.fromstring(xml)
    item = raiz.find("m:build/m:item", NS_MODELO)
    assert item is not None
    assert item.attrib["transform"] == "1 0 0 0 1 0 0 0 1 0 0 0"
    V_lidos = re_vertices(xml)
    assert np.allclose(V_lidos, V, atol=1e-5)


def re_vertices(xml):
    import re
    pares = re.findall(r'<vertex x="([^"]+)" y="([^"]+)" z="([^"]+)"/>', xml)
    return np.array([[float(a), float(b), float(c)] for a, b, c in pares], dtype=float)
