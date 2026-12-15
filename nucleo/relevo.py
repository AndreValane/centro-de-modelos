# -*- coding: utf-8 -*-
"""Detecção de faces planas e construção do relevo 3D dos modelos importados.

O relevo (nome, logo e QR Code) é gerado em coordenadas locais da face
escolhida pelo usuário e convertido para coordenadas 3D do modelo. Cada
elemento vira um prisma fechado (watertight) embutido 0,08 mm na superfície e
saliente ``relevo_mm`` acima dela.
"""
import math
import os
import unicodedata

import numpy as np

from . import caminhos, constantes
from . import imagem as img

try:
    import trimesh
except ImportError:  # pragma: no cover
    trimesh = None

EMBUTIDO_MM = 0.08
PROFUNDIDADE_INLAY_MIN_MM = 0.40   # 5 camadas de 0,08 mm no modo rebaixado
VAZADO_EXTERNO_MM = 0.5            # quanto o cortador avanca para fora da face
VAZADO_PROFUNDIDADE_PADRAO_MM = 0.8
VAZADO_PROFUNDIDADE_MIN_MM = 0.2
VAZADO_PAREDE_MIN_MM = 0.4
_TOL_NORMAL = math.cos(math.radians(1.0))
_TOL_OFFSET = 0.05          # mm
_RESOLUCOES = (4, 6, 8)
_LOGOS_DIR_INICIAL = os.path.join(constantes.RAIZ, "logos")
LOGOS_DIR = _LOGOS_DIR_INICIAL


def _logos_dir_efetivo():
    if LOGOS_DIR and str(LOGOS_DIR) != _LOGOS_DIR_INICIAL:
        return LOGOS_DIR
    env = os.environ.get("CENTRO_MODELOS_LOGOS_DIR")
    if env:
        return env
    return os.path.join(constantes.RAIZ, "logos")


# ------------------------------------------------------------------ utilidades
def _fmt(x, nd=1):
    s = ("%." + str(nd) + "f") % float(x)
    s = s.rstrip("0").rstrip(".")
    if s in ("-0", ""):
        s = "0"
    return s.replace(".", ",")


def _area_fmt(a):
    return "%s mm²" % _fmt(a, 1)


def _bool(valor):
    if isinstance(valor, str):
        return valor.strip().lower() in ("1", "true", "sim", "s", "yes", "on")
    return bool(valor)


def _num(valor, padrao, minimo=None, maximo=None):
    try:
        v = float(valor)
    except (TypeError, ValueError):
        v = float(padrao)
    if not math.isfinite(v):
        v = float(padrao)
    if minimo is not None:
        v = max(v, float(minimo))
    if maximo is not None:
        v = min(v, float(maximo))
    return v


def _num_livre(valor, padrao=0.0, minimo=None, maximo=None):
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        valor = padrao
    return _num(valor, padrao, minimo, maximo)


def _normalizar(vetor):
    vetor = np.asarray(vetor, dtype=float)
    norma = float(np.linalg.norm(vetor))
    if norma < 1e-12:
        return vetor
    return vetor / norma


# ------------------------------------------------------------------ faces planas
def _base_local(normal):
    """Base ortonormal (u=direita, v=cima) vista de fora da face."""
    n = _normalizar(normal)
    ref = np.array([0.0, 1.0, 0.0])
    if abs(float(np.dot(n, ref))) >= 0.95:
        ref = np.array([0.0, 0.0, 1.0])
    v = _normalizar(ref - np.dot(ref, n) * n)
    u = _normalizar(np.cross(v, n))
    return u, v


def _ponto_em_triangulos(ponto, tris2d):
    """Teste vetorizado ponto-em-triângulo 2D. tris2d: (T,3,2)."""
    if tris2d is None or len(tris2d) == 0:
        return False
    a = tris2d[:, 0, :]
    b = tris2d[:, 1, :]
    c = tris2d[:, 2, :]
    v0 = b - a
    v1 = c - a
    v2 = np.asarray(ponto, dtype=float)[None, :] - a
    den = v0[:, 0] * v1[:, 1] - v1[:, 0] * v0[:, 1]
    ok = np.abs(den) > 1e-12
    if not np.any(ok):
        return False
    den = den[ok]
    v0, v1, v2 = v0[ok], v1[ok], v2[ok]
    s = (v2[:, 0] * v1[:, 1] - v1[:, 0] * v2[:, 1]) / den
    t = (v0[:, 0] * v2[:, 1] - v2[:, 0] * v0[:, 1]) / den
    dentro = (s >= -1e-9) & (t >= -1e-9) & (s + t <= 1.0 + 1e-9)
    return bool(np.any(dentro))


def _tipo_face(normal):
    nx, ny, nz = float(normal[0]), float(normal[1]), float(normal[2])
    if nz > 0.95:
        return "topo (+Z)"
    if nz < -0.95:
        return "base (-Z)"
    if ny > 0.95:
        return "frente (+Y)"
    if ny < -0.95:
        return "trás (-Y)"
    if nx > 0.95:
        return "direita (+X)"
    if nx < -0.95:
        return "esquerda (-X)"
    return "inclinada"


def _chave_ordenacao(face):
    """Maior área primeiro; empate: face horizontal de topo (+Z) antes; depois determinístico."""
    n = face["normal"]
    prioridade_topo = 0 if float(n[2]) > 0.95 else 1
    return (-round(float(face["area"]), 9), prioridade_topo,
            round(float(n[0]), 6), round(float(n[1]), 6),
            round(float(n[2]), 6), round(float(face["_d"]), 6),
            int(face["faces"][0]) if len(face["faces"]) else 1 << 30)


def detectar_faces_planas(mesh, max_faces=12, area_min=None):
    """Clusteriza faces coplanares e conexas e devolve as maiores superfícies.

    Cada item possui: normal, origem, u, v, area, u_min/u_max/v_min/v_max,
    faces (índices numpy), rotulo e indice. As faces são ordenadas por área
    decrescente (a maior é a padrão); em caso de empate, a face horizontal de
    topo (+Z) vem primeiro e depois vale uma ordem determinística.
    """
    if mesh is None or len(getattr(mesh, "faces", [])) == 0:
        return []
    try:
        n_faces = int(len(mesh.faces))
        normais = np.asarray(mesh.face_normals, dtype=float)
        triangulos = np.asarray(mesh.triangles, dtype=float)
        areas = np.asarray(mesh.area_faces, dtype=float)
    except Exception:
        return []
    if n_faces == 0:
        return []

    norma = np.linalg.norm(normais, axis=1)
    validas = norma > 1e-12
    normais = np.where(validas[:, None], normais / np.where(norma[:, None] > 0, norma[:, None], 1.0),
                       np.array([0.0, 0.0, 1.0]))
    centroides = triangulos.mean(axis=1)
    offsets = np.einsum("ij,ij->i", normais, centroides)

    area_total = float(np.sum(areas))
    limiar = float(area_min) if area_min is not None else 2.0
    limiar = max(limiar, 0.0015 * area_total)

    clusters = []
    try:
        adj = np.asarray(mesh.face_adjacency, dtype=int)
    except Exception:
        adj = np.zeros((0, 2), dtype=int)
    if len(adj):
        a, b = adj[:, 0], adj[:, 1]
        mesmo_plano = (np.einsum("ij,ij->i", normais[a], normais[b]) > _TOL_NORMAL)
        mesmo_plano &= np.abs(offsets[a] - offsets[b]) < _TOL_OFFSET
        arestas = adj[mesmo_plano]
    else:
        arestas = np.zeros((0, 2), dtype=int)

    if len(arestas):
        try:
            grupos = trimesh.graph.connected_components(arestas)
        except Exception:
            grupos = []
            vistos = np.zeros(n_faces, dtype=bool)
            pais = np.arange(n_faces)

            def raiz(i):
                while pais[i] != i:
                    pais[i] = pais[pais[i]]
                    i = pais[i]
                return i

            for i, j in arestas:
                ri, rj = raiz(int(i)), raiz(int(j))
                if ri != rj:
                    pais[rj] = ri
            mapa = {}
            for i, j in arestas:
                mapa.setdefault(raiz(int(i)), []).append(int(i))
                mapa.setdefault(raiz(int(j)), []).append(int(j))
            grupos = [np.asarray(sorted(set(v)), dtype=int) for v in mapa.values()]
            vistos[:] = False
    else:
        grupos = []

    usadas = np.zeros(n_faces, dtype=bool)
    if len(arestas):
        usadas[np.unique(arestas.ravel())] = True
    isoladas = np.nonzero((~usadas) & (areas >= limiar))[0]
    grupos = list(grupos) + [np.array([int(i)], dtype=int) for i in isoladas]

    for grupo in grupos:
        ids = np.asarray(grupo, dtype=int)
        if len(ids) == 0:
            continue
        area = float(np.sum(areas[ids]))
        if area < limiar:
            continue
        n = _normalizar(normais[ids].mean(axis=0))
        if np.linalg.norm(n) < 0.5:
            continue
        u, v = _base_local(n)
        base = n * float(np.mean(offsets[ids]))
        origem = base
        # ponto garantidamente dentro da região: centroide ponderado ou,
        # se cair fora (face côncava/irregular), centroide do maior triângulo
        pesos = areas[ids]
        soma = float(np.sum(pesos))
        candidato = (np.sum(centroides[ids] * pesos[:, None], axis=0) / soma) if soma > 0 else centroides[ids[0]]
        tri = triangulos[ids]
        rel = tri.reshape(-1, 3) - origem
        tris2d = np.stack([(rel @ u).reshape(-1, 3), (rel @ v).reshape(-1, 3)], axis=-1)
        if not _ponto_em_triangulos((candidato - origem) @ np.column_stack([u, v]),
                                    tris2d):
            maior = int(np.argmax(pesos))
            candidato = tri[maior].mean(axis=0)
        origem = candidato

        rel = tri.reshape(-1, 3) - origem
        a = rel @ u
        b = rel @ v
        face = {
            "normal": n,
            "origem": origem,
            "u": u,
            "v": v,
            "area": area,
            "u_min": float(np.min(a)),
            "u_max": float(np.max(a)),
            "v_min": float(np.min(b)),
            "v_max": float(np.max(b)),
            "faces": ids,
            "_d": float(np.mean(offsets[ids])),
        }
        clusters.append(face)

    clusters.sort(key=_chave_ordenacao)

    faces = []
    for indice, face in enumerate(clusters[:max(0, int(max_faces))]):
        face = dict(face)
        face.pop("_d", None)
        face["indice"] = indice
        face["rotulo"] = "Face %d — %s · %s" % (indice + 1, _tipo_face(face["normal"]),
                                                _area_fmt(face["area"]))
        faces.append(face)
    return faces


def opcoes_faces(mesh, max_faces=12):
    """Opções prontas para o campo ``select`` do manifesto."""
    faces = detectar_faces_planas(mesh, max_faces=max_faces)
    if not faces:
        return [{"valor": "0", "rotulo": "Superfície automática (nenhuma face plana detectada)"}]
    return [{"valor": str(f["indice"]), "rotulo": f["rotulo"]} for f in faces]


def face_por_indice(faces, valor):
    """Resolve o índice textual do item com fallback para a primeira face."""
    if not faces:
        return None
    try:
        indice = int(str(valor).strip())
    except (TypeError, ValueError):
        indice = 0
    if indice < 0 or indice >= len(faces):
        indice = 0
    return faces[indice]


# ------------------------------------------------------------------ apoio
def _resolucao(parametros, para_preview):
    bruto = (parametros or {}).get("resolucao_relevo_px_por_mm", 6)
    try:
        res = int(round(float(bruto)))
    except (TypeError, ValueError):
        res = 6
    if res <= 0:
        res = 6
    res = max(2, min(12, res))
    if para_preview:
        res = min(res, 3)
    return res


def _recortar(mask):
    if mask is None or not np.any(mask):
        return None
    ys, xs = np.nonzero(mask)
    return mask[int(ys.min()):int(ys.max()) + 1, int(xs.min()):int(xs.max()) + 1]


def _resolver_caminho(caminho, cfg_logos_dir=None):
    """Resolve a logo somente dentro da pasta de logos (LOGOS_DIR/cfg)."""
    base = cfg_logos_dir or _logos_dir_efetivo()
    return caminhos.caminho_logo(caminho, logos_dir=base)


def _normalizar_acabamento(valor):
    """Aceita 'vazado'/'vazada' (case-insensitive, tolerante a acentos)."""
    if isinstance(valor, str):
        texto = unicodedata.normalize("NFKD", valor)
        texto = texto.encode("ascii", "ignore").decode("ascii").strip().lower()
        if texto in ("vazado", "vazada"):
            return "vazado"
    return "filamento"


def _acabamento(item, elemento):
    return _normalizar_acabamento((item or {}).get("acabamento_%s" % elemento))


def _sufixo_modo(parte):
    modo = parte.get("modo")
    if modo == "inlay":
        return " (rente)"
    if modo == "vazado":
        profundidade = parte.get("profundidade_mm")
        if profundidade is not None:
            return " (vazado %s mm)" % _fmt(profundidade, 2)
        return " (vazado)"
    return ""


def _mascara_nome(texto, fonte, tam_px, largura_max_px):
    linhas = img.quebrar_linhas_nome(texto, fonte, max(1.0, largura_max_px))
    if not any(str(l).strip() for l in linhas):
        return None
    try:
        larguras = [float(fonte.getlength(l)) for l in linhas]
    except Exception:
        larguras = [float(tam_px) * max(1, len(l)) * 0.6 for l in linhas]
    passo = 1.05 * float(tam_px)
    larg = int(math.ceil(max(larguras + [float(tam_px)]))) + 8
    alt = int(math.ceil(passo * (len(linhas) - 1) + tam_px * 1.2)) + 8
    from PIL import Image, ImageDraw
    canvas = Image.new("L", (max(1, larg), max(1, alt)), 0)
    desenho = ImageDraw.Draw(canvas)
    for i, linha in enumerate(linhas):
        if not linha:
            continue
        y = 4 + passo * i + tam_px * 0.5
        try:
            desenho.text((larg / 2.0, y), linha, fill=255, font=fonte, anchor="mm")
        except Exception:
            x = (larg - larguras[i]) / 2.0
            desenho.text((x, 4 + passo * i), linha, fill=255, font=fonte)
    return _recortar(np.asarray(canvas, dtype=np.uint8) > 127)


def _footprint(nome, mask, x_mm, y_mm, cell_mm, h):
    linhas, colunas = mask.shape
    u0 = float(x_mm) - colunas * cell_mm / 2.0
    v_top = float(y_mm) + linhas * cell_mm / 2.0
    return {
        "nome": nome,
        "mask": mask,
        "u0": u0,
        "v_top": v_top,
        "u1": u0 + colunas * cell_mm,
        "v0": v_top - linhas * cell_mm,
        "cell_mm": float(cell_mm),
        "h": float(h),
    }


def _fora_da_caixa(face, fp):
    tol = 1e-6
    return (fp["u0"] < face["u_min"] - tol or fp["u1"] > face["u_max"] + tol or
            fp["v0"] < face["v_min"] - tol or fp["v_top"] > face["v_max"] + tol)


def _amostras_mask(fp, max_pts=320):
    rr, cc = np.nonzero(fp["mask"])
    total = len(rr)
    if total == 0:
        return None
    if total > max_pts:
        escolha = np.linspace(0, total - 1, max_pts).astype(int)
        rr, cc = rr[escolha], cc[escolha]
    a = fp["u0"] + (cc + 0.5) * fp["cell_mm"]
    b = fp["v_top"] - (rr + 0.5) * fp["cell_mm"]
    return np.column_stack([a, b])


def _tris_face_2d(mesh, face, limite=3000):
    ids = np.asarray(face["faces"], dtype=int)
    if len(ids) == 0:
        return None
    tri = np.asarray(mesh.triangles, dtype=float)[ids]
    # limita a complexidade: prefere os maiores triângulos
    if len(tri) > limite:
        areas = np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)
        maiores = np.argsort(areas)[-limite:]
        tri = tri[maiores]
        ids = ids[maiores]
    rel = tri.reshape(-1, 3) - face["origem"]
    a = (rel @ face["u"]).reshape(-1, 3)
    b = (rel @ face["v"]).reshape(-1, 3)
    return np.stack([a, b], axis=-1)


def _pontos_fora_da_face(pontos, tris2d):
    if pontos is None or len(pontos) == 0 or tris2d is None or len(tris2d) == 0:
        return 0
    return len(pontos) - int(np.count_nonzero(pontos_em_triangulos(pontos, tris2d)))


def pontos_em_triangulos(pontos, tris2d, lote=128):
    """Teste vetorizado (P,2) contra (T,3,2): retorna booleano (P,)."""
    pontos = np.asarray(pontos, dtype=float).reshape(-1, 2)
    dentro_total = np.zeros(len(pontos), dtype=bool)
    if len(pontos) == 0 or tris2d is None or len(tris2d) == 0:
        return dentro_total
    tris2d = np.asarray(tris2d, dtype=float)
    for inicio in range(0, len(pontos), lote):
        bloco = pontos[inicio:inicio + lote][:, None, :]
        a = tris2d[None, :, 0, :]
        b = tris2d[None, :, 1, :]
        c = tris2d[None, :, 2, :]
        v0 = b - a
        v1 = c - a
        v2 = bloco - a
        den = v0[..., 0] * v1[..., 1] - v1[..., 0] * v0[..., 1]
        valido = np.abs(den) > 1e-12
        den_seguro = np.where(valido, den, 1.0)
        s = (v2[..., 0] * v1[..., 1] - v1[..., 0] * v2[..., 1]) / den_seguro
        t = (v0[..., 0] * v2[..., 1] - v2[..., 0] * v0[..., 1]) / den_seguro
        dentro = valido & (s >= -1e-9) & (t >= -1e-9) & (s + t <= 1.0 + 1e-9)
        dentro_total[inicio:inicio + lote] = np.any(dentro, axis=1)
    return dentro_total


def _malha_prismatica(mask, cell_mm, u0, v_top, h, face, embutido=EMBUTIDO_MM):
    """Prisma fechado da máscara, topo em t=h e base em t=-embutido.

    Para o relevo saliente padrão: h=altura e embutido=EMBUTIDO_MM.
    Para o inlay rente: h=0 (topo na superfície) e embutido=profundidade.

    Cada célula preenchida possui quatro cantos; cantos vizinhos em células
    4-conectadas são unificados para a malha ficar sem arestas internas.
    Células que se tocam apenas na diagonal mantêm vértices separados — assim
    a malha permanece edge-manifold (watertight) mesmo em padrões xadrez.
    """
    mask = np.asarray(mask, dtype=bool)
    linhas, colunas = mask.shape
    rr, cc = np.nonzero(mask)
    n_cel = len(rr)
    if n_cel == 0:
        raise ValueError("Máscara vazia: nada para extrudar.")
    indexado = np.full((linhas + 2, colunas + 2), -1, dtype=int)
    indexado[rr + 1, cc + 1] = np.arange(n_cel, dtype=int)

    # ---- união dos cantos compartilhados por células 4-vizinhas
    pai = np.arange(4 * n_cel, dtype=int)

    def _raiz(i):
        while pai[i] != i:
            pai[i] = pai[pai[i]]
            i = pai[i]
        return i

    def _unir(a, b):
        ra, rb = _raiz(int(a)), _raiz(int(b))
        if ra != rb:
            pai[rb] = ra

    direita = (cc + 1 < colunas) & (mask[rr, np.minimum(cc + 1, colunas - 1)])
    for k in np.nonzero(direita)[0]:
        kr = int(indexado[rr[k] + 1, cc[k] + 2])
        _unir(4 * k + 1, 4 * kr + 0)
        _unir(4 * k + 3, 4 * kr + 2)
    baixo = (rr + 1 < linhas) & (mask[np.minimum(rr + 1, linhas - 1), cc])
    for k in np.nonzero(baixo)[0]:
        kb = int(indexado[rr[k] + 2, cc[k] + 1])
        _unir(4 * k + 2, 4 * kb + 0)
        _unir(4 * k + 3, 4 * kb + 1)

    raizes = np.array([_raiz(i) for i in range(4 * n_cel)], dtype=int)
    _, inv = np.unique(raizes, return_inverse=True)
    inv = inv.astype(int)
    n_raizes = int(inv.max()) + 1

    grade_r = np.stack([rr, rr, rr + 1, rr + 1], axis=1).ravel()
    grade_c = np.stack([cc, cc + 1, cc, cc + 1], axis=1).ravel()
    a_inst = u0 + grade_c * cell_mm
    b_inst = v_top - grade_r * cell_mm
    a = np.zeros(n_raizes, dtype=float)
    b = np.zeros(n_raizes, dtype=float)
    a[inv] = a_inst
    b[inv] = b_inst

    # Cantos que pertencem a componentes que se tocam apenas na diagonal manteriam
    # a mesma posição; separa-os por 0,0002 mm para continuarem topologicamente
    # distintos (evita não-manifold após a união e ao recarregar o 3MF).
    primeiro = np.full(n_raizes, len(inv), dtype=int)
    np.minimum.at(primeiro, inv, np.arange(len(inv), dtype=int))
    gr_raiz = grade_r[primeiro]
    gc_raiz = grade_c[primeiro]
    contagem = {}
    eps = 2e-4
    for raiz in range(n_raizes):
        chave = (int(gr_raiz[raiz]), int(gc_raiz[raiz]))
        repeticao = contagem.get(chave, 0)
        if repeticao:
            a[raiz] += eps * repeticao
            b[raiz] += eps * repeticao
        contagem[chave] = repeticao + 1

    origem = face["origem"]
    u, v, n = face["u"], face["v"], face["normal"]
    planos = origem[None, :] + np.outer(a, u) + np.outer(b, v)
    topo = planos + float(h) * n[None, :]
    base = planos - float(embutido) * n[None, :]
    vertices = np.vstack([topo, base])

    t00, t01 = inv[0::4], inv[1::4]
    t10, t11 = inv[2::4], inv[3::4]
    b00, b01 = t00 + n_raizes, t01 + n_raizes
    b10, b11 = t10 + n_raizes, t11 + n_raizes

    faces = [
        np.column_stack([t00, t10, t11]),
        np.column_stack([t00, t11, t01]),
        np.column_stack([b00, b11, b10]),
        np.column_stack([b00, b01, b11]),
    ]

    mp = np.pad(mask, 1, constant_values=False)
    dentro = mp[1:-1, 1:-1]
    bordas = {
        "esq": dentro & ~mp[1:-1, 0:-2],
        "dir": dentro & ~mp[1:-1, 2:],
        "cima": dentro & ~mp[0:-2, 1:-1],
        "baixo": dentro & ~mp[2:, 1:-1],
    }
    for tipo, sel in bordas.items():
        if not np.any(sel):
            continue
        rb, cb = np.nonzero(sel)
        k = indexado[rb + 1, cb + 1]
        i00, i01 = inv[4 * k + 0], inv[4 * k + 1]
        i10, i11 = inv[4 * k + 2], inv[4 * k + 3]
        q00, q01 = i00 + n_raizes, i01 + n_raizes
        q10, q11 = i10 + n_raizes, i11 + n_raizes
        if tipo == "esq":
            A, B, C, D = q00, q10, i10, i00
            faces.extend([np.column_stack([A, B, C]), np.column_stack([A, C, D])])
        elif tipo == "dir":
            A, B, C, D = q01, q11, i11, i01
            faces.extend([np.column_stack([A, C, B]), np.column_stack([A, D, C])])
        elif tipo == "cima":
            A, B, C, D = q00, q01, i01, i00
            faces.extend([np.column_stack([A, C, B]), np.column_stack([A, D, C])])
        else:
            A, B, C, D = q10, q11, i11, i10
            faces.extend([np.column_stack([A, B, C]), np.column_stack([A, C, D])])

    faces = np.vstack([f for f in faces if len(f)])
    malha = trimesh.Trimesh(vertices=vertices, faces=faces, process=False)
    try:
        malha.remove_unreferenced_vertices()
    except Exception:
        pass
    try:
        if float(malha.volume) < 0:
            malha.invert()
    except Exception:
        pass
    return malha


def _defaults_para_face(face):
    if not face:
        return {"nome_mm": 6.0, "logo_mm": 15.0, "qr_mm": 20.0}
    largura = max(0.1, float(face["u_max"]) - float(face["u_min"]))
    altura = max(0.1, float(face["v_max"]) - float(face["v_min"]))
    ref = min(largura, altura)
    qr = min(40.0, max(6.0, 0.45 * ref))
    qr = min(qr, max(4.0, 0.90 * ref))
    logo = min(25.0, max(5.0, 0.25 * ref))
    logo = min(logo, max(3.0, 0.90 * ref))
    nome = min(10.0, max(3.0, 0.09 * altura))
    nome = min(nome, max(2.0, 0.80 * altura))
    return {
        "nome_mm": round(nome, 1),
        "logo_mm": round(logo, 1),
        "qr_mm": round(qr, 1),
    }


# ------------------------------------------------------------------ relevo
def _valor_superficie(item, chave):
    """Face do elemento; item antigo com apenas 'superficie' usa fallback."""
    valor = item.get(chave)
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        valor = item.get("superficie", "0")
    return valor


def _face_curta(face):
    return str(face.get("rotulo", "Face")).split(" · ")[0]


def _parte_relevo(elemento, rotulo, mask, x_mm, y_mm, cell_mm, face, h):
    """Cria o prisma do elemento; usa inlay rente se o saliente fosse para z<0."""
    fp = _footprint(elemento, mask, x_mm, y_mm, cell_mm, h)
    malha = _malha_prismatica(mask, cell_mm, fp["u0"], fp["v_top"], h, face)
    z_min = float(np.asarray(malha.vertices, dtype=float)[:, 2].min())
    if z_min < -0.005:
        profundidade = max(float(h), PROFUNDIDADE_INLAY_MIN_MM)
        fp = _footprint(elemento, mask, x_mm, y_mm, cell_mm, profundidade)
        fp["modo"] = "inlay"
        malha = _malha_prismatica(mask, cell_mm, fp["u0"], fp["v_top"], 0.0, face,
                                  embutido=profundidade)
        modo = "inlay"
        altura = profundidade
    else:
        fp["modo"] = "saliente"
        modo = "saliente"
        altura = float(h)
    return {
        "elemento": elemento,
        "rotulo": rotulo,
        "face_indice": int(face["indice"]),
        "face": face,
        "malha": malha,
        "footprint": fp,
        "modo": modo,
        "altura_mm": altura,
    }


def _parte_vazada(elemento, rotulo, mask, x_mm, y_mm, cell_mm, face, mesh,
                  profundidade_mm=VAZADO_PROFUNDIDADE_PADRAO_MM,
                  h_externo=VAZADO_EXTERNO_MM, avisos=None):
    """Prisma-cortador de rebaixo raso (nao atravessa a peca).

    O topo fica um pouco fora da face (h_externo) e a base vai apenas
    ``profundidade_efetiva`` para dentro da peca. A espessura local e medida
    pela projecao dos vertices na normal da face e a profundidade e limitada
    para manter pelo menos ``VAZADO_PAREDE_MIN_MM`` de parede.
    """
    vertices = np.asarray(mesh.vertices, dtype=float)
    origem = np.asarray(face["origem"], dtype=float)
    normal = np.asarray(face["normal"], dtype=float)
    if len(vertices):
        t = (vertices - origem) @ normal
        t_min = float(np.min(t))
    else:
        t_min = 0.0
    espessura_local = max(0.0, -t_min)
    max_depth = espessura_local - VAZADO_PAREDE_MIN_MM
    if max_depth < VAZADO_PROFUNDIDADE_MIN_MM - 1e-9:
        raise ValueError(
            "Espessura insuficiente na face para rebaixo vazado do %s: disponível %s mm "
            "(mínimo %s mm de profundidade e %s mm de parede)."
            % (rotulo.lower(), _fmt(espessura_local, 2),
               _fmt(VAZADO_PROFUNDIDADE_MIN_MM, 1), _fmt(VAZADO_PAREDE_MIN_MM, 1)))
    try:
        solicitada = float(profundidade_mm)
    except (TypeError, ValueError):
        solicitada = VAZADO_PROFUNDIDADE_PADRAO_MM
    if not math.isfinite(solicitada) or solicitada <= 0.0:
        solicitada = VAZADO_PROFUNDIDADE_PADRAO_MM
    solicitada = max(solicitada, VAZADO_PROFUNDIDADE_MIN_MM)
    profundidade = min(solicitada, max_depth)
    if solicitada > max_depth + 1e-9 and avisos is not None:
        avisos.append(
            "Profundidade do vazado limitada a %s mm no %s para manter %s mm de parede."
            % (_fmt(max_depth, 2), rotulo.lower(), _fmt(VAZADO_PAREDE_MIN_MM, 1)))
    embutido = float(profundidade)
    fp = _footprint(elemento, mask, x_mm, y_mm, cell_mm, h_externo)
    malha = _malha_prismatica(mask, cell_mm, fp["u0"], fp["v_top"],
                              h_externo, face, embutido=embutido)
    fp["modo"] = "vazado"
    fp["profundidade_mm"] = embutido
    return {
        "elemento": elemento,
        "rotulo": rotulo,
        "face_indice": int(face["indice"]),
        "face": face,
        "malha": malha,
        "footprint": fp,
        "modo": "vazado",
        "altura_mm": float(h_externo + embutido),
        "profundidade_mm": embutido,
    }


def construir_relevo(mesh, parametros, item, faces=None, para_preview=False,
                     logos_dir=None):
    """Constrói as partes de relevo para o item, cada elemento na sua face.

    Retorna {"partes", "avisos", "face", "resumo", "altura_mm"}. Cada parte é
    {"elemento", "rotulo", "face_indice", "face", "malha", "footprint",
     "modo", "altura_mm"}; "modo" é "saliente" (união booleana), "inlay"
    (rente, rebaixado, para faces cujo relevo saliente ultrapassaria z<0) ou
    "vazado" (cortador de rebaixo raso para nome/logo com acabamento vazado).
    A chave "face" do resultado é a face da primeira parte (compatibilidade).
    """
    parametros = dict(parametros or {})
    item = dict(item or {})
    avisos = []
    resumo = []
    incluir_nome = _bool(item.get("incluir_nome"))
    incluir_logo = _bool(item.get("incluir_logo"))
    incluir_qr = _bool(item.get("incluir_qr"))
    if not (incluir_nome or incluir_logo or incluir_qr):
        return {"partes": [], "avisos": [], "face": None, "resumo": [], "altura_mm": 0.0}

    if faces is None:
        faces = detectar_faces_planas(mesh)
    if not faces:
        avisos.append("Nenhuma superfície plana adequada foi encontrada para receber "
                      "a personalização; a peça foi mantida sem relevo.")
        return {"partes": [], "avisos": avisos, "face": None, "resumo": [], "altura_mm": 0.0}

    h = _num(parametros.get("relevo_mm", 0.6), 0.6, 0.2, 2.0)
    prof_vazado = _num(
        parametros.get("vazado_profundidade_mm", VAZADO_PROFUNDIDADE_PADRAO_MM),
        VAZADO_PROFUNDIDADE_PADRAO_MM, VAZADO_PROFUNDIDADE_MIN_MM)
    res = _resolucao(parametros, para_preview)
    fonte = str(parametros.get("fonte") or "").strip()
    partes = []
    tris2d_cache = {}

    def _face_elem(chave):
        return face_por_indice(faces, _valor_superficie(item, chave))

    def _avisar_fora(face, fp, rotulo):
        msg = ("Elemento '%s' pode ficar fora da face selecionada (%s); "
               "ajuste a posição ou o tamanho." % (rotulo, _face_curta(face)))
        if _fora_da_caixa(face, fp):
            avisos.append(msg)
            return
        idx = int(face["indice"])
        if idx not in tris2d_cache:
            tris2d_cache[idx] = _tris_face_2d(mesh, face)
        pontos = _amostras_mask(fp)
        if pontos is None:
            return
        fora = _pontos_fora_da_face(pontos, tris2d_cache[idx])
        if fora > max(2, int(0.02 * len(pontos))):
            avisos.append(msg)

    # ------------------------------------------------------------ nome
    if incluir_nome:
        face = _face_elem("superficie_nome")
        defaults = _defaults_para_face(face)
        largura_face = float(face["u_max"]) - float(face["u_min"])
        texto = str(item.get("texto_nome") or "").strip()
        if not texto:
            avisos.append("Nome marcado para inclusão na %s, mas o texto está vazio; "
                          "nada foi adicionado." % _face_curta(face))
        else:
            nome_mm = _num_livre(item.get("nome_mm"), defaults["nome_mm"], 1.0, 50.0)
            tam_px = max(4, int(round(nome_mm * res)))
            try:
                fonte_obj = img.carregar_fonte({"fonte": fonte}, tam_px, avisos)
            except Exception:
                from PIL import ImageFont
                fonte_obj = ImageFont.load_default(size=tam_px)
                avisos.append("Não foi possível carregar a fonte '%s'; usando a fonte padrão." % fonte)
            max_largura_px = max(4.0, 0.90 * largura_face * res)
            try:
                mask = _mascara_nome(texto, fonte_obj, tam_px, max_largura_px)
            except Exception as erro:
                mask = None
                avisos.append("Não foi possível desenhar o nome na %s: %s"
                              % (_face_curta(face), erro))
            mask = _recortar(mask) if mask is not None else None
            if mask is None:
                avisos.append("Não foi possível gerar o relevo do nome na %s; ele foi ignorado."
                              % _face_curta(face))
            else:
                x = _num_livre(item.get("nome_x"), 0.0, -500.0, 500.0)
                y = _num_livre(item.get("nome_y"), 0.0, -500.0, 500.0)
                if _acabamento(item, "nome") == "vazado":
                    parte = _parte_vazada("nome", "Nome", mask, x, y, 1.0 / res,
                                          face, mesh, profundidade_mm=prof_vazado,
                                          avisos=avisos)
                else:
                    parte = _parte_relevo("nome", "Nome", mask, x, y, 1.0 / res, face, h)
                _avisar_fora(face, parte["footprint"], "Nome")
                partes.append(parte)
                resumo.append('Nome "%s" · %s mm%s'
                              % (_resumir_texto(texto), _fmt(nome_mm, 1),
                                 _sufixo_modo(parte)))

    # ------------------------------------------------------------ logo
    if incluir_logo:
        face = _face_elem("superficie_logo")
        defaults = _defaults_para_face(face)
        caminho_rel = str(item.get("logo") or "").strip()
        if not caminho_rel:
            avisos.append("Logo marcado para inclusão na %s, mas nenhum arquivo foi escolhido; "
                          "logo ignorado." % _face_curta(face))
        else:
            caminho = _resolver_caminho(caminho_rel, logos_dir)
            if not caminho or not os.path.isfile(caminho):
                avisos.append("Logo '%s' não encontrada ou fora da pasta de logos permitida; "
                              "logo ignorado (%s)."
                              % (caminho_rel, _face_curta(face)))
            else:
                logo_mm = _num_livre(item.get("logo_mm"), defaults["logo_mm"], 2.0, 150.0)
                bw = max(4, int(round(logo_mm * res)))
                try:
                    mask = _recortar(img.mascara_logo(caminho, bw, bw))
                except Exception as erro:
                    mask = None
                    avisos.append("Não foi possível rasterizar a logo '%s' na %s: %s"
                                  % (caminho_rel, _face_curta(face), erro))
                if mask is None:
                    avisos.append("A logo '%s' não gerou nenhuma área para relevo na %s; "
                                  "logo ignorado." % (caminho_rel, _face_curta(face)))
                else:
                    x = _num_livre(item.get("logo_x"), 0.0, -500.0, 500.0)
                    y = _num_livre(item.get("logo_y"), 0.0, -500.0, 500.0)
                    if _acabamento(item, "logo") == "vazado":
                        parte = _parte_vazada("logo", "Logo", mask, x, y, 1.0 / res,
                                              face, mesh, profundidade_mm=prof_vazado,
                                              avisos=avisos)
                    else:
                        parte = _parte_relevo("logo", "Logo", mask, x, y, 1.0 / res, face, h)
                    _avisar_fora(face, parte["footprint"], "Logo")
                    partes.append(parte)
                    resumo.append("Logo %s · %s mm%s"
                                  % (os.path.basename(caminho), _fmt(logo_mm, 1),
                                     _sufixo_modo(parte)))

    # ------------------------------------------------------------ QR
    if incluir_qr:
        face = _face_elem("superficie_qr")
        defaults = _defaults_para_face(face)
        texto_qr = str(item.get("qr") or "").strip()
        if not texto_qr:
            avisos.append("QR Code marcado para inclusão na %s, mas o link está vazio; "
                          "QR ignorado." % _face_curta(face))
        else:
            try:
                matriz = img.qr_matrix(texto_qr)
            except Exception as erro:
                matriz = None
                avisos.append("Não foi possível gerar o QR Code na %s: %s"
                              % (_face_curta(face), erro))
            if matriz is not None and matriz.size:
                n = int(matriz.shape[0])
                qr_mm = _num_livre(item.get("qr_mm"), defaults["qr_mm"], 0.5, 150.0)
                cell = qr_mm / float(n)
                x = _num_livre(item.get("qr_x"), 0.0, -500.0, 500.0)
                y = _num_livre(item.get("qr_y"), 0.0, -500.0, 500.0)
                mask = matriz.astype(bool)
                parte = _parte_relevo("qr", "QR Code", mask, x, y, cell, face, h)
                _avisar_fora(face, parte["footprint"], "QR Code")
                partes.append(parte)
                resumo.append("QR Code · %s mm%s" % (_fmt(qr_mm, 1), _sufixo_modo(parte)))

    face_principal = partes[0]["face"] if partes else _face_elem("superficie_nome")
    return {
        "partes": partes,
        "avisos": avisos,
        "face": face_principal,
        "resumo": resumo,
        "altura_mm": h if partes else 0.0,
    }


def _resumir_texto(texto, limite=32):
    texto = " ".join(str(texto or "").split())
    if len(texto) <= limite:
        return texto
    return texto[:limite - 1].rstrip() + "…"
