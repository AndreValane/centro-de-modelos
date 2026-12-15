# -*- coding: utf-8 -*-
"""Servidor HTTP local: Handler enxuto, roteador por tabela e validacoes."""
import json
import os
import re
import sys
import traceback
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, urlsplit

from nucleo.erros import (
    ErroDominio,
    HostInvalido,
    NaoEncontrado,
    OrigemInvalida,
    TipoMidiaInvalido,
    Validacao,
)

from . import rotas
from .erros import resposta_erro
from .respostas import erro_resposta


def _separar_host_porta(valor):
    """Separa 'host:porta' / '[::1]:porta' em (host, porta|None)."""
    texto = str(valor or "").strip().lower()
    if not texto:
        return None, None
    if texto.startswith("["):
        fim = texto.find("]")
        if fim < 0:
            return None, None
        host = texto[1:fim]
        resto = texto[fim + 1:]
        if not resto:
            return host or None, None
        if not resto.startswith(":"):
            return None, None
        porta = resto[1:]
        if not porta.isdigit():
            return None, None
        return host or None, int(porta)
    if texto.count(":") == 1:
        host, porta = texto.rsplit(":", 1)
        if porta and not porta.isdigit():
            return None, None
        return (host or None), (int(porta) if porta else None)
    if ":" in texto:
        return None, None
    return texto, None


def _normalizar_host_permitido(valor):
    texto = str(valor or "").strip().lower()
    if not texto:
        return None
    if texto.startswith("["):
        fim = texto.find("]")
        if fim < 0:
            return None
        return texto[1:fim] or None
    if texto.count(":") == 1:
        host, porta = texto.rsplit(":", 1)
        if porta.isdigit() or not porta:
            return host or None
    return texto


def hosts_permitidos(host_configurado=None, extras=None):
    """Hosts aceitos no cabecalho Host (protecao contra DNS rebinding)."""
    permitidos = {"localhost", "127.0.0.1", "::1"}
    if host_configurado and str(host_configurado).strip().lower() not in ("0.0.0.0", "::", ""):
        host = _normalizar_host_permitido(host_configurado)
        if host:
            permitidos.add(host)
    for nome_env in ("CENTRO_HOSTS_EXTRAS", "GERADOR_HOSTS_EXTRAS",
                     "CENTRO_MODELOS_HOSTS", "CENTRO_MODELOS_HOSTS_EXTRAS",
                     "HOSTS_EXTRAS"):
        bruto = os.environ.get(nome_env) or ""
        for item in re.split(r"[,;\s]+", bruto):
            host = _normalizar_host_permitido(item)
            if host:
                permitidos.add(host)
    if extras:
        for item in extras:
            host = _normalizar_host_permitido(item)
            if host:
                permitidos.add(host)
    return permitidos


@dataclass
class Requisicao:
    handler: object
    metodo: str
    caminho: str
    match: re.Match
    cfg: object

    def grupo(self, indice):
        return self.match.group(indice)

    def ler_json(self):
        return self.handler._ler_json(self.cfg)


class Handler(BaseHTTPRequestHandler):
    server_version = "CentroDeModelos/1.0"

    # ------------------------------------------------------------ validacoes
    def _validar_host(self):
        host, _porta = _separar_host_porta(self.headers.get("Host"))
        if not host:
            raise HostInvalido("Host ausente ou invalido.")
        permitidos = getattr(self.server, "allowed_hosts", None) or {"localhost", "127.0.0.1", "::1"}
        if host not in permitidos:
            raise HostInvalido("Host nao permitido.")

    def _validar_origem(self):
        origem = self.headers.get("Origin")
        if origem is None:
            return
        origem = origem.strip()
        if not origem or origem.lower() == "null":
            raise OrigemInvalida("Origem nao permitida.")
        try:
            url = urlsplit(origem)
            porta_origem = url.port
        except ValueError:
            raise OrigemInvalida("Origem nao permitida.")
        if url.scheme.lower() != "http" or not url.hostname:
            raise OrigemInvalida("Origem nao permitida.")
        host_cabecalho, porta_host = _separar_host_porta(self.headers.get("Host"))
        if not host_cabecalho:
            raise OrigemInvalida("Origem nao permitida.")
        porta_origem = porta_origem if porta_origem is not None else 80
        porta_host = porta_host if porta_host is not None else 80
        if url.hostname.lower() != host_cabecalho or porta_origem != porta_host:
            raise OrigemInvalida("Origem nao permitida.")

    def _validar_content_type(self):
        bruto = self.headers.get("Content-Type") or ""
        tipo = bruto.split(";", 1)[0].strip().lower()
        if tipo != "application/json":
            raise TipoMidiaInvalido("Content-Type deve ser application/json.")

    # -------------------------------------------------------------- leitura
    def _ler_json(self, cfg):
        if self.headers.get("Transfer-Encoding"):
            raise Validacao("Transfer-Encoding nao suportado.")
        bruto = self.headers.get("Content-Length")
        if bruto is None or not str(bruto).strip():
            n = 0
        else:
            try:
                n = int(str(bruto).strip())
            except ValueError:
                raise Validacao("Content-Length invalido.")
            if n < 0:
                raise Validacao("Content-Length invalido.")
        if n > int(cfg.limite_json):
            raise Validacao("Requisicao muito grande.")
        partes = []
        restante = n
        while restante > 0:
            bloco = self.rfile.read(restante)
            if not bloco:
                break
            partes.append(bloco)
            restante -= len(bloco)
        dados = b"".join(partes)
        if not dados.strip():
            return {}
        try:
            texto = dados.decode("utf-8")
        except UnicodeDecodeError as erro:
            raise Validacao("Requisicao invalida (UTF-8): %s" % erro)
        try:
            obj = json.loads(texto)
        except json.JSONDecodeError as erro:
            raise Validacao("JSON invalido: %s" % erro)
        if not isinstance(obj, dict):
            raise Validacao("O corpo JSON deve ser um objeto.")
        return obj

    # ------------------------------------------------------------- respostas
    def _enviar_resposta(self, resposta):
        try:
            if resposta.arquivo is not None:
                tamanho = os.path.getsize(resposta.arquivo)
                self.send_response(resposta.status)
                self.send_header("Content-Type", resposta.content_type)
                self.send_header("Content-Length", str(tamanho))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                for k, v in (resposta.headers or {}).items():
                    self.send_header(k, v)
                self.end_headers()
                with open(resposta.arquivo, "rb") as fh:
                    while True:
                        bloco = fh.read(64 * 1024)
                        if not bloco:
                            break
                        self.wfile.write(bloco)
            else:
                corpo = resposta.corpo if resposta.corpo is not None else b""
                self.send_response(resposta.status)
                self.send_header("Content-Type", resposta.content_type)
                self.send_header("Content-Length", str(len(corpo)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                for k, v in (resposta.headers or {}).items():
                    self.send_header(k, v)
                self.end_headers()
                if corpo:
                    self.wfile.write(corpo)
        except ConnectionError:
            pass
        finally:
            if resposta.limpar_arquivo:
                try:
                    os.unlink(resposta.limpar_arquivo)
                except OSError:
                    pass

    # ------------------------------------------------------------- despacho
    def _despachar(self, metodo):
        caminho = urlparse(self.path).path
        try:
            self._validar_host()
            if metodo in ("POST", "DELETE"):
                self._validar_origem()
            if metodo == "POST":
                self._validar_content_type()
            for metodo_rota, padrao, view in rotas.ROTAS:
                if metodo_rota != metodo:
                    continue
                m = padrao.match(caminho)
                if not m:
                    continue
                req = Requisicao(handler=self, metodo=metodo, caminho=caminho,
                                 match=m, cfg=self.server.cfg)
                resposta = view(req)
                return self._enviar_resposta(resposta)
            raise NaoEncontrado("Rota nao encontrada: " + caminho)
        except ErroDominio as erro:
            return self._enviar_resposta(resposta_erro(erro))
        except ConnectionError:
            pass
        except Exception as erro:
            traceback.print_exc()
            return self._enviar_resposta(erro_resposta(500, erro))

    def do_GET(self):
        self._despachar("GET")

    def do_POST(self):
        self._despachar("POST")

    def do_DELETE(self):
        self._despachar("DELETE")

    def log_message(self, fmt, *args):
        # log enxuto apenas para API
        if "/api/" in (args[0] if args else ""):
            sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))


class ServidorCentro(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, endereco, cfg, allowed_hosts=None):
        super().__init__(endereco, Handler)
        self.cfg = cfg
        # hosts locais + host configurado + extras (parametro e variaveis de ambiente)
        self.allowed_hosts = hosts_permitidos(endereco[0], extras=allowed_hosts)


def criar_servidor(cfg, host="127.0.0.1", port=0, allowed_hosts=None):
    """Cria o ThreadingHTTPServer configurado com cfg (ja faz bind)."""
    return ServidorCentro((host, int(port)), cfg, allowed_hosts=allowed_hosts)
