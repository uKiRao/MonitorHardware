"""Descobre quais programas estão usando a placa de vídeo."""
import collections
import ctypes
import re

pdh = ctypes.WinDLL("pdh")
CAMINHO = r"\GPU Engine(*)\Utilization Percentage"
FALTA_ESPACO = 0x800007D2
FORMATO_DECIMAL = 0x200


class Valor(ctypes.Structure):
    _fields_ = [("situacao", ctypes.c_ulong), ("numero", ctypes.c_double)]


class Item(ctypes.Structure):
    _fields_ = [("nome", ctypes.c_wchar_p), ("valor", Valor)]


class LeitorDaGpu:
    """Usa os mesmos contadores do Gerenciador de Tarefas do Windows."""

    def __init__(self):
        self.uso_total = None
        self.processos = {}  # número do processo: quanto ele usa
        self.contador = ctypes.c_void_p()
        self.consulta = ctypes.c_void_p()
        self.funciona = pdh.PdhOpenQueryW(None, None, ctypes.byref(self.consulta)) == 0
        if self.funciona:
            self.funciona = pdh.PdhAddEnglishCounterW(self.consulta, CAMINHO, None, ctypes.byref(self.contador)) == 0

    def pedir_ao_windows(self):
        if not self.funciona or pdh.PdhCollectQueryData(self.consulta) != 0:
            return []
        tamanho, quantos = ctypes.c_ulong(0), ctypes.c_ulong(0)
        pedido = (self.contador, FORMATO_DECIMAL, ctypes.byref(tamanho), ctypes.byref(quantos))
        # A primeira chamada diz quanto espaço precisa, a segunda traz os dados.
        if pdh.PdhGetFormattedCounterArrayW(*pedido, None) & 0xFFFFFFFF != FALTA_ESPACO:
            return []
        memoria = ctypes.create_string_buffer(tamanho.value)
        if pdh.PdhGetFormattedCounterArrayW(*pedido, memoria) != 0:
            return []
        itens = ctypes.cast(memoria, ctypes.POINTER(Item))
        return [(itens[i].nome, itens[i].valor.numero) for i in range(quantos.value) if itens[i].valor.situacao in (0, 1)]

    def ler(self, nomes, quantos=5):
        """Recebe {número do processo: nome} e devolve [("jogo.exe", 92.0), ...]."""
        por_motor = collections.Counter()
        motores = collections.Counter()
        processos = {}
        for texto, uso in self.pedir_ao_windows():
            partes = re.match(r"pid_(\d+)_(.+)", texto)
            if partes and uso > 0:
                numero = int(partes[1])
                processos[numero] = max(processos.get(numero, 0), min(uso, 100))
                programa = nomes.get(numero, "Desconhecido")
                por_motor[programa, partes[2]] += uso
                motores[partes[2]] += uso
        self.processos = processos
        # A placa tem vários motores (3D, vídeo, cópia...). Vale o mais usado, como no Windows.
        self.uso_total = min(max(motores.values(), default=0), 100) if self.funciona else None
        maiores = {}
        for (programa, motor), uso in por_motor.items():
            maiores[programa] = max(maiores.get(programa, 0), min(uso, 100))
        ordem = sorted(maiores.items(), key=lambda item: item[1], reverse=True)
        return [(programa, uso) for programa, uso in ordem if uso >= 0.1][:quantos]
