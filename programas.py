"""Lista os programas abertos que mais usam memória e fecha os que a pessoa pedir."""
import collections
import ctypes
import os
from ctypes import wintypes

import psutil

user32 = ctypes.WinDLL("user32")
kernel32 = ctypes.WinDLL("kernel32")
user32.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p]
user32.IsWindowVisible.argtypes = [ctypes.c_void_p]
user32.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
CADA_JANELA = ctypes.WINFUNCTYPE(wintypes.BOOL, ctypes.c_void_p, ctypes.c_void_p)
FECHAR = 0x10  # WM_CLOSE, o mesmo que clicar no X
MINIMO = 50 * 1024**2
WINDOWS = os.path.normcase(os.environ.get("SystemRoot", r"C:\Windows")) + os.sep

Programa = collections.namedtuple("Programa", "nome memoria processos")


def sessao(numero):
    resposta = wintypes.DWORD()
    return resposta.value if kernel32.ProcessIdToSessionId(numero, ctypes.byref(resposta)) else None


def abertos(nomes, memorias, menos=(), quantos=8):
    """Só programas da pessoa: os do Windows, os serviços e este app ficam de fora."""
    meu = os.getpid()
    fora = {nomes.get(meu), "msedgewebview2.exe", *menos}  # o webview é parte de outros programas
    por_nome = collections.defaultdict(list)
    for numero, nome in nomes.items():
        por_nome[nome].append(numero)
    lista = []
    for nome, numeros in por_nome.items():
        memoria = sum(memorias.get(numero, 0) for numero in numeros)
        if nome not in fora and memoria >= MINIMO:
            lista.append((memoria, nome, numeros))
    achados = []
    for memoria, nome, numeros in sorted(lista, reverse=True):
        processos = []
        for numero in numeros:
            try:
                processo = psutil.Process(numero)
                do_windows = os.path.normcase(processo.exe()).startswith(WINDOWS)
            except (psutil.Error, OSError):
                do_windows = True  # se não dá para saber de onde é, não mexe
            if do_windows or sessao(numero) != sessao(meu):
                break
            processos.append(processo)
        else:
            achados.append(Programa(nome, memoria, processos))
            if len(achados) == quantos:
                break
    return achados


def vivos(programa):
    # O psutil confere a hora em que o processo nasceu, então nunca confunde com outro de mesmo número.
    return [processo for processo in programa.processos if processo.is_running()]


def pedir_para_fechar(programa):
    """Igual a clicar no X: o programa ainda pode perguntar se quer salvar."""
    numeros = {processo.pid for processo in vivos(programa)}

    def olhar(janela, _):
        dono = wintypes.DWORD()
        user32.GetWindowThreadProcessId(janela, ctypes.byref(dono))
        if dono.value in numeros and user32.IsWindowVisible(janela):
            user32.PostMessageW(janela, FECHAR, None, None)
        return True

    user32.EnumWindows(CADA_JANELA(olhar), None)


def forcar(programa):
    for processo in vivos(programa):
        try:
            processo.terminate()
        except psutil.Error:
            pass
