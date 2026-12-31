"""Aba Temperaturas: escolher quais aparecem e as cores delas."""
from tkinter import colorchooser

import customtkinter as ctk

import tema
from temperaturas import FOLGA, escrever

PRONTAS = ["#4ade80", "#2dd4bf", "#38bdf8", "#a78bfa", "#f472b6", "#fbbf24", "#fb923c", "#f87171", "#ffffff"]
FAIXAS = [("boa", "Boa"), ("media", "Média"), ("alta", "Alta")]


class AbaTemperaturas:
    def __init__(self, aba, temperaturas, ao_escolher_no_jogo):
        self.aba, self.temperaturas = aba, temperaturas
        self.ao_escolher_no_jogo = ao_escolher_no_jogo
        self.valores = {}  # chave: texto com a temperatura de agora

        self.listas = tema.vazio(aba)
        self.listas.pack(fill="x")
        self.listas.grid_columnconfigure((0, 1), weight=1, uniform="listas")
        self.criar_cores()
        temperaturas.ao_mudar_lista.append(self.montar_listas)
        self.montar_listas()

    # ----- Quais aparecem -----
    def montar_listas(self):
        for item in self.listas.winfo_children():
            item.destroy()
        self.valores = {}
        for coluna, (tipo, nome) in enumerate([("cpu", "Processador"), ("gpu", "Placa de vídeo")]):
            cartao = tema.cartao(self.listas)
            cartao.grid(row=0, column=coluna, sticky="nsew", padx=(0, 6) if coluna == 0 else (6, 0))
            topo = tema.vazio(cartao)
            topo.pack(fill="x", padx=(16, 6), pady=(12, 4))
            tema.titulo(topo, nome, tipo).pack(side="left")
            for texto in ("No jogo", "No app"):
                tema.texto(topo, texto, 12, cor=tema.CINZA, width=56).pack(side="right")
            lista = tema.rolagem(cartao, height=206)  # mostra o começo da próxima linha, para saber que tem mais
            lista.pack(fill="both", expand=True, padx=(8, 6), pady=(0, 10))
            itens = [t for t in self.temperaturas.lista if t.tipo == tipo]
            if not itens:
                tema.texto(lista, "Nenhum sensor encontrado.", 13, cor=tema.CINZA).pack(anchor="w", padx=8, pady=8)
            for item in itens:
                self.criar_linha(lista, item)
        self.atualizar()

    def criar_linha(self, lista, item):
        linha = tema.vazio(lista)
        linha.pack(fill="x", pady=3)
        tema.texto(linha, item.nome, 13, wraplength=140, justify="left").pack(side="left", padx=(8, 0))
        for lugar in ("jogo", "app"):
            espaco = tema.vazio(linha, width=56, height=26)
            espaco.pack(side="right")
            espaco.pack_propagate(False)
            caixa = ctk.CTkCheckBox(espaco, text="", width=20, checkbox_width=20, checkbox_height=20, corner_radius=6, border_width=2, fg_color=tema.ROXO, hover_color=tema.ROXO_ESCURO, border_color="#5a5a6b")
            caixa.configure(command=lambda caixa=caixa, lugar=lugar: self.escolheu(lugar, item.chave, caixa.get()))
            caixa.place(relx=0.5, rely=0.5, anchor="center")
            if item.chave in self.temperaturas.chaves_de(lugar):
                caixa.select()
        valor = tema.texto(linha, "--", 13, True)
        valor.pack(side="right", padx=8)
        self.valores[item.chave] = (item, valor)

    def escolheu(self, lugar, chave, mostrar):
        self.temperaturas.escolher(lugar, chave, bool(mostrar))
        if lugar == "jogo":
            self.ao_escolher_no_jogo()

    def atualizar(self):
        for item, valor in self.valores.values():
            valor.configure(text=escrever(item), text_color=self.temperaturas.cor(item))

    # ----- Cores -----
    def criar_cores(self):
        cartao = tema.cartao(self.aba)
        cartao.pack(fill="x", pady=(12, 16))
        topo = tema.vazio(cartao)
        topo.pack(fill="x", padx=16, pady=(12, 4))
        tema.titulo(topo, "Cores", "cores").pack(side="left")
        tema.botao(topo, "Voltar ao padrão", self.voltar, nome_do_icone="desfazer", height=28).pack(side="right")
        colunas = tema.vazio(cartao)
        colunas.pack(fill="x", padx=10)
        colunas.grid_columnconfigure((0, 1, 2), weight=1, uniform="cores")
        self.exemplos, self.bolinhas, self.limites, self.barras = {}, {}, {}, {}
        for coluna, (nome, titulo) in enumerate(FAIXAS):
            quadro = ctk.CTkFrame(colunas, fg_color="#16161c", corner_radius=10)
            quadro.grid(row=0, column=coluna, sticky="nsew", padx=5)
            linha = tema.vazio(quadro)
            linha.pack(fill="x", padx=12, pady=(8, 2))
            tema.texto(linha, titulo, 13, True).pack(side="left")
            self.exemplos[nome] = tema.texto(linha, "", 22, True)
            self.exemplos[nome].pack(side="right")
            cores = tema.vazio(quadro)
            cores.pack(fill="x", padx=9, pady=2)
            self.bolinhas[nome] = {}
            for cor in PRONTAS:
                bolinha = ctk.CTkButton(cores, text="", width=20, height=20, corner_radius=10, fg_color=cor, hover_color=cor, border_color="white", command=lambda nome=nome, cor=cor: self.trocar(nome, cor))
                bolinha.pack(side="left", padx=2)
                self.bolinhas[nome][cor] = bolinha
            tema.botao(quadro, "Outra cor...", lambda nome=nome: self.outra_cor(nome), height=26, font=tema.letra(12)).pack(fill="x", padx=11, pady=(6, 4))
            self.limites[nome] = tema.texto(quadro, "", 12, cor=tema.CINZA)
            self.limites[nome].pack(anchor="w", padx=12, pady=(0, 0 if nome != "boa" else 8))
            if nome != "boa":
                menor, maior = (40, 95) if nome == "media" else (45, 100)
                self.barras[nome] = tema.barra(quadro, menor, maior, lambda valor, nome=nome: self.mudar_limite(nome, valor), height=16, width=180)
                self.barras[nome].pack(fill="x", padx=8, pady=(2, 10))
                self.barras[nome].bind("<ButtonRelease-1>", lambda evento: self.temperaturas.avisar_escolhas())
        tema.texto(cartao, f"O hotspot e a memória da placa trabalham mais quentes, então neles a cor só muda {FOLGA}°C depois.", 12, cor=tema.CINZA).pack(anchor="w", padx=18, pady=(8, 10))
        self.mostrar_cores()

    def mostrar_cores(self):
        media, alta = self.temperaturas.limites["media"], self.temperaturas.limites["alta"]
        exemplos = {"boa": media - 15, "media": media, "alta": alta}
        frases = {"boa": f"Abaixo de {media}°C", "media": f"A partir de {media}°C", "alta": f"A partir de {alta}°C"}
        for nome, cor in self.temperaturas.cores.items():
            self.exemplos[nome].configure(text=f"{exemplos[nome]}°C", text_color=cor)
            self.limites[nome].configure(text=frases[nome])
            for pronta, bolinha in self.bolinhas[nome].items():
                bolinha.configure(border_width=2 if pronta == cor else 0)
        for nome, barra in self.barras.items():
            barra.set(self.temperaturas.limites[nome])
        self.atualizar()

    def trocar(self, nome, cor):
        self.temperaturas.trocar_cor(nome, cor)
        self.mostrar_cores()

    def outra_cor(self, nome):
        _, cor = colorchooser.askcolor(self.temperaturas.cores[nome], parent=self.aba, title="Escolha a cor")
        if cor:
            self.trocar(nome, cor)

    def mudar_limite(self, nome, valor):
        self.temperaturas.trocar_limite(nome, valor)
        self.mostrar_cores()

    def voltar(self):
        self.temperaturas.voltar_cores()
        self.mostrar_cores()
