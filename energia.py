"""Lê e troca o plano de energia do Windows."""
import ctypes
import uuid

powrprof = ctypes.WinDLL("powrprof")
kernel32 = ctypes.WinDLL("kernel32")
kernel32.LocalFree.argtypes = [ctypes.c_void_p]

# Os três planos que já vêm no Windows
PLANOS = {
    "economia": "a1841308-3541-4fab-bc81-f71556f20b4a",
    "equilibrado": "381b4222-f694-41f0-9685-ff5bb260df2e",
    "desempenho": "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c",
}
# Muitos notebooks só têm o Equilibrado. Neles, quem muda é o "modo de energia".
NENHUM = "00000000-0000-0000-0000-000000000000"
MODOS = {
    "economia": "961cc777-2547-4f9d-8174-7d86181b8a7a",
    "equilibrado": NENHUM,
    "desempenho": "ded574b5-45a0-4f42-8737-46345c09c238",
}


def para_windows(texto):
    return (ctypes.c_ubyte * 16)(*uuid.UUID(texto).bytes_le)


def do_windows(dados):
    return str(uuid.UUID(bytes_le=bytes(dados)))


def existentes():
    planos = set()
    while len(planos) < 100:
        dados, tamanho = (ctypes.c_ubyte * 16)(), ctypes.c_ulong(16)
        if powrprof.PowerEnumerate(None, None, None, 16, len(planos), dados, ctypes.byref(tamanho)) != 0:
            break
        planos.add(do_windows(dados))
    return planos


def ler_estado():
    """Devolve [plano, modo], do jeito que o Windows está agora, ou None se não der para ler."""
    ponteiro = ctypes.POINTER(ctypes.c_ubyte * 16)()
    if powrprof.PowerGetActiveScheme(None, ctypes.byref(ponteiro)) != 0:
        return None
    plano = do_windows(ponteiro.contents)
    kernel32.LocalFree(ponteiro)
    modo = NENHUM
    try:
        dados = (ctypes.c_ubyte * 16)()
        if powrprof.PowerGetEffectiveOverlayScheme(dados) == 0:
            modo = do_windows(dados)
    except AttributeError:
        pass  # Windows antigo, sem modo de energia
    return [plano, modo]


def aplicar(estado):
    """Coloca um [plano, modo] que ler_estado() devolveu. Diz se deu certo."""
    plano, modo = estado
    if powrprof.PowerSetActiveScheme(None, para_windows(plano)) != 0:
        return False
    atual = ler_estado()
    if atual is not None and atual[1] != modo:
        try:
            return powrprof.PowerSetActiveOverlayScheme(para_windows(modo)) == 0
        except AttributeError:
            return False
    return True


def perfil_atual():
    """O nome do perfil ligado agora, ou None se for um plano que o app não conhece."""
    estado = ler_estado()
    if estado is None:
        return None
    plano, modo = estado
    if plano == PLANOS["equilibrado"]:
        return next((nome for nome, codigo in MODOS.items() if codigo == modo), "equilibrado")
    return next((nome for nome, codigo in PLANOS.items() if codigo == plano), None)


def trocar(perfil):
    if PLANOS[perfil] in existentes():
        return aplicar([PLANOS[perfil], NENHUM])
    return aplicar([PLANOS["equilibrado"], MODOS[perfil]])
