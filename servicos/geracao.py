# -*- coding: utf-8 -*-
"""Servico de geracao (usado pela API /gerar e pelo CLI gerar_chaveiro.py)."""
import os

from nucleo import estado as estado_nucleo
from nucleo import manifestos, plugins
from nucleo.constantes import PERFIL_PADRAO
from nucleo.erros import Validacao

from . import catalogo, perfis as perfis_servico, regras_impressao


class ErroGeracaoItem(Exception):
    """Falha ao gerar uma variante especifica (usada pelo CLI)."""

    def __init__(self, indice, nome, erro):
        self.indice = indice
        self.nome = nome
        self.erro = erro
        super().__init__("Erro na variante #%d (%s): %s"
                         % (indice + 1, nome or "?", erro))


def resolver_perfil(cfg, perfil_id):
    if perfil_id is None or (isinstance(perfil_id, str) and not perfil_id.strip()):
        perfil_id = PERFIL_PADRAO
    perfil = perfis_servico.obter_perfil(cfg, perfil_id)
    template = perfis_servico.caminho_template(cfg, perfil["id"])
    return perfil, template


def _obter_contexto(cfg, id_modelo):
    manifest = catalogo.obter_manifesto(cfg, id_modelo)
    plugin = plugins.carregar_plugin(manifest=manifest, modelos_dir=cfg.modelos_dir)
    return manifest, plugin


def _template_do_item(cfg, perfil, manifest, parametros, item):
    """Template 3MF final do perfil ajustado ao tipo/caracteristicas da peca."""
    if perfil["id"] == "limpo":
        return None
    contexto = regras_impressao.contexto_peca(cfg, manifest, parametros, item)
    return perfis_servico.template_para_geracao(cfg, perfil["id"], contexto)


def previsualizar(cfg, id_modelo, parametros, item):
    _manifest, plugin = _obter_contexto(cfg, id_modelo)
    try:
        return plugin.visualizar(parametros or {}, item or {})
    except Exception as erro:
        raise Validacao(str(erro)) from erro


def _nome_item(item, indice):
    if isinstance(item, dict):
        return item.get("nome") or ("Item %d" % (indice + 1))
    return "Item %d" % (indice + 1)


def _montar_resultado(r, item, indice, perfil_id):
    return {
        "indice": indice,
        "nome": _nome_item(item, indice),
        "arquivo": r.get("arquivo"),
        "url": "/saida/" + r.get("arquivo", ""),
        "verts": r.get("verts"),
        "tris": r.get("tris"),
        "tamanho_mb": r.get("tamanho_mb"),
        "avisos": r.get("avisos") or [],
        "info": r.get("info") or [],
        "perfil": perfil_id,
    }


def gerar_modelos(cfg, id_modelo, corpo):
    """Executa POST /api/modelos/<id>/gerar e devolve o dicionario de resposta."""
    corpo = corpo or {}
    parametros = corpo.get("parametros") or {}
    itens = corpo.get("itens") or []
    if not isinstance(itens, list) or not itens:
        raise Validacao("Nenhum item para gerar.")
    manifest, plugin = _obter_contexto(cfg, id_modelo)
    try:
        perfil, _template_neutro = resolver_perfil(cfg, corpo.get("perfil"))
    except (ValueError, KeyError) as erro:
        raise Validacao("Perfil de impressão inválido: %s" % erro) from erro
    perfil_id = perfil["id"]
    perfil_nome = perfil["nome"]

    indice = corpo.get("indice", None)
    if indice is not None:
        try:
            indice = int(indice)
        except (TypeError, ValueError):
            raise Validacao("Indice invalido.")
        if indice < 0 or indice >= len(itens):
            raise Validacao("Item selecionado nao existe.")
        indices = [indice]
    else:
        indices = list(range(len(itens)))

    # salva o estado atual antes de gerar
    estado_nucleo.salvar_estado(manifest, {"parametros": parametros, "itens": itens},
                                raiz=cfg.raiz, modelos_dir=cfg.modelos_dir)
    nomes = manifestos.nomes_arquivos(manifest, itens)
    os.makedirs(cfg.saida_dir, exist_ok=True)
    resultados, erros = [], []
    for i in indices:
        item = itens[i]
        try:
            template = _template_do_item(cfg, perfil, manifest, parametros, item)
            r = plugin.gerar(parametros, item, cfg.saida_dir, template,
                             nome_arquivo=nomes[i])
            resultados.append(_montar_resultado(r, item, i, perfil_id))
        except Exception as erro:
            erros.append({"indice": i, "nome": _nome_item(item, i),
                          "erro": str(erro), "perfil": perfil_id})
    return {"ok": len(erros) == 0, "perfil": perfil_id,
            "perfil_nome": perfil_nome,
            "resultados": resultados, "erros": erros}


def gerar_do_estado(cfg, id_modelo, perfil_id, ao_resultado=None):
    """Gera todos os itens do estado salvo (fluxo do CLI).

    Retorna (perfil, lista_de_resultados); levanta ErroGeracaoItem na primeira
    variante que falhar, apos chamar `ao_resultado` para cada sucesso.
    """
    perfil, _template_neutro = resolver_perfil(cfg, perfil_id)
    manifest, plugin = _obter_contexto(cfg, id_modelo)
    estado = estado_nucleo.carregar_estado(manifest, raiz=cfg.raiz,
                                           modelos_dir=cfg.modelos_dir)
    parametros = estado.get("parametros") or {}
    itens = estado.get("itens") or []
    os.makedirs(cfg.saida_dir, exist_ok=True)
    nomes = manifestos.nomes_arquivos(manifest, itens)
    registros = []
    for i, (item, nome_arq) in enumerate(zip(itens, nomes)):
        try:
            template = _template_do_item(cfg, perfil, manifest, parametros, item)
            r = plugin.gerar(parametros, item, cfg.saida_dir, template,
                             nome_arquivo=nome_arq)
            registro = _montar_resultado(r, item, i, perfil["id"])
        except Exception as erro:
            nome = item.get("nome", "?") if isinstance(item, dict) else "?"
            raise ErroGeracaoItem(i, nome, erro) from erro
        registros.append(registro)
        if ao_resultado is not None:
            ao_resultado(registro)
    return perfil, registros
