# -*- coding: utf-8 -*-
"""Geracao de malha extrudada a partir de mascaras de placa/topo/base."""
import numpy as np


def snap_pontos(pontos, poligonos):
    """Projeta pontos no contorno (para a borda nao ficar quadriculada)."""
    segs = []
    for poly in poligonos:
        if poly is None or len(poly) < 2:
            continue
        for i in range(len(poly)):
            segs.append((poly[i - 1], poly[i]))
    if not segs:
        return pontos.copy()
    A = np.array([s[0] for s in segs], dtype=float)   # (M,2)
    B = np.array([s[1] for s in segs], dtype=float)
    AB = B - A
    L2 = np.sum(AB * AB, axis=1)
    L2[L2 == 0] = 1e-12
    out = pontos.copy()
    for i, p in enumerate(pontos):
        ap = p - A
        t = np.clip(np.sum(ap * AB, axis=1) / L2, 0, 1)
        proj = A + t[:, None] * AB
        d = np.sum((proj - p) ** 2, axis=1)
        out[i] = proj[int(np.argmin(d))]
    return out


def malha_extrusada(placa, topo, base, res, espessura, outline, hole,
                    rebaixo_base=None, profundidade_rebaixo=0.0):
    """Constroi (vertices, triangulos, paint_color) de uma placa extrudada.

    placa/topo/base sao mascaras booleanas (H, W) em resolucao res px/mm.
    topo/base escolhem a cor pintada ("8" = 2o filamento, "4" = 1o).
    O modelo fica centralizado na origem em X/Y e de z=0 a z=espessura.

    Se ``rebaixo_base`` (mascara booleana H, W) for fornecida, as celulas
    marcadas (e presentes em ``placa``) tem a face inferior elevada para
    ``z = profundidade_rebaixo`` em vez de z = 0, formando um rebaixo raso na
    face de baixo. As paredes internas do bolsao vao de z=0 ate
    ``profundidade_rebaixo``; a face superior continua em z=espessura.
    Sem rebaixo (``rebaixo_base`` None, tudo False ou profundidade <= 0) a
    malha resultante e identica a extrusao usual.
    """
    H, W = placa.shape
    usar_rebaixo = False
    rebaixo = None
    prof = 0.0
    if rebaixo_base is not None:
        rebaixo = np.asarray(rebaixo_base, dtype=bool)
        if rebaixo.shape != placa.shape:
            raise ValueError("Mascara de rebaixo com dimensoes diferentes da placa.")
        prof = float(profundidade_rebaixo or 0.0)
        if not np.isfinite(prof):
            prof = 0.0
        usar_rebaixo = bool(np.any(rebaixo & placa)) and prof > 0.0
        if usar_rebaixo and prof >= float(espessura) - 1e-9:
            raise ValueError("Profundidade do rebaixo deve ser menor que a espessura da placa.")

    xs = (np.arange(W + 1)) * (1.0 / res)
    ys = (np.arange(H + 1)) * (1.0 / res)

    # vertices de borda -> projeta no contorno real
    borda = []
    for r in range(H + 1):
        for c in range(W + 1):
            cells = []
            for rr, cc in ((r - 1, c - 1), (r - 1, c), (r, c - 1), (r, c)):
                if 0 <= rr < H and 0 <= cc < W:
                    cells.append(placa[rr, cc])
            if cells and any(cells) and not all(cells):
                borda.append((r, c))
    xs_map = {(r, c): (xs[c], ys[r]) for r, c in borda}
    if borda:
        pts = np.array([[xs[c], ys[r]] for r, c in borda])
        pts = snap_pontos(pts, [outline, hole])
        for (r, c), p in zip(borda, pts):
            xs_map[(r, c)] = (p[0], p[1])

    def pos(r, c):
        if (r, c) in xs_map:
            return xs_map[(r, c)]
        return (xs[c], ys[r])

    verts = []
    cache_vert = {}

    def get(r, c, z):
        z = float(z)
        key = (r, c, round(z, 6))
        if key not in cache_vert:
            px, py = pos(r, c)
            cache_vert[key] = len(verts)
            verts.append((px - W / (2.0 * res), H / (2.0 * res) - py, z))
        return cache_vert[key]

    def _e_rebaixado(r, c):
        return usar_rebaixo and bool(rebaixo[r, c])

    def _subdividir(tri, aresta, meio):
        a, b, c = tri
        for u, v, w in ((a, b, c), (b, c, a), (c, a, b)):
            if {u, v} == aresta:
                return [(u, meio, w), (meio, v, w)]
        return [tri]

    def _emitir_parede(p, q, s, t, tipo, p_meio=None, q_meio=None):
        if tipo == "top":
            bases = [(p, q, t), (p, t, s)]
        elif tipo == "bottom":
            bases = [(p, t, q), (p, s, t)]
        elif tipo == "left":
            bases = [(p, s, t), (p, t, q)]
        else:
            bases = [(p, t, s), (p, q, t)]
        for tri in bases:
            if p_meio is not None and {p, s}.issubset(tri):
                emitidos = _subdividir(tri, {p, s}, p_meio)
            elif q_meio is not None and {q, t}.issubset(tri):
                emitidos = _subdividir(tri, {q, t}, q_meio)
            else:
                emitidos = [tri]
            for item in emitidos:
                tris.append(item)
                paint.append("4")

    def _lateral_rebaixado(r, c, rebaixada):
        if rebaixada or not usar_rebaixo:
            return False
        if not (0 <= r < H and 0 <= c < W):
            return False
        return bool(placa[r, c]) and bool(rebaixo[r, c])

    tris = []
    paint = []
    for r in range(H):
        for c in range(W):
            if not placa[r, c]:
                continue
            rebaixada = _e_rebaixado(r, c)
            z_base = prof if rebaixada else 0.0
            a, b = get(r, c, espessura), get(r, c + 1, espessura)
            d, e = get(r + 1, c, espessura), get(r + 1, c + 1, espessura)
            pt = "8" if topo[r, c] else "4"
            tris += [(a, b, e), (a, e, d)]
            paint += [pt, pt]

            a, b = get(r, c, z_base), get(r, c + 1, z_base)
            d, e = get(r + 1, c, z_base), get(r + 1, c + 1, z_base)
            pb = "8" if base[r, c] else "4"
            tris += [(a, d, e), (a, e, b)]
            paint += [pb, pb]

            if r == 0 or not placa[r - 1, c]:
                p, q = get(r, c, z_base), get(r, c + 1, z_base)
                s, t = get(r, c, espessura), get(r, c + 1, espessura)
                p_meio = (get(r, c, prof)
                          if _lateral_rebaixado(r, c - 1, rebaixada) else None)
                q_meio = (get(r, c + 1, prof)
                          if _lateral_rebaixado(r, c + 1, rebaixada) else None)
                _emitir_parede(p, q, s, t, "top", p_meio, q_meio)
            elif rebaixada and not _e_rebaixado(r - 1, c):
                # parede interna do bolsao (lado de cima), normal para o solido vizinho
                p, q = get(r, c, 0.0), get(r, c + 1, 0.0)
                s, t = get(r, c, prof), get(r, c + 1, prof)
                tris += [(p, t, q), (p, s, t)]
                paint += ["4", "4"]
            if r == H - 1 or not placa[r + 1, c]:
                p, q = get(r + 1, c, z_base), get(r + 1, c + 1, z_base)
                s, t = get(r + 1, c, espessura), get(r + 1, c + 1, espessura)
                p_meio = (get(r + 1, c, prof)
                          if _lateral_rebaixado(r, c - 1, rebaixada) else None)
                q_meio = (get(r + 1, c + 1, prof)
                          if _lateral_rebaixado(r, c + 1, rebaixada) else None)
                _emitir_parede(p, q, s, t, "bottom", p_meio, q_meio)
            elif rebaixada and not _e_rebaixado(r + 1, c):
                p, q = get(r + 1, c, 0.0), get(r + 1, c + 1, 0.0)
                s, t = get(r + 1, c, prof), get(r + 1, c + 1, prof)
                tris += [(p, q, t), (p, t, s)]
                paint += ["4", "4"]
            if c == 0 or not placa[r, c - 1]:
                p, q = get(r, c, z_base), get(r + 1, c, z_base)
                s, t = get(r, c, espessura), get(r + 1, c, espessura)
                p_meio = (get(r, c, prof)
                          if _lateral_rebaixado(r - 1, c, rebaixada) else None)
                q_meio = (get(r + 1, c, prof)
                          if _lateral_rebaixado(r + 1, c, rebaixada) else None)
                _emitir_parede(p, q, s, t, "left", p_meio, q_meio)
            elif rebaixada and not _e_rebaixado(r, c - 1):
                p, q = get(r, c, 0.0), get(r + 1, c, 0.0)
                s, t = get(r, c, prof), get(r + 1, c, prof)
                tris += [(p, t, s), (p, q, t)]
                paint += ["4", "4"]
            if c == W - 1 or not placa[r, c + 1]:
                p, q = get(r, c + 1, z_base), get(r + 1, c + 1, z_base)
                s, t = get(r, c + 1, espessura), get(r + 1, c + 1, espessura)
                p_meio = (get(r, c + 1, prof)
                          if _lateral_rebaixado(r - 1, c, rebaixada) else None)
                q_meio = (get(r + 1, c + 1, prof)
                          if _lateral_rebaixado(r + 1, c, rebaixada) else None)
                _emitir_parede(p, q, s, t, "right", p_meio, q_meio)
            elif rebaixada and not _e_rebaixado(r, c + 1):
                p, q = get(r, c + 1, 0.0), get(r + 1, c + 1, 0.0)
                s, t = get(r, c + 1, prof), get(r + 1, c + 1, prof)
                tris += [(p, s, t), (p, t, q)]
                paint += ["4", "4"]

    V = np.array(verts, dtype=float)
    T = np.array(tris, dtype=int)
    if len(T) == 0:
        raise ValueError("Mascara da placa vazia: nada para gerar.")
    vol = np.sum(np.einsum("ij,ij->i", V[T[:, 0]], np.cross(V[T[:, 1]], V[T[:, 2]]))) / 6.0
    if vol < 0:
        T = T[:, [0, 2, 1]]
    return V, T, paint
