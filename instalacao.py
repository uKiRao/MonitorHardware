"""Copia o app para Arquivos de Programas, cria o atalho e liga o início junto com o Windows."""
import ctypes
import filecmp
import getpass
import os
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path
from xml.sax.saxutils import escape

SEGUNDO_PLANO = "--segundo-plano"
TAREFA = "MonitorHardware"
SEM_JANELA = 0x08000000  # não pisca uma tela preta


# ----- Pastas do Windows -----
def codigo(texto):
    return (ctypes.c_ubyte * 16)(*uuid.UUID(texto).bytes_le)


def pasta_do_windows(texto):
    """Pergunta ao Windows onde fica a pasta: a área de trabalho pode estar no OneDrive."""
    caminho = ctypes.c_wchar_p()
    if ctypes.windll.shell32.SHGetKnownFolderPath(codigo(texto), 0, None, ctypes.byref(caminho)) != 0:
        raise OSError("O Windows não disse onde fica a pasta")
    pasta = Path(caminho.value)
    ctypes.windll.ole32.CoTaskMemFree(caminho)
    return pasta


def exe_instalado():
    # Em Arquivos de Programas só um administrador mexe. É importante, porque o app abre como administrador.
    return pasta_do_windows("905e63b6-c1bf-494e-b29c-65b732d3d21a") / "MonitorHardware" / "MonitorHardware.exe"


def arquivo_do_atalho():
    return pasta_do_windows("b4bfcc3a-db2c-424c-b029-7fe99a87c641") / "Monitor de Hardware.lnk"


# ----- Cópia instalada -----
def numeros(versao):
    return tuple(int(parte) for parte in versao.split("."))


def versao_instalada():
    try:
        return numeros((exe_instalado().parent / "versao.txt").read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return ()


def sou_o_instalado():
    return os.path.normcase(sys.executable) == os.path.normcase(exe_instalado())


def ha_um_mais_novo(versao):
    """A pessoa abriu um .exe antigo, mas o instalado já foi atualizado."""
    return not sou_o_instalado() and exe_instalado().exists() and versao_instalada() > numeros(versao)


def instalar(versao):
    """Deixa em Arquivos de Programas uma cópia igual a este .exe."""
    destino = exe_instalado()
    if not sou_o_instalado():
        destino.parent.mkdir(parents=True, exist_ok=True)
        if not destino.exists() or not filecmp.cmp(sys.executable, destino, shallow=False):
            # Copia com outro nome e troca no fim, para nunca ficar um .exe pela metade.
            temporario = destino.with_suffix(".copia")
            shutil.copyfile(sys.executable, temporario)
            os.replace(temporario, destino)
    (destino.parent / "versao.txt").write_text(versao, encoding="utf-8")


# ----- Atalho na área de trabalho -----
def chamar(objeto, posicao, *valores):
    """Chama uma função de um objeto do Windows (COM) pela posição dela na lista."""
    lista = ctypes.cast(objeto, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    tipos = [ctypes.c_wchar_p if isinstance(v, str) else ctypes.c_int if isinstance(v, int) else ctypes.c_void_p for v in valores]
    resposta = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *tipos)(lista[posicao])(objeto, *valores)
    if posicao != 2 and resposta < 0:
        raise OSError(f"O Windows recusou o atalho ({resposta & 0xFFFFFFFF:#x})")


def criar_atalho():
    alvo = exe_instalado()
    ole32 = ctypes.windll.ole32
    iniciou = ole32.CoInitialize(None) >= 0
    atalho, arquivo = ctypes.c_void_p(), ctypes.c_void_p()
    try:
        if ole32.CoCreateInstance(codigo("00021401-0000-0000-c000-000000000046"), None, 1, codigo("000214f9-0000-0000-c000-000000000046"), ctypes.byref(atalho)) != 0:
            raise OSError("O Windows não criou o atalho")
        chamar(atalho, 20, str(alvo))  # para onde aponta
        chamar(atalho, 9, str(alvo.parent))  # pasta de trabalho
        chamar(atalho, 7, "Temperatura e desempenho do PC")  # texto ao passar o mouse
        chamar(atalho, 17, str(alvo), 0)  # ícone
        chamar(atalho, 0, ctypes.cast(codigo("0000010b-0000-0000-c000-000000000046"), ctypes.c_void_p), ctypes.cast(ctypes.byref(arquivo), ctypes.c_void_p))
        chamar(arquivo, 6, str(arquivo_do_atalho()), 1)  # salvar
    finally:
        for objeto in (arquivo, atalho):
            if objeto:
                chamar(objeto, 2)  # avisa o Windows que não precisa mais dele
        if iniciou:
            ole32.CoUninitialize()


def tem_atalho():
    return arquivo_do_atalho().exists()


def apagar_atalho():
    arquivo_do_atalho().unlink(missing_ok=True)


# ----- Iniciar junto com o Windows -----
def texto_da_tarefa():
    usuario = escape(f"{os.environ.get('USERDOMAIN', '.')}\\{getpass.getuser()}")
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>Abre o Monitor de Hardware em segundo plano</Description></RegistrationInfo>
  <Triggers><LogonTrigger><Enabled>true</Enabled><UserId>{usuario}</UserId></LogonTrigger></Triggers>
  <Principals><Principal id="Author"><UserId>{usuario}</UserId><LogonType>InteractiveToken</LogonType><RunLevel>HighestAvailable</RunLevel></Principal></Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <Priority>5</Priority>
  </Settings>
  <Actions Context="Author"><Exec><Command>{escape(str(exe_instalado()))}</Command><Arguments>{SEGUNDO_PLANO}</Arguments></Exec></Actions>
</Task>"""


def agendador(*opcoes):
    programa = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "schtasks.exe")
    return subprocess.run([programa, *opcoes], capture_output=True, creationflags=SEM_JANELA, timeout=20).returncode == 0


def inicia_com_o_windows():
    return agendador("/query", "/tn", TAREFA)


def ligar_inicio():
    # O jeito comum de iniciar com o Windows não abre programas que pedem administrador. O Agendador abre.
    numero, caminho = tempfile.mkstemp(suffix=".xml")
    try:
        with os.fdopen(numero, "w", encoding="utf-16") as arquivo:
            arquivo.write(texto_da_tarefa())
        if not agendador("/create", "/tn", TAREFA, "/xml", caminho, "/f"):
            raise OSError("O Windows não criou a tarefa")
    finally:
        os.remove(caminho)


def desligar_inicio():
    if inicia_com_o_windows() and not agendador("/delete", "/tn", TAREFA, "/f"):
        raise OSError("O Windows não apagou a tarefa")
