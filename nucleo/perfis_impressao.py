# -*- coding: utf-8 -*-
"""Motor de perfis de impressao (material x qualidade + regras por peca).

Estrutura em disco (perfis_dir):
    k2pro/base.3mf         3MF base da Creality K2 Pro 0.4 mm
    materiais/<id>.json    {"id", "nome", "descricao", "ordem", "ajustes"}
    qualidades/<id>.json   {"id", "nome", "descricao", "ordem", "ajustes"}
    regras.json            {"versao", "regras": [{"id", "quando", "ajustes"}]}

Os JSONs de material/qualidade sao descobertos dinamicamente: adicionar um
material novo e so criar o arquivo. A montagem da configuracao e pura e segue
a ordem: base -> material -> qualidade -> regras da peca (as regras vencem).
"""
import copy
import hashlib
import json
import math
import os
import tempfile
import threading
import zipfile

from . import caminhos, constantes
from .erros import NaoEncontrado, Validacao

PERFIL_LIMPO = "limpo"
PERFIL_LIMPO_INFO = {
    "id": PERFIL_LIMPO,
    "nome": "Sem perfil (limpo)",
    "descricao": "3MF com geometria e cores, sem configurações de impressora/fatiador.",
    "material": "",
    "qualidade": "",
}

_ARQUIVO_BASE = os.path.join("k2pro", "base.3mf")
_ARQUIVO_REGRAS = "regras.json"
_CONFIG_3MF = "Metadata/project_settings.config"
_MODELO_3MF = "3D/3dmodel.model"
_AUSENTE = object()

_OPERADORES = {"eq", "ne", "gt", "gte", "lt", "lte", "in", "not_in", "entre", "existe"}
_LOCK_CACHE = threading.Lock()
_CACHE_DIR_PADRAO = ".cache_perfis"


def _caminho_base(perfis_dir=None):
    return os.path.abspath(str(perfis_dir or constantes.PERFIS_DIR))


def _aviso(mensagem):
    print("AVISO: " + mensagem)


def _numero(valor):
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        return None
    if not math.isfinite(float(valor)):
        return None
    return float(valor)


def _ler_json(caminho):
    with open(caminho, encoding="utf-8-sig") as fh:
        return json.load(fh)


# --------------------------------------------------------------- descoberta
def _validar_opcoes_condicao(condicao, origem):
    if not isinstance(condicao, dict):
        raise Validacao("%s: 'quando' deve ser um objeto." % origem)
    for chave, esperado in condicao.items():
        if not isinstance(chave, str) or not chave.strip():
            raise Validacao("%s: chave de condicao invalida: %r" % (origem, chave))
        if isinstance(esperado, dict):
            for operador, alvo in esperado.items():
                if operador not in _OPERADORES:
                    raise Validacao("%s: operador desconhecido em '%s': %r"
                                    % (origem, chave, operador))
                if operador in ("gt", "gte", "lt", "lte"):
                    if isinstance(alvo, bool) or not isinstance(alvo, (int, float)):
                        raise Validacao("%s: operador '%s' em '%s' exige numero."
                                        % (origem, operador, chave))
                elif operador in ("in", "not_in"):
                    if not isinstance(alvo, list):
                        raise Validacao("%s: operador '%s' em '%s' exige lista."
                                        % (origem, operador, chave))
                elif operador == "entre":
                    if (not isinstance(alvo, (list, tuple)) or len(alvo) != 2
                            or any(isinstance(x, bool) or not isinstance(x, (int, float))
                                   for x in alvo)):
                        raise Validacao("%s: operador 'entre' em '%s' exige [min, max]."
                                        % (origem, chave))
                elif operador == "existe":
                    if not isinstance(alvo, bool):
                        raise Validacao("%s: operador 'existe' em '%s' exige true/false."
                                        % (origem, chave))
        elif not isinstance(esperado, (bool, int, float, str)) and esperado is not None:
            raise Validacao("%s: valor invalido para condicao '%s': %r"
                            % (origem, chave, esperado))


def _ler_definicoes(pasta, rotulo):
    """Le todos os JSONs de uma pasta (materiais/ ou qualidades/).

    Arquivos invalidos sao ignorados com AVISO para nao quebrar a listagem.
    """
    definicoes = []
    vistos = set()
    if not os.path.isdir(pasta):
        return definicoes
    for nome_arq in sorted(os.listdir(pasta)):
        if not nome_arq.lower().endswith(".json"):
            continue
        caminho = os.path.join(pasta, nome_arq)
        if not os.path.isfile(caminho):
            continue
        stem = os.path.splitext(nome_arq)[0]
        try:
            dados = _ler_json(caminho)
        except Exception as erro:
            _aviso("%s invalido em %s (%s)" % (rotulo, caminho, erro))
            continue
        if not isinstance(dados, dict):
            _aviso("%s invalido em %s (conteudo nao e objeto)" % (rotulo, caminho))
            continue
        pid = dados.get("id")
        if not isinstance(pid, str) or not caminhos.id_valido(pid) or pid != stem:
            _aviso("%s invalido em %s (id %r deve ser valido e igual ao nome do arquivo)"
                   % (rotulo, caminho, pid))
            continue
        if pid in vistos:
            _aviso("%s duplicado ignorado em %s" % (rotulo, caminho))
            continue
        nome = dados.get("nome")
        if not isinstance(nome, str) or not nome.strip():
            _aviso("%s invalido em %s ('nome' obrigatorio)" % (rotulo, caminho))
            continue
        descricao = dados.get("descricao", "")
        if descricao is None:
            descricao = ""
        if not isinstance(descricao, str):
            _aviso("%s invalido em %s ('descricao' deve ser texto)" % (rotulo, caminho))
            continue
        ajustes = dados.get("ajustes")
        if not isinstance(ajustes, dict):
            _aviso("%s invalido em %s ('ajustes' deve ser um objeto)" % (rotulo, caminho))
            continue
        for chave, valor in ajustes.items():
            if not isinstance(chave, str) or not chave.strip():
                _aviso("%s invalido em %s (chave de ajuste invalida)" % (rotulo, caminho))
                break
            if isinstance(valor, float) and not math.isfinite(valor):
                _aviso("%s invalido em %s (valor nao finito em '%s')"
                       % (rotulo, caminho, chave))
                break
        else:
            ordem = _numero(dados.get("ordem"))
            item = {
                "id": pid,
                "nome": nome.strip(),
                "descricao": descricao.strip(),
                "ordem": ordem,
                "ajustes": copy.deepcopy(ajustes),
                "_arquivo": os.path.abspath(caminho),
            }
            vistos.add(pid)
            definicoes.append(item)
    definicoes.sort(key=lambda d: (
        0 if d["ordem"] is not None else 1,
        d["ordem"] if d["ordem"] is not None else 0.0,
        d["nome"].casefold(),
        d["id"],
    ))
    return definicoes


def listar_materiais(perfis_dir=None):
    base = _caminho_base(perfis_dir)
    return _ler_definicoes(os.path.join(base, "materiais"), "material")


def listar_qualidades(perfis_dir=None):
    base = _caminho_base(perfis_dir)
    return _ler_definicoes(os.path.join(base, "qualidades"), "qualidade")


def _perfil_combinado(material, qualidade):
    descricoes = [d for d in (material.get("descricao"), qualidade.get("descricao")) if d]
    return {
        "id": "%s_%s" % (material["id"], qualidade["id"]),
        "nome": "%s — %s" % (material["nome"], qualidade["nome"]),
        "descricao": " · ".join(descricoes),
        "material": material["id"],
        "qualidade": qualidade["id"],
    }


def _publico(dados):
    return {k: v for k, v in dados.items() if not k.startswith("_")}


def listar_catalogo(perfis_dir=None):
    """Retorna {materiais, qualidades, perfis} completos (com ajustes/arquivos)."""
    materiais = listar_materiais(perfis_dir)
    qualidades = listar_qualidades(perfis_dir)
    perfis = [_perfil_combinado(m, q) for m in materiais for q in qualidades]
    return {"materiais": materiais, "qualidades": qualidades, "perfis": perfis}


def listar_catalogo_publico(perfis_dir=None):
    """Contrato publico de GET /api/perfis (sem ajustes nem caminhos internos)."""
    catalogo = listar_catalogo(perfis_dir)
    return {
        "materiais": [
            {"id": m["id"], "nome": m["nome"], "descricao": m["descricao"]}
            for m in catalogo["materiais"]
        ],
        "qualidades": [
            {"id": q["id"], "nome": q["nome"], "descricao": q["descricao"]}
            for q in catalogo["qualidades"]
        ],
        "perfis": [dict(p) for p in catalogo["perfis"]],
    }


def obter_definicao(id_perfil, perfis_dir=None):
    """Resolve um id material_qualidade nas definicoes completas."""
    pid = str(id_perfil or "").strip()
    if pid == PERFIL_LIMPO:
        return {"limpo": True, "perfil": dict(PERFIL_LIMPO_INFO)}
    if not caminhos.id_valido(pid):
        raise Validacao("id de perfil invalido: %r" % (id_perfil,))
    catalogo = listar_catalogo(perfis_dir)
    for material in catalogo["materiais"]:
        for qualidade in catalogo["qualidades"]:
            if "%s_%s" % (material["id"], qualidade["id"]) == pid:
                return {
                    "limpo": False,
                    "material": material,
                    "qualidade": qualidade,
                    "perfil": _perfil_combinado(material, qualidade),
                }
    raise NaoEncontrado("Perfil nao encontrado: %s" % pid)


# ------------------------------------------------------------------- regras
def ler_regras(perfis_dir=None):
    """Le e valida regras.json; ausente = sem regras; invalido = Validacao."""
    caminho = os.path.join(_caminho_base(perfis_dir), _ARQUIVO_REGRAS)
    if not os.path.isfile(caminho):
        return []
    try:
        dados = _ler_json(caminho)
    except Exception as erro:
        raise Validacao("Regras de impressao invalidas em %s: %s" % (caminho, erro)) from erro
    if isinstance(dados, dict):
        lista = dados.get("regras", [])
    elif isinstance(dados, list):
        lista = dados
    else:
        raise Validacao("Regras de impressao invalidas em %s: esperado objeto ou lista."
                        % caminho)
    if not isinstance(lista, list):
        raise Validacao("Regras de impressao invalidas em %s: 'regras' deve ser lista."
                        % caminho)
    regras = []
    for indice, regra in enumerate(lista):
        origem = "regra #%d de %s" % (indice + 1, _ARQUIVO_REGRAS)
        if not isinstance(regra, dict):
            raise Validacao("%s deve ser um objeto." % origem)
        rid = regra.get("id", "regra_%d" % (indice + 1))
        if not isinstance(rid, str) or not rid.strip():
            raise Validacao("%s tem id invalido." % origem)
        quando = regra.get("quando", {})
        if quando is None:
            quando = {}
        _validar_opcoes_condicao(quando, "%s (%s)" % (origem, rid))
        ajustes = regra.get("ajustes")
        if not isinstance(ajustes, dict):
            raise Validacao("%s (%s): 'ajustes' deve ser um objeto." % (origem, rid))
        descricao = regra.get("descricao", "")
        regras.append({
            "id": rid.strip(),
            "descricao": str(descricao or ""),
            "quando": copy.deepcopy(quando),
            "ajustes": copy.deepcopy(ajustes),
        })
    return regras


def _como_bool(valor):
    if isinstance(valor, bool):
        return valor
    if valor is None:
        return False
    if isinstance(valor, str):
        return valor.strip().lower() in ("1", "true", "sim", "s", "yes", "on")
    return bool(valor)


def _operador_corresponde(valor, operador, alvo):
    if operador == "existe":
        tem = valor is not _AUSENTE and valor is not None
        return tem == bool(alvo)
    if valor is _AUSENTE or valor is None:
        return False
    if operador == "eq":
        return valor == alvo
    if operador == "ne":
        return valor != alvo
    if operador in ("gt", "gte", "lt", "lte", "entre"):
        atual = _numero(valor)
        if atual is None:
            return False
        if operador == "entre":
            return float(alvo[0]) <= atual <= float(alvo[1])
        limite = _numero(alvo)
        if limite is None:
            return False
        if operador == "gt":
            return atual > limite
        if operador == "gte":
            return atual >= limite
        if operador == "lt":
            return atual < limite
        return atual <= limite
    if operador == "in":
        return valor in alvo
    if operador == "not_in":
        return valor not in alvo
    raise Validacao("Operador de condicao desconhecido: %r" % (operador,))


def condicao_corresponde(contexto, quando):
    """Testa uma condicao declarativa contra o contexto da peca."""
    if not quando:
        return True
    if not isinstance(quando, dict):
        return False
    contexto = contexto if isinstance(contexto, dict) else {}
    for chave, esperado in quando.items():
        valor = contexto.get(chave, _AUSENTE)
        if isinstance(esperado, bool):
            atual = False if valor is _AUSENTE or valor is None else _como_bool(valor)
            if atual != esperado:
                return False
        elif isinstance(esperado, dict):
            for operador, alvo in esperado.items():
                if not _operador_corresponde(valor, operador, alvo):
                    return False
        else:
            if valor is _AUSENTE:
                return False
            if isinstance(esperado, (int, float)) and not isinstance(esperado, bool):
                atual = _numero(valor)
                if atual is None or atual != float(esperado):
                    return False
            elif valor != esperado:
                return False
    return True


def regras_aplicaveis(contexto, regras):
    lista = regras.get("regras") if isinstance(regras, dict) else regras
    if not isinstance(lista, list):
        return []
    return [r for r in lista
            if isinstance(r, dict) and condicao_corresponde(contexto, r.get("quando"))]


def aplicar_ajustes(base, ajustes):
    """Retorna copia de base com ajustes (dict) sobrescritos."""
    resultado = copy.deepcopy(dict(base)) if isinstance(base, dict) else {}
    if ajustes is None:
        return resultado
    if not isinstance(ajustes, dict):
        raise Validacao("Ajustes de perfil devem ser um objeto.")
    for chave, valor in ajustes.items():
        resultado[str(chave)] = copy.deepcopy(valor)
    return resultado


def montar_configuracao(base_settings, material, qualidade, regras, contexto):
    """Monta project_settings.config: base -> material -> qualidade -> regras."""
    config = copy.deepcopy(dict(base_settings)) if isinstance(base_settings, dict) else {}
    for definicao in (material, qualidade):
        if isinstance(definicao, dict):
            config = aplicar_ajustes(config, definicao.get("ajustes"))
    for regra in regras_aplicaveis(contexto or {}, regras):
        config = aplicar_ajustes(config, regra.get("ajustes"))
    return config


# ------------------------------------------------------------- 3MF base
def ler_blobs_3mf(caminho):
    caminho = os.fspath(caminho)
    if not os.path.isfile(caminho):
        raise Validacao("3MF base nao encontrado: %s" % caminho)
    try:
        with zipfile.ZipFile(caminho) as zf:
            return {nome: zf.read(nome) for nome in zf.namelist()}
    except (zipfile.BadZipFile, OSError) as erro:
        raise Validacao("3MF base invalido ou ilegivel (%s): %s" % (caminho, erro)) from erro


def ler_settings_de_blobs(blobs):
    dados = blobs.get(_CONFIG_3MF) if isinstance(blobs, dict) else None
    if dados is None:
        raise Validacao("3MF base sem %s." % _CONFIG_3MF)
    try:
        settings = json.loads(dados.decode("utf-8-sig"))
    except Exception as erro:
        raise Validacao("Configuracao invalida em %s do 3MF base: %s"
                        % (_CONFIG_3MF, erro)) from erro
    if not isinstance(settings, dict):
        raise Validacao("Configuracao em %s do 3MF base deve ser um objeto JSON."
                        % _CONFIG_3MF)
    return settings


def config_para_bytes(config):
    return json.dumps(config, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def substituir_config_3mf(blobs, config):
    novos = dict(blobs)
    novos[_CONFIG_3MF] = config_para_bytes(config)
    return novos


def _hash_arquivo(caminho):
    if not caminho or not os.path.isfile(caminho):
        return "ausente"
    digest = hashlib.sha1()
    with open(caminho, "rb") as fh:
        for bloco in iter(lambda: fh.read(65536), b""):
            digest.update(bloco)
    return digest.hexdigest()


def gerar_template_cache(perfis_dir, cache_dir, id_perfil, contexto=None):
    """Gera (ou reutiliza) o template 3MF do perfil com as regras do contexto.

    Retorna o caminho absoluto do .3mf em cache; None para o perfil "limpo".
    O cache e enderecado por sha1(perfil + contexto + conteudo dos JSONs/base)
    e gravado de forma atomica (tmp + os.replace) e thread-safe.
    """
    pid = str(id_perfil or "").strip()
    if pid == PERFIL_LIMPO:
        return None
    base = _caminho_base(perfis_dir)
    definicao = obter_definicao(pid, base)
    material = definicao["material"]
    qualidade = definicao["qualidade"]
    base_3mf = os.path.join(base, _ARQUIVO_BASE)
    regras_arquivo = os.path.join(base, _ARQUIVO_REGRAS)
    if not os.path.isfile(base_3mf):
        raise Validacao("3MF base nao encontrado: %s" % base_3mf)
    regras = ler_regras(base)
    contexto = contexto if isinstance(contexto, dict) else {}
    try:
        contexto_txt = json.dumps(contexto, sort_keys=True, ensure_ascii=False,
                                  separators=(",", ":"), default=str, allow_nan=False)
    except (TypeError, ValueError) as erro:
        raise Validacao("Contexto da peca invalido: %s" % erro) from erro
    assinatura = "|".join([
        pid,
        _hash_arquivo(material.get("_arquivo")),
        _hash_arquivo(qualidade.get("_arquivo")),
        _hash_arquivo(base_3mf),
        _hash_arquivo(regras_arquivo),
        contexto_txt,
    ])
    chave = hashlib.sha1(assinatura.encode("utf-8")).hexdigest()
    cache = os.path.abspath(str(cache_dir or os.path.join(
        os.path.dirname(base), "saida", _CACHE_DIR_PADRAO)))
    alvo = os.path.join(cache, chave + ".3mf")
    if os.path.isfile(alvo):
        return alvo
    with _LOCK_CACHE:
        if os.path.isfile(alvo):
            return alvo
        try:
            os.makedirs(cache, exist_ok=True)
        except OSError as erro:
            raise Validacao("Nao foi possivel criar o cache de perfis: %s" % erro) from erro
        try:
            blobs = ler_blobs_3mf(base_3mf)
            settings = ler_settings_de_blobs(blobs)
            config = montar_configuracao(settings, material, qualidade, regras, contexto)
            blobs_final = substituir_config_3mf(blobs, config)
            if _MODELO_3MF not in blobs_final:
                raise Validacao("3MF base invalido: %s ausente." % _MODELO_3MF)
            fd, tmp = tempfile.mkstemp(prefix=chave[:12] + "_", suffix=".tmp", dir=cache)
            os.close(fd)
            try:
                with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zf:
                    for nome, dados in blobs_final.items():
                        zf.writestr(nome, dados)
                os.replace(tmp, alvo)
            except Exception:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
                raise
        except Validacao:
            raise
        except Exception as erro:
            raise Validacao("Nao foi possivel gerar o template do perfil '%s': %s"
                            % (pid, erro)) from erro
    return alvo
