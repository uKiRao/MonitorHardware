"""Acompanha um jogo por alguns minutos e descobre o que acontecia no PC na hora das travadas."""
import bisect
import collections
import ctypes
import json
import re
import statistics
import struct
import threading
import time
from typing import NamedTuple

import psutil

import config
import fps
import jogando
import placa
import quedas
from processos import NUCLEOS, LeitorDeProcessos

ARQUIVO = config.ARQUIVO.parent / "travamentos.json"
GUARDAR = 20
DURACAO = 180  # segundos de jogo
MINIMO = 20
A_CADA = 0.5  # segundos entre uma medida e outra
TRAVADA = 40  # milésimos: menos que isso quase não dá para notar
VEZES = 2.5  # quanto o quadro precisa demorar a mais que os vizinhos
PAUSA = 5000  # mais que isso é carregamento ou jogo parado, não travada
POUCAS = 4  # com menos travadas que isso, não dá para ter certeza de nada
DO_WINDOWS = {"system", "registry", "memory compression", "dwm.exe", "csrss.exe", "audiodg.exe", "secure system", "sistema", "desconhecido"}
APELIDOS = {
    "msmpeng.exe": "o antivírus do Windows", "tiworker.exe": "o Windows Update", "trustedinstaller.exe": "o Windows Update",
    "searchindexer.exe": "a pesquisa do Windows", "compattelrunner.exe": "a telemetria do Windows", "steam.exe": "a Steam",
}
CONTADORES = {
    "nucleos": r"\Processor Information(*)\% Processor Time",
    "ritmo": r"\Processor Information(_Total)\% Processor Performance",
    "dpc": r"\Processor Information(_Total)\% DPC Time",
    "paginas": r"\Memory\Pages Input/sec",
    "parado": r"\PhysicalDisk(*)\% Idle Time",
    "espera": r"\PhysicalDisk(*)\Avg. Disk sec/Transfer",
    "video": r"\GPU Adapter Memory(*)\Dedicated Usage",
    "motores": r"\GPU Engine(*)\Utilization Percentage",
}


class Momento(NamedTuple):
    """Como o PC estava em um pedacinho de tempo. Tudo em %, a não ser quando avisado."""
    inicio: float
    fim: float
    cpu: float
    nucleo: float  # o núcleo mais ocupado
    cpu_jogo: float
    outro_cpu: tuple  # (programa, quanto): o que mais usa, fora o jogo
    gpu: float
    gpu_jogo: float
    outro_gpu: tuple
    ram: float
    paginas: float  # pedaços de memória buscados no disco, por segundo
    video: float  # memória da placa, ou None
    disco: float
    disco_do_jogo: bool  # se o disco mais ocupado é o do jogo
    espera: float  # milésimos que o disco leva para responder
    outro_disco: tuple  # (programa, MB por segundo)
    dpc: float  # tempo do processador preso em drivers
    ritmo: float  # velocidade do processador
    quente: tuple  # (peça, temperatura) no limite, ou None


# ----- Medir -----
class Contadores:
    """Vários contadores do Windows em um pedido só."""

    def __init__(self, caminhos):
        self.consulta, self.contadores = ctypes.c_void_p(), dict.fromkeys(caminhos)
        placa.pdh.PdhOpenQueryW(None, None, ctypes.byref(self.consulta))
        for nome, caminho in caminhos.items():
            contador = ctypes.c_void_p()
            if placa.pdh.PdhAddEnglishCounterW(self.consulta, caminho, None, ctypes.byref(contador)) == 0:
                self.contadores[nome] = contador
        placa.pdh.PdhCollectQueryData(self.consulta)

    def ler(self):
        """{nome: {parte: valor}}. O que o PC não tiver vem vazio."""
        placa.pdh.PdhCollectQueryData(self.consulta)
        return {nome: self.ler_um(contador) for nome, contador in self.contadores.items()}

    def ler_um(self, contador):
        if contador is None:
            return {}
        tamanho, quantos = ctypes.c_ulong(0), ctypes.c_ulong(0)
        pedido = (contador, placa.FORMATO_DECIMAL, ctypes.byref(tamanho), ctypes.byref(quantos))
        placa.pdh.PdhGetFormattedCounterArrayW(*pedido, None)
        memoria = ctypes.create_string_buffer(max(tamanho.value, 1))
        if not tamanho.value or placa.pdh.PdhGetFormattedCounterArrayW(*pedido, memoria) != 0:
            return {}
        itens = ctypes.cast(memoria, ctypes.POINTER(placa.Item))
        return {itens[i].nome: itens[i].valor.numero for i in range(quantos.value) if itens[i].valor.situacao in (0, 1)}

    def fechar(self):
        placa.pdh.PdhCloseQuery(self.consulta)


class LeitorDetalhado(LeitorDeProcessos):
    def ler_tudo(self):
        """{(processo, quando abriu): (nome, tempo de processador, bytes lidos e gravados)}"""
        achados, posicao = {}, 0
        if not self.pedir_ao_windows():
            return achados
        while True:
            proximo, = struct.unpack_from("<I", self.memoria, posicao)
            criado, usuario, sistema, tamanho = struct.unpack_from("<qqqH", self.memoria, posicao + 32)
            endereco, = struct.unpack_from("<Q", self.memoria, posicao + 64)
            numero, = struct.unpack_from("<Q", self.memoria, posicao + 80)
            lidos, gravados = struct.unpack_from("<qq", self.memoria, posicao + 232)
            if numero != 0:
                achados[numero, criado] = ctypes.wstring_at(endereco, tamanho // 2) if endereco else "Sistema", usuario + sistema, lidos + gravados
            if proximo == 0:
                return achados
            posicao += proximo


class Coletor:
    """Mede o PC em separado, sem atrapalhar a janela nem o jogo."""

    def __init__(self, numero, programa, temperaturas, video_total):
        self.numero, self.programa, self.temperaturas, self.video_total = numero, programa, temperaturas, video_total
        self.letra = letra_do_disco(numero)
        self.momentos = []
        self.quadros = []  # (hora em que apareceu, quantos milésimos demorou)
        self.na_frente = False  # se a pessoa está mesmo no jogo
        self.acabar = threading.Event()
        self.trabalho = threading.Thread(target=self.medir, daemon=True)
        self.trabalho.start()

    def terminar(self):
        self.acabar.set()
        self.trabalho.join(3)

    def tempo(self):
        """Quantos segundos de jogo já foram medidos."""
        return len(self.momentos) * A_CADA

    def chegaram(self, horas):
        """Os horários dos quadros do jogo, em ordem."""
        self.quadros += [(b, (b - a) * 1000) for a, b in zip(horas, horas[1:]) if 0 < (b - a) * 1000 < PAUSA]

    def medir(self):
        contadores, leitor = Contadores(CONTADORES), LeitorDetalhado()
        antes, hora = leitor.ler_tudo(), time.time()
        try:
            while not self.acabar.wait(A_CADA):
                na_frente = self.na_frente
                lidos, agora, fim = contadores.ler(), leitor.ler_tudo(), time.time()
                if na_frente and fim > hora:
                    self.momentos.append(self.juntar(hora, fim, lidos, antes, agora))
                antes, hora = agora, fim
        finally:
            contadores.fechar()

    def juntar(self, inicio, fim, lidos, antes, agora):
        meu = psutil.Process().pid
        cpu, disco, nomes = collections.Counter(), collections.Counter(), {}
        for chave, (nome, tempo, bytes_) in agora.items():
            nomes[chave[0]] = nome
            _, tempo_antes, bytes_antes = antes.get(chave, (nome, tempo, bytes_))
            cpu[nome] += (tempo - tempo_antes) / 100_000 / (fim - inicio) / NUCLEOS
            disco[nome] += (bytes_ - bytes_antes) / 1e6 / (fim - inicio)
        gpu, motores = collections.Counter(), collections.Counter()
        for texto, uso in lidos["motores"].items():
            partes = re.match(r"pid_(\d+)_(.+)", texto)
            if partes and uso > 0:
                motores[partes[2]] += uso
                nome = nomes.get(int(partes[1]), "Desconhecido")
                gpu[nome] = max(gpu[nome], min(uso, 100))
        fora = DO_WINDOWS | {self.programa.lower(), nomes.get(meu, "").lower()}

        def outro(contas):
            return max(((n, round(v, 1)) for n, v in contas.items() if n.lower() not in fora), key=lambda par: par[1], default=("", 0))

        nucleos = [v for nome, v in lidos["nucleos"].items() if "_Total" not in nome]
        discos = {nome: 100 - parado for nome, parado in lidos["parado"].items() if nome != "_Total"}
        ocupado = max(discos, key=discos.get, default="")
        quentes = [(t.nome, t.valor) for t in self.temperaturas.lista if t.valor is not None and t.valor >= quedas.limite_perigoso(t.chave)]
        return Momento(
            inicio, fim, lidos["nucleos"].get("_Total", sum(nucleos) / max(1, len(nucleos))), max(nucleos, default=0), cpu[self.programa], outro(cpu),
            min(max(motores.values(), default=0), 100), gpu[self.programa], outro(gpu), psutil.virtual_memory().percent, sum(lidos["paginas"].values()),
            max(lidos["video"].values(), default=0) / self.video_total * 100 if self.video_total else None,
            max(discos.get(ocupado, 0), 0), bool(self.letra) and self.letra in ocupado, max((lidos["espera"].get(nome, 0) * 1000 for nome in discos), default=0),
            outro(disco), sum(lidos["dpc"].values()), sum(lidos["ritmo"].values()), max(quentes, key=lambda par: par[1], default=None),
        )


# ----- Achar as travadas -----
class Travada(NamedTuple):
    inicio: float
    fim: float
    demora: float  # milésimos do pior quadro


def achar(quadros):
    """Quadros que demoraram bem mais que os vizinhos. Os que vêm colados contam como uma travada só."""
    demoras, achadas = [demora for _, demora in quadros], []
    for bloco in range(0, len(quadros), 60):
        normal = statistics.median(demoras[max(0, bloco - 60):bloco + 120])
        for hora, demora in quadros[bloco:bloco + 60]:
            if demora < max(TRAVADA, VEZES * normal):
                continue
            inicio = hora - demora / 1000
            if achadas and inicio - achadas[-1].fim < 0.25:
                achadas[-1] = Travada(achadas[-1].inicio, hora, max(achadas[-1].demora, demora))
            else:
                achadas.append(Travada(inicio, hora, demora))
    return achadas


# ----- Procurar a causa -----
def apelido(programa):
    return APELIDOS.get(programa.lower(), re.sub(r"\.exe$", "", programa, flags=re.IGNORECASE))


def mais_comum(pares):
    """O programa que mais aparece em [(programa, quanto), ...] e quanto ele usou em média."""
    soma = collections.Counter()
    for nome, quanto in pares:
        soma[nome] += quanto
    nome = max(soma, key=soma.get, default="")
    valores = [quanto for outro, quanto in pares if outro == nome]
    return apelido(nome), round(sum(valores) / len(valores)) if valores else 0


def media(valores):
    valores = [v for v in valores if v is not None]
    return round(sum(valores) / len(valores)) if valores else 0


def causa(titulo, certeza, texto, dica):
    return {"titulo": titulo, "certeza": certeza, "texto": texto, "dica": dica}


def suspeitos(normal_cpu):
    """(nome, como reconhecer, se vale quando acontece o tempo todo)"""
    return [
        ("memoria", lambda m: m.ram >= 94 or m.ram >= 88 and m.paginas >= 150, True),
        ("calor", lambda m: m.quente is not None, True),
        ("programa", lambda m: m.outro_cpu[1] >= 25 or m.outro_cpu[1] >= 10 and m.cpu >= 80, True),
        ("programa_gpu", lambda m: m.outro_gpu[1] >= 15 and m.gpu >= 90, True),
        ("processador", lambda m: m.cpu >= 93 or m.nucleo >= 97 and m.gpu < 80, True),
        ("video", lambda m: m.video is not None and m.video >= 95, True),
        ("disco", lambda m: m.disco >= 90 or m.espera >= 50, True),
        ("driver", lambda m: m.dpc >= 8, False),
        ("efeitos", lambda m: m.cpu_jogo >= normal_cpu + 20, False),
    ]


def fechar(programa, conselho):
    """O antivírus e as partes do Windows não são para fechar."""
    if programa in APELIDOS.values() and programa != "a Steam":
        return "Deixe essa tarefa terminar antes de jogar. Ela costuma parar sozinha depois de alguns minutos."
    return conselho


NO_HD = "Jogo instalado em um HD", "O HD é lento para carregar o mapa enquanto você joga.", "Mova o jogo para um SSD. Na Steam: botão direito no jogo, Propriedades, Arquivos instalados, Mover."


def explicar(nome, ms, no_hd):
    """(título, o que foi visto, o que fazer). ms são os momentos das travadas em que a causa apareceu."""
    if nome == "memoria":
        return "Falta de memória RAM", f"A RAM estava {media(m.ram for m in ms)}% cheia. Sem espaço, o Windows usa o disco, que é muito mais lento.", "Feche navegador e outros programas antes de jogar. Se acontecer sempre, o PC precisa de mais RAM."
    if nome == "calor":
        peca, graus = max((m.quente for m in ms), key=lambda par: par[1])
        return "Calor demais", f"{peca} chegou a {graus:.0f}°C. Nessa temperatura a peça fica mais lenta para se proteger.", "Limpe a poeira, melhore a ventilação e confira a pasta térmica."
    if nome == "programa":
        quem, quanto = mais_comum([m.outro_cpu for m in ms])
        return "Outro programa pesando", f"Na hora das travadas, {quem} usava {quanto}% do processador.", fechar(quem, "Feche esse programa antes de jogar, ou deixe a tarefa dele para outra hora.")
    if nome == "programa_gpu":
        quem, quanto = mais_comum([m.outro_gpu for m in ms])
        return "Outro programa usando a placa", f"A placa de vídeo estava no limite e {quem} usava {quanto}% dela.", "Feche esse programa, ou diminua a qualidade da transmissão ou do vídeo."
    if nome == "processador":
        return "Processador no limite", f"O processador estava em {media(m.cpu for m in ms)}% e a placa de vídeo em {media(m.gpu for m in ms)}%.", "Limite o FPS e diminua multidão, sombras e distância de visão, que pesam no processador."
    if nome == "video":
        return "Memória da placa cheia", f"A memória da placa de vídeo estava {media(m.video for m in ms)}% cheia.", "Diminua a qualidade das texturas e a resolução."
    if nome == "disco":
        quem, quanto = mais_comum([m.outro_disco for m in ms])
        texto = f"O disco estava {media(m.disco for m in ms)}% ocupado, levando até {max(m.espera for m in ms):.0f} milésimos para responder."
        if quanto >= 20:
            return "Disco sobrecarregado", f"{texto} Ao mesmo tempo, {quem} lia ou gravava {quanto} MB por segundo.", fechar(quem, "Pause downloads e feche esse programa enquanto joga.")
        if no_hd and sum(m.disco_do_jogo for m in ms) * 2 > len(ms):
            return NO_HD[0], f"{texto} {NO_HD[1]}", NO_HD[2]
        return "Disco sobrecarregado", texto, "Pause downloads e atualizações, e deixe espaço livre no disco."
    if nome == "driver":
        return "Driver segurando o processador", f"Drivers ocuparam {media(m.dpc for m in ms)}% do processador nas travadas. O normal é quase zero.", "Atualize os drivers de vídeo, rede e som, e teste sem aparelhos USB que não usa."
    return "O jogo montando efeitos", f"O próprio jogo passou a usar {media(m.cpu_jogo for m in ms)}% do processador nas travadas. É comum ao entrar em lugares novos.", "Costuma diminuir depois de jogar um pouco. Se o jogo tiver a opção de preparar os shaders, deixe terminar."


def separar(travadas, momentos):
    """([os momentos de cada travada], [os momentos sem travada])"""
    fins = [m.fim for m in momentos]
    grupos, usados = [], set()
    for t in travadas:
        perto = []
        for i in range(bisect.bisect_left(fins, t.inicio - 0.1), len(momentos)):
            if momentos[i].inicio > t.fim + 0.1:
                break
            perto.append(momentos[i])
            usados.add(i)
        if perto:
            grupos.append(perto)
    return grupos, [m for i, m in enumerate(momentos) if i not in usados]


def ficou_esperando(grupos, calmos):
    """Se o processador e a placa trabalharam menos nas travadas: o jogo estava parado, esperando dados."""
    if not grupos or not calmos:
        return False
    nas_travadas = [m for grupo in grupos for m in grupo]
    return all(statistics.median(map(quanto, nas_travadas)) <= 0.75 * statistics.median(map(quanto, calmos)) for quanto in (lambda m: m.gpu_jogo, lambda m: m.cpu_jogo))


def procurar_causas(grupos, calmos, no_hd=False):
    """Compara como o PC estava nas travadas com como estava no resto do tempo."""
    if not grupos:
        return []
    poucas = len(grupos) < POUCAS
    normal_cpu = statistics.median([m.cpu_jogo for m in calmos or [m for grupo in grupos for m in grupo]])
    esperando = ficou_esperando(grupos, calmos)
    achadas = []
    for nome, reconhecer, vale_sempre in suspeitos(normal_cpu):
        dentro = sum(any(map(reconhecer, grupo)) for grupo in grupos) / len(grupos)
        fora = sum(map(reconhecer, calmos)) / len(calmos) if calmos else 0
        so_na_travada = dentro - fora >= 0.25 and dentro >= 2 * fora
        # O que acontece o tempo todo não explica por que travou naquela hora, mas ainda atrapalha.
        if dentro < 0.3 or not so_na_travada and not (vale_sempre and dentro >= 0.5):
            continue
        if nome == "processador" and fora < 0.4:
            continue  # um pico só na travada é o jogo carregando algo, que está logo abaixo
        pontos = dentro * (1 if so_na_travada else 0.75)
        if nome == "efeitos":
            pontos *= 0.8  # se outra coisa também explica, ela vem antes
        if nome == "disco" and (no_hd or esperando):
            pontos += 0.3
        provavel = pontos >= 0.55 and not poucas and (nome != "video" or so_na_travada)
        ms = [m for grupo in grupos for m in grupo if reconhecer(m)]
        titulo, texto, dica = explicar(nome, ms, no_hd)
        vezes = sum(any(map(reconhecer, grupo)) for grupo in grupos)
        achadas.append((provavel, pontos, nome, causa(titulo, "Provável" if provavel else "Possível", f"{texto} Apareceu em {vezes} de {len(grupos)} travadas.", dica)))
    if no_hd and not any(nome == "disco" for _, _, nome, _ in achadas):
        titulo, texto, dica = NO_HD
        if esperando:
            texto += " Nas travadas, o processador e a placa ficaram quase parados, esperando dados."
        achadas.append((esperando and not poucas, 0.6 if esperando else 0.3, "disco", causa(titulo, "Provável" if esperando and not poucas else "Possível", texto, dica)))
    achadas.sort(key=lambda item: item[:2], reverse=True)
    return [item for *_, item in achadas[:3]]


# ----- O resultado -----
def analisar(quadros, momentos, jogo, inicio, duracao, no_hd=False):
    travadas = achar(quadros)
    grupos, calmos = separar(travadas, momentos)
    causas = procurar_causas(grupos, calmos, no_hd)
    fps_medio, _ = fps.resumir(collections.Counter(max(1, round(demora * 100)) for _, demora in quadros))
    minutos = max(duracao / 60, 0.1)
    if not travadas:
        titulo, texto = "Nenhuma travada", "O jogo rodou liso enquanto o app olhava. Analise de novo quando ele estiver travando."
        if momentos and media(m.gpu for m in momentos) >= 95:
            texto += " A placa de vídeo está no limite: para ter mais FPS, diminua os gráficos."
    else:
        titulo = causas[0]["titulo"] if causas and causas[0]["certeza"] == "Provável" else "Travadas encontradas"
        texto = f"{len(travadas)} {'travada' if len(travadas) == 1 else 'travadas'} em {escrever_tempo(duracao)}. A pior congelou o jogo por {escrever_demora(max(t.demora for t in travadas))}."
        if len(travadas) < POUCAS:
            texto += " São poucas para ter certeza da causa."
        if momentos and (not causas or causas[0]["certeza"] != "Provável"):
            if ficou_esperando(grupos, calmos):
                causas.append(causa("O jogo esperando alguma coisa", "Possível", "Nas travadas, o processador e a placa ficaram quase parados, esperando dados do disco ou do servidor do jogo.", "Se o jogo for online, teste em outro horário e com cabo de rede. Se não for, confira os arquivos do jogo."))
            else:
                causas.append(causa("O próprio jogo", "Possível", "Memória, disco, temperatura e outros programas não explicam a maioria das travadas.", "Atualize o jogo e o driver de vídeo, confira os arquivos do jogo e teste sem mods."))
    por_segundo = {}
    for hora, demora in quadros:
        segundo = int(hora - inicio)
        por_segundo[segundo] = max(por_segundo.get(segundo, 0), round(demora))
    return {
        "tipo": "travadas", "id": int(inicio), "hora": int(inicio), "jogo": jogo, "titulo": titulo, "texto": texto, "duracao": round(duracao),
        "travadas": len(travadas), "por_minuto": round(len(travadas) / minutos, 1), "pior": round(max((t.demora for t in travadas), default=0)),
        "fps": None if fps_medio is None else round(fps_medio),
        "causas": causas, "medidas": [medir_media([m for grupo in grupos for m in grupo]), medir_media(calmos)], "no_hd": no_hd, "grafico": sorted(por_segundo.items()),
    }


def medir_media(ms):
    """O que vai no texto copiado, para dar para entender um resultado estranho."""
    if not ms:
        return None
    return {
        "processador": media(m.cpu for m in ms), "jogo no processador": media(m.cpu_jogo for m in ms), "placa": media(m.gpu for m in ms), "RAM": media(m.ram for m in ms),
        "memória da placa": media(m.video for m in ms), "disco": media(m.disco for m in ms), "resposta do disco (ms)": media(m.espera for m in ms), "leitura de memória no disco": media(m.paginas for m in ms), "drivers": media(m.dpc for m in ms),
    }


def escrever_tempo(segundos):
    return f"{round(segundos)} segundos" if segundos < 90 else f"{round(segundos / 60)} minutos"


def escrever_demora(milesimos):
    return f"{milesimos / 1000:.1f} segundos".replace(".", ",") if milesimos >= 1000 else f"{milesimos:.0f} milésimos de segundo"


def letra_do_disco(numero):
    try:
        return psutil.Process(numero).exe()[:2].upper()
    except (psutil.Error, OSError):
        return ""


def perguntar_ao_disco(letra, pergunta, tamanho):
    """Devolve a resposta do disco em bytes, ou vazio se ele não souber responder."""
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.CreateFileW.restype = ctypes.c_void_p
    disco = ctypes.c_void_p(kernel32.CreateFileW(f"\\\\.\\{letra}", 0, 3, None, 3, 0, None))
    pedido, resposta, lidos = struct.pack("<II4x", pergunta, 0), ctypes.create_string_buffer(tamanho), ctypes.c_ulong()
    deu = kernel32.DeviceIoControl(disco, 0x2D1400, pedido, 12, resposta, tamanho, ctypes.byref(lidos), None)
    kernel32.CloseHandle(disco)
    return resposta.raw[:lidos.value] if deu else b""


def e_hd(letra):
    """Se o disco é do tipo que gira, ou None se ele não disser."""
    resposta = perguntar_ao_disco(letra, 7, 12)
    return bool(resposta[8]) if len(resposta) > 8 else None


# ----- O botão Analisar -----
class Analise:
    """Espera um jogo, mede por alguns minutos e entrega o resultado."""

    def __init__(self, recados, temperaturas, video_total, ao_comecar, ao_terminar):
        self.recados, self.temperaturas, self.video_total = recados, temperaturas, video_total
        self.ao_comecar, self.ao_terminar = ao_comecar, ao_terminar
        self.estado = None  # None, "esperando", "analisando" ou "concluindo"
        self.coletor = None
        self.nome = ""
        vistos = config.ler().get("jogos_vistos")
        self.vistos = [nome for nome in vistos if isinstance(nome, str)] if isinstance(vistos, list) else []

    def comecar(self):
        self.estado = "esperando"

    def vigiar(self, jogo):
        """Chamado a cada leitura. jogo = (número do processo, nome do programa) ou None."""
        if jogo is not None and jogo[1] not in self.vistos:
            self.vistos = [*self.vistos, jogo[1]][-50:]  # ajuda a reconhecer o jogo se ele fechar sozinho
            config.salvar({"jogos_vistos": self.vistos})
        if self.estado == "esperando" and jogo is not None and jogando.programa_na_frente() == jogo[0]:
            self.nome = jogando.nome_do_jogo(*jogo)
            self.coletor = Coletor(*jogo, self.temperaturas, self.video_total)
            self.estado = "analisando"
            self.ao_comecar(self.nome)
        elif self.estado == "analisando":
            if jogo is None or jogo[0] != self.coletor.numero:
                self.terminar(fechou=True)
            elif self.coletor.tempo() >= DURACAO:
                self.terminar()

    def ver_quadros(self, numero, na_frente, horas):
        """Só vale com o jogo na frente: minimizado, ele desenha menos de propósito."""
        if self.estado == "analisando":
            no_jogo = numero == na_frente == self.coletor.numero
            if no_jogo and self.coletor.na_frente:
                self.coletor.chegaram(horas)
            self.coletor.na_frente = no_jogo

    def terminar(self, fechou=False):
        coletor, nome, self.coletor = self.coletor, self.nome, None
        if self.estado != "analisando":
            self.estado = None
            return
        self.estado = "concluindo"

        def fazer():
            resultado = None
            try:
                coletor.terminar()
                if coletor.tempo() >= MINIMO and len(coletor.quadros) >= 100:
                    resultado = analisar(coletor.quadros, coletor.momentos, nome, coletor.momentos[0].inicio, coletor.tempo(), e_hd(coletor.letra))
                    guardar(resultado)
            finally:
                self.recados.put(lambda: self.entregar(resultado, fechou))

        threading.Thread(target=fazer, daemon=True).start()

    def entregar(self, resultado, fechou):
        self.estado = None
        self.ao_terminar(resultado, fechou)


# ----- Guardar -----
def ler_guardadas():
    try:
        dados = json.loads(ARQUIVO.read_text(encoding="utf-8"))
        return [r for r in dados if isinstance(r, dict) and {"tipo", "id", "hora", "jogo", "titulo", "texto", "travadas", "por_minuto", "pior", "fps", "causas", "grafico"} <= r.keys()]
    except (OSError, ValueError, TypeError):
        return []


def guardar(resultado):
    try:
        ARQUIVO.parent.mkdir(parents=True, exist_ok=True)
        temporario = ARQUIVO.with_suffix(".tmp")
        temporario.write_text(json.dumps([resultado, *ler_guardadas()][:GUARDAR], ensure_ascii=False), encoding="utf-8")
        temporario.replace(ARQUIVO)
    except OSError:
        pass  # disco cheio ou sem permissão
