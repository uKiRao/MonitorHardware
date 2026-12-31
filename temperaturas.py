"""Lê as temperaturas do PC e guarda quais a pessoa quer ver e em que cores."""
import re

import config

PRINCIPAIS = {
    "cpu": ["CPU Package", "Core (Tctl/Tdie)", "Core (Tctl)", "Core (Tdie)", "Core Average"],
    "gpu": ["GPU Core", "GPU Hot Spot"],
}
# Nome do sensor: (nome na tela, nome curto para a sobreposição)
NOMES = {
    "CPU Package": ("Processador", "CPU"), "Core (Tctl/Tdie)": ("Processador", "CPU"), "Core (Tctl)": ("Processador", "CPU"), "Core (Tdie)": ("Processador (Tdie)", "CPU"),
    "Core Max": ("Núcleo mais quente", "CPU máx"), "Core Average": ("Média dos núcleos", "CPU média"),
    "GPU Core": ("Placa de vídeo", "GPU"), "GPU Hot Spot": ("Hotspot da placa", "Hotspot"),
    "GPU Memory": ("Memória da placa", "VRAM"), "GPU Memory Junction": ("Memória da placa", "VRAM"),
}
CORES = {"boa": "#4ade80", "media": "#fbbf24", "alta": "#f87171"}
LIMITES = {"media": 65, "alta": 80}
FOLGA = 15  # o hotspot e a memória da placa trabalham mais quentes
SEM_LEITURA = "#8b8b99"


def traduzir(original):
    if original in NOMES:
        return NOMES[original]
    nucleo = re.fullmatch(r"(?:CPU )?(P-|E-|LP-E-)?Core #(\d+)", original)
    if nucleo:
        tipo = f" {nucleo[1].strip('-')}" if nucleo[1] else ""
        return f"Núcleo{tipo} {nucleo[2]}", f"Núcleo{tipo} {nucleo[2]}"
    bloco = re.fullmatch(r"CCD(\d+) \(Tdie\)", original)
    if bloco:
        return f"Bloco {bloco[1]} (CCD)", f"CCD {bloco[1]}"
    return original, original.removeprefix("GPU ").removeprefix("CPU ")


class Temperatura:
    def __init__(self, chave, sensor, original, tipo, peca):
        self.chave, self.sensor, self.original = chave, sensor, original
        self.tipo, self.peca = tipo, peca
        self.nome, self.curto = traduzir(original)
        self.esquenta_mais = tipo == "gpu" and re.search("hot ?spot|memory|junction", original, re.IGNORECASE) is not None
        self.vez = 1  # 2 se for da segunda placa de vídeo do PC
        self.valor = None
        self.maxima = None  # desde que o app abriu

    def ler(self):
        valor = self.sensor.Value
        # Sensor sem leitura vem vazio, zerado ou com um número impossível.
        self.valor = valor if valor is not None and 0 < valor < 150 else None
        if self.valor is not None:
            self.maxima = max(self.maxima or 0, self.valor)


class Temperaturas:
    def __init__(self, sensores, placa_principal=None):
        self.sensores = sensores
        self.placa_principal = placa_principal  # em notebooks com duas placas, a mais forte
        self.lista = []
        self.leituras = 0
        self.ao_mudar_lista = []  # quem quer saber quando aparece um sensor novo
        self.ao_mudar_escolhas = []  # quem quer saber quando a pessoa troca algo
        self.ler_escolhas()
        self.procurar()

    # ----- Achar e ler os sensores -----
    def pecas(self, tipo):
        """[(número, peça), ...], com a placa de vídeo mais forte na frente."""
        achadas = [peca for peca in self.sensores.Hardware if str(peca.HardwareType).lower().startswith(tipo)]
        return sorted(enumerate(achadas), key=lambda par: tipo == "gpu" and str(par[1].Name) != self.placa_principal)

    def procurar(self):
        """Monta a lista de temperaturas. Alguns sensores só aparecem depois da primeira leitura."""
        antigas = {t.chave: t for t in self.lista}
        nova = []
        for tipo in ("cpu", "gpu"):
            for vez, (i, peca) in enumerate(self.pecas(tipo), 1):
                usados = set()
                for sensor in peca.Sensors:
                    original = str(sensor.Name)
                    if str(sensor.SensorType) != "Temperature" or "Distance" in original:
                        continue
                    chave = f"{tipo}{i}/{original}"
                    if chave in usados:
                        continue
                    usados.add(chave)
                    item = antigas.get(chave) or Temperatura(chave, sensor, original, tipo, str(peca.Name))
                    item.vez = vez
                    if vez > 1:  # segunda placa de vídeo, comum em notebook
                        item.nome, item.curto = (f"{parte} {vez}" for parte in traduzir(original))
                    nova.append(item)
        nova.sort(key=self.ordem)
        mudou = [t.chave for t in nova] != [t.chave for t in self.lista]
        self.lista = nova
        return mudou

    def ordem(self, item):
        """Primeiro o processador, depois a placa. Em cada um, os mais importantes na frente e os núcleos no fim."""
        principais = PRINCIPAIS[item.tipo]
        peso = principais.index(item.original) if item.original in principais else 20
        numero = re.search(r"#(\d+)", item.original)
        return item.tipo, item.vez, 50 + int(numero[1]) if numero else peso, item.nome

    def atualizar(self):
        self.leituras += 1
        if self.leituras <= 5 or self.leituras % 15 == 0:
            if self.procurar():
                for funcao in self.ao_mudar_lista:
                    funcao()
        for item in self.lista:
            item.ler()

    def achar(self, chave):
        return next((t for t in self.lista if t.chave == chave), None)

    def principal(self, tipo):
        """A temperatura mais importante do processador ou da placa de vídeo."""
        candidatas = [t for t in self.lista if t.tipo == tipo and t.original in PRINCIPAIS[tipo]]
        if tipo == "gpu":
            candidatas = [t for t in candidatas if t.peca == self.placa_principal] or candidatas
        com_leitura = [t for t in candidatas if t.valor is not None]
        return min(com_leitura or candidatas, key=lambda t: PRINCIPAIS[tipo].index(t.original), default=None)

    # ----- Escolhas da pessoa -----
    def ler_escolhas(self):
        dados = config.ler()
        guardado = dados.get("temperaturas")
        guardado = guardado if isinstance(guardado, dict) else {}
        self.escolhidas = {}
        for lugar in ("app", "jogo"):
            chaves = guardado.get(lugar)
            # None quer dizer "ainda não escolheu": aí valem as principais.
            self.escolhidas[lugar] = {c for c in chaves if isinstance(c, str)} if isinstance(chaves, list) else None
        self.cores = dict(CORES)
        cores = guardado.get("cores")
        for nome, cor in cores.items() if isinstance(cores, dict) else ():
            if nome in CORES and isinstance(cor, str) and re.fullmatch("#[0-9a-fA-F]{6}", cor):
                self.cores[nome] = cor
        self.limites = dict(LIMITES)
        limites = guardado.get("limites")
        if isinstance(limites, dict) and all(type(limites.get(n)) is int for n in LIMITES) and 30 <= limites["media"] < limites["alta"] <= 110:
            self.limites = {n: limites[n] for n in LIMITES}
        # Quem tinha desligado CPU ou GPU na versão 1.4 continua com elas desligadas.
        antigo = dados.get("sobreposicao")
        self.desligadas_antes = {t for t in ("cpu", "gpu") if isinstance(antigo, dict) and antigo.get(t) is False}

    def salvar(self):
        config.salvar({"temperaturas": {lugar: None if c is None else sorted(c) for lugar, c in self.escolhidas.items()} | {"cores": self.cores, "limites": self.limites}})

    def avisar_escolhas(self):
        self.salvar()
        for funcao in self.ao_mudar_escolhas:
            funcao()

    def chaves_de(self, lugar):
        if self.escolhidas[lugar] is not None:
            return self.escolhidas[lugar]
        tipos = [t for t in ("cpu", "gpu") if lugar == "app" or t not in self.desligadas_antes]
        return {t.chave for t in map(self.principal, tipos) if t is not None}

    def visiveis(self, lugar):
        chaves = self.chaves_de(lugar)
        return [t for t in self.lista if t.chave in chaves]

    def escolher(self, lugar, chave, mostrar):
        chaves = set(self.chaves_de(lugar))
        (chaves.add if mostrar else chaves.discard)(chave)
        self.escolhidas[lugar] = chaves
        self.avisar_escolhas()

    # ----- Cores -----
    def limite(self, nome, item=None):
        return self.limites[nome] + (FOLGA if item is not None and item.esquenta_mais else 0)

    def cor(self, item):
        if item is None or item.valor is None:
            return SEM_LEITURA
        if item.valor >= self.limite("alta", item):
            return self.cores["alta"]
        if item.valor >= self.limite("media", item):
            return self.cores["media"]
        return self.cores["boa"]

    def trocar_cor(self, nome, cor):
        # Preto puro é a cor "invisível" da sobreposição, então vira um preto quase igual.
        self.cores[nome] = "#010101" if cor.lower() == "#000000" else cor.lower()
        self.avisar_escolhas()

    def trocar_limite(self, nome, valor):
        """A alta fica sempre pelo menos 5 graus acima da média: uma empurra a outra."""
        self.limites[nome] = round(valor)
        if nome == "media":
            self.limites["alta"] = max(self.limites["alta"], self.limites["media"] + 5)
        else:
            self.limites["media"] = min(self.limites["media"], self.limites["alta"] - 5)

    def voltar_cores(self):
        self.cores, self.limites = dict(CORES), dict(LIMITES)
        self.avisar_escolhas()


def escrever(item):
    return "--" if item is None or item.valor is None else f"{item.valor:.0f}°C"
