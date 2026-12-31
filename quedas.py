"""Descobre por que o PC desligou sozinho, juntando a caixa-preta com o que o Windows anotou."""
import calendar
import json
import os
import re
import struct
import subprocess
import time
import xml.etree.ElementTree as ET

import config

ARQUIVO = config.ARQUIVO.parent / "desligamentos.json"
DIAS = 60
GUARDAR = 20
MINUTOS = 10  # quanto do gráfico guardar
SEM_JANELA = 0x08000000
XML = "{http://schemas.microsoft.com/win/2004/08/events/event}"

# O que interessa no registro do Windows: (de quem é o aviso, quais números)
FONTES = [
    ("Microsoft-Windows-Kernel-Power", "(EventID=41 or EventID=86 or EventID=87 or EventID=88)"),  # caiu sem avisar, calor crítico
    ("EventLog", "EventID=6008"),  # a que horas caiu
    ("Microsoft-Windows-WER-SystemErrorReporting", "EventID=1001"),  # tela azul
    ("Microsoft-Windows-WHEA-Logger", "(Level=1 or Level=2)"),  # erro grave de hardware
    ("Display", "EventID=4101"),  # driver de vídeo travou
    ("User32", "EventID=1074"),  # reiniciado por um programa
]
ATUALIZACAO = ("mousocoreworker.exe", "usoclient.exe", "wuauclt.exe", "musnotification.exe")

ERROS = {
    0x124: ("WHEA_UNCORRECTABLE_ERROR", "É um erro do próprio hardware: processador, overclock ou energia."),
    0x101: ("CLOCK_WATCHDOG_TIMEOUT", "Um núcleo do processador parou de responder. Costuma ser overclock ou energia."),
    0x116: ("VIDEO_TDR_FAILURE", "A placa de vídeo ou o driver dela parou de responder."),
    0x117: ("VIDEO_TDR_TIMEOUT_DETECTED", "A placa de vídeo ou o driver dela parou de responder."),
    0x119: ("VIDEO_SCHEDULER_INTERNAL_ERROR", "Problema na placa de vídeo ou no driver dela."),
    0x1A: ("MEMORY_MANAGEMENT", "O principal suspeito é a memória RAM."),
    0x50: ("PAGE_FAULT_IN_NONPAGED_AREA", "Os suspeitos são a memória RAM ou um driver."),
    0x7A: ("KERNEL_DATA_INPAGE_ERROR", "Os suspeitos são o SSD ou HD e o cabo dele."),
    0x154: ("UNEXPECTED_STORE_EXCEPTION", "Os suspeitos são o SSD ou HD e a memória RAM."),
    0xEF: ("CRITICAL_PROCESS_DIED", "Uma parte essencial do Windows parou. Pode ser arquivo corrompido ou o SSD."),
    0x133: ("DPC_WATCHDOG_VIOLATION", "Um driver demorou demais para responder."),
    0x9F: ("DRIVER_POWER_STATE_FAILURE", "Um driver falhou ao dormir ou acordar o PC."),
    0xD1: ("DRIVER_IRQL_NOT_LESS_OR_EQUAL", "O principal suspeito é um driver."),
    0x0A: ("IRQL_NOT_LESS_OR_EQUAL", "Os suspeitos são um driver ou a memória RAM."),
    0x3B: ("SYSTEM_SERVICE_EXCEPTION", "O principal suspeito é um driver."),
    0x7E: ("SYSTEM_THREAD_EXCEPTION_NOT_HANDLED", "O principal suspeito é um driver."),
}


# ----- Perguntar ao Windows -----
def hora_do_windows(texto):
    return calendar.timegm(time.strptime(texto[:19], "%Y-%m-%dT%H:%M:%S"))


def ler_eventos(registro="System", fontes=FONTES, dias=DIAS):
    """[{"fonte", "numero", "hora", "dados", "binario"}, ...] dos últimos dias."""
    desde = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(time.time() - dias * 86400))
    filtros = " or ".join(f"(Provider[@Name='{nome}'] and {numeros})" for nome, numeros in fontes)
    programa = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "wevtutil.exe")
    pedido = [programa, "qe", registro, f"/q:*[System[({filtros}) and TimeCreated[@SystemTime>='{desde}']]]", "/f:xml", "/rd:true", "/c:300", "/uni:true"]
    resposta = subprocess.run(pedido, capture_output=True, creationflags=SEM_JANELA, timeout=60)
    return entender(resposta.stdout.decode("utf-16", errors="replace").lstrip("\ufeff"))


def entender(texto):
    eventos = []
    for pedaco in re.findall(r"<Event .*?</Event>", texto, re.DOTALL):
        try:
            evento = ET.fromstring(pedaco)
            sistema = evento.find(XML + "System")
            itens = evento.findall(f"{XML}EventData/{XML}Data")
            eventos.append({
                "fonte": sistema.find(XML + "Provider").get("Name"),
                "numero": int(sistema.find(XML + "EventID").text),
                "hora": hora_do_windows(sistema.find(XML + "TimeCreated").get("SystemTime")),
                "dados": {item.get("Name") or str(i): item.text or "" for i, item in enumerate(itens)},
                "binario": evento.findtext(f"{XML}EventData/{XML}Binary") or "",
            })
        except (ET.ParseError, AttributeError, ValueError, TypeError):
            continue
    return eventos


# ----- Juntar as pistas -----
def numero(texto):
    try:
        return int(texto, 0)
    except (TypeError, ValueError):
        return 0


def hora_da_queda(evento):
    """O aviso 6008 traz a última hora em que o Windows estava vivo, escondida na parte binária."""
    try:
        ano, mes, _, dia, hora, minuto, segundo, _ = struct.unpack_from("<8H", bytes.fromhex(evento["binario"]), 16)
        return calendar.timegm((ano, mes, dia, hora, minuto, segundo))
    except (struct.error, ValueError):
        return None


def limite_perigoso(chave):
    """A partir de quantos graus a peça costuma se proteger."""
    nome = chave.lower()
    if nome.startswith("cpu"):
        return 95
    return 105 if re.search("hot ?spot|memory|junction", nome) else 90


def aviso_da(queda, eventos):
    """O aviso 6008 que pertence a essa queda."""
    return next((e for e in eventos if e["numero"] == 6008 and -60 <= e["hora"] - queda["hora"] <= 600), None)


def ler_completo():
    """O Windows só anota a hora da queda alguns segundos depois de ligar, então espera um pouco por ela."""
    for _ in range(10):
        eventos = ler_eventos()
        if not any(e["numero"] == 41 and time.time() - e["hora"] < 600 and not aviso_da(e, eventos) for e in eventos):
            break
        time.sleep(3)
    return eventos


def montar(eventos, gravacao):
    """Um relatório para cada vez que o PC desligou sozinho."""
    relatorios = []
    caidas = sorted((e for e in eventos if e["numero"] == 41), key=lambda e: e["hora"], reverse=True)
    momentos = [] if gravacao["fim"] else gravacao["momentos"]
    for evento in caidas:
        ligou = evento["hora"]
        aviso = aviso_da(evento, eventos)
        caiu = hora_da_queda(aviso) if aviso else None
        antes = []
        # A gravação é da última vez que o app abriu, então só pode ser de uma queda.
        if momentos and momentos[-1][0] < ligou and (caiu is None or momentos[-1][0] > caiu - 900):
            antes = [m for m in momentos if m[0] > momentos[-1][0] - MINUTOS * 60]
            caiu = momentos[-1][0]
            momentos = []
        perto = lambda e: (caiu or ligou) - 600 <= e["hora"] <= ligou + 1800
        relatorios.append(explicar(evento, [e for e in eventos if e is not evento and perto(e)], caiu or ligou, antes, gravacao["nomes"]))
    for evento in eventos:
        programa = next(iter(evento["dados"].values()), "").split(" (")[0].split("\\")[-1]
        if evento["numero"] == 1074 and programa.lower() in ATUALIZACAO:
            relatorios.append(relatorio(evento["hora"], evento["hora"], "Atualização do Windows", "O Windows Update reiniciou o PC para instalar uma atualização. Não é defeito.", [], {}))
    return sorted(relatorios, key=lambda r: r["hora"], reverse=True)


def explicar(evento, perto, caiu, antes, nomes):
    dados = evento["dados"]
    numeros = {e["numero"] for e in perto if e["fonte"] == "Microsoft-Windows-Kernel-Power"}
    fontes = {e["fonte"] for e in perto}
    codigo = numero(dados.get("BugcheckCode"))
    if not codigo:
        azul = next((e for e in perto if e["numero"] == 1001), None)
        achado = re.match(r"0x[0-9a-fA-F]+", next(iter(azul["dados"].values()), "")) if azul else None
        codigo = numero(achado[0]) if achado else 0

    # As temperaturas do último minuto, que são as que contam
    quentes = {}
    for _, temperaturas, *_ in [m for m in antes if m[0] > caiu - 60]:
        for chave, valor in temperaturas.items():
            if valor >= limite_perigoso(chave):
                quentes[chave] = max(valor, quentes.get(chave, 0))
    pior = max(quentes, key=lambda c: quentes[c] - limite_perigoso(c), default=None)
    calor = f"{nomes[pior][0]} chegou a {quentes[pior]:.0f}°C no último minuto." if pior else ""
    esforco = max((max(m[2], m[3] or 0) for m in antes if m[0] > caiu - 60), default=0)

    if codigo:
        nome, dica = ERROS.get(codigo, ("", "Pesquise esse código para saber mais."))
        titulo, texto = "Tela azul", f"O Windows parou com o erro 0x{codigo:X}{f' ({nome})' if nome else ''}. {dica}"
    elif numeros & {86, 87, 88}:
        titulo, texto = "Desligou por calor", "O próprio Windows anotou que o PC passou do limite de temperatura."
    elif "Microsoft-Windows-WHEA-Logger" in fontes or numero(dados.get("WHEABootErrorCount")):
        titulo, texto = "Erro de hardware", "O Windows anotou um erro grave em uma peça. As causas mais comuns são overclock, fonte ou peça com defeito."
    elif numero(dados.get("PowerButtonTimestamp")) or dados.get("LongPowerButtonPressDetected") == "true":
        titulo, texto = "Desligado no botão", "O botão de ligar foi apertado. Se foi porque a tela congelou, o problema é o travamento, não a energia."
    elif numero(dados.get("SleepInProgress")):
        titulo, texto = "Caiu enquanto dormia", "O PC ficou sem energia ou travou no modo de suspensão."
    elif pior:
        titulo, texto = "Provável calor", "O PC apagou de repente e estava quente demais. As peças desligam sozinhas para se proteger."
    elif antes and esforco >= 80:
        titulo, texto = "Apagou no esforço", f"O PC apagou de repente com {esforco}% de uso e temperaturas normais. O principal suspeito é a fonte, mas queda de luz dá o mesmo resultado."
    elif antes:
        titulo, texto = "Apagou de repente", "As temperaturas estavam normais e o PC estava tranquilo. Os suspeitos são queda de luz, tomada, fonte ou o botão de reiniciar."
    else:
        titulo, texto = "Apagou de repente", "O Windows não teve tempo de anotar o motivo. Pode ser queda de luz, fonte, calor ou o botão de reiniciar."
    if calor:
        texto += " " + calor
    if "Display" in fontes:
        texto += " O driver da placa de vídeo travou pouco antes."
    return relatorio(evento["hora"], caiu, titulo, texto, antes, nomes)


def relatorio(codigo, hora, titulo, texto, antes, nomes):
    principais = {}
    for chave, (_, _, tipo) in nomes.items():
        principais.setdefault(tipo, chave)  # a primeira de cada peça é a mais importante
    temperaturas = []
    for chave, (nome, curto, _) in nomes.items():
        valores = [m[1][chave] for m in antes if chave in m[1]]
        if valores and "#" not in chave:  # núcleo por núcleo seria coisa demais
            temperaturas.append([nome, valores[-1], max(valores), max(valores) >= limite_perigoso(chave)])
    ultimo = antes[-1] if antes else None
    return {
        "id": codigo, "hora": hora, "titulo": titulo, "texto": texto, "gravado": bool(antes), "temperaturas": temperaturas,
        "grafico": [[round(m[0] - hora), m[1].get(principais.get("cpu")), m[1].get(principais.get("gpu"))] for m in antes],
        "uso": [ultimo[2], ultimo[3], ultimo[4]] if ultimo else None,
        "programas_cpu": ultimo[5] if ultimo else [], "programas_gpu": ultimo[6] if ultimo else [],
    }


# ----- Guardar os relatórios -----
def ler_guardados():
    try:
        dados = json.loads(ARQUIVO.read_text(encoding="utf-8"))
        return [r for r in dados if isinstance(r, dict) and {"id", "hora", "titulo", "texto", "gravado", "temperaturas", "grafico", "uso", "programas_cpu", "programas_gpu"} <= r.keys()]
    except (OSError, ValueError, TypeError):
        return []


def analisar(gravacao):
    """Atualiza os relatórios. Devolve (todos, os que apareceram agora e são recentes)."""
    guardados = {r["id"]: r for r in ler_guardados()}
    novos = []
    for r in montar(ler_completo(), gravacao):
        antigo = guardados.get(r["id"])
        if antigo is None and time.time() - r["id"] < 86400:
            novos.append(r)
        # Quem já tem as temperaturas não pode ser trocado por um sem elas.
        if antigo is None or r["gravado"] or not antigo["gravado"]:
            guardados[r["id"]] = r
    todos = sorted(guardados.values(), key=lambda r: r["hora"], reverse=True)[:GUARDAR]
    try:
        temporario = ARQUIVO.with_suffix(".tmp")
        temporario.write_text(json.dumps(todos, ensure_ascii=False), encoding="utf-8")
        temporario.replace(ARQUIVO)
    except OSError:
        pass
    return todos, novos


def em_texto(r):
    """O relatório para colar em uma conversa."""
    partes = [f"{r['titulo']} em {time.strftime('%d/%m/%Y às %H:%M:%S', time.localtime(r['hora']))}", r["texto"]]
    if r["temperaturas"]:
        partes.append("Temperaturas (no fim / máxima em 10 min):")
        partes += [f"  {nome}: {fim:.0f}°C / {maior:.0f}°C" for nome, fim, maior, _ in r["temperaturas"]]
    if r["uso"]:
        cpu, gpu, ram = r["uso"]
        partes.append(f"Uso: processador {cpu}%, placa de vídeo {'--' if gpu is None else gpu}%, RAM {ram}%")
    for titulo, lista in (("Usando o processador", r["programas_cpu"]), ("Usando a placa de vídeo", r["programas_gpu"])):
        if lista:
            partes.append(f"{titulo}: " + ", ".join(f"{nome} {uso}%" for nome, uso in lista))
    return "\n".join(partes)
