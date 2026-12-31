"""Descobre quais programas estão usando o processador."""
import collections
import ctypes
import os
import struct
import time

ntdll = ctypes.WinDLL("ntdll")
NUCLEOS = os.cpu_count()


class LeitorDeProcessos:
    """Compara duas leituras: quanto cada programa usou entre uma e outra."""

    def __init__(self):
        self.memoria = ctypes.create_string_buffer(1024 * 1024)
        self.nomes = {}  # número do processo: nome do programa
        self.memorias = {}  # número do processo: memória que só ele usa, em bytes
        self.tempos_antes = {}
        self.hora_antes = None

    def pedir_ao_windows(self):
        # Uma pergunta só traz todos os processos. Se não couber, aumenta o espaço.
        precisa = ctypes.c_ulong()
        while True:
            resposta = ntdll.NtQuerySystemInformation(5, self.memoria, len(self.memoria), ctypes.byref(precisa))
            if resposta & 0xFFFFFFFF != 0xC0000004:
                return resposta == 0
            self.memoria = ctypes.create_string_buffer(precisa.value + 256 * 1024)

    def ler(self, quantos=5):
        """Devolve uma lista como [("jogo.exe", 41.5), ...], do maior para o menor."""
        if not self.pedir_ao_windows():
            return []
        agora = time.perf_counter()
        tempos = {}
        nomes = {}
        memorias = {}
        soma = collections.Counter()
        posicao = 0
        while True:
            proximo, = struct.unpack_from("<I", self.memoria, posicao)
            criado, usuario, sistema, tamanho = struct.unpack_from("<qqqH", self.memoria, posicao + 32)
            endereco, = struct.unpack_from("<Q", self.memoria, posicao + 64)
            numero, = struct.unpack_from("<Q", self.memoria, posicao + 80)
            if numero != 0:  # o 0 é o tempo parado do processador
                nome = ctypes.wstring_at(endereco, tamanho // 2) if endereco else "Sistema"
                nomes[numero] = nome
                memorias[numero], = struct.unpack_from("<q", self.memoria, posicao + 8)
                tempo = usuario + sistema
                tempos[numero, criado] = tempo
                gasto = tempo - self.tempos_antes.get((numero, criado), tempo)
                if gasto > 0:
                    soma[nome] += gasto
            if proximo == 0:
                break
            posicao += proximo
        lista = []
        if self.hora_antes is not None:
            total = (agora - self.hora_antes) * 10_000_000 * NUCLEOS  # o Windows conta em 100 nanossegundos
            lista = [(nome, gasto * 100 / total) for nome, gasto in soma.most_common(quantos)]
        self.nomes, self.memorias = nomes, memorias
        self.tempos_antes = tempos
        self.hora_antes = agora
        return lista
