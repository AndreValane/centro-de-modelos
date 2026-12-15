# -*- coding: utf-8 -*-
"""Helpers pequenos e compartilhados pelo nucleo e pelos servicos."""
import json
import math

_VALORES_VERDADEIROS = ("1", "true", "sim", "s", "yes", "on", "verdadeiro")


def fmt(x, nd=2):
    """Formata numero com virgula decimal e sem zeros finais inuteis."""
    valor = float(x)
    if not math.isfinite(valor):
        return str(x)
    s = ("%." + str(int(nd)) + "f") % valor
    s = s.rstrip("0").rstrip(".")
    if s in ("-0", ""):
        s = "0"
    return s.replace(".", ",")


def coerce_bool(valor, padrao=False):
    """Converte booleano, numero ou texto ("true"/"sim"/"1"...) para bool."""
    if valor is None:
        return bool(padrao)
    if isinstance(valor, bool):
        return valor
    if isinstance(valor, str):
        return valor.strip().lower() in _VALORES_VERDADEIROS
    return bool(valor)


# Alias em portugues para quem preferir.
para_bool = coerce_bool


def json_limpo(obj):
    """Serializa e desserializa para garantir tipos JSON (numpy, etc.)."""
    return json.loads(json.dumps(
        obj, ensure_ascii=False,
        default=lambda o: o.item() if hasattr(o, "item") else str(o),
    ))


def garantir_extensao(nome, extensao):
    """Acrescenta a extensao (ex.: '.3mf') se o nome ainda nao terminar com ela."""
    texto = str(nome or "")
    if not texto.lower().endswith(str(extensao).lower()):
        texto += extensao
    return texto
