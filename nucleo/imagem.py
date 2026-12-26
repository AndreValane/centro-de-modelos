# -*- coding: utf-8 -*-
"""Utilitarios de imagem: mascaras de logo (SVG/PNG), QR, texto e colagem."""
import os
import re

import numpy as np
from PIL import Image, ImageDraw, ImageFont

try:
    import qrcode
except ImportError as erro:  # pragma: no cover
    raise ImportError("Falta instalar qrcode: python -m pip install qrcode") from erro

try:
    from svg.path import parse_path
except ImportError:  # pragma: no cover
    parse_path = None


_NUM = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")


def _nums(txt):
    return [float(v) for v in _NUM.findall(txt or "")]


def _attr_num(el, nome, padrao=0.0):
    v = el.get(nome)
    if v is None:
        return padrao
    m = _NUM.search(v)
    return float(m.group()) if m else padrao


def _identidade():
    return (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)


def _mat_mul(m1, m2):
    a1, b1, c1, d1, e1, f1 = m1
    a2, b2, c2, d2, e2, f2 = m2
    return (a1 * a2 + c1 * b2, b1 * a2 + d1 * b2,
            a1 * c2 + c1 * d2, b1 * c2 + d1 * d2,
            a1 * e2 + c1 * f2 + e1, b1 * e2 + d1 * f2 + f1)


def _parse_transform(txt):
    """Converte transform="translate(...) scale(...) ..." em matriz afim 2x3."""
    m = _identidade()
    for nome, args in re.findall(r"([A-Za-z]+)\s*\(([^)]*)\)", txt or ""):
        v = _nums(args)
        nome = nome.lower()
        if nome == "matrix" and len(v) >= 6:
            t = tuple(v[:6])
        elif nome == "translate" and v:
            t = (1.0, 0.0, 0.0, 1.0, v[0], v[1] if len(v) > 1 else 0.0)
        elif nome == "scale" and v:
            sx = v[0]
            sy = v[1] if len(v) > 1 else sx
            t = (sx, 0.0, 0.0, sy, 0.0, 0.0)
        elif nome == "rotate" and v:
            a = np.deg2rad(v[0])
            ca, sa = np.cos(a), np.sin(a)
            r = (ca, sa, -sa, ca, 0.0, 0.0)
            if len(v) >= 3:
                cx, cy = v[1], v[2]
                r = _mat_mul(_mat_mul((1.0, 0.0, 0.0, 1.0, cx, cy), r),
                             (1.0, 0.0, 0.0, 1.0, -cx, -cy))
            t = r
        elif nome == "skewx" and v:
            t = (1.0, 0.0, np.tan(np.deg2rad(v[0])), 1.0, 0.0, 0.0)
        elif nome == "skewy" and v:
            t = (1.0, np.tan(np.deg2rad(v[0])), 0.0, 1.0, 0.0, 0.0)
        else:
            continue
        m = _mat_mul(m, t)
    return m


def _aplicar_matriz(m, pts, x_min=0.0, y_min=0.0):
    a, b, c, d, e, f = m
    x = pts[:, 0] - x_min
    y = pts[:, 1] - y_min
    return np.column_stack([a * x + c * y + e, b * x + d * y + f])


def _estilo(el):
    d = {}
    for item in (el.get("style") or "").split(";"):
        if ":" in item:
            k, v = item.split(":", 1)
            d[k.strip().lower()] = v.strip()
    return d


def _fill_el(el, fill_pai):
    st = _estilo(el)
    f = st.get("fill", el.get("fill"))
    if f is None:
        return fill_pai
    f = f.strip()
    if f.lower() in ("none", "transparent"):
        return None
    if f.startswith("url("):
        return "black"
    return f


def svg_mask(caminho, w_px, h_px):
    """Rasteriza um SVG (path/rect/circle/ellipse/polygon + transforms) em mascara booleana."""
    import xml.etree.ElementTree as ET

    if parse_path is None:
        raise RuntimeError("Falta instalar svg.path: python -m pip install svg.path")

    tree = ET.parse(caminho)
    root = tree.getroot()
    vb = root.get("viewBox")
    if vb:
        vx, vy, W, H = [float(v) for v in vb.replace(",", " ").split()]
    else:
        vx = vy = 0.0
        W = _attr_num(root, "width", 100.0)
        H = _attr_num(root, "height", 100.0)
    if W <= 0 or H <= 0:
        raise ValueError("SVG com dimensoes invalidas: %s" % caminho)

    subs = []
    ids = {}
    for node in root.iter():
        ident = node.get("id")
        if ident:
            ids[ident] = node

    def emit(pts, mat):
        if len(pts) < 3:
            return
        arr = _aplicar_matriz(mat, np.array([[p.real, p.imag] for p in pts], float), vx, vy)
        keep = np.ones(len(arr), dtype=bool)
        keep[1:] = np.any(np.abs(np.diff(arr, axis=0)) > 1e-9, axis=1)
        arr = arr[keep]
        if len(arr) > 2 and np.allclose(arr[0], arr[-1]):
            arr = arr[:-1]
        if len(arr) > 2:
            subs.append(arr)

    def retangulo(x, y, w, h, rx, ry):
        rx = max(0.0, min(rx, w / 2.0))
        ry = max(0.0, min(ry, h / 2.0))
        if rx <= 0 or ry <= 0:
            return [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
        pts = []
        for cx, cy, a0 in ((x + w - rx, y + ry, -np.pi / 2),
                           (x + w - rx, y + h - ry, 0.0),
                           (x + rx, y + h - ry, np.pi / 2),
                           (x + rx, y + ry, np.pi)):
            pts += [(cx + rx * np.cos(t), cy + ry * np.sin(t))
                    for t in np.linspace(a0, a0 + np.pi / 2, 10)]
        return pts

    def elipse(cx, cy, rx, ry, n=72):
        return [(cx + rx * np.cos(t), cy + ry * np.sin(t))
                for t in np.linspace(0, 2 * np.pi, n, endpoint=False)]

    def walk(el, mat_pai, fill_pai, profundidade=0):
        tag = el.tag.split("}")[-1]
        if tag in ("defs", "clipPath", "mask", "symbol", "marker", "pattern",
                   "title", "desc", "metadata", "linearGradient", "radialGradient"):
            return
        st = _estilo(el)
        if st.get("display") == "none" or el.get("display") == "none":
            return
        fill = _fill_el(el, fill_pai)
        mat = _mat_mul(mat_pai, _parse_transform(el.get("transform")))

        if tag == "use":
            href = (el.get("href") or el.get("{http://www.w3.org/1999/xlink}href")
                    or el.get("xlink:href") or "")
            if not href.startswith("#") or profundidade >= 12:
                return
            ref = ids.get(href[1:])
            if ref is None:
                return
            ux, uy = _attr_num(el, "x", 0.0), _attr_num(el, "y", 0.0)
            mat_use = _mat_mul(mat, (1.0, 0.0, 0.0, 1.0, ux, uy)) if (ux or uy) else mat
            walk(ref, mat_use, fill, profundidade + 1)
            return
        if tag in ("svg", "g", "a", "switch"):
            for ch in el:
                walk(ch, mat, fill, profundidade)
            return
        if fill is None:
            return

        if tag == "path":
            d = el.get("d")
            if not d:
                return
            pts = []
            for seg in parse_path(d):
                n = seg.__class__.__name__
                if n == "Move":
                    emit(pts, mat)
                    pts = [seg.end]
                    continue
                if not pts:
                    pts = [seg.start]
                if n == "Line":
                    pts.append(seg.end)
                elif n in ("CubicBezier", "QuadraticBezier", "Arc"):
                    for t in np.linspace(0, 1, 40)[1:]:
                        pts.append(seg.point(t))
                elif n == "Close":
                    pts.append(pts[0])
            emit(pts, mat)
        elif tag == "rect":
            w = _attr_num(el, "width")
            h = _attr_num(el, "height")
            if w <= 0 or h <= 0:
                return
            rx = _attr_num(el, "rx", _attr_num(el, "ry", 0.0))
            ry = _attr_num(el, "ry", rx)
            pts = retangulo(_attr_num(el, "x"), _attr_num(el, "y"), w, h, rx, ry)
            emit([complex(p[0], p[1]) for p in pts], mat)
        elif tag == "circle":
            r = _attr_num(el, "r")
            if r > 0:
                pts = elipse(_attr_num(el, "cx"), _attr_num(el, "cy"), r, r)
                emit([complex(p[0], p[1]) for p in pts], mat)
        elif tag == "ellipse":
            rx, ry = _attr_num(el, "rx"), _attr_num(el, "ry")
            if rx > 0 and ry > 0:
                pts = elipse(_attr_num(el, "cx"), _attr_num(el, "cy"), rx, ry)
                emit([complex(p[0], p[1]) for p in pts], mat)
        elif tag in ("polygon", "polyline"):
            v = _nums(el.get("points"))
            pts = [complex(v[i], v[i + 1]) for i in range(0, len(v) - 1, 2)]
            emit(pts, mat)

    fill_raiz = _fill_el(root, "black")
    walk(root, _identidade(), fill_raiz)

    if not subs:
        return np.zeros((h_px, w_px), dtype=bool)

    esc = min(w_px / W, h_px / H)
    offx = (w_px - W * esc) / 2.0
    offy = (h_px - H * esc) / 2.0
    edges = []
    for s in subs:
        p = np.empty_like(s)
        p[:, 0] = s[:, 0] * esc + offx - 0.5
        p[:, 1] = s[:, 1] * esc + offy - 0.5
        for i in range(len(p) - 1):
            edges.append((p[i, 0], p[i, 1], p[i + 1, 0], p[i + 1, 1]))
        edges.append((p[-1, 0], p[-1, 1], p[0, 0], p[0, 1]))

    E = np.array(edges)
    x0, y0, x1, y1 = E[:, 0], E[:, 1], E[:, 2], E[:, 3]
    mask = np.zeros((h_px, w_px), dtype=bool)
    for row in range(h_px):
        y = row + 0.5
        m = ((y0 <= y) & (y1 > y)) | ((y1 <= y) & (y0 > y))
        if not m.any():
            continue
        i = np.where(m)[0]
        t = (y - y0[i]) / (y1[i] - y0[i])
        xs = x0[i] + t * (x1[i] - x0[i])
        ds = np.where(y1[i] > y0[i], 1, -1)
        o = np.argsort(xs)
        xs, ds = xs[o], ds[o]
        wind = 0
        prev = 0
        for k in range(len(xs)):
            cur = int(np.ceil(xs[k] - 1e-9))
            if wind != 0 and cur > prev:
                mask[row, max(prev, 0):min(cur, w_px)] = True
            wind += ds[k]
            prev = cur
        if wind != 0 and prev < w_px:
            mask[row, max(prev, 0):] = True
    return mask


def png_mask(caminho, w_px, h_px):
    """Rasteriza um PNG: fundo transparente usa a silhueta; PNG opaco usa pixels escuros."""
    img = Image.open(caminho).convert("RGBA")
    k = min(w_px / img.width, h_px / img.height)
    nw, nh = max(1, int(img.width * k)), max(1, int(img.height * k))
    img = img.resize((nw, nh), Image.LANCZOS)
    a = np.array(img)
    if a[:, :, 3].min() < 250:
        forma = a[:, :, 3] > 128
    else:
        forma = a[:, :, :3].mean(axis=2) < 150
    out = np.zeros((h_px, w_px), dtype=bool)
    ox, oy = (w_px - nw) // 2, (h_px - nh) // 2
    out[oy:oy + nh, ox:ox + nw] = forma
    return out


def mascara_logo(caminho, w_px, h_px):
    """Escolhe o rasterizador pela extensao do arquivo de logo."""
    if str(caminho).lower().endswith(".svg"):
        return svg_mask(caminho, w_px, h_px)
    return png_mask(caminho, w_px, h_px)


def qr_matrix(texto):
    q = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, border=0, box_size=1)
    q.add_data(texto)
    q.make(fit=True)
    return np.array(q.get_matrix(), dtype=bool)


def colar(destino, patch, ox, oy):
    """Cola um retangulo booleano em destino, recortando nas bordas.

    Retorna (inteiro, colados): inteiro=True se o patch coube todo no canvas.
    """
    h, w = patch.shape
    H, W = destino.shape
    x0, y0 = max(0, ox), max(0, oy)
    x1, y1 = min(W, ox + w), min(H, oy + h)
    if x1 <= x0 or y1 <= y0:
        return False, 0
    sub = patch[y0 - oy:y1 - oy, x0 - ox:x1 - ox]
    destino[y0:y1, x0:x1] |= sub
    inteiro = (x0 == ox and y0 == oy and x1 == ox + w and y1 == oy + h)
    return inteiro, int(sub.sum())


def quebrar_linhas_nome(texto, fonte, largura_max_px):
    """Quebra o nome em linhas: respeita \\n e quebra automaticamente nos espacos."""
    linhas = []
    for bloco in str(texto).split("\n"):
        palavras = bloco.split()
        if not palavras:
            linhas.append("")
            continue
        atual = ""
        for p in palavras:
            cand = p if not atual else atual + " " + p
            if not atual or fonte.getlength(cand) <= largura_max_px:
                atual = cand
            else:
                linhas.append(atual)
                atual = p
        linhas.append(atual)
    return linhas or [str(texto)]


def _valor_fonte_cfg(cfg):
    if cfg is None:
        return ""
    if isinstance(cfg, dict):
        valor = cfg.get("fonte")
    else:
        valor = getattr(cfg, "fonte", None)
        if valor is None and hasattr(cfg, "get"):
            valor = cfg.get("fonte")
    if valor is None:
        return ""
    return str(valor).strip()


def carregar_fonte(cfg, tamanho, avisos=None):
    """Carrega a fonte configurada usando a resolucao segura de nucleo.fontes.

    Aceita apenas fontes dentro dos diretorios permitidos (empacotadas,
    sistema ou override). Se a fonte configurada nao existir/for invalida,
    usa a fonte padrao disponivel e registra um aviso claro.
    """
    from . import fontes as fontes_mod

    pedido = _valor_fonte_cfg(cfg)
    caminho = fontes_mod.resolver_fonte(pedido or "auto")
    if caminho:
        try:
            return ImageFont.truetype(caminho, tamanho)
        except Exception as erro:
            motivo = "invalida (%s)" % erro
    else:
        motivo = "nao encontrada ou fora dos diretorios permitidos"

    padrao = fontes_mod.fonte_padrao()
    if padrao and (not caminho or os.path.normcase(padrao) != os.path.normcase(caminho)):
        try:
            fonte = ImageFont.truetype(padrao, tamanho)
        except Exception:
            fonte = None
        if fonte is not None:
            if avisos is not None:
                avisos.append("fonte '%s' %s; usando %s" % (pedido or "padrao", motivo, padrao))
            return fonte

    if avisos is not None:
        if pedido and pedido.casefold() != "auto":
            avisos.append("fonte '%s' %s; usando fonte padrao do Pillow"
                          % (pedido, motivo))
        else:
            avisos.append("nenhuma fonte .ttf/.otf disponivel; usando fonte padrao do Pillow")
    try:
        return ImageFont.load_default(size=tamanho)
    except TypeError:  # Pillow antigo
        return ImageFont.load_default()
