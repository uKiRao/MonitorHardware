"""Avisa na tela quando o PC esquenta demais, mesmo dentro do jogo."""
import time
import tkinter as tk
import winsound

import customtkinter as ctk

import animacoes
import config
import tema
from sobreposicao import deixar_clique_passar
from temperaturas import FOLGA

NORMAL = {"ligado": True, "cpu": 90, "gpu": 85}
FAIXAS = {"cpu": ("Processador", 70, 100), "gpu": ("Placa de vídeo", 65, 100)}
SEGUIDAS = 4  # leituras quentes antes de avisar, para não reclamar de um pico rápido
ESFRIOU = 5  # quantos graus precisa cair para valer como um novo aquecimento
ESPERA, REPETE = 180, 600  # segundos entre avisos, e para lembrar se continuar quente


class Faixa:
    """Um aviso rápido no alto da tela, por cima do jogo. O mouse passa direto por ele."""

    def __init__(self, janela):
        self.janela = tk.Toplevel(janela, bg=tema.CARTAO, highlightthickness=2)
        self.janela.overrideredirect(True)
        self.janela.attributes("-topmost", True)
        self.janela.withdraw()
        self.icone = ctk.CTkLabel(self.janela, text="", fg_color=tema.CARTAO)
        self.icone.pack(side="left", padx=(16, 8), pady=12)
        self.rotulo = tema.texto(self.janela, "", 16, True, fg_color=tema.CARTAO)
        self.rotulo.pack(side="left", padx=(0, 18))
        self.sumir_depois = None
        deixar_clique_passar(self.janela)

    def mostrar(self, texto, icone, cor, segundos=4):
        if self.sumir_depois is not None:
            self.janela.after_cancel(self.sumir_depois)
        self.rotulo.configure(text=texto)
        self.icone.configure(image=tema.icone(icone, 20, cor))
        self.janela.configure(highlightbackground=cor, highlightcolor=cor)
        self.janela.update_idletasks()
        self.janela.geometry(f"+{(self.janela.winfo_screenwidth() - self.janela.winfo_reqwidth()) // 2}+48")
        self.janela.deiconify()
        self.janela.attributes("-topmost", True)
        deixar_clique_passar(self.janela)
        self.sumir_depois = self.janela.after(segundos * 1000, self.sumir)

    def sumir(self):
        self.sumir_depois = None
        self.janela.withdraw()


class AvisoDeCalor:
    def __init__(self, aba, temperaturas, faixa):
        self.temperaturas, self.faixa = temperaturas, faixa
        guardado = config.ler().get("calor")
        guardado = guardado if isinstance(guardado, dict) else {}
        self.escolhas = dict(NORMAL)
        if isinstance(guardado.get("ligado"), bool):
            self.escolhas["ligado"] = guardado["ligado"]
        for tipo, (_, menor, maior) in FAIXAS.items():
            if type(guardado.get(tipo)) is int and menor <= guardado[tipo] <= maior:
                self.escolhas[tipo] = guardado[tipo]
        self.quentes = {}  # sensor: leituras quentes seguidas
        self.avisos = {}  # tipo da peça: (hora do último aviso, já esfriou depois dele?)

        cartao = tema.cartao(aba)
        cartao.pack(fill="x", pady=(12, 0))
        topo = tema.vazio(cartao)
        topo.pack(fill="x", padx=18, pady=(14, 6))
        tema.titulo(topo, "Aviso de calor", "aviso").pack(side="left")
        tema.botao(topo, "Ver como fica", self.exemplo, width=110, height=30).pack(side="right")
        self.chave = tema.chave(cartao, "Avisar quando esquentar demais", self.mudar)
        self.chave.pack(anchor="w", padx=18, pady=(4, 10))
        if self.escolhas["ligado"]:
            self.chave.select()
        self.textos = {}
        for tipo, (nome, menor, maior) in FAIXAS.items():
            linha = tema.vazio(cartao)
            linha.pack(fill="x", padx=18, pady=(0, 10))
            self.textos[tipo] = tema.texto(linha, "", 13, width=170, anchor="w")
            self.textos[tipo].pack(side="left")
            barra = tema.barra(linha, menor, maior, lambda valor, tipo=tipo: self.mudar_limite(tipo, valor))
            barra.set(self.escolhas[tipo])
            barra.pack(side="left", fill="x", expand=True)
            barra.bind("<ButtonRelease-1>", lambda evento: self.salvar())
            self.escrever(tipo)

    def escrever(self, tipo):
        self.textos[tipo].configure(text=f"{FAIXAS[tipo][0]}: {self.escolhas[tipo]}°C")

    def salvar(self):
        config.salvar({"calor": self.escolhas})

    def mudar(self):
        self.escolhas["ligado"] = bool(self.chave.get())
        self.quentes, self.avisos = {}, {}
        self.salvar()

    def mudar_limite(self, tipo, valor):
        self.escolhas[tipo] = round(valor)
        self.escrever(tipo)

    def exemplo(self):
        self.avisar("Placa de vídeo", 95)

    def avisar(self, nome, valor):
        self.faixa.mostrar(f"{nome} em {valor:.0f}°C", "aviso", tema.VERMELHO, 7)
        try:
            winsound.PlaySound("SystemExclamation", winsound.SND_ALIAS | winsound.SND_ASYNC)
        except RuntimeError:
            pass  # PC sem som

    # ----- A cada leitura -----
    def vigiar(self):
        if not self.escolhas["ligado"]:
            return
        for tipo in FAIXAS:
            principal = self.temperaturas.principal(tipo)
            itens = [t for t in self.temperaturas.lista if t.tipo == tipo and (t is principal or t.esquenta_mais and t.vez == 1)]
            self.conferir(tipo, [(t, t.valor - self.escolhas[tipo] - (FOLGA if t.esquenta_mais else 0)) for t in itens if t.valor is not None])

    def conferir(self, tipo, itens):
        """itens = [(temperatura, quantos graus acima do limite), ...]"""
        if not itens:
            return
        for item, passou in itens:
            self.quentes[item.chave] = self.quentes.get(item.chave, 0) + 1 if passou >= 0 else 0
        pior, passou = max(itens, key=lambda par: par[1])
        ultimo, esfriou = self.avisos.get(tipo, (None, True))
        if passou <= -ESFRIOU and not esfriou:
            esfriou = True
            self.avisos[tipo] = ultimo, True
        if self.quentes[pior.chave] < SEGUIDAS:
            return
        faz = None if ultimo is None else time.monotonic() - ultimo
        if faz is None or faz >= REPETE or esfriou and faz >= ESPERA:
            self.avisos[tipo] = time.monotonic(), False
            self.avisar(pior.nome, pior.valor)
