# -*- coding: utf-8 -*-
"""Modelo: Chaveiro QR (frente com QR, verso com logo + nome)."""
import json
import math
import os
import unicodedata

import numpy as np
from PIL import Image, ImageDraw
from matplotlib.path import Path as MPath

from nucleo import caminhos, constantes, imagem, preview, tresmf

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(os.path.dirname(AQUI))
_LOGOS_DIR_INICIAL = os.path.join(RAIZ, "logos")
LOGOS_DIR = _LOGOS_DIR_INICIAL


def _logos_dir_efetivo():
    if LOGOS_DIR and str(LOGOS_DIR) != _LOGOS_DIR_INICIAL:
        return LOGOS_DIR
    env = os.environ.get("CENTRO_MODELOS_LOGOS_DIR")
    if env:
        return env
    return os.path.join(constantes.RAIZ, "logos")

CORTE_X_PADRAO = 7.5
CORTE_Y_PADRAO = 13.5


# --------------------------------------------------------------- estado
def carregar_estado(caminho):
    """Le o estado canonico {parametros, itens}; aceita o formato plano antigo."""
    with open(caminho, encoding="utf-8-sig") as fh:
        dados = json.load(fh)
    if isinstance(dados, dict) and "parametros" in dados and "itens" in dados:
        return {"parametros": dados.get("parametros") or {},
                "itens": dados.get("itens") or []}
    if isinstance(dados, dict):
        itens = dados.get("variantes") or []
        parametros = {k: v for k, v in dados.items() if k != "variantes"}
        return {"parametros": parametros, "itens": itens}
    return {"parametros": {}, "itens": []}


def salvar_estado(caminho, estado):
    """Grava sempre no formato canonico {parametros, itens}."""
    dados = {"parametros": dict(estado.get("parametros") or {}),
             "itens": list(estado.get("itens") or [])}
    with open(caminho, "w", encoding="utf-8") as fh:
        json.dump(dados, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def _bool_item(valor, padrao=True):
    if valor is None:
        return padrao
    if isinstance(valor, str):
        return valor.strip().lower() in ("1", "true", "sim", "s", "yes", "on")
    return bool(valor)


def _normalizar_acabamento(valor):
    """'vazado' (rebaixo raso) ou 'filamento' (padrao/desconhecido)."""
    if isinstance(valor, str):
        texto = unicodedata.normalize("NFKD", valor)
        texto = texto.encode("ascii", "ignore").decode("ascii").strip().lower()
        if texto in ("vazado", "vazada"):
            return "vazado"
    return "filamento"


def _normalizar_item(item):
    """Aceita aliases do modelo importado (texto_nome) e flags incluir_*."""
    var = dict(item or {})
    for chave in ("incluir_nome", "incluir_logo", "incluir_qr"):
        if chave in var:
            var[chave] = _bool_item(var.get(chave), True)
        else:
            var[chave] = True
    nome = var.get("nome")
    if not (isinstance(nome, str) and nome.strip()):
        nome = var.get("texto_nome")
    var["nome"] = "" if nome is None else str(nome)
    for chave in ("qr", "logo"):
        valor = var.get(chave)
        var[chave] = "" if valor is None else str(valor)
    for chave in ("acabamento_nome", "acabamento_logo"):
        var[chave] = _normalizar_acabamento(var.get(chave))
    return var


# --------------------------------------------------------------- contorno
def _fillet(P, A, B, r, n=12):
    """Arco de concordancia no vertice P entre as arestas P-A e P-B."""
    P = np.array(P, float); A = np.array(A, float); B = np.array(B, float)
    u = A - P; v = B - P
    u /= np.linalg.norm(u); v /= np.linalg.norm(v)
    ang = np.arccos(np.clip(np.dot(u, v), -1, 1))
    if ang < 1e-3 or abs(ang - np.pi) < 1e-3:
        return [tuple(P)]
    t = r / np.tan(ang / 2.0)
    T1 = P + u * t
    T2 = P + v * t
    bis = u + v
    bis /= np.linalg.norm(bis)
    C = P + bis * (r / np.sin(ang / 2.0))
    a1 = np.arctan2(T1[1] - C[1], T1[0] - C[0])
    a2 = np.arctan2(T2[1] - C[1], T2[0] - C[0])
    da = (a2 - a1 + np.pi) % (2 * np.pi) - np.pi
    return [(C[0] + r * np.cos(a1 + da * k / n),
             C[1] + r * np.sin(a1 + da * k / n)) for k in range(n + 1)]


def _corpo_quadrado(cfg):
    """Retangulo principal ("quadrado") abaixo do chanfro."""
    return (0.0, float(cfg.get("corte_y", CORTE_Y_PADRAO)),
            float(cfg["largura"]), float(cfg["altura"]))


def _centro_quadrado(cfg):
    x0, y0, x1, y1 = _corpo_quadrado(cfg)
    return (x0 + x1) / 2.0, (y0 + y1) / 2.0


def _placa_poligonos(cfg):
    """Contorno da placa (quadrado + aba triangular chanfrada) + furo."""
    W, H = float(cfg["largura"]), float(cfg["altura"])
    r = float(cfg["raio_canto"])
    cx0 = float(cfg.get("corte_x", CORTE_X_PADRAO))
    cy1 = float(cfg.get("corte_y", CORTE_Y_PADRAO))
    rf = float(cfg.get("raio_chanfro", r))

    if not (0 < cx0 < W and 0 < cy1 < H):
        raise ValueError("corte_x/corte_y fora da placa: corte_x deve ficar entre 0 e "
                         "largura, corte_y entre 0 e altura")

    A = np.array([cx0, 0.0])
    B = np.array([W, cy1])

    def arco(cx, cy, a0, a1, n=18):
        return [(cx + r * np.cos(t), cy + r * np.sin(t))
                for t in np.linspace(a0, a1, n)]

    pts = [(r, 0.0)]
    pts += _fillet(A, (r, 0.0), B, rf)
    pts += _fillet(B, A, (W, H - r), rf)
    pts += [(W, H - r)]
    pts += arco(W - r, H - r, 0, np.pi / 2)[1:]
    pts += [(r, H)]
    pts += arco(r, H - r, np.pi / 2, np.pi)[1:]
    pts += [(0, r)]
    pts += arco(r, r, np.pi, 1.5 * np.pi)[1:-1]
    out = np.array(pts, dtype=float)

    hx, hy = float(cfg["furo_x"]), float(cfg["furo_y"])
    hr = float(cfg["furo_diam"]) / 2.0
    hole = np.array([(hx + hr * np.cos(t), hy + hr * np.sin(t))
                     for t in np.linspace(0, 2 * np.pi, 72, endpoint=False)])
    return out, hole


def _mask(outline, hole, W, H, res):
    yy, xx = np.mgrid[0:H, 0:W]
    p = np.column_stack([((xx + 0.5) * (1.0 / res)).ravel(), ((yy + 0.5) * (1.0 / res)).ravel()])
    dentro = MPath(outline, closed=True).contains_points(p).reshape(H, W)
    if hole is not None and len(hole):
        dentro &= ~MPath(hole, closed=True).contains_points(p).reshape(H, W)
    return dentro


# ---------------------------------------------------------------- desenho
VAZADO_PROFUNDIDADE_PADRAO_MM = 0.8
VAZADO_PROFUNDIDADE_MIN_MM = 0.2
VAZADO_PAREDE_MIN_MM = 0.4


def _profundidade_vazado(cfg, avisos, rotulo):
    """Profundidade efetiva do rebaixo, limitada pela espessura da placa."""
    espessura = float(cfg["espessura"])
    max_depth = espessura - VAZADO_PAREDE_MIN_MM
    padrao = VAZADO_PROFUNDIDADE_PADRAO_MM
    bruto = cfg.get("vazado_profundidade_mm", padrao)
    valor = None
    try:
        valor = float(bruto)
    except (TypeError, ValueError):
        valor = None
    if valor is None or not math.isfinite(valor) or valor <= 0.0:
        avisos.append(
            "[%s] profundidade do vazado inválida (%r); usando o padrão de %s mm"
            % (rotulo, bruto, _fmt(padrao)))
        valor = padrao
    if valor < VAZADO_PROFUNDIDADE_MIN_MM - 1e-9:
        avisos.append(
            "[%s] profundidade do vazado ajustada para o mínimo de %s mm"
            % (rotulo, _fmt(VAZADO_PROFUNDIDADE_MIN_MM)))
        valor = VAZADO_PROFUNDIDADE_MIN_MM
    if max_depth < VAZADO_PROFUNDIDADE_MIN_MM - 1e-9:
        raise ValueError(
            "[%s] espessura insuficiente para rebaixo vazado (mínimo %s mm de profundidade "
            "e %s mm de parede)" % (rotulo, _fmt(VAZADO_PROFUNDIDADE_MIN_MM),
                                    _fmt(VAZADO_PAREDE_MIN_MM)))
    if valor > max_depth + 1e-9:
        avisos.append(
            "[%s] Profundidade do vazado limitada a %s mm para manter %s mm de parede"
            % (rotulo, _fmt(max_depth), _fmt(VAZADO_PAREDE_MIN_MM)))
        valor = max_depth
    return round(float(valor), 6)


def _desenhar(cfg, var, res):
    """Retorna (placa, topo, base, outline, hole, avisos, rebaixo_base, profundidade).

    Elementos com acabamento "vazado" nao cortam a placa: entram em uma mascara
    de rebaixo raso na face de baixo (mesmo espaco de ``base``, espelhada junto
    quando ``espelhar_base`` e true). O fundo do rebaixo continua com o
    filamento 1 (essas regioes ficam fora de ``base``).
    """
    avisos = []
    var = _normalizar_item(var)
    W = int(round(float(cfg["largura"]) * res))
    H = int(round(float(cfg["altura"]) * res))
    outline, hole = _placa_poligonos(cfg)
    placa = _mask(outline, hole, W, H, res)
    rotulo = var.get("nome") or var.get("arquivo") or "?"

    topo = np.zeros((H, W), dtype=bool)
    base = np.zeros((H, W), dtype=bool)
    rebaixo = np.zeros((H, W), dtype=bool)
    rebaixo_regioes = []  # (elemento, rotulo_elemento, mascara_no_canvas)
    topo_antes = topo.copy()

    if var.get("incluir_qr"):
        qr_texto = str(var.get("qr") or "").strip()
        if not qr_texto:
            raise ValueError("[%s] preencha o campo 'qr' (link do QR Code)." % rotulo)

        # QR: por padrao centralizado automaticamente na parte quadrada
        qr = imagem.qr_matrix(qr_texto)
        n = qr.shape[0]
        lado = max(1, int(round(float(cfg["qr_mm"]) * res)) // n)
        qr_img = np.kron(qr, np.ones((lado, lado), dtype=bool))
        hh, ww = qr_img.shape
        cx_auto, cy_auto = _centro_quadrado(cfg)
        qr_x = cfg.get("qr_x", "auto")
        qr_y = cfg.get("qr_y", "auto")
        cx = cx_auto if qr_x in (None, "", "auto") else float(qr_x)
        cy = cy_auto if qr_y in (None, "", "auto") else float(qr_y)
        oy = int(round(cy * res - hh / 2.0))
        ox = int(round(cx * res - ww / 2.0))
        inteiro, _ = imagem.colar(topo, qr_img, ox, oy)
        if not inteiro:
            avisos.append("[%s] QR ultrapassa os limites da placa; diminua qr_mm ou ajuste qr_y" % rotulo)
        bx0, by0, bx1, by1 = _corpo_quadrado(cfg)
        qx0, qx1 = ox / float(res), (ox + ww) / float(res)
        qy0, qy1 = oy / float(res), (oy + hh) / float(res)
        if qx0 < bx0 - 1e-6 or qx1 > bx1 + 1e-6 or qy0 < by0 - 1e-6 or qy1 > by1 + 1e-6:
            avisos.append("[%s] QR nao cabe todo na parte quadrada (x %.1f..%.1f, y %.1f..%.1f mm); "
                          "reduza qr_mm ou use qr_y manual" % (rotulo, bx0, bx1, by0, by1))
        topo_antes = topo.copy()

    # logo + nome (face de baixo)
    if var.get("incluir_logo") and var.get("logo"):
        caminho = caminhos.caminho_logo(var["logo"], logos_dir=_logos_dir_efetivo())
        if not caminho:
            avisos.append("[%s] logo '%s' fora da pasta de logos permitida "
                          "(use logos/<arquivo>); gerado sem logo" % (rotulo, var["logo"]))
        elif os.path.isfile(caminho):
            bw = int(round(float(cfg["logo_mm"]) * res))
            try:
                m = imagem.mascara_logo(caminho, bw, bw)
            except Exception as erro:
                avisos.append("[%s] erro ao ler a logo -> %s (%s); gerado sem logo"
                              % (rotulo, caminho, erro))
                m = None
            if m is not None:
                if not m.any():
                    avisos.append("[%s] logo vazia ou invisivel -> %s (SVG sem formas desenhaveis "
                                  "ou imagem sem contraste; gerado sem logo)" % (rotulo, caminho))
                else:
                    ox = int(round(W / 2 - bw / 2))
                    oy = int(round(float(cfg["logo_y"]) * res - bw / 2))
                    if var.get("acabamento_logo") == "vazado":
                        regiao = np.zeros((H, W), dtype=bool)
                        inteiro, _ = imagem.colar(regiao, m, ox, oy)
                        rebaixo |= regiao
                        rebaixo_regioes.append(("logo", "Logo", regiao))
                    else:
                        inteiro, _ = imagem.colar(base, m, ox, oy)
                    if not inteiro:
                        avisos.append("[%s] logo ultrapassa os limites da placa; reduza logo_mm ou logo_y" % rotulo)
        else:
            avisos.append("[%s] logo nao encontrada -> %s (gerado sem logo)" % (rotulo, caminho))

    if var.get("incluir_nome") and var.get("nome"):
        f = imagem.carregar_fonte(cfg, int(round(float(cfg["nome_mm"]) * res)), avisos)
        largura_max = float(cfg.get("nome_largura_max", float(cfg["largura"]) - 8.0)) * res
        linhas = imagem.quebrar_linhas_nome(var["nome"], f, largura_max)
        espacamento = float(cfg.get("nome_espacamento", 1.05))
        passo = float(cfg["nome_mm"]) * res * espacamento
        img = Image.new("L", (W, H), 0)
        draw = ImageDraw.Draw(img)
        y0 = float(cfg["nome_y"]) * res - (len(linhas) - 1) * passo / 2.0
        for k, linha in enumerate(linhas):
            draw.text((W / 2.0, y0 + k * passo), linha, font=f, fill=255, anchor="mm")
            if f.getlength(linha) > W:
                avisos.append("[%s] linha do nome maior que a placa -> '%s'; reduza nome_mm "
                              "ou quebre manualmente com \\n no campo Nome" % (rotulo, linha))
        if linhas and (y0 - float(cfg["nome_mm"]) * res / 2.0 < 0 or
                       y0 + (len(linhas) - 1) * passo + float(cfg["nome_mm"]) * res / 2.0 > H):
            avisos.append("[%s] nome ultrapassa os limites da placa; ajuste nome_y/nome_mm" % rotulo)
        mascara_nome = np.array(img) > 128
        if var.get("acabamento_nome") == "vazado":
            rebaixo |= mascara_nome
            rebaixo_regioes.append(("nome", "Nome", mascara_nome))
        else:
            base |= mascara_nome

    espelhar = bool(cfg.get("espelhar_base", True))
    if espelhar:
        base = base[:, ::-1]
        rebaixo = rebaixo[:, ::-1]

    # a placa permanece inteira (sem furo passante); o rebaixo so age onde ha placa
    placa_final = placa
    base = base & ~rebaixo
    rebaixo_base = rebaixo & placa_final
    profundidade_rebaixo = 0.0
    if rebaixo.any():
        profundidade_rebaixo = _profundidade_vazado(cfg, avisos, rotulo)
        total_placa = int(placa.sum())
        area_rebaixo = int(rebaixo_base.sum())
        if total_placa > 0 and area_rebaixo / float(total_placa) > 0.60:
            avisos.append("[%s] o rebaixo vazado ocupa %d%% da placa; verifique o tamanho/posicao "
                          "do nome/logo" % (rotulo, int(round(100.0 * area_rebaixo / total_placa))))
        fora_placa = ~placa
        adjacente_fora = np.zeros_like(placa)
        adjacente_fora[1:] |= fora_placa[:-1]
        adjacente_fora[:-1] |= fora_placa[1:]
        adjacente_fora[:, 1:] |= fora_placa[:, :-1]
        adjacente_fora[:, :-1] |= fora_placa[:, 1:]
        for _elem, rotulo_elem, regiao in rebaixo_regioes:
            reg = regiao[:, ::-1] if espelhar else regiao
            if not (reg & placa).any():
                avisos.append("[%s] o rebaixo vazado do %s nao fica sobre a placa"
                              % (rotulo, rotulo_elem.lower()))
                continue
            if (reg & fora_placa).any():
                avisos.append("[%s] o rebaixo vazado do %s ultrapassa a borda ou o furo da placa; "
                              "a parte fora da placa nao sera rebaixada"
                              % (rotulo, rotulo_elem.lower()))
            elif (reg & adjacente_fora & placa).any():
                avisos.append("[%s] o rebaixo vazado do %s encosta na borda ou no furo da placa"
                              % (rotulo, rotulo_elem.lower()))

    base_final = base & placa_final
    topo_final = topo & placa_final
    if int((topo_antes & ~placa).sum()) > 0:
        avisos.append("[%s] parte do QR foi cortada pela borda ou pelo furo" % rotulo)
    return (placa_final, topo_final, base_final, outline, hole, avisos,
            rebaixo_base, profundidade_rebaixo)


def desenhar(cfg, var, res):
    """Compatibilidade: retorna (placa, topo, base, outline, hole)."""
    placa, topo, base, outline, hole, avisos, _rebaixo, _prof = _desenhar(cfg, var, res)
    for a in avisos:
        print("   AVISO: " + a)
    return placa, topo, base, outline, hole


# ------------------------------------------------------------- diagnostico
def _fmt(x, nd=2):
    s = ("%." + str(nd) + "f") % float(x)
    s = s.rstrip("0").rstrip(".")
    return s.replace(".", ",")


def _diagnostico(cfg, var, res):
    var = _normalizar_item(var)
    (placa, topo, base, outline, hole, avisos,
     rebaixo_base, profundidade_rebaixo) = _desenhar(cfg, var, res)
    W, H = placa.shape[1], placa.shape[0]
    info = [
        "Peça: %s × %s × %s mm" % (_fmt(cfg["largura"]), _fmt(cfg["altura"]), _fmt(cfg["espessura"])),
    ]
    if var.get("incluir_qr"):
        qr = imagem.qr_matrix(str(var.get("qr") or "").strip())
        n = qr.shape[0]
        lado = max(1, int(round(float(cfg["qr_mm"]) * res)) // n)
        qr_mm = lado * n / float(res)
        cx_auto, cy_auto = _centro_quadrado(cfg)
        qr_x = cfg.get("qr_x", "auto")
        qr_y = cfg.get("qr_y", "auto")
        cx = cx_auto if qr_x in (None, "", "auto") else float(qr_x)
        cy = cy_auto if qr_y in (None, "", "auto") else float(qr_y)
        bx0, by0, bx1, by1 = _corpo_quadrado(cfg)
        qx0, qx1 = cx - qr_mm / 2.0, cx + qr_mm / 2.0
        qy0, qy1 = cy - qr_mm / 2.0, cy + qr_mm / 2.0
        info.extend([
            "QR: %d módulos · %s mm/módulo · %s × %s mm" % (n, _fmt(lado / res, 3), _fmt(qr_mm), _fmt(qr_mm)),
            "Centro do QR: x %s mm, y %s mm (%s)" % (
                _fmt(cx), _fmt(cy),
                "automático" if qr_y in (None, "", "auto") else "manual"),
            "Margens no quadrado: esq %s · dir %s · cima %s · baixo %s mm" % (
                _fmt(qx0 - bx0), _fmt(bx1 - qx1), _fmt(qy0 - by0), _fmt(by1 - qy1)),
        ])
    else:
        info.append("QR: (não incluído)")
    if var.get("incluir_nome") and var.get("nome"):
        f = imagem.carregar_fonte(cfg, int(round(float(cfg["nome_mm"]) * res)))
        largura_max = float(cfg.get("nome_largura_max", float(cfg["largura"]) - 8.0)) * res
        linhas = imagem.quebrar_linhas_nome(var["nome"], f, largura_max)
        nome_vazado = var.get("acabamento_nome") == "vazado"
        profundidade_txt = _fmt(profundidade_rebaixo)
        sufixo = " (vazado %s mm — rebaixo)" % profundidade_txt if nome_vazado else ""
        info.append("Nome (%d %s): %s%s" % (
            len(linhas), "linha" if len(linhas) == 1 else "linhas",
            " / ".join(linhas), sufixo))
        if nome_vazado:
            info.append("Acabamento do nome: vazado (rebaixo raso de %s mm; não atravessa a placa)"
                        % profundidade_txt)
    else:
        info.append("Nome: (vazio)")
    if var.get("incluir_logo") and var.get("logo"):
        logo_vazado = var.get("acabamento_logo") == "vazado"
        profundidade_txt = _fmt(profundidade_rebaixo)
        sufixo = " (vazado %s mm — rebaixo)" % profundidade_txt if logo_vazado else ""
        info.append("Logo: %s%s" % (var.get("logo"), sufixo))
        if logo_vazado:
            info.append("Acabamento da logo: vazado (rebaixo raso de %s mm; não atravessa a placa)"
                        % profundidade_txt)
    else:
        info.append("Logo: (nenhuma)")
    return (placa, topo, base, outline, hole, avisos, info,
            rebaixo_base, profundidade_rebaixo)


# ---------------------------------------------------------------- API
def visualizar(parametros, item):
    cfg = dict(parametros or {})
    var = _normalizar_item(item)
    res = float(cfg.get("resolucao_px_por_mm", 8))
    (placa, topo, base, outline, hole, avisos, info,
     rebaixo_base, _profundidade) = _diagnostico(cfg, var, res)
    rebaixo_mask = rebaixo_base if rebaixo_base.any() else None
    vista3d = {
        "tipo": "placa",
        "largura": float(cfg["largura"]),
        "altura": float(cfg["altura"]),
        "espessura": float(cfg["espessura"]),
        "contorno": np.round(outline, 4).tolist(),
        "furos": [np.round(hole, 4).tolist()] if hole is not None and len(hole) else [],
        "textura_topo": preview.textura_topo_data_url(placa, topo),
        "textura_base": preview.textura_base_data_url(placa, base, rebaixo=rebaixo_mask),
    }
    nome = var.get("arquivo") or var.get("nome") or "chaveiro"
    return {
        "frente": preview.preview_frente(placa, topo),
        "verso": preview.preview_verso(placa, base, rebaixo=rebaixo_mask),
        "vista3d": vista3d,
        "info": info,
        "avisos": avisos,
        "arquivo_sugerido": "chaveiro_%s.3mf" % _slug_local(nome),
    }


def _slug_local(texto):
    from nucleo.modelos import slug
    return slug(texto, "chaveiro")


def gerar(parametros, item, dir_saida, caminho_template=None, nome_arquivo=None):
    cfg = dict(parametros or {})
    var = _normalizar_item(item)
    res = float(cfg.get("resolucao_px_por_mm", 8))
    (placa, topo, base, outline, hole, avisos, info,
     rebaixo_base, profundidade_rebaixo) = _diagnostico(cfg, var, res)
    rebaixo_mask = rebaixo_base if rebaixo_base.any() else None
    os.makedirs(dir_saida, exist_ok=True)
    if not nome_arquivo:
        nome_arquivo = "chaveiro_%s.3mf" % _slug_local(var.get("arquivo") or var.get("nome") or "chaveiro")
    if not nome_arquivo.lower().endswith(".3mf"):
        nome_arquivo += ".3mf"
    destino = os.path.join(dir_saida, nome_arquivo)
    nv, nt = tresmf.escrever_3mf(
        destino, placa, topo, base, res, float(cfg["espessura"]), outline, hole,
        caminho_template, nome_objeto="Chaveiro",
        rebaixo_base=rebaixo_mask, profundidade_rebaixo=profundidade_rebaixo)
    return {
        "arquivo": nome_arquivo,
        "caminho": destino,
        "verts": nv,
        "tris": nt,
        "tamanho_mb": round(os.path.getsize(destino) / 1e6, 2),
        "avisos": avisos,
        "info": info,
    }
