"""Percebe quando um jogo está aberto, sem mexer no jogo."""
import ctypes
from ctypes import wintypes

user32 = ctypes.WinDLL("user32")
user32.GetForegroundWindow.restype = ctypes.c_void_p
user32.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
user32.GetWindowRect.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
user32.MonitorFromWindow.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
user32.MonitorFromWindow.restype = ctypes.c_void_p
user32.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]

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


def programa_em_tela_cheia():
    """O número do processo que ocupa a tela toda agora, ou None."""
    janela = user32.GetForegroundWindow()
    if not janela:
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

    def ler(self, nomes, programas_gpu):
        """Devolve o nome do jogo aberto, ou None. O jogo continua valendo se a pessoa der alt+tab."""
        if self.jogo is not None:
            if nomes.get(self.jogo[0]) == self.jogo[1]:
                return self.jogo[1]
            self.jogo = None
        numero = programa_em_tela_cheia()
        nome = nomes.get(numero)
        if nome is None or nome.lower() in NAO_SAO_JOGOS or dict(programas_gpu).get(nome, 0) < USO_MINIMO:
            self.suspeito, self.vezes = None, 0
            return None
        self.vezes = self.vezes + 1 if self.suspeito == numero else 1
        self.suspeito = numero
        if self.vezes >= LEITURAS:
            self.jogo = numero, nome
            return nome
        return None
