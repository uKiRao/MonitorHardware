"""Lê no registro do Windows por que os jogos fecharam sozinhos."""
import collections
import os
import re
import time

import config
import quedas
from travadas import causa

DIAS = 30
PERTO = 60  # segundos entre o crash e outro aviso do Windows para um explicar o outro
FONTES = [("Application Error", "EventID=1000"), ("Application Hang", "EventID=1002")]
DO_SISTEMA = [
    ("Display", "EventID=4101"),  # driver de vídeo travou
    ("Microsoft-Windows-Resource-Exhaustion-Detector", "EventID=2004"),  # acabou a memória
    ("Microsoft-Windows-WHEA-Logger", "(Level=1 or Level=2)"),  # erro grave de hardware
]
PASTAS_DE_JOGOS = re.compile(r"\\steamapps\\common\\([^\\]+)|\\(?:Epic Games|XboxGames|Riot Games|EA Games|Origin Games|GOG Games|GOG Galaxy\\Games|Ubisoft Game Launcher\\games)\\([^\\]+)", re.IGNORECASE)
AJUDANTES = re.compile(r"crash|report|launcher|setup|install|helper|redist|easyanticheat|beservice", re.IGNORECASE)  # vêm junto do jogo, mas não são ele
PASTAS_COMUNS = {"bin", "binaries", "win64", "win32", "x64", "x86", "game", "retail", "build", "release", "shipping"}
PASTAS_DE_PROGRAMAS = re.compile(r"\\(windows|program files|program files \(x86\)|programdata|users)\\", re.IGNORECASE)
DO_WINDOWS = re.compile(r"^.:\\windows\\", re.IGNORECASE)
PECAS_DE_JOGO = re.compile(r"^(steam_api|eossdk|bink2|unityplayer|oo2core|nvngx_dlss|sl\.interposer|amd_fidelityfx|libxess|galaxy64?\.dll|physx|fmod|xinput1_)", re.IGNORECASE)

# De quem é a parte que falhou
MODS = re.compile(r"\\(mods?|modengine[^\\]*|bepinex|reframework|plugins|scripts)\\", re.IGNORECASE)
VIDEO = re.compile(r"^(ati|amdx|amdvlk|amd_|nvwgf|nvd3d|nvoglv|nvgpucomp|nvlddmkm|nvcuda|igd|igc|igxe|vulkan)", re.IGNORECASE)
DIRECTX = re.compile(r"^(d3d|dxgi|dxcore)", re.IGNORECASE)
SOBREPOSICAO = re.compile(r"overlay|discord|rtss|reshade|specialk|obs-|graphics-hook|fraps", re.IGNORECASE)
ANTITRAPACA = re.compile(r"easyanticheat|^eac|^beclient|battleye|vgk|gameguard", re.IGNORECASE)
WINDOWS = re.compile(r"^(ntdll|kernelbase|kernel32|ucrtbase|vcruntime|msvcp|msvcr|user32|win32u|combase|unknown)", re.IGNORECASE)
SEM_MEMORIA = {0xC0000017, 0xE0000008, 0x8007000E, 0xC000012D}
SEM_PLACA = {0x887A0005, 0x887A0006, 0x887A0007, 0x887A0020}

EXPLICACOES = {
    "memoria": ("Faltou memória", "O Windows ficou sem memória quando o jogo fechou.", "Feche outros programas antes de jogar e deixe espaço livre no disco C:."),
    "hardware": ("Erro de hardware", "O Windows anotou um erro grave em uma peça na mesma hora.", "Desfaça overclock e confira temperaturas e fonte."),
    "video": ("Driver da placa de vídeo", "A falha aconteceu no driver da placa de vídeo.", "Atualize o driver no site da AMD, NVIDIA ou Intel. Se já está no mais novo, teste o anterior. Desfaça overclock da placa."),
    "sobreposicao": ("Programa por cima do jogo", "A falha aconteceu em um programa que desenha por cima do jogo.", "Desligue a sobreposição do Discord, da Steam e de outros programas, e teste de novo."),
    "antitrapaca": ("Sistema antitrapaça", "A falha aconteceu no sistema antitrapaça do jogo.", "Confira os arquivos do jogo e reinstale o antitrapaça, que fica na pasta dele."),
    "mod": ("Mod com problema", "A falha aconteceu em um mod ou em algo que ele carrega.", "Atualize ou tire esse mod. Eles costumam parar de funcionar quando o jogo atualiza."),
    "jogo": ("Erro do próprio jogo", "A falha aconteceu dentro do próprio jogo.", "Confira os arquivos do jogo na loja, atualize o jogo e teste sem mods."),
    "parou": ("O jogo parou de responder", "O jogo congelou e o Windows o fechou, ou você fechou.", "Clique em Analisar e jogue, para ver o que acontece com o PC antes de congelar."),
    "windows": ("Causa não identificada", "O Windows não soube dizer de onde veio a falha. Quase sempre é do jogo, de um mod ou de um driver.", "Confira os arquivos do jogo, atualize o driver de vídeo e teste sem mods e sobreposições."),
    "outra": ("Uma parte do jogo falhou", "A falha aconteceu em um arquivo carregado pelo jogo.", "Confira os arquivos do jogo na loja e teste sem mods."),
}


def nome_do_jogo(caminho, programa, vistos):
    """O nome da pasta do jogo, ou None se não for um jogo."""
    if AJUDANTES.search(programa):
        return None
    pasta = PASTAS_DE_JOGOS.search(caminho)
    if pasta:
        return pasta[1] or pasta[2]
    if programa.lower() not in vistos and not parece_jogo(caminho):
        return None
    partes = caminho.split("\\")[1:-1]
    while partes and partes[-1].lower() in PASTAS_COMUNS:
        partes.pop()
    return partes[-1] if partes else re.sub(r"\.exe$", "", programa, flags=re.IGNORECASE)


def parece_jogo(caminho):
    """Fora das pastas das lojas, vale o que está junto do programa. Se a pasta já foi apagada, vale o lugar dela."""
    pasta = os.path.dirname(caminho)
    if DO_WINDOWS.search(caminho):
        return False
    try:
        return any(PECAS_DE_JOGO.search(arquivo) for arquivo in os.listdir(pasta))
    except OSError:
        return bool(caminho) and not PASTAS_DE_PROGRAMAS.search(caminho)


def e_mod(crash):
    """A parte que falhou não é do jogo nem do Windows, ou está em uma pasta de mods."""
    parte, pasta = crash["parte_em"].lower(), os.path.dirname(crash["caminho"]).lower()
    return bool(parte) and (MODS.search(parte) is not None or not parte.startswith(pasta) and "\\windows\\" not in parte and "\\program files" not in parte)


def entender(evento):
    """O que interessa em um aviso do Windows. Os antigos vêm sem nome nos campos, mas na mesma ordem."""
    dados = list(evento["dados"].values()) + [""] * 12
    if evento["numero"] == 1002:
        return {"hora": evento["hora"], "programa": dados[0], "caminho": dados[5], "parou": True, "parte": "", "parte_em": "", "codigo": 0, "ponto": ""}
    return {"hora": evento["hora"], "programa": dados[0], "caminho": dados[10], "parou": False, "parte": dados[3], "parte_em": dados[11], "codigo": quedas.numero("0x" + dados[6].removeprefix("0x")), "ponto": dados[7]}


def tipo(crash, avisos):
    perto = {a["fonte"] for a in avisos if abs(a["hora"] - crash["hora"]) <= PERTO}
    parte = crash["parte"]
    if "Microsoft-Windows-WHEA-Logger" in perto:
        return "hardware"
    if "Microsoft-Windows-Resource-Exhaustion-Detector" in perto or crash["codigo"] in SEM_MEMORIA:
        return "memoria"
    if "Display" in perto or crash["codigo"] in SEM_PLACA or VIDEO.search(parte) or DIRECTX.search(parte):
        return "video"
    if crash["parou"]:
        return "parou"
    if SOBREPOSICAO.search(parte):
        return "sobreposicao"
    if ANTITRAPACA.search(parte):
        return "antitrapaca"
    if parte.lower() == crash["programa"].lower():
        return "jogo"
    if parte.lower() == "unknown":  # o Windows não soube dizer
        return "windows"
    if e_mod(crash):
        return "mod"
    return "windows" if WINDOWS.search(parte) else "outra"


def montar(crashes, avisos, vistos=()):
    """Um relatório para cada jogo, do que fechou por último para o mais antigo."""
    por_jogo = {}
    for crash in crashes:
        jogo = nome_do_jogo(crash["caminho"], crash["programa"], vistos)
        if jogo:
            por_jogo.setdefault(jogo, []).append(crash)
    relatorios = []
    for jogo, lista in por_jogo.items():
        lista.sort(key=lambda c: c["hora"], reverse=True)
        tipos = collections.defaultdict(list)
        for crash in lista:
            tipos[tipo(crash, avisos)].append(crash)
        causas = []
        for nome, casos in sorted(tipos.items(), key=lambda par: len(par[1]), reverse=True):
            titulo, texto, dica = EXPLICACOES[nome]
            certeza = "Possível" if nome in ("windows", "outra", "parou") else "Provável"
            partes = sorted({c["parte"] for c in casos if c["parte"].lower() not in ("", "unknown")} - {c["programa"] for c in casos})
            if partes:
                texto += f" Arquivo: {', '.join(partes[:3])}."
            if len(lista) > 1:
                texto += f" Aconteceu em {len(casos)} de {len(lista)} vezes."
            if nome == "jogo" and len(casos) > 1:
                iguais = collections.Counter(c["ponto"] for c in casos).most_common(1)[0][1]
                if iguais > 1:
                    texto += f" Em {iguais} delas foi exatamente no mesmo ponto, o que indica defeito do jogo ou arquivo estragado."
                else:
                    texto += " Cada vez foi em um ponto diferente, o que também pode ser RAM com defeito ou overclock."
            if nome == "jogo" and "mod" in tipos:
                texto += " Como esse jogo está com mods, eles também são suspeitos."
            causas.append(causa(titulo, certeza, texto, dica))
        relatorios.append({
            "tipo": "crash", "id": f"crash {jogo}", "hora": lista[0]["hora"], "jogo": jogo, "titulo": "Fechou sozinho" if not lista[0]["parou"] else "Parou de responder",
            "texto": f"{len(lista)} {'vez' if len(lista) == 1 else 'vezes'} nos últimos {DIAS} dias.", "horas": [c["hora"] for c in lista], "causas": causas,
        })
    return sorted(relatorios, key=lambda r: r["hora"], reverse=True)


def ler():
    vistos = config.ler().get("jogos_vistos")
    vistos = {nome.lower() for nome in vistos if isinstance(nome, str)} if isinstance(vistos, list) else ()
    crashes = [entender(e) for e in quedas.ler_eventos("Application", FONTES, DIAS)]
    return montar(crashes, quedas.ler_eventos("System", DO_SISTEMA, DIAS) if crashes else [], vistos)


def quando(relatorio):
    horas = [time.strftime("%d/%m às %H:%M", time.localtime(hora)) for hora in relatorio["horas"]]
    return ", ".join(horas[:4]) + (f" e mais {len(horas) - 4}" if len(horas) > 4 else "")
