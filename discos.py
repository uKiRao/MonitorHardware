"""Lê o uso e o espaço de cada disco do PC e guarda quais aparecem na sobreposição."""
import ctypes
import re
import struct
import threading
import time
from typing import NamedTuple

import psutil

import config
from travadas import Contadores, e_hd, perguntar_ao_disco

CONTADORES = {
    "parado": r"\PhysicalDisk(*)\% Idle Time",
    "lendo": r"\PhysicalDisk(*)\Disk Read Bytes/sec",
    "gravando": r"\PhysicalDisk(*)\Disk Write Bytes/sec",
}
A_CADA = 2  # segundos entre uma leitura e outra
ESPACO_A_CADA = 10  # o espaço muda devagar
CHEIO = 0.9  # a partir daqui o disco está quase cheio


class Parte(NamedTuple):
    """Cada letra do disco. Um disco dividido em C: e D: tem duas."""
    letra: str
    nome: str
    usado: int
    total: int


class Leitura(NamedTuple):
    letras: tuple
    uso: float  # em %, ou None se o Windows não informar
    lendo: float  # bytes por segundo
    gravando: float
    partes: list
    modelo: str
    tipo: str  # "SSD", "HD" ou vazio quando o disco não diz


class Disco:
    """Um disco de verdade do PC, com todas as letras dele."""

    def __init__(self, leitura):
        self.letras = leitura.letras
        self.curto = "Disco " + "/".join(letra[0] for letra in self.letras)
        self.nome = "Disco " + " e ".join(self.letras)
        self.receber(leitura)

    def receber(self, leitura):
        self.uso, self.lendo, self.gravando = leitura.uso, leitura.lendo, leitura.gravando
        self.partes, self.modelo, self.tipo = leitura.partes, leitura.modelo, leitura.tipo


class Discos:
    """A leitura roda separada, porque um disco lento ou dormindo travaria a janela."""

    def __init__(self):
        self.lista = []
        self.leituras = []  # o que a leitura separada achou por último
        self.ao_mudar_lista = []  # quem quer saber quando um disco entra ou sai
        self.ao_mudar_escolhas = []
        guardado = config.ler().get("discos_no_jogo")
        self.no_jogo = {letra for letra in guardado if isinstance(letra, str)} if isinstance(guardado, list) else set()
        threading.Thread(target=self.vigiar, daemon=True).start()

    # ----- Leitura separada da janela -----
    def vigiar(self):
        ctypes.windll.kernel32.SetThreadErrorMode(1, None)  # sem janelas do Windows pedindo para inserir um disco
        contadores = Contadores(CONTADORES)
        sobre, partes, hora = {}, {}, 0
        time.sleep(1)  # o uso é a diferença entre duas leituras
        while True:
            lidos = contadores.ler()
            grupos = separar(lidos["parado"])
            if time.monotonic() - hora >= ESPACO_A_CADA or any(letra not in partes for letras in grupos.values() for letra in letras):
                partes = {letra: ler_parte(letra) for letras in grupos.values() for letra in letras}
                hora = time.monotonic()
            sobre = {letras: sobre.get(letras) or descobrir(letras[0]) for letras in grupos.values()}
            novas = []
            for nome, letras in grupos.items():
                com_espaco = [partes[letra] for letra in letras if partes[letra] is not None]
                if com_espaco:  # leitor de cartão vazio tem letra, mas não tem disco
                    parado = lidos["parado"].get(nome)
                    uso = None if parado is None else max(0, min(100, 100 - parado))
                    novas.append(Leitura(letras, uso, lidos["lendo"].get(nome, 0), lidos["gravando"].get(nome, 0), com_espaco, *sobre[letras]))
            self.leituras = sorted(novas, key=lambda leitura: leitura.letras)
            time.sleep(A_CADA)

    # ----- Na janela -----
    def atualizar(self):
        leituras = self.leituras
        if [leitura.letras for leitura in leituras] != [disco.letras for disco in self.lista]:
            self.lista = [Disco(leitura) for leitura in leituras]
            for funcao in self.ao_mudar_lista:
                funcao()
        else:
            for disco, leitura in zip(self.lista, leituras):
                disco.receber(leitura)

    def aparece(self, disco):
        return not self.no_jogo.isdisjoint(disco.letras)

    def visiveis(self):
        return [disco for disco in self.lista if self.aparece(disco)]

    def escolher(self, disco, mostrar):
        # Guarda a letra, porque o número do disco pode mudar quando o PC liga.
        self.no_jogo = self.no_jogo.difference(disco.letras) | ({disco.letras[0]} if mostrar else set())
        config.salvar({"discos_no_jogo": sorted(self.no_jogo)})
        for funcao in self.ao_mudar_escolhas:
            funcao()


# ----- Perguntas ao Windows -----
def separar(nomes):
    """O Windows chama cada disco de "0 C: D:". Devolve {nome: letras}, só com os que têm letra."""
    grupos = {nome: tuple(sorted(re.findall(r"\b[A-Z]:", nome))) for nome in nomes if nome != "_Total"}
    grupos = {nome: letras for nome, letras in grupos.items() if letras}
    if grupos:
        return grupos
    # Sem os contadores do Windows, ainda dá para mostrar o espaço.
    return {disco.device[:2]: (disco.device[:2],) for disco in psutil.disk_partitions() if "fixed" in disco.opts}


def ler_parte(letra):
    try:
        espaco = psutil.disk_usage(letra + "\\")
    except OSError:
        return None
    nome = ctypes.create_unicode_buffer(261)
    ctypes.windll.kernel32.GetVolumeInformationW(letra + "\\", nome, 261, None, None, None, None, 0)
    return Parte(letra, nome.value, espaco.used, espaco.total) if espaco.total else None


def descobrir(letra):
    """Devolve (modelo, "SSD" ou "HD")."""
    gira = e_hd(letra)
    return ler_modelo(perguntar_ao_disco(letra, 0, 1024)), "" if gira is None else "HD" if gira else "SSD"


def ler_modelo(dados):
    if len(dados) < 20:
        return ""

    def pedaco(lugar):
        inicio, = struct.unpack_from("<I", dados, lugar)
        return dados[inicio:].split(b"\0")[0].decode("ascii", "ignore").strip() if inicio else ""

    marca, modelo = pedaco(12), pedaco(16)
    return modelo if marca.upper() in ("", "ATA", "NVME") or modelo.startswith(marca) else f"{marca} {modelo}"


# ----- Escrever os números -----
def escrever_uso(disco):
    return "--" if disco.uso is None else f"{disco.uso:.0f}%"


def escrever_tamanho(quanto):
    gb = quanto / 1024**3
    if gb >= 1000:
        return f"{gb / 1024:.1f} TB".replace(".", ",")
    return f"{gb:.0f} GB" if gb >= 10 else f"{gb:.1f} GB".replace(".", ",")


def escrever_velocidade(quanto):
    mb = quanto / 1024**2
    return f"{mb:.0f} MB/s" if mb >= 10 or mb < 0.05 else f"{mb:.1f} MB/s".replace(".", ",")
