# -*- coding: utf-8 -*-
"""
CENTRO DE MODELOS — servidor local

    python app.py

Abre a galeria no navegador (http://127.0.0.1:8765).
A implementacao HTTP vive em `servidor/` e as regras de negocio em `servicos/`.
"""
import argparse
import os
import sys
import threading
import webbrowser

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:
    sys.path.insert(0, AQUI)

# Reexports mantidos por compatibilidade com imports antigos.
from nucleo.util import json_limpo as _json_limpo  # noqa: E402,F401
from servidor.http import Handler  # noqa: E402,F401
from servidor.http import criar_servidor  # noqa: E402
from servicos.config import LIMITE_IMPORTACAO, LIMITE_JSON, Configuracao  # noqa: E402,F401
from servicos.logos import EXT_LOGO, nome_logo_seguro as _slug_arquivo_logo  # noqa: E402,F401

WEB_DIR = os.path.join(AQUI, "web")
LOGOS_DIR = os.path.join(AQUI, "logos")
SAIDA_DIR = os.path.join(AQUI, "saida")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Centro de Modelos (servidor local)")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args(argv)

    cfg = Configuracao(raiz=AQUI)
    os.makedirs(cfg.logos_dir, exist_ok=True)
    os.makedirs(cfg.saida_dir, exist_ok=True)

    try:
        from servicos import importacao as importacao_servico
        migrados = importacao_servico.atualizar_modelos_importados(cfg)
        if migrados:
            print("Modelos importados atualizados: %s" % ", ".join(migrados))
    except Exception as erro:
        print("AVISO: não foi possível migrar modelos importados: %s" % erro)

    servidor = None
    porta = args.port
    for _tentativa in range(20):
        try:
            servidor = criar_servidor(cfg, args.host, porta)
            break
        except OSError:
            porta += 1
    if servidor is None:
        sys.exit("Nao foi possivel iniciar o servidor local.")

    url = "http://%s:%d/" % (args.host, porta)
    print("=" * 60)
    print(" CENTRO DE MODELOS")
    print(" Abra no navegador: %s" % url)
    print(" Para encerrar: Ctrl+C")
    print("=" * 60)
    if not args.no_browser:
        threading.Timer(0.7, lambda: webbrowser.open(url)).start()
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\nEncerrando...")
    finally:
        servidor.server_close()


if __name__ == "__main__":
    main()
