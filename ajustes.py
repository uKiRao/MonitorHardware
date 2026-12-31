"""Confere ajustes do Windows que atrapalham jogos. Só lê, quem muda é a pessoa."""
import ctypes
import winreg
from ctypes import wintypes


class Modo(ctypes.Structure):
    _fields_ = [
        ("nome", wintypes.WCHAR * 32), ("versao", wintypes.WORD), ("motorista", wintypes.WORD), ("tamanho", wintypes.WORD), ("extra", wintypes.WORD),
        ("campos", wintypes.DWORD), ("posicao", ctypes.c_byte * 16), ("cores", ctypes.c_short * 5), ("formulario", wintypes.WCHAR * 32),
        ("pontos", wintypes.WORD), ("bits", wintypes.DWORD), ("largura", wintypes.DWORD), ("altura", wintypes.DWORD),
        ("opcoes", wintypes.DWORD), ("hz", wintypes.DWORD), ("resto", wintypes.DWORD * 8),
    ]


def ler_modo(numero):
    modo = Modo()
    modo.tamanho = ctypes.sizeof(Modo)
    return modo if ctypes.windll.user32.EnumDisplaySettingsW(None, numero, ctypes.byref(modo)) else None


def hz_do_monitor():
    """Devolve (Hz de agora, máximo que o monitor aceita nesta resolução)."""
    agora = ler_modo(-1 & 0xFFFFFFFF)
    if agora is None:
        return None, None
    maior, numero = agora.hz, 0
    while (modo := ler_modo(numero)) is not None:
        if (modo.largura, modo.altura) == (agora.largura, agora.altura):
            maior = max(maior, modo.hz)
        numero += 1
    return agora.hz, maior


def ler_registro(caminho, nome, padrao):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, caminho) as chave:
            return winreg.QueryValueEx(chave, nome)[0]
    except OSError:
        return padrao  # nunca foi mudado: vale o padrão do Windows


def conferir():
    """[(ajuste, situação, está bom?, tela do Windows que muda), ...]. None quer dizer que não há o que julgar."""
    agora, maior = hz_do_monitor()
    # Alguns monitores mostram 59 em vez de 60, por isso a folga.
    bom = agora is None or agora >= maior - 2
    monitor = "Não encontrado" if agora is None else f"{agora} Hz" if bom else f"{agora} Hz de {maior} Hz"
    jogo = ler_registro(r"Software\Microsoft\GameBar", "AutoGameModeEnabled", 1) != 0
    gravando = ler_registro(r"Software\Microsoft\Windows\CurrentVersion\GameDVR", "HistoricalCaptureEnabled", 0) != 0
    return [
        ("Monitor", monitor, bom, "ms-settings:display-advanced"),
        ("Modo de Jogo", "Ligado" if jogo else "Desligado", jogo, "ms-settings:gaming-gamemode"),
        ("Gravação em segundo plano", "Ligada" if gravando else "Desligada", not gravando, "ms-settings:gaming-gamedvr"),
        ("Abrir junto com o Windows", "Veja o que dá para tirar", None, "ms-settings:startupapps"),
    ]
