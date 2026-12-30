"""Guarda as escolhas do usuário em %APPDATA%/MonitorHardware/config.json."""
import json
import os
from pathlib import Path

ARQUIVO = Path(os.environ.get("APPDATA", Path.home())) / "MonitorHardware" / "config.json"


def ler():
    try:
        dados = json.loads(ARQUIVO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}  # primeira vez, ou arquivo estragado: começa do zero
    return dados if isinstance(dados, dict) else {}


def salvar(novos):
    dados = ler() | novos
    try:
        ARQUIVO.parent.mkdir(parents=True, exist_ok=True)
        # Escreve em outro arquivo e troca no fim, para nunca deixar um pela metade.
        temporario = ARQUIVO.with_suffix(".tmp")
        temporario.write_text(json.dumps(dados, indent=2), encoding="utf-8")
        temporario.replace(ARQUIVO)
    except OSError:
        pass  # sem permissão para gravar: o app segue, só não lembra na próxima vez
