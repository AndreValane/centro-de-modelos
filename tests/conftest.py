# -*- coding: utf-8 -*-
import base64
import http.client
import json
import os
import shutil
import threading
from contextlib import contextmanager

import pytest

from servidor.http import criar_servidor
from servicos.config import Configuracao

RAIZ_PROJETO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PLUGIN_FAKE = r'''# -*- coding: utf-8 -*-
import json
import os


def visualizar(parametros, item):
    return {
        "frente": None,
        "verso": None,
        "vista3d": {"tipo": "malha", "vertices": [], "triangulos": [], "cores": []},
        "info": ["fake:" + str((parametros or {}).get("valor", ""))],
        "avisos": [],
        "arquivo_sugerido": "fake.3mf",
        "eco_parametros": parametros or {},
        "eco_item": item or {},
    }


def gerar(parametros, item, dir_saida, caminho_template, nome_arquivo=None):
    nome = nome_arquivo or ("fake_" + str((parametros or {}).get("valor", "x")) + ".3mf")
    nome = os.path.basename(str(nome).replace("\\", "/"))
    if not nome.lower().endswith(".3mf"):
        nome += ".3mf"
    destino = os.path.join(dir_saida, nome)
    with open(destino, "wb") as fh:
        fh.write(b"fake-3mf:" + json.dumps({"p": parametros or {}, "i": item or {},
                                            "t": caminho_template}).encode("utf-8"))
    return {
        "arquivo": nome,
        "caminho": destino,
        "verts": 3,
        "tris": 1,
        "tamanho_mb": round(os.path.getsize(destino) / 1e6, 2),
        "avisos": ["aviso fake"],
        "info": ["info fake"],
    }
'''

PLUGIN_COM_HOOKS = r'''# -*- coding: utf-8 -*-
import json
import os


def salvar_estado(caminho, estado):
    dados = {"parametros": dict(estado.get("parametros") or {}),
             "itens": list(estado.get("itens") or [])}
    dados["parametros"]["salvo_por_hook"] = True
    with open(caminho, "w", encoding="utf-8") as fh:
        json.dump(dados, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def carregar_estado(caminho):
    with open(caminho, encoding="utf-8") as fh:
        dados = json.load(fh)
    dados.setdefault("parametros", {})["lido_por_hook"] = True
    dados.setdefault("itens", [])
    return dados


def visualizar(parametros, item):
    return {"vista3d": {"tipo": "malha", "vertices": [], "triangulos": [], "cores": []},
            "info": [], "avisos": []}


def gerar(parametros, item, dir_saida, caminho_template, nome_arquivo=None):
    nome = nome_arquivo or "hook.3mf"
    with open(os.path.join(dir_saida, nome), "wb") as fh:
        fh.write(b"x")
    return {"arquivo": nome, "verts": 0, "tris": 0, "tamanho_mb": 0.0,
            "avisos": [], "info": []}
'''


def criar_modelo(cfg, id_modelo="modelo_teste", nome="Modelo Teste", plugin=PLUGIN_FAKE,
                 manifest_extra=None, estado_texto=None, criar_pasta=True):
    pasta = os.path.join(cfg.modelos_dir, id_modelo)
    if criar_pasta:
        os.makedirs(pasta, exist_ok=True)
    manifest = {
        "id": id_modelo,
        "nome": nome,
        "descricao": "modelo de teste",
        "icone": "🧪",
        "schema_modelo": 1,
        "motor": "placa",
        "layout": "fixo",
        "prefixo_arquivo": "teste",
        "campos": [
            {"id": "nome", "rotulo": "Nome", "tipo": "texto", "padrao": ""},
        ],
        "parametros": [
            {"id": "valor", "rotulo": "Valor", "tipo": "texto", "padrao": "x"},
        ],
    }
    if manifest_extra:
        manifest.update(manifest_extra)
    with open(os.path.join(pasta, "modelo.json"), "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=2)
    with open(os.path.join(pasta, "gerador.py"), "w", encoding="utf-8") as fh:
        fh.write(plugin)
    if estado_texto is not None:
        with open(os.path.join(pasta, "dados.json"), "w", encoding="utf-8") as fh:
            fh.write(estado_texto)
    return pasta


@pytest.fixture
def cfg(tmp_path):
    raiz = tmp_path / "gerador"
    c = Configuracao(raiz=str(raiz))
    for pasta in (c.modelos_dir, c.perfis_dir, c.logos_dir, c.saida_dir, c.web_dir):
        os.makedirs(pasta, exist_ok=True)
    origem = os.path.join(RAIZ_PROJETO, "perfis")
    if os.path.isdir(origem):
        shutil.copytree(origem, c.perfis_dir, dirs_exist_ok=True)
    return c


@contextmanager
def rodar_servidor(cfg, allowed_hosts=None):
    servidor = criar_servidor(cfg, "127.0.0.1", 0, allowed_hosts=allowed_hosts)
    porta = servidor.server_address[1]
    thread = threading.Thread(target=servidor.serve_forever, daemon=True)
    thread.start()
    try:
        yield servidor, porta
    finally:
        servidor.shutdown()
        servidor.server_close()
        thread.join(timeout=5)


def requisitar(porta, metodo, caminho, corpo=None, headers=None, content_type="application/json",
               host_header=None):
    cabecalhos = dict(headers or {})
    if host_header is not None:
        cabecalhos["Host"] = host_header
    dados = None
    if corpo is not None:
        if isinstance(corpo, (dict, list)):
            dados = json.dumps(corpo).encode("utf-8")
        elif isinstance(corpo, str):
            dados = corpo.encode("utf-8")
        else:
            dados = corpo
        if content_type is not None and "Content-Type" not in cabecalhos:
            cabecalhos["Content-Type"] = content_type
    conn = http.client.HTTPConnection("127.0.0.1", porta, timeout=15)
    try:
        conn.request(metodo, caminho, body=dados, headers=cabecalhos)
        resp = conn.getresponse()
        bruto = resp.read()
        return resp.status, dict(resp.getheaders()), bruto
    finally:
        conn.close()


def json_resposta(bruto):
    return json.loads(bruto.decode("utf-8"))


def b64(dados):
    if isinstance(dados, str):
        dados = dados.encode("utf-8")
    return base64.b64encode(dados).decode("ascii")
