"""Grava os últimos minutos no disco, como a caixa-preta de um avião, para sobreviver se o PC cair."""
import json
import os
import queue
import threading
import time

import config

PASTA = config.ARQUIVO.parent / "caixa-preta"
POR_ARQUIVO = 300  # leituras: a cada 10 minutos começa outro arquivo e o mais antigo some


class Gravador:
    """São dois arquivos em rodízio, então sempre existem pelo menos os últimos 10 minutos."""

    def __init__(self):
        self.fila = queue.Queue()
        self.sensores = None
        self.quantas = 0
        self.arquivo = None
        try:
            PASTA.mkdir(parents=True, exist_ok=True)
            # O que sobrou da última vez fica guardado para ser analisado.
            for nome in ("anterior", "atual"):
                antigo = PASTA / f"{nome}.jsonl"
                guardado = PASTA / f"ultima-{nome}.jsonl"
                guardado.unlink(missing_ok=True)
                if antigo.exists():
                    antigo.replace(guardado)
        except OSError:
            pass
        # Gravar pode demorar se o disco estiver ocupado, então não pode ser junto com a janela.
        self.trabalho = threading.Thread(target=self.escrever, daemon=True)
        self.trabalho.start()

    def guardar(self, lista, uso_cpu, uso_gpu, ram, programas_cpu, programas_gpu):
        sensores = [[t.chave, t.nome, t.curto, t.tipo] for t in lista]
        if sensores != self.sensores:
            self.sensores = sensores
            self.fila.put({"sensores": sensores})
        self.fila.put([
            round(time.time(), 1), [None if t.valor is None else round(t.valor, 1) for t in lista], round(uso_cpu), None if uso_gpu is None else round(uso_gpu), round(ram),
            [[nome, round(uso)] for nome, uso in programas_cpu[:4]], [[nome, round(uso)] for nome, uso in programas_gpu[:4]],
        ])

    def terminar(self):
        """O app fechou do jeito certo: não foi queda."""
        self.fila.put({"fim": True})
        self.fila.put(None)
        self.trabalho.join(3)

    # ----- Daqui para baixo roda em separado -----
    def escrever(self):
        cabecalho = None
        while (item := self.fila.get()) is not None:
            if isinstance(item, dict) and "sensores" in item:
                cabecalho = item
            try:
                if self.arquivo is None or self.quantas >= POR_ARQUIVO:
                    self.trocar_arquivo()
                    if cabecalho is not None and item is not cabecalho:
                        self.linha(cabecalho)
                self.linha(item)
                self.quantas += 1
                if self.quantas % 2 == 0 or isinstance(item, dict):
                    self.arquivo.flush()
                    os.fsync(self.arquivo.fileno())  # obriga o Windows a gravar agora, sem deixar para depois
            except OSError:
                self.fechar_arquivo()  # disco cheio ou sem permissão: tenta de novo na próxima leitura
        self.fechar_arquivo()

    def linha(self, item):
        self.arquivo.write(json.dumps(item, ensure_ascii=False, separators=(",", ":")) + "\n")

    def trocar_arquivo(self):
        self.fechar_arquivo()
        if (PASTA / "atual.jsonl").exists():
            (PASTA / "atual.jsonl").replace(PASTA / "anterior.jsonl")
        self.arquivo = open(PASTA / "atual.jsonl", "w", encoding="utf-8")
        self.quantas = 0

    def fechar_arquivo(self):
        try:
            if self.arquivo is not None:
                self.arquivo.close()
        except OSError:
            pass
        self.arquivo = None


def ler_ultima():
    """O que estava gravado da última vez: {"fim": fechou certo?, "nomes": {...}, "momentos": [...]}."""
    fim, nomes, momentos, sensores = False, {}, [], []
    for nome in ("anterior", "atual"):
        try:
            texto = (PASTA / f"ultima-{nome}.jsonl").read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for linha in texto.split("\n"):
            try:
                item = json.loads(linha)
                if isinstance(item, dict):
                    fim = "fim" in item
                    if "sensores" in item:
                        sensores = [chave for chave, *_ in item["sensores"]]
                        nomes.update({chave: resto for chave, *resto in item["sensores"]})
                else:
                    hora, valores, *resto = item
                    momentos.append((float(hora), {c: v for c, v in zip(sensores, valores) if v is not None}, *resto))
            except (ValueError, TypeError):
                continue  # se a energia caiu no meio da gravação, a última linha vem pela metade
    return {"fim": fim, "nomes": nomes, "momentos": momentos}
