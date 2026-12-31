"""Mede o FPS dos jogos pelos avisos de quadro que o próprio Windows dá, sem mexer no jogo."""
import ctypes
import struct
import threading
import uuid
from ctypes import wintypes

advapi32 = ctypes.WinDLL("advapi32")
SESSAO = "MonitorHardware_FPS"
JA_EXISTE = 183
SEGUNDO = 10_000_000  # os horários vêm em pedacinhos de 100 nanossegundos
DE_1601_A_1970 = 11_644_473_600  # o Windows conta os segundos desde 1601
PAUSA = SEGUNDO  # mais de um segundo sem quadro é carregamento ou jogo minimizado, não FPS baixo

# Quem avisa: (código, filtro, números dos avisos de "quadro pronto")
DXGI = uuid.UUID("ca11c036-0102-4a2d-a6ad-f03cfed5d3c9")  # DirectX 10, 11 e 12
D3D9 = uuid.UUID("783aca0a-790e-4d7f-8451-aa850511c6b9")  # DirectX 9
NUCLEO = uuid.UUID("802ec45a-1e99-4b83-9920-87c98277ba9d")  # todos, inclusive Vulkan e OpenGL
AVISOS = [(DXGI, 0x2, [42, 55]), (D3D9, 0x2, [1]), (NUCLEO, 0x8000000, [184])]
FONTES = {codigo.bytes_le: i for i, (codigo, *_) in enumerate(AVISOS)}


# ----- Os formatos que o Windows pede -----
class Propriedades(ctypes.Structure):
    _fields_ = [
        ("tamanho", wintypes.ULONG), ("_1", wintypes.ULONG), ("_2", ctypes.c_ulonglong), ("_3", ctypes.c_longlong), ("codigo", ctypes.c_ubyte * 16),
        ("relogio", wintypes.ULONG), ("opcoes", wintypes.ULONG), ("kb_por_bloco", wintypes.ULONG), ("minimo", wintypes.ULONG), ("maximo", wintypes.ULONG),
        ("_4", wintypes.ULONG), ("modo", wintypes.ULONG), ("entrega", wintypes.ULONG), ("_5", wintypes.ULONG * 8), ("_6", ctypes.c_void_p),
        ("lugar_do_arquivo", wintypes.ULONG), ("lugar_do_nome", wintypes.ULONG), ("nome", ctypes.c_wchar * 256),
    ]


class Filtro(ctypes.Structure):
    _fields_ = [("dados", ctypes.c_ulonglong), ("tamanho", wintypes.ULONG), ("tipo", wintypes.ULONG)]


class Pedido(ctypes.Structure):
    _fields_ = [("versao", wintypes.ULONG), ("_1", wintypes.ULONG), ("_2", wintypes.ULONG), ("origem", ctypes.c_ubyte * 16), ("filtros", ctypes.POINTER(Filtro)), ("quantos", wintypes.ULONG)]


AO_AVISAR = ctypes.WINFUNCTYPE(None, ctypes.c_void_p)


class Escuta(ctypes.Structure):
    _fields_ = [
        ("arquivo", ctypes.c_wchar_p), ("nome", ctypes.c_wchar_p), ("_1", ctypes.c_longlong), ("_2", wintypes.ULONG), ("modo", wintypes.ULONG),
        ("_3", ctypes.c_ubyte * 88), ("_4", ctypes.c_ulonglong * 35), ("_5", ctypes.c_void_p), ("_6", wintypes.ULONG * 3), ("ao_avisar", AO_AVISAR),
        ("_7", wintypes.ULONG), ("_8", ctypes.c_void_p),
    ]


advapi32.StartTraceW.argtypes = [ctypes.POINTER(ctypes.c_ulonglong), ctypes.c_wchar_p, ctypes.POINTER(Propriedades)]
advapi32.ControlTraceW.argtypes = [ctypes.c_ulonglong, ctypes.c_wchar_p, ctypes.POINTER(Propriedades), wintypes.ULONG]
advapi32.EnableTraceEx2.argtypes = [ctypes.c_ulonglong, ctypes.c_void_p, wintypes.ULONG, ctypes.c_ubyte, ctypes.c_ulonglong, ctypes.c_ulonglong, wintypes.ULONG, ctypes.POINTER(Pedido)]
advapi32.OpenTraceW.argtypes = [ctypes.POINTER(Escuta)]
advapi32.OpenTraceW.restype = ctypes.c_ulonglong
advapi32.ProcessTrace.argtypes = [ctypes.POINTER(ctypes.c_ulonglong), wintypes.ULONG, ctypes.c_void_p, ctypes.c_void_p]
advapi32.CloseTrace.argtypes = [ctypes.c_ulonglong]


def propriedades():
    p = Propriedades()
    p.tamanho = ctypes.sizeof(p)
    p.relogio = 1  # o relógio mais preciso
    p.opcoes = 0x20000
    p.kb_por_bloco, p.minimo, p.maximo = 64, 8, 32
    p.modo = 0x100 | 0x10  # na hora, com a entrega contada em milésimos
    p.entrega = 250
    p.lugar_do_nome = Propriedades.nome.offset
    return p


class MedidorDeFps:
    def __init__(self):
        self.ligado = False
        self.quadros = []  # os quadros que chegaram: (processo, fonte, tela do jogo, horário)
        self.ultimos = {}  # o último quadro da leitura anterior
        self.horas = []  # quando cada quadro da última leitura apareceu, em segundos
        self.receber = AO_AVISAR(self.chegou)  # precisa ficar guardado enquanto o Windows usa

    # ----- Ligar e desligar -----
    def ligar(self):
        """Diz se deu certo. Sem permissão, o app só fica sem o FPS."""
        if self.ligado:
            return True
        sessao = ctypes.c_ulonglong()
        erro = advapi32.StartTraceW(ctypes.byref(sessao), SESSAO, ctypes.byref(propriedades()))
        if erro == JA_EXISTE:  # sobrou da última vez, se o app foi fechado à força
            self.parar_sessao()
            erro = advapi32.StartTraceW(ctypes.byref(sessao), SESSAO, ctypes.byref(propriedades()))
        if erro != 0:
            return False
        for codigo, filtro, numeros in AVISOS:
            # Pede só os avisos de quadro: os outros são milhares por segundo.
            lista = ctypes.create_string_buffer(struct.pack(f"<BBH{len(numeros)}H", 1, 0, len(numeros), *numeros))
            escolha = Filtro(ctypes.addressof(lista), len(lista) - 1, 0x80000200)
            pedido = Pedido(versao=2, filtros=ctypes.pointer(escolha), quantos=1)
            advapi32.EnableTraceEx2(sessao, codigo.bytes_le, 1, 5, filtro, 0, 0, ctypes.byref(pedido))
        escuta = Escuta(nome=SESSAO, modo=0x100 | 0x10000000, ao_avisar=self.receber)
        self.aberta = ctypes.c_ulonglong(advapi32.OpenTraceW(ctypes.byref(escuta)))
        if self.aberta.value == 0xFFFFFFFFFFFFFFFF:
            self.parar_sessao()
            return False
        self.quadros, self.ultimos = [], {}
        self.ligado = True
        threading.Thread(target=lambda: advapi32.ProcessTrace(ctypes.byref(self.aberta), 1, None, None), daemon=True).start()
        return True

    def parar_sessao(self):
        advapi32.ControlTraceW(0, SESSAO, ctypes.byref(propriedades()), 1)

    def desligar(self):
        if self.ligado:
            self.ligado = False
            self.parar_sessao()
            advapi32.CloseTrace(self.aberta)

    # ----- Roda em separado, uma vez para cada quadro -----
    def chegou(self, aviso):
        processo, hora, codigo = struct.unpack("<12xIq16s", ctypes.string_at(aviso, 40))
        fonte = FONTES.get(codigo)
        if fonte is None:
            return
        tela = 0
        if fonte == 0:
            dados = ctypes.c_void_p.from_address(aviso + 96).value
            if dados and ctypes.c_ushort.from_address(aviso + 86).value >= 12:
                tela, opcoes = struct.unpack("<QI", ctypes.string_at(dados, 12))
                if opcoes & 1:
                    return  # é só um teste do jogo, não um quadro
        self.quadros.append((processo, fonte, tela, hora))  # um passo só: a leitura nunca pega pela metade

    # ----- Ler -----
    def ler(self, processo):
        """Devolve (FPS, [tempo de cada quadro em milésimos]) desde a última leitura, ou (None, [])."""
        quadros, self.quadros, self.horas = self.quadros, [], []
        separados = {}
        for dono, fonte, tela, hora in quadros:
            if dono == processo:
                separados.setdefault((dono, fonte, tela), []).append(hora)
        do_jogo = list(separados.items())
        ultimos, self.ultimos = self.ultimos, {chave: max(horas) for chave, horas in do_jogo}
        if not do_jogo:
            self.ultimos = {chave: hora for chave, hora in ultimos.items() if chave[0] == processo}
            return None, []
        # Um jogo pode ter mais de uma janela: vale a que mais desenha. O aviso do núcleo soma todas,
        # então só entra quando os outros não contam quase nada, como em jogos Vulkan e OpenGL.
        diretos = [par for par in do_jogo if par[0][1] != 2]
        nucleo = [par for par in do_jogo if par[0][1] == 2]
        chave, horas = max(diretos or nucleo, key=lambda par: len(par[1]))
        if nucleo and len(horas) < len(nucleo[0][1]) / 4:
            chave, horas = nucleo[0]
        horas = sorted(horas)
        if chave in ultimos:
            horas.insert(0, ultimos[chave])
        self.horas = [hora / SEGUNDO - DE_1601_A_1970 for hora in horas]
        tempos = [(b - a) / 10_000 for a, b in zip(horas, horas[1:]) if 0 < b - a < PAUSA]
        return (1000 * len(tempos) / sum(tempos) if tempos else None), tempos


def resumir(tempos):
    """(FPS médio, FPS do 1% mais lento). Recebe um Counter {tempo do quadro em centésimos de milésimo: quantas vezes}."""
    total = sum(tempos.values())
    if not total:
        return None, None
    media = 100_000 * total / sum(tempo * vezes for tempo, vezes in tempos.items())
    faltam = max(1, total // 100)
    for tempo in sorted(tempos, reverse=True):
        faltam -= tempos[tempo]
        if faltam <= 0:
            return media, 100_000 / tempo
