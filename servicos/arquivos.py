# -*- coding: utf-8 -*-
"""Servico de arquivos: estaticos, saida e ZIP em arquivo temporario."""
import os
import re
import tempfile
import zipfile

from nucleo import caminhos
from nucleo.erros import NaoEncontrado, Validacao

_NOME_INVALIDO_RE = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


def resolver_estatico(cfg, rel):
    try:
        alvo = caminhos.safe_join(cfg.web_dir, rel)
    except (Validacao, ValueError):
        raise NaoEncontrado("Arquivo nao encontrado.")
    if not os.path.isfile(alvo):
        raise NaoEncontrado("Arquivo nao encontrado.")
    return alvo


def resolver_saida(cfg, rel):
    try:
        alvo = caminhos.safe_join(cfg.saida_dir, rel)
    except (Validacao, ValueError):
        raise NaoEncontrado("Arquivo nao encontrado.")
    if not os.path.isfile(alvo):
        raise NaoEncontrado("Arquivo nao encontrado.")
    return alvo


def validar_arquivos_zip(cfg, arquivos):
    if not isinstance(arquivos, list) or not arquivos:
        raise Validacao("Informe a lista de arquivos para compactar.")
    base = os.path.abspath(cfg.saida_dir)
    validos = []
    invalidos = []
    vistos = set()
    for bruto in arquivos:
        if not isinstance(bruto, str):
            invalidos.append(str(bruto))
            continue
        nome = bruto.strip()
        if (not nome or nome in (".", "..") or
                os.path.basename(nome) != nome or
                _NOME_INVALIDO_RE.search(nome)):
            invalidos.append(bruto)
            continue
        try:
            alvo = caminhos.safe_join(base, nome)
        except (Validacao, ValueError):
            invalidos.append(bruto)
            continue
        if not os.path.isfile(alvo):
            continue
        if nome in vistos:
            continue
        vistos.add(nome)
        validos.append((nome, alvo))
    if invalidos:
        raise Validacao("Nome de arquivo invalido: %s"
                        % ", ".join(str(x) for x in invalidos))
    if not validos:
        raise Validacao("Nenhum arquivo encontrado na pasta de saida.")
    return validos


def criar_zip(cfg, arquivos):
    """Cria o ZIP em arquivo temporario e retorna (caminho, tamanho_bytes).

    O chamador e responsavel por remover o arquivo temporario.
    """
    validos = validar_arquivos_zip(cfg, arquivos)
    fd, temporario = tempfile.mkstemp(prefix="centro_zip_", suffix=".zip")
    os.close(fd)
    try:
        with zipfile.ZipFile(temporario, "w", zipfile.ZIP_DEFLATED) as zf:
            for nome, alvo in validos:
                zf.write(alvo, arcname=nome)
        return temporario, os.path.getsize(temporario)
    except BaseException:
        try:
            os.unlink(temporario)
        except OSError:
            pass
        raise
