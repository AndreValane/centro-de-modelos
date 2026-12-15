# -*- coding: utf-8 -*-
"""Cache LRU thread-safe com invalidacao por prefixo de caminho."""
import os
import threading
from collections import OrderedDict


class CacheLRU:
    """Cache LRU minimo, seguro para uso concorrente (ThreadingHTTPServer)."""

    def __init__(self, maxsize=12):
        maxsize = int(maxsize)
        if maxsize < 1:
            raise ValueError("maxsize deve ser >= 1")
        self.maxsize = maxsize
        self._dados = OrderedDict()
        self._lock = threading.RLock()

    def get(self, chave, padrao=None):
        with self._lock:
            if chave in self._dados:
                self._dados.move_to_end(chave)
                return self._dados[chave]
            return padrao

    def put(self, chave, valor):
        with self._lock:
            if chave in self._dados:
                self._dados[chave] = valor
                self._dados.move_to_end(chave)
                return valor
            self._dados[chave] = valor
            while len(self._dados) > self.maxsize:
                self._dados.popitem(last=False)
            return valor

    # Aliases de dicionario para conveniencia.
    def __getitem__(self, chave):
        sentinela = object()
        valor = self.get(chave, sentinela)
        if valor is sentinela:
            raise KeyError(chave)
        return valor

    def __setitem__(self, chave, valor):
        self.put(chave, valor)

    def __contains__(self, chave):
        with self._lock:
            return chave in self._dados

    def __len__(self):
        with self._lock:
            return len(self._dados)

    def pop(self, chave, padrao=None):
        with self._lock:
            return self._dados.pop(chave, padrao)

    def clear(self):
        with self._lock:
            self._dados.clear()

    def chaves(self):
        with self._lock:
            return list(self._dados.keys())

    def invalidar_prefixo(self, prefixo):
        """Remove entradas cujo primeiro item da chave (caminho) comeca por prefixo."""
        alvo = os.path.normcase(os.path.abspath(str(prefixo))).rstrip("\\/")
        if not alvo:
            return 0
        removidas = 0
        with self._lock:
            for chave in list(self._dados.keys()):
                caminho = chave[0] if isinstance(chave, tuple) and chave else chave
                if not isinstance(caminho, str):
                    continue
                normal = os.path.normcase(os.path.abspath(caminho))
                if normal == alvo or normal.startswith(alvo + os.sep):
                    self._dados.pop(chave, None)
                    removidas += 1
        return removidas


_CACHES = []
_CACHES_LOCK = threading.Lock()


def registrar_cache(cache):
    with _CACHES_LOCK:
        if cache not in _CACHES:
            _CACHES.append(cache)
    return cache


def invalidar_caminho(prefixo):
    """Invalida, em todos os caches registrados, entradas sob o caminho dado."""
    with _CACHES_LOCK:
        caches = list(_CACHES)
    total = 0
    for cache in caches:
        total += cache.invalidar_prefixo(prefixo)
    return total


# Alias descritivo usado por servicos/testes.
invalidar_por_prefixo = invalidar_caminho
