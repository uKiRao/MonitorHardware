"""Percebe quando um jogo está aberto, sem mexer no jogo."""
import ctypes
import re
from ctypes import wintypes

user32 = ctypes.WinDLL("user32")
user32.GetForegroundWindow.restype = ctypes.c_void_p
user32.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
user32.GetWindowTextW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
user32.GetWindowRect.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
user32.MonitorFromWindow.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
user32.MonitorFromWindow.restype = ctypes.c_void_p
user32.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
user32.GetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int]

SO_MAXIMIZADA = 0x01C00000  # maximizada e com barra de título
USO_MINIMO = 15  # quanto da placa de vídeo o programa precisa usar
LEITURAS = 2  # quantas vezes seguidas, para não confundir com algo rápido
# Também ocupam a tela toda e usam a placa, mas não são jogos.
NAO_SAO_JOGOS = {
    "explorer.exe", "chrome.exe", "msedge.exe", "firefox.exe", "opera.exe", "brave.exe", "vivaldi.exe", "vlc.exe", "mpc-hc64.exe",
    "spotify.exe", "netflix.exe", "discord.exe", "obs64.exe", "code.exe", "powerpnt.exe", "photoshop.exe", "applicationframehost.exe",
    "searchhost.exe", "startmenuexperiencehost.exe", "shellexperiencehost.exe", "lockapp.exe", "dwm.exe", "steamwebhelper.exe",
}


class InfoDoMonitor(ctypes.Structure):
    _fields_ = [("tamanho", wintypes.DWORD), ("tela", wintypes.RECT), ("trabalho", wintypes.RECT), ("opcoes", wintypes.DWORD)]


def programa_na_frente():
    """O número do processo da janela que a pessoa está usando, ou None."""
    numero = wintypes.DWORD()
    user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), ctypes.byref(numero))
    return numero.value or None


def nome_do_jogo(numero, programa):
    """O título da janela do jogo. Se não servir, fica o nome do programa."""
    texto = ctypes.create_unicode_buffer(200)
    if programa_na_frente() == numero:
        user32.GetWindowTextW(user32.GetForegroundWindow(), texto, 200)
    titulo = re.split(r" [-|–] ", texto.value.strip())[0].strip()
    return titulo if 2 <= len(titulo) <= 40 else re.sub(r"\.exe$", "", programa, flags=re.IGNORECASE)


def programa_em_tela_cheia():
    """O número do processo que ocupa a tela toda agora, ou None."""
    janela = user32.GetForegroundWindow()
    if not janela:
        return None
    # Num monitor sem barra de tarefas, uma janela maximizada também cobre a tela toda.
    if user32.GetWindowLongW(janela, -16) & SO_MAXIMIZADA == SO_MAXIMIZADA:
        return None
    lugar, info = wintypes.RECT(), InfoDoMonitor()
    info.tamanho = ctypes.sizeof(info)
    monitor = user32.MonitorFromWindow(janela, 2)
    if not user32.GetWindowRect(janela, ctypes.byref(lugar)) or not user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
        return None
    tela = info.tela
    if lugar.left > tela.left or lugar.top > tela.top or lugar.right < tela.right or lugar.bottom < tela.bottom:
        return None
    numero = wintypes.DWORD()
    user32.GetWindowThreadProcessId(janela, ctypes.byref(numero))
    return numero.value or None


class DetectorDeJogo:
    def __init__(self):
        self.jogo = None  # (número do processo, nome)
        self.suspeito = None
        self.vezes = 0

    def ler(self, nomes, usos):
        """Recebe {processo: nome} e {processo: uso da placa}. Devolve o nome do jogo aberto, ou None.
        O jogo continua valendo se a pessoa der alt+tab, até ele fechar ou outro jogo entrar em tela cheia."""
        if self.jogo is not None and nomes.get(self.jogo[0]) != self.jogo[1]:
            self.jogo = None
        numero = programa_em_tela_cheia()
        nome = nomes.get(numero)
        # O uso é do próprio dono da janela: nos navegadores e parecidos, quem desenha é outro processo.
        if nome is None or (numero, nome) == self.jogo or nome.lower() in NAO_SAO_JOGOS or usos.get(numero, 0) < USO_MINIMO:
            self.suspeito, self.vezes = None, 0
        else:
            self.vezes = self.vezes + 1 if self.suspeito == numero else 1
            self.suspeito = numero
            if self.vezes >= LEITURAS:
                self.jogo = numero, nome
        return None if self.jogo is None else self.jogo[1]
