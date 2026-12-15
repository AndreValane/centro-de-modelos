# -*- coding: utf-8 -*-
"""Objetos de resposta HTTP e helpers de serializacao."""
import json
import mimetypes
import os
from dataclasses import dataclass, field
from typing import Dict, Optional

from nucleo.util import json_limpo


@dataclass
class Resposta:
    status: int = 200
    corpo: Optional[bytes] = None
    arquivo: Optional[str] = None
    content_type: str = "application/json; charset=utf-8"
    headers: Dict[str, str] = field(default_factory=dict)
    limpar_arquivo: Optional[str] = None


def json_bytes(obj):
    return json.dumps(json_limpo(obj), ensure_ascii=False).encode("utf-8")


def json_resposta(status, obj):
    return Resposta(status=status, corpo=json_bytes(obj),
                    content_type="application/json; charset=utf-8")


def erro_resposta(status, msg):
    return json_resposta(status, {"ok": False, "erro": str(msg)})


def tipo_mime(caminho):
    ctype = mimetypes.guess_type(str(caminho))[0] or "application/octet-stream"
    if ctype == "text/javascript":
        ctype = "application/javascript"
    return ctype


def arquivo_resposta(caminho, download=False, headers=None, content_type=None):
    extra = dict(headers or {})
    if download:
        extra["Content-Disposition"] = 'attachment; filename="%s"' % os.path.basename(caminho)
    return Resposta(status=200, arquivo=caminho, content_type=content_type or tipo_mime(caminho),
                    headers=extra)
