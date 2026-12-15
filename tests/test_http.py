# -*- coding: utf-8 -*-
import io
import json
import os
import zipfile

import pytest

from conftest import b64, criar_modelo, json_resposta, requisitar, rodar_servidor
from servicos.config import Configuracao


@pytest.fixture
def ambiente(cfg):
    with open(os.path.join(cfg.web_dir, "index.html"), "w", encoding="utf-8") as fh:
        fh.write("<!doctype html><html><body>ok</body></html>")
    with open(os.path.join(cfg.web_dir, "app.js"), "w", encoding="utf-8") as fh:
        fh.write("console.log('ok');")
    with open(os.path.join(cfg.raiz, "segredo.txt"), "w", encoding="utf-8") as fh:
        fh.write("SEGREDO")
    os.makedirs(cfg.logos_dir, exist_ok=True)
    with open(os.path.join(cfg.logos_dir, "logo.svg"), "w", encoding="utf-8") as fh:
        fh.write("<svg xmlns='http://www.w3.org/2000/svg' width='10' height='10'></svg>")
    with open(os.path.join(cfg.logos_dir, "logo.png"), "wb") as fh:
        fh.write(b"\x89PNG\r\n\x1a\nfake")
    os.makedirs(cfg.saida_dir, exist_ok=True)
    with open(os.path.join(cfg.saida_dir, "existente.3mf"), "wb") as fh:
        fh.write(b"3mf-existente")
    criar_modelo(cfg, "m_http")
    criar_modelo(cfg, "chaveiro_qr")
    return cfg


def test_get_estaticos_e_seguranca(ambiente):
    with rodar_servidor(ambiente) as (_srv, porta):
        st, h, corpo = requisitar(porta, "GET", "/")
        assert st == 200
        assert b"<!doctype html>" in corpo
        assert h.get("X-Content-Type-Options") == "nosniff"
        assert h.get("Cache-Control") == "no-store"

        st, h, _ = requisitar(porta, "GET", "/app.js")
        assert st == 200
        assert "javascript" in h.get("Content-Type", "").lower()
        assert h.get("X-Content-Type-Options") == "nosniff"

        for caminho in ("/../app.py", "/%2e%2e/app.py", "/..%2fapp.py",
                        "/%2e%2e%2f%2e%2e%2fapp.py"):
            st, _h, _c = requisitar(porta, "GET", caminho)
            assert st == 404, caminho
        st, _h, _c = requisitar(porta, "GET", "/api/rota_inexistente")
        assert st == 404

        st, _h, _c = requisitar(porta, "GET", "/saida/../segredo.txt")
        assert st in (400, 404)
        st, _h, _c = requisitar(porta, "GET", "/saida/%2e%2e/segredo.txt")
        assert st in (400, 404)
        st, h, corpo = requisitar(porta, "GET", "/saida/existente.3mf")
        assert st == 200 and corpo == b"3mf-existente"
        assert h.get("Content-Disposition") == 'attachment; filename="existente.3mf"'
        assert h.get("X-Content-Type-Options") == "nosniff"

        st, _h, _c = requisitar(porta, "GET", "/logos/../segredo.txt")
        assert st in (400, 404)
        st, _h, _c = requisitar(porta, "GET", "/logos/%2e%2e/segredo.txt")
        assert st in (400, 404)
        st, h, corpo = requisitar(porta, "GET", "/logos/logo.svg")
        assert st == 200 and b"<svg" in corpo
        assert h.get("X-Content-Type-Options") == "nosniff"
        assert h.get("Content-Security-Policy") == "sandbox"
        st, h, corpo = requisitar(porta, "GET", "/logos/logo.png")
        assert st == 200
        assert h.get("X-Content-Type-Options") == "nosniff"
        assert "Content-Security-Policy" not in h
        st, _h, _c = requisitar(porta, "GET", "/logos/nao_existe.svg")
        assert st == 404


def test_host_permitido_e_dns_rebinding(ambiente, monkeypatch):
    with rodar_servidor(ambiente, allowed_hosts={"extra.teste"}) as (_srv, porta):
        st, _h, _c = requisitar(porta, "GET", "/api/modelos", host_header="evil.example")
        assert st == 403
        st, _h, _c = requisitar(porta, "GET", "/api/modelos",
                                host_header="evil.example:%d" % porta)
        assert st == 403
        st, _h, _c = requisitar(porta, "GET", "/api/modelos",
                                host_header="localhost:%d" % porta)
        assert st == 200
        st, _h, _c = requisitar(porta, "GET", "/api/modelos",
                                host_header="[::1]:%d" % porta)
        assert st == 200
        st, _h, _c = requisitar(porta, "GET", "/api/modelos",
                                host_header="extra.teste:%d" % porta)
        assert st == 200
        # POST e DELETE tambem validam Host
        st, _h, _c = requisitar(porta, "POST", "/api/modelos/m_http/estado",
                                {"parametros": {}, "itens": []},
                                host_header="evil.example")
        assert st == 403
        st, _h, _c = requisitar(porta, "DELETE", "/api/modelos/m_http",
                                host_header="evil.example")
        assert st == 403
        # host extra via variavel de ambiente (cria novo servidor)
    monkeypatch.setenv("CENTRO_HOSTS_EXTRAS", "viaenv.teste")
    with rodar_servidor(ambiente) as (_srv, porta):
        st, _h, _c = requisitar(porta, "GET", "/api/modelos",
                                host_header="viaenv.teste:%d" % porta)
        assert st == 200


def test_origin_e_content_type(ambiente):
    with rodar_servidor(ambiente) as (_srv, porta):
        base = "http://127.0.0.1:%d" % porta
        # Content-Type obrigatorio em POST
        st, _h, _c = requisitar(porta, "POST", "/api/modelos/m_http/estado",
                                {"parametros": {}, "itens": []}, content_type=None)
        assert st == 415
        st, _h, _c = requisitar(porta, "POST", "/api/modelos/m_http/estado",
                                {"parametros": {}, "itens": []}, content_type="text/plain")
        assert st == 415
        st, _h, corpo = requisitar(porta, "POST", "/api/modelos/m_http/estado",
                                   {"parametros": {"valor": "v"}, "itens": []},
                                   content_type="application/json; charset=utf-8")
        assert st == 200 and json_resposta(corpo)["ok"] is True

        # Origin de outra origem rejeitado; mesma origem aceito; sem Origin aceito
        st, _h, _c = requisitar(porta, "POST", "/api/modelos/m_http/estado",
                                {"parametros": {}, "itens": []},
                                headers={"Origin": "http://evil.example"})
        assert st == 403
        st, _h, _c = requisitar(porta, "POST", "/api/modelos/m_http/estado",
                                {"parametros": {}, "itens": []},
                                headers={"Origin": "http://127.0.0.1:1"})
        assert st == 403
        st, _h, _c = requisitar(porta, "POST", "/api/modelos/m_http/estado",
                                {"parametros": {}, "itens": []},
                                headers={"Origin": "null"})
        assert st == 403
        st, _h, _c = requisitar(porta, "POST", "/api/modelos/m_http/estado",
                                {"parametros": {}, "itens": []},
                                headers={"Origin": base})
        assert st == 200
        st, _h, _c = requisitar(porta, "POST", "/api/modelos/m_http/estado",
                                {"parametros": {}, "itens": []})
        assert st == 200
        # DELETE valida Origin
        criar_modelo(ambiente, "m_del_origin")
        st, _h, _c = requisitar(porta, "DELETE", "/api/modelos/m_del_origin",
                                headers={"Origin": "http://evil.example"})
        assert st == 403
        assert os.path.isdir(os.path.join(ambiente.modelos_dir, "m_del_origin"))
        st, _h, _c = requisitar(porta, "DELETE", "/api/modelos/m_del_origin",
                                headers={"Origin": base})
        assert st == 200


def test_body_json_limites_e_erros(ambiente):
    with rodar_servidor(ambiente) as (_srv, porta):
        st, _h, corpo = requisitar(porta, "POST", "/api/modelos/m_http/estado",
                                   corpo="{", content_type="application/json")
        assert st == 400 and "erro" in json_resposta(corpo)
        st, _h, corpo = requisitar(porta, "POST", "/api/modelos/m_http/estado",
                                   corpo="[1, 2]", content_type="application/json")
        assert st == 400
        st, _h, corpo = requisitar(porta, "POST", "/api/modelos/m_http/estado",
                                   corpo=b"", content_type="application/json")
        assert st == 200  # corpo vazio equivale a {}
        st, _h, corpo = requisitar(porta, "POST", "/api/modelos/m_http/estado",
                                   corpo=b"x" * 200, content_type="application/json")
        assert st == 400
    cfg_pequeno = Configuracao(raiz=ambiente.raiz, limite_json=20)
    with rodar_servidor(cfg_pequeno) as (_srv, porta):
        st, _h, corpo = requisitar(porta, "POST", "/api/modelos/m_http/estado",
                                   corpo=json.dumps({"parametros": {"a": "x" * 50},
                                                     "itens": []}),
                                   content_type="application/json")
        assert st == 400
        assert "muito grande" in json_resposta(corpo)["erro"]


def test_endpoints_api_completos(ambiente):
    with rodar_servidor(ambiente) as (_srv, porta):
        st, _h, corpo = requisitar(porta, "GET", "/api/perfis")
        dados = json_resposta(corpo)
        assert st == 200 and dados["ok"] is True and dados["padrao"] == "abs_normal"
        assert [m["id"] for m in dados["materiais"]] == ["abs", "petg", "pla"]
        assert [q["id"] for q in dados["qualidades"]] == ["rapido", "normal", "qualidade"]
        assert len(dados["perfis"]) == 9
        assert dados["perfis"][0]["id"] == "abs_rapido"
        assert all(p["id"] != "limpo" for p in dados["perfis"])
        assert all({"id", "nome", "descricao", "material", "qualidade"} <= set(p)
                   for p in dados["perfis"])

        st, _h, corpo = requisitar(porta, "GET", "/api/modelos")
        dados = json_resposta(corpo)
        assert st == 200 and dados["ok"] is True
        ids = [m["id"] for m in dados["modelos"]]
        assert "m_http" in ids and "chaveiro_qr" in ids
        for m in dados["modelos"]:
            assert not any(k.startswith("_") for k in m)
            assert "estado" in m and "erro" in m

        # logos via API
        st, _h, corpo = requisitar(porta, "GET", "/api/logos")
        assert st == 200 and any(x["nome"] == "logo.svg" for x in json_resposta(corpo)["logos"])
        st, _h, corpo = requisitar(porta, "POST", "/api/logos",
                                   {"nome": "Novo Logo.png", "conteudo": b64(b"PNGDATA")})
        dados = json_resposta(corpo)
        assert st == 200 and dados["nome"] == "Novo_Logo.png"
        assert os.path.isfile(os.path.join(ambiente.logos_dir, "Novo_Logo.png"))
        st, _h, corpo = requisitar(porta, "GET", dados["url"])
        assert st == 200 and corpo == b"PNGDATA"
        st, _h, corpo = requisitar(porta, "POST", "/api/logos",
                                   {"nome": "x.exe", "conteudo": b64(b"x")})
        assert st == 400

        # estado
        st, _h, corpo = requisitar(porta, "POST", "/api/modelos/m_http/estado",
                                   {"parametros": {"valor": "abc"},
                                    "itens": [{"nome": "Ana"}]})
        dados = json_resposta(corpo)
        assert st == 200 and dados["ok"] and dados["estado"]["parametros"]["valor"] == "abc"

        # preview
        st, _h, corpo = requisitar(porta, "POST", "/api/modelos/m_http/preview",
                                   {"parametros": {"valor": "pv"}, "item": {"nome": "Bia"}})
        dados = json_resposta(corpo)
        assert st == 200 and dados["ok"]
        assert dados["preview"]["eco_parametros"] == {"valor": "pv"}

        # gerar (perfil padrao abs_normal)
        st, _h, corpo = requisitar(porta, "POST", "/api/modelos/m_http/gerar",
                                   {"parametros": {"valor": "g"},
                                    "itens": [{"nome": "Ana"}, {"nome": "Ana"}]})
        dados = json_resposta(corpo)
        assert st == 200 and dados["ok"] is True
        assert dados["perfil"] == "abs_normal" and dados["perfil_nome"] == "ABS — Normal"
        assert len(dados["resultados"]) == 2
        assert all(r["perfil"] == "abs_normal" for r in dados["resultados"])
        arq = dados["resultados"][0]["arquivo"]
        assert arq == "teste_Ana.3mf"
        assert os.path.isfile(os.path.join(ambiente.saida_dir, arq))
        st, h, corpo2 = requisitar(porta, "GET", "/saida/" + arq)
        assert st == 200 and h.get("Content-Disposition", "").endswith('filename="%s"' % arq)

        # perfil limpo continua aceito internamente
        st, _h, corpo = requisitar(porta, "POST", "/api/modelos/m_http/gerar",
                                   {"parametros": {}, "itens": [{"nome": "Limpo"}],
                                    "perfil": "limpo"})
        dados = json_resposta(corpo)
        assert st == 200 and dados["ok"] is True
        assert dados["perfil"] == "limpo"
        assert dados["perfil_nome"] == "Sem perfil (limpo)"
        assert dados["resultados"][0]["perfil"] == "limpo"

        # chaveiro_qr com perfil novo
        st, _h, corpo = requisitar(porta, "POST", "/api/modelos/chaveiro_qr/gerar",
                                   {"parametros": {}, "itens": [{"nome": "Ana"}],
                                    "perfil": "abs_normal"})
        dados = json_resposta(corpo)
        assert st == 200 and dados["ok"] is True
        assert dados["perfil"] == "abs_normal"
        assert dados["perfil_nome"] == "ABS — Normal"

        # gerar perfil invalido (inclusive perfis antigos) -> 400
        for perfil_invalido in ("inexistente", "k2pro_abs_v2", "k2pro_abs_v1"):
            st, _h, corpo = requisitar(porta, "POST", "/api/modelos/m_http/gerar",
                                       {"parametros": {}, "itens": [{"nome": "A"}],
                                        "perfil": perfil_invalido})
            assert st == 400
            assert json_resposta(corpo)["erro"].startswith("Perfil de impressão inválido:")

        # zip
        st, h, corpo = requisitar(porta, "POST", "/api/zip",
                                  {"arquivos": [arq, "existente.3mf"]})
        assert st == 200
        assert h.get("Content-Type") == "application/zip"
        assert h.get("Content-Disposition") == 'attachment; filename="arquivos.zip"'
        with zipfile.ZipFile(io.BytesIO(corpo)) as zf:
            assert sorted(zf.namelist()) == sorted([arq, "existente.3mf"])
        st, _h, corpo = requisitar(porta, "POST", "/api/zip", {"arquivos": ["../x.3mf"]})
        assert st == 400

        # importar validacoes basicas
        st, _h, corpo = requisitar(porta, "POST", "/api/importar",
                                   {"nome_arquivo": "", "conteudo": ""})
        assert st == 400
        st, _h, corpo = requisitar(porta, "POST", "/api/importar",
                                   {"nome_arquivo": "a.obj", "conteudo": b64(b"x" * 30)})
        assert st == 400
        assert "Formato não suportado" in json_resposta(corpo)["erro"]

        # modelo inexistente
        st, _h, corpo = requisitar(porta, "POST", "/api/modelos/nao_existe/estado",
                                   {"parametros": {}, "itens": []})
        assert st == 404
        assert "Modelo nao encontrado" in json_resposta(corpo)["erro"]

        # DELETE protegido / inexistente / valido
        st, _h, corpo = requisitar(porta, "DELETE", "/api/modelos/chaveiro_qr")
        assert st == 400
        assert json_resposta(corpo)["erro"] == "O modelo base Chaveiro QR não pode ser excluído."
        st, _h, corpo = requisitar(porta, "DELETE", "/api/modelos/nao_existe")
        assert st == 404
        assert json_resposta(corpo)["erro"] == "Modelo não encontrado."
        st, _h, corpo = requisitar(porta, "DELETE", "/api/modelos/%2e%2e")
        assert st == 400
        assert json_resposta(corpo)["erro"] == "Modelo inválido."
        st, _h, corpo = requisitar(porta, "DELETE", "/api/modelos/..%2f..")
        assert st == 400
        assert os.path.isdir(os.path.join(ambiente.modelos_dir, "m_http"))
        criar_modelo(ambiente, "m_apagar")
        st, _h, corpo = requisitar(porta, "DELETE", "/api/modelos/m_apagar")
        assert st == 200 and json_resposta(corpo) == {"ok": True, "id": "m_apagar"}
        assert not os.path.exists(os.path.join(ambiente.modelos_dir, "m_apagar"))


def test_upload_logo_limite_http(ambiente):
    cfg_peq = Configuracao(raiz=ambiente.raiz, limite_logo=10)
    with rodar_servidor(cfg_peq) as (_srv, porta):
        st, _h, corpo = requisitar(porta, "POST", "/api/logos",
                                   {"nome": "grande.png", "conteudo": b64(b"x" * 11)})
        assert st == 400
        assert "grande" in json_resposta(corpo)["erro"]
        st, _h, _c = requisitar(porta, "POST", "/api/logos",
                                {"nome": "ok.png", "conteudo": b64(b"x" * 10)})
        assert st == 200
