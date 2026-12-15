# -*- coding: utf-8 -*-
"""Geracao de imagens de pre-visualizacao (frente/verso/texturas 3D)."""
import base64
import io

import numpy as np
from PIL import Image

COR_PLACA = (236, 236, 232)
COR_TINTA = (22, 22, 22)
COR_REBAIXO = (212, 212, 208)   # cinza sutil para o miolo de rebaixos rasos


def mascara_rgba(placa, tinta=None, cor_placa=COR_PLACA, cor_tinta=COR_TINTA,
                 rebaixo=None, cor_rebaixo=COR_REBAIXO):
    """Converte mascaras em imagem RGBA (fundo externo transparente).

    ``rebaixo`` (opcional) e uma mascara booleana de rebaixo raso: o miolo
    recebe um cinza levemente mais escuro que a placa (nao e filamento 2).
    """
    H, W = placa.shape
    arr = np.zeros((H, W, 4), dtype=np.uint8)
    arr[placa, :3] = cor_placa
    arr[placa, 3] = 255
    if rebaixo is not None:
        sel = placa & rebaixo
        arr[sel, :3] = cor_rebaixo
    if tinta is not None:
        sel = placa & tinta
        arr[sel, :3] = cor_tinta
    return Image.fromarray(arr, "RGBA")


def imagem_data_url(img, max_lado=None, nitido=False):
    """Converte PIL.Image em data URL PNG; opcionalmente redimensiona."""
    if max_lado:
        largura, altura = img.size
        escala = min(1.0, float(max_lado) / max(largura, altura))
        if escala < 1.0:
            novo = (max(1, int(round(largura * escala))), max(1, int(round(altura * escala))))
            img = img.resize(novo, Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def preview_frente(placa, topo, max_lado=640):
    """Face de cima: QR/gravura na orientacao em que sera impressa."""
    return imagem_data_url(mascara_rgba(placa, topo), max_lado=max_lado)


def preview_verso(placa, base, max_lado=640, rebaixo=None):
    """Face de baixo: mostra o nome/logo legivel (desfaz o espelhamento)."""
    rebaixo_verso = rebaixo[:, ::-1] if rebaixo is not None else None
    return imagem_data_url(mascara_rgba(placa, base[:, ::-1], rebaixo=rebaixo_verso),
                           max_lado=max_lado)


def textura_topo_data_url(placa, topo):
    """Textura RGBA da face de cima (para o visualizador 3D)."""
    return imagem_data_url(mascara_rgba(placa, topo))


def textura_base_data_url(placa, base, rebaixo=None):
    """Textura RGBA da face de baixo como pintada no mundo (espelhada)."""
    return imagem_data_url(mascara_rgba(placa, base, rebaixo=rebaixo))
