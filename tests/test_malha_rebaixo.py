# -*- coding: utf-8 -*-
import numpy as np
import pytest
import trimesh

from nucleo.malha import malha_extrusada


def _placas(H=10, W=10):
    placa = np.ones((H, W), dtype=bool)
    topo = np.zeros((H, W), dtype=bool)
    base = np.zeros((H, W), dtype=bool)
    return placa, topo, base


def test_malha_sem_rebaixo_regressao_identica():
    placa, topo, base = _placas(6, 5)
    placa[0, 0] = False
    base[2:4, 2:4] = True
    topo[1:3, 1:2] = True
    reb_zero = np.zeros_like(placa)

    V0, T0, p0 = malha_extrusada(placa, topo, base, 1.0, 3.0, None, None)
    V1, T1, p1 = malha_extrusada(placa, topo, base, 1.0, 3.0, None, None,
                                 rebaixo_base=None, profundidade_rebaixo=0.0)
    V2, T2, p2 = malha_extrusada(placa, topo, base, 1.0, 3.0, None, None,
                                 rebaixo_base=reb_zero, profundidade_rebaixo=0.8)
    V3, T3, p3 = malha_extrusada(placa, topo, base, 1.0, 3.0, None, None,
                                 rebaixo_base=np.ones_like(placa),
                                 profundidade_rebaixo=0.0)

    for V, T, p in ((V1, T1, p1), (V2, T2, p2), (V3, T3, p3)):
        assert np.array_equal(V0, V)
        assert np.array_equal(T0, T)
        assert p0 == p

    assert set(np.round(V0[:, 2], 6)) == {0.0, 3.0}
    assert len(V0) == len(np.unique(np.round(V0, 6), axis=0))
    malha = trimesh.Trimesh(V0, T0, process=False)
    assert malha.is_watertight
    assert malha.is_winding_consistent
    celulas = int(placa.sum())
    assert malha.volume == pytest.approx(celulas * 3.0)
    assert p0.count("8") == 2 * (int(topo.sum()) + int(base.sum()))


def test_malha_rebaixo_quadrado_volume_z_e_watertight():
    placa, topo, base = _placas(10, 10)
    reb = np.zeros_like(placa)
    reb[3:7, 3:7] = True
    espessura = 4.0
    prof = 0.8
    V, T, paint = malha_extrusada(
        placa, topo, base, 1.0, espessura, None, None,
        rebaixo_base=reb, profundidade_rebaixo=prof)

    assert set(np.round(V[:, 2], 6)) == {0.0, prof, espessura}
    assert len(V) == len(np.unique(np.round(V, 6), axis=0))
    malha = trimesh.Trimesh(V, T, process=False)
    assert malha.is_watertight
    assert malha.is_winding_consistent
    esperado = 100 * espessura - 16 * prof
    assert malha.volume == pytest.approx(esperado, abs=1e-6)
    # paredes internas do bolsao existem (triangulos verticais entre 0 e prof)
    niveis = [set(np.round(V[tri, 2], 6)) for tri in T]
    assert any(n == {0.0, prof} for n in niveis)
    assert set(paint) == {"4"}


def test_malha_rebaixo_encostando_borda_continua_fechada():
    placa, topo, base = _placas(10, 10)
    reb = np.zeros_like(placa)
    reb[0:2, 0:2] = True
    reb[3:7, 3:7] = True
    V, T, _paint = malha_extrusada(
        placa, topo, base, 1.0, 4.0, None, None,
        rebaixo_base=reb, profundidade_rebaixo=0.8)
    malha = trimesh.Trimesh(V, T, process=False)
    assert malha.is_watertight
    assert malha.is_winding_consistent
    assert malha.volume == pytest.approx(400 - 20 * 0.8, abs=1e-6)


def test_malha_rebaixo_pinta_fundo_com_cor_da_celula():
    placa, topo, base = _placas(8, 8)
    reb = np.zeros_like(placa)
    reb[2:6, 2:6] = True
    base[2:6, 2:6] = True  # celulas rebaixadas marcadas como base
    topo[0:2, 0:2] = True
    V, T, paint = malha_extrusada(
        placa, topo, base, 0.5, 4.0, None, None,
        rebaixo_base=reb, profundidade_rebaixo=0.8)
    malha = trimesh.Trimesh(V, T, process=False)
    assert malha.is_watertight
    # topo (2 por celula) + fundo das celulas com base (2 por celula)
    assert paint.count("8") == 2 * (int(topo.sum()) + int(base.sum()))
    # paredes (externas e internas) continuam "4"
    assert paint.count("4") == len(T) - paint.count("8")


def test_malha_rebaixo_uma_celula_e_validacoes():
    placa = np.ones((1, 1), dtype=bool)
    topo = np.zeros_like(placa)
    base = np.zeros_like(placa)
    reb = np.ones_like(placa)
    V, T, paint = malha_extrusada(placa, topo, base, 1.0, 2.0, None, None,
                                  rebaixo_base=reb, profundidade_rebaixo=0.5)
    malha = trimesh.Trimesh(V, T, process=False)
    assert malha.is_watertight
    assert malha.volume == pytest.approx(1.0 * (2.0 - 0.5))
    assert set(paint) == {"4"}

    with pytest.raises(ValueError, match="menor que a espessura"):
        malha_extrusada(placa, topo, base, 1.0, 2.0, None, None,
                        rebaixo_base=reb, profundidade_rebaixo=2.0)
    with pytest.raises(ValueError, match="dimensoes diferentes"):
        malha_extrusada(placa, topo, base, 1.0, 2.0, None, None,
                        rebaixo_base=np.ones((2, 2), dtype=bool),
                        profundidade_rebaixo=0.5)
