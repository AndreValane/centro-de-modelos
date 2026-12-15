# -*- coding: utf-8 -*-
"""
GERADOR DE CHAVEIRO QR  —  Creality K2 Pro / Creality Print 7.3

    python gerar_chaveiro.py [--perfil abs_normal|petg_rapido|pla_qualidade|...|limpo]

Gera um .3mf por item salvo em modelos/chaveiro_qr/dados.json.
Por padrão usa abs_normal (ABS + qualidade Normal) com o 3MF da K2 Pro e
configurações ajustadas automaticamente ao tipo de peça. Use --perfil limpo
para gerar um 3MF sem configurações de impressora.
O fluxo de geracao compartilhado vive em `servicos/geracao.py`.
"""
import argparse
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:
    sys.path.insert(0, AQUI)

try:
    from nucleo import modelos as reg
    from servicos import geracao
    from servicos.config import Configuracao
except ImportError as erro:
    sys.exit("Falta instalar dependencias:  python -m pip install numpy pillow matplotlib qrcode svg.path\n(%s)" % erro)

MODELO_ID = "chaveiro_qr"
PASTA_SAIDA = os.path.join(AQUI, "saida")


def _imprimir_resultado(registro):
    for aviso in registro.get("avisos") or []:
        print("   AVISO: " + aviso)
    print("%-28s -> %s  (%d verts, %d tris, %.1f MB)"
          % (registro.get("nome", "?"), registro.get("arquivo"), registro.get("verts") or 0,
             registro.get("tris") or 0, registro.get("tamanho_mb") or 0.0))


def main(argv=None, cfg=None):
    ap = argparse.ArgumentParser(description="Gera os chaveiros QR salvos (CLI legado).")
    ap.add_argument("--perfil", default=reg.PERFIL_PADRAO,
                    help="Perfil de impressao: <material>_<qualidade> (padrao: %s) ou limpo"
                         % reg.PERFIL_PADRAO)
    args = ap.parse_args(argv)
    cfg = cfg or Configuracao(raiz=AQUI)
    try:
        perfil, _template = geracao.resolver_perfil(cfg, args.perfil)
    except (ValueError, KeyError) as erro:
        sys.exit("Perfil de impressao invalido: %s" % erro)
    print("Perfil de impressao: %s - %s" % (perfil["id"], perfil["nome"]))
    try:
        geracao.gerar_do_estado(cfg, MODELO_ID, args.perfil,
                                ao_resultado=_imprimir_resultado)
    except geracao.ErroGeracaoItem as erro:
        sys.exit(str(erro))


if __name__ == "__main__":
    main()
