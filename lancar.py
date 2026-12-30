"""Gera o .exe e lança a versão no GitHub.

Como usar:
1. Mude a VERSAO no app.py (exemplo: de "1.0.0" para "1.0.1").
2. Rode: python lancar.py "o que mudou nesta versão"
"""
import re
import subprocess
import sys
from pathlib import Path


def rodar(*comando):
    print(">", " ".join(comando))
    subprocess.run(comando, check=True)


if len(sys.argv) != 2:
    sys.exit('Diga o que mudou. Exemplo: python lancar.py "Corrigi a sobreposição"')

mudancas = sys.argv[1]
codigo = Path("app.py").read_text(encoding="utf-8")
versao = re.search(r'^VERSAO = "(\d+\.\d+\.\d+)"', codigo, re.MULTILINE).group(1)
etiqueta = f"v{versao}"

existe = subprocess.run(["gh", "release", "view", etiqueta], capture_output=True)
if existe.returncode == 0:
    sys.exit(f"A versão {versao} já foi lançada. Aumente a VERSAO no app.py.")

# Primeiro gera o .exe: se der erro aqui, nada é enviado.
rodar(sys.executable, "-m", "PyInstaller", "--noconfirm", "--onefile", "--windowed", "--uac-admin",
      "--name", "MonitorHardware", "--icon", "icone.ico", "--add-data", "icone.ico;.",
      "--collect-all", "HardwareMonitor", "--collect-all", "customtkinter", "app.py")

rodar("git", "add", "-A")
mudou = subprocess.run(["git", "diff", "--cached", "--quiet"]).returncode != 0
if mudou:
    rodar("git", "commit", "-m", f"Versão {versao}: {mudancas}")
rodar("git", "push", "-u", "origin", "main")
rodar("gh", "release", "create", etiqueta, "dist/MonitorHardware.exe",
      "--target", "main", "--title", f"Versão {versao}", "--notes", mudancas)
print(f"Pronto! A versão {versao} está no ar.")
