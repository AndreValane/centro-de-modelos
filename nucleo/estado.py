# -*- coding: utf-8 -*-
"""Estado persistido dos modelos: caminho seguro, lock, escrita atomica e legado."""
import json
import os
import re
import tempfile
import threading

from . import caminhos, constantes, manifestos, plugins
from .erros import Validacao

# Unicos modelos com migracao legada fora da pasta do modelo.
LEGADO_POR_MODELO = {
    "chaveiro_qr": ("variantes_backup_v1.json", "variantes.json"),
}

_LOCKS = {}
_LOCKS_LOCK = threading.Lock()


def obter_lock(chave):
    """Retorna (criando se preciso) um RLock para a chave/pasta de modelo."""
    texto = os.path.abspath(str(chave))
    normal = os.path.normcase(texto)
    with _LOCKS_LOCK:
        lock = _LOCKS.get(normal)
        if lock is None:
            lock = threading.RLock()
            _LOCKS[normal] = lock
        return lock


def lock_do_modelo(manifest, modelos_dir=None):
    return obter_lock(manifestos.pasta_modelo(manifest, modelos_dir=modelos_dir))


def caminho_estado(manifest, raiz=None, modelos_dir=None):
    """Caminho absoluto do estado do modelo, sempre dentro da pasta do modelo.

    - Ausente -> <pasta_modelo>/dados.json.
    - Manifestos antigos com "modelos/<id>/dados.json" sao mapeados para
      <pasta_modelo>/dados.json.
    - Caminhos absolutos ou com '..' saindo da pasta sao rejeitados.
    """
    del raiz  # mantido por compatibilidade de assinatura; nao ha mais caminho na raiz
    pasta = manifestos.pasta_modelo(manifest, modelos_dir=modelos_dir)
    rel = manifest.get("estado") if isinstance(manifest, dict) else None
    if rel is None:
        return os.path.join(pasta, "dados.json")
    if not isinstance(rel, str):
        raise Validacao("Caminho de estado invalido no manifesto: %r" % (rel,))
    texto = rel.strip()
    if not texto:
        return os.path.join(pasta, "dados.json")
    bruto = texto
    if os.path.isabs(texto) or re.match(r"^[A-Za-z]:", texto) or texto.startswith(("/", "\\")):
        raise Validacao("Caminho de estado invalido no manifesto (deve ser relativo): %s" % bruto)
    normal = texto.replace("\\", "/")
    pasta_nome = os.path.basename(os.path.normpath(pasta))
    id_manifesto = str(manifest.get("id") or "")
    for identificador in {id_manifesto, pasta_nome}:
        if not identificador:
            continue
        legado = "modelos/%s/dados.json" % identificador
        if normal.lower() == legado.lower():
            return os.path.join(pasta, "dados.json")
    try:
        return caminhos.safe_join(pasta, normal)
    except Validacao as erro:
        raise Validacao("Caminho de estado invalido no manifesto: %s" % bruto) from erro


def normalizar_estado(dados):
    """Aceita o formato canonico {parametros, itens} e o formato plano antigo."""
    if not isinstance(dados, dict):
        return {"parametros": {}, "itens": []}
    if "parametros" in dados and "itens" in dados:
        return {"parametros": dados.get("parametros") or {},
                "itens": dados.get("itens") or []}
    if "variantes" in dados:
        parametros = {k: v for k, v in dados.items() if k != "variantes"}
        return {"parametros": parametros, "itens": dados.get("variantes") or []}
    return {"parametros": {}, "itens": []}


# Mantem o nome antigo privado para imports internos/tests.
_normalizar_estado = normalizar_estado


def _candidatos_estado_legado(manifest, caminho, raiz=None, modelos_dir=None):
    """Arquivos legados na raiz para modelos com migracao historica (chaveiro)."""
    base_raiz = os.path.abspath(str(raiz or constantes.RAIZ))
    pasta = manifestos.pasta_modelo(manifest, modelos_dir=modelos_dir)
    ids = set()
    if isinstance(manifest, dict) and manifest.get("id"):
        ids.add(str(manifest.get("id")))
    ids.add(os.path.basename(os.path.normpath(pasta)))
    candidatos = []
    for ident in sorted(ids):
        for nome in LEGADO_POR_MODELO.get(ident, ()):
            arq = os.path.join(base_raiz, nome)
            if arq == caminho or arq in candidatos:
                continue
            if os.path.isfile(arq):
                candidatos.append(arq)
    return candidatos


def escrita_atomica(caminho, escritor):
    """Executa escritor(caminho_temporario) e troca o arquivo atomicamente."""
    caminho = os.path.abspath(str(caminho))
    pasta = os.path.dirname(caminho)
    os.makedirs(pasta, exist_ok=True)
    fd, temporario = tempfile.mkstemp(prefix=".tmp_estado_", suffix=".json", dir=pasta)
    os.close(fd)
    try:
        escritor(temporario)
        os.replace(temporario, caminho)
    except BaseException:
        try:
            os.unlink(temporario)
        except OSError:
            pass
        raise


def escrever_json_atomico(caminho, dados):
    """Grava um objeto JSON de forma atomica (temp no mesmo diretorio + replace)."""
    def _escrever(destino):
        with open(destino, "w", encoding="utf-8") as fh:
            json.dump(dados, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
            fh.flush()
            try:
                os.fsync(fh.fileno())
            except OSError:
                pass
    escrita_atomica(caminho, _escrever)


def _defaults_manifesto(manifest):
    """Defaults de parametros documentados no manifesto (sem sobrescrever estado)."""
    defaults = {}
    if not isinstance(manifest, dict):
        return defaults
    padrao = manifest.get("parametros_padrao")
    if isinstance(padrao, dict):
        defaults.update(padrao)
    parametros = manifest.get("parametros")
    if isinstance(parametros, list):
        for item in parametros:
            if not isinstance(item, dict):
                continue
            chave = item.get("id")
            if not chave:
                continue
            if "default" in item:
                defaults.setdefault(chave, item["default"])
            elif "padrao" in item:
                defaults.setdefault(chave, item["padrao"])
    return defaults


def _com_defaults_manifesto(manifest, estado):
    """Mescla defaults ausentes do manifesto preservando valores ja salvos."""
    parametros = _defaults_manifesto(manifest)
    atuais = estado.get("parametros") if isinstance(estado, dict) else None
    if isinstance(atuais, dict):
        parametros.update(atuais)
    itens = estado.get("itens") if isinstance(estado, dict) else None
    if not isinstance(itens, list):
        itens = []
    return {"parametros": parametros, "itens": itens}


def carregar_estado(manifest, raiz=None, modelos_dir=None):
    """Retorna {"parametros": {...}, "itens": [...]} usando hooks do plugin se houver.

    Se o dados.json canonico nao existir mas houver um estado legado do modelo
    (ex.: backup do chaveiro na raiz), converte, grava no caminho canonico e retorna.
    Defaults do manifesto ausentes no estado salvo sao mesclados em memoria.
    """
    caminho = caminho_estado(manifest, raiz=raiz, modelos_dir=modelos_dir)
    lock = lock_do_modelo(manifest, modelos_dir=modelos_dir)
    with lock:
        plugin = plugins.carregar_plugin(manifest=manifest, modelos_dir=modelos_dir)
        if os.path.isfile(caminho):
            if callable(getattr(plugin, "carregar_estado", None)):
                estado = plugin.carregar_estado(caminho)
            else:
                with open(caminho, encoding="utf-8-sig") as fh:
                    estado = normalizar_estado(json.load(fh))
            return _com_defaults_manifesto(manifest, estado)
        for legado in _candidatos_estado_legado(manifest, caminho, raiz=raiz,
                                                modelos_dir=modelos_dir):
            try:
                if callable(getattr(plugin, "carregar_estado", None)):
                    estado = plugin.carregar_estado(legado)
                else:
                    with open(legado, encoding="utf-8-sig") as fh:
                        estado = normalizar_estado(json.load(fh))
                estado = _com_defaults_manifesto(manifest, estado)
                salvar_estado(manifest, estado, raiz=raiz, modelos_dir=modelos_dir)
                return estado
            except Exception as erro:
                print("AVISO: estado legado invalido em %s (%s)" % (legado, erro))
                continue
        return {"parametros": _defaults_manifesto(manifest), "itens": []}


def salvar_estado(manifest, estado, raiz=None, modelos_dir=None):
    """Grava o estado canônico de forma atomica e serializada por modelo."""
    canal = caminho_estado(manifest, raiz=raiz, modelos_dir=modelos_dir)
    lock = lock_do_modelo(manifest, modelos_dir=modelos_dir)
    with lock:
        plugin = plugins.carregar_plugin(manifest=manifest, modelos_dir=modelos_dir)
        normalizado = {"parametros": estado.get("parametros") or {},
                       "itens": estado.get("itens") or []}

        def _gravar(destino):
            hook = getattr(plugin, "salvar_estado", None)
            if callable(hook):
                hook(destino, normalizado)
            else:
                with open(destino, "w", encoding="utf-8") as fh:
                    json.dump(normalizado, fh, ensure_ascii=False, indent=2)
                    fh.write("\n")
                    fh.flush()
                    try:
                        os.fsync(fh.fileno())
                    except OSError:
                        pass

        escrita_atomica(canal, _gravar)
        return normalizado
