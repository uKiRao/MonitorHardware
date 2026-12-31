"""Grava o resumo de cada partida: FPS, temperaturas e uso do PC."""
import collections
import json
import time

import config
import fps
import jogando

PASTA = config.ARQUIVO.parent / "partidas"
MINIMO = 60  # segundos: menos que isso não vira resumo
SALVAR_A_CADA = 60  # assim, se o PC cair no meio, quase nada se perde
GUARDAR = 50
PONTOS = 240  # no gráfico
CAMPOS = {"id", "jogo", "duracao", "fps", "fps_baixo", "temperaturas", "usos", "grafico"}


class Partida:
    def __init__(self, numero, programa):
        self.numero, self.programa = numero, programa
        self.nome = jogando.nome_do_jogo(numero, programa)
        self.inicio = time.time()
        self.duracao, self.salva_em = 0, 0
        self.antes = time.monotonic()
        self.tempos = collections.Counter()  # quantos quadros levaram cada tempo, em centésimos de milésimo
        self.novos = []  # quadros que chegaram desde a última leitura
        self.temperaturas = {}  # sensor: [nome, soma, quantas, maior]
        self.usos = [[0, 0], [0, 0], [0, 0]]  # soma e quantas: processador, placa e RAM
        self.pontos = []  # (segundos, processador, placa, FPS)

    def quadros(self, tempos):
        self.novos += tempos
        self.tempos.update(max(1, round(tempo * 100)) for tempo in tempos)

    def ler(self, temperaturas, usos):
        agora = time.monotonic()
        self.duracao += min(agora - self.antes, 10)  # se o PC dormiu no meio, esse tempo não conta
        self.antes = agora
        for t in temperaturas.lista:
            if t.valor is not None and "#" not in t.chave:
                item = self.temperaturas.setdefault(t.chave, [t.nome, 0, 0, 0])
                item[1:] = item[1] + t.valor, item[2] + 1, max(item[3], t.valor)
        for soma, uso in zip(self.usos, usos):
            if uso is not None:
                soma[0] += uso
                soma[1] += 1
        principais = [temperaturas.principal(tipo) for tipo in ("cpu", "gpu")]
        self.principais = [None if t is None else t.chave for t in principais]
        media = 1000 * len(self.novos) / sum(self.novos) if self.novos else None
        self.novos = []
        self.pontos.append((self.duracao, *(None if t is None else t.valor for t in principais), media))

    def resumo(self):
        def media(valores):
            valores = [v for v in valores if v is not None]
            return round(sum(valores) / len(valores), 1) if valores else None

        juntar = -(-len(self.pontos) // PONTOS) or 1
        grupos = [self.pontos[i:i + juntar] for i in range(0, len(self.pontos), juntar)]
        fps_medio, fps_baixo = fps.resumir(self.tempos)
        return {
            "id": int(self.inicio), "jogo": self.nome, "duracao": round(self.duracao),
            "fps": None if fps_medio is None else round(fps_medio), "fps_baixo": None if fps_baixo is None else round(fps_baixo),
            # [nome, média, máxima, de qual peça é a principal]
            "temperaturas": [[nome, round(soma / quantas), round(maior), {self.principais[0]: "cpu", self.principais[1]: "gpu"}.get(chave)] for chave, (nome, soma, quantas, maior) in self.temperaturas.items()],
            "usos": [round(soma / quantas) if quantas else None for soma, quantas in self.usos],
            "grafico": [[round(grupo[-1][0]), *(media(coluna) for coluna in list(zip(*grupo))[1:])] for grupo in grupos],
        }


class Gravador:
    """Com o botão Gravar ligado, cada jogo aberto vira um resumo quando fecha."""

    def __init__(self, ao_comecar, ao_salvar):
        self.ao_comecar, self.ao_salvar = ao_comecar, ao_salvar
        self.ligado = config.ler().get("gravar_partidas") is True
        self.atual = None

    def mudar(self, ligado):
        self.ligado = ligado
        config.salvar({"gravar_partidas": ligado})
        if not ligado:
            self.terminar()

    def vigiar(self, jogo, temperaturas, usos):
        """jogo = (número do processo, nome do programa) ou None."""
        if not self.ligado:
            return
        if self.atual is not None and jogo != (self.atual.numero, self.atual.programa):
            self.terminar()
        if jogo is None:
            return
        if self.atual is None:
            self.atual = Partida(*jogo)
            self.ao_comecar(self.atual)
            return
        self.atual.ler(temperaturas, usos)
        if self.atual.duracao >= max(MINIMO, self.atual.salva_em + SALVAR_A_CADA):
            self.atual.salva_em = self.atual.duracao
            salvar(self.atual.resumo())

    def terminar(self):
        partida, self.atual = self.atual, None
        if partida is not None and partida.duracao >= MINIMO:
            resumo = partida.resumo()
            salvar(resumo)
            self.ao_salvar(resumo)


# ----- Arquivos -----
def salvar(resumo):
    try:
        PASTA.mkdir(parents=True, exist_ok=True)
        arquivo = PASTA / f"{resumo['id']}.json"
        temporario = arquivo.with_suffix(".tmp")
        temporario.write_text(json.dumps(resumo, ensure_ascii=False), encoding="utf-8")
        temporario.replace(arquivo)
    except OSError:
        pass  # disco cheio ou sem permissão


def ler_todas():
    """Os resumos guardados, do mais novo para o mais velho. Passando do limite, os mais velhos saem."""
    todas = []
    try:
        arquivos = sorted((a for a in PASTA.glob("*.json") if a.stem.isdigit()), key=lambda a: int(a.stem), reverse=True)
        for velho in arquivos[GUARDAR:]:
            velho.unlink(missing_ok=True)
    except OSError:
        return []
    for arquivo in arquivos[:GUARDAR]:
        try:
            dados = json.loads(arquivo.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(dados, dict) and CAMPOS <= dados.keys():
            todas.append(dados)
    return todas


def apagar(resumo):
    try:
        (PASTA / f"{resumo['id']}.json").unlink(missing_ok=True)
    except OSError:
        pass


# ----- Textos -----
def escrever_tempo(segundos):
    horas, minutos = divmod(round(segundos) // 60, 60)
    return f"{horas}h {minutos:02d}min" if horas else f"{minutos} min"


def em_texto(r):
    partes = [f"{r['jogo']} em {time.strftime('%d/%m/%Y às %H:%M', time.localtime(r['id']))}, {escrever_tempo(r['duracao'])}"]
    if r["fps"] is not None:
        partes.append(f"FPS: {r['fps']} em média, {r['fps_baixo']} no 1% mais lento")
    if r["temperaturas"]:
        partes.append("Temperaturas (média / máxima):")
        partes += [f"  {nome}: {media}°C / {maior}°C" for nome, media, maior, _ in r["temperaturas"]]
    usos = [f"{nome} {uso}%" for nome, uso in zip(("processador", "placa de vídeo", "RAM"), r["usos"]) if uso is not None]
    if usos:
        partes.append("Uso médio: " + ", ".join(usos))
    return "\n".join(partes)
