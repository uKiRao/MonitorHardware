"""Aba Desempenho: perfis, modo automático, programas pesados e ajustes do Windows."""
import os
import threading

import customtkinter as ctk

import ajustes
import config
import energia
import programas
import tema
from jogando import DetectorDeJogo

PERFIS = [("economia", "Economia", "Esquenta menos", "devagar"), ("equilibrado", "Equilibrado", "Padrão do Windows", "medio"), ("desempenho", "Desempenho", "Mais velocidade", "desempenho")]


class AbaDesempenho:
    def __init__(self, aba, janela, icone_da_janela):
        self.aba, self.janela, self.icone_da_janela = aba, janela, icone_da_janela
        self.detector = DetectorDeJogo()
        self.jogo = None
        self.nomes, self.memorias = {}, {}
        self.linhas = {}  # nome do programa: partes da linha dele
        self.marcado = ""  # perfil que está pintado de roxo
        self.leitura = None  # a pergunta ao Windows que ainda está sem resposta
        guardado = config.ler().get("desempenho")
        guardado = guardado if isinstance(guardado, dict) else {}
        self.automatico = guardado.get("automatico") is True
        voltar = guardado.get("voltar")
        # Como estava a energia antes do jogo. Fica no arquivo para voltar mesmo se o PC desligar no meio.
        self.voltar = voltar if isinstance(voltar, list) and len(voltar) == 2 else None
        self.desfazer()

        self.criar_perfis()
        baixo = tema.vazio(aba)
        baixo.pack(fill="both", expand=True, pady=(12, 16))
        baixo.grid_columnconfigure((0, 1), weight=1, uniform="metade")
        baixo.grid_rowconfigure(0, weight=1)
        self.criar_programas(baixo)
        self.criar_ajustes(baixo)
        self.ler_perfil()

    # ----- Perfis de energia -----
    def criar_perfis(self):
        cartao = tema.cartao(self.aba)
        cartao.pack(fill="x")
        tema.titulo(cartao, "Perfil de energia", "desempenho").pack(anchor="w", padx=18, pady=(14, 8))
        linha = tema.vazio(cartao)
        linha.pack(fill="x", padx=13)
        linha.grid_columnconfigure((0, 1, 2), weight=1, uniform="perfis")
        self.botoes = {}
        for coluna, (nome, titulo, resumo, icone) in enumerate(PERFIS):
            botao = tema.botao(linha, f"  {titulo}\n  {resumo}", lambda nome=nome: self.escolher(nome), image=tema.icone(icone, 26), height=64, anchor="w", border_width=1, border_color=tema.BORDA, corner_radius=12)
            botao._text_label.configure(justify="left")  # o botão não tem opção para isso
            botao.grid(row=0, column=coluna, sticky="ew", padx=5)
            self.botoes[nome] = botao
        fim = tema.vazio(cartao)
        fim.pack(fill="x", padx=18, pady=(12, 14))
        self.chave = tema.chave(fim, "Ligar o Desempenho sozinho ao jogar", self.mudar_automatico)
        self.chave.pack(side="left")
        if self.automatico:
            self.chave.select()
        self.situacao = tema.texto(fim, "", 13, cor=tema.CINZA)
        self.situacao.pack(side="right")

    def ler_perfil(self):
        """O Windows pode demorar para responder, então a pergunta é feita fora da janela."""
        if self.leitura is not None:
            return
        self.leitura = leitura = []
        threading.Thread(target=lambda: leitura.append(energia.perfil_atual()), daemon=True).start()
        self.aba.after(50, lambda: self.conferir_leitura(leitura))

    def conferir_leitura(self, leitura):
        if leitura is not self.leitura:
            return  # a pessoa trocou de perfil enquanto isso, então essa resposta já é velha
        if leitura:
            self.leitura = None
            self.mostrar_perfil(leitura[0])
        else:
            self.aba.after(50, lambda: self.conferir_leitura(leitura))

    def mostrar_perfil(self, atual):
        if atual != self.marcado:
            self.marcado = atual
            for nome, botao in self.botoes.items():
                ligado = nome == atual
                botao.configure(fg_color=tema.ROXO if ligado else tema.CARTAO_ALTO, border_color=tema.ROXO_CLARO if ligado else tema.BORDA)
        if self.jogo is not None:
            self.situacao.configure(text=f"Jogando: {self.sem_final(self.jogo)}")
        else:
            self.situacao.configure(text="Esperando um jogo" if self.automatico else "")

    def escolher(self, nome):
        self.voltar = None  # a pessoa escolheu, então é esse que fica
        self.salvar()
        if not energia.trocar(nome):
            self.situacao.configure(text="O Windows não deixou trocar")
            return
        self.leitura = None
        self.mostrar_perfil(nome)

    # ----- Ligar sozinho ao jogar -----
    def salvar(self):
        config.salvar({"desempenho": {"automatico": self.automatico, "voltar": self.voltar}})

    def mudar_automatico(self):
        self.automatico = bool(self.chave.get())
        if not self.automatico:
            self.jogo = None
            self.detector = DetectorDeJogo()
            self.desfazer()
        self.salvar()
        self.leitura = None
        self.ler_perfil()

    def desfazer(self):
        """Volta a energia para como estava antes do jogo."""
        if self.voltar is None:
            return
        # Se a pessoa trocou por fora no meio do jogo, vale a escolha dela.
        if energia.perfil_atual() == "desempenho":
            try:
                energia.aplicar(self.voltar)
            except (ValueError, TypeError, AttributeError):
                pass  # arquivo estragado: não há para onde voltar
        self.voltar = None
        self.salvar()

    def vigiar(self, nomes, memorias, programas_gpu):
        """Chamado a cada leitura, mesmo com a aba fechada."""
        self.nomes, self.memorias = nomes, memorias
        if not self.automatico:
            return
        antes, self.jogo = self.jogo, self.detector.ler(nomes, programas_gpu)
        if self.jogo is not None and antes is None:
            estado = energia.ler_estado()
            if estado is not None and energia.perfil_atual() != "desempenho":
                self.voltar = estado
                self.salvar()  # antes de trocar, para nunca perder o caminho de volta
                energia.trocar("desempenho")
        elif self.jogo is None and antes is not None:
            self.desfazer()

    # ----- Programas pesados -----
    def criar_programas(self, dono):
        cartao = tema.cartao(dono)
        cartao.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        topo = tema.vazio(cartao)
        topo.pack(fill="x", padx=16, pady=(12, 4))
        tema.titulo(topo, "Usando mais RAM", "programas").pack(side="left")
        tema.botao(topo, "", self.listar_programas, nome_do_icone="desfazer", width=30, height=28).pack(side="right")
        self.lista = tema.rolagem(cartao)
        self.lista.pack(fill="both", expand=True, padx=(8, 6), pady=(0, 10))

    def listar_programas(self):
        """A ordem só muda aqui, para um botão nunca trocar de lugar embaixo do mouse."""
        for item in self.lista.winfo_children():
            item.destroy()
        self.linhas = {}
        for programa in programas.abertos(self.nomes, self.memorias, [self.jogo]):
            linha = tema.vazio(self.lista)
            linha.pack(fill="x", pady=3)
            botao = tema.botao(linha, "Fechar", lambda nome=programa.nome: self.fechar(nome), width=74, height=26, font=tema.letra(12))
            botao.pack(side="right", padx=(8, 4))
            memoria = tema.texto(linha, self.escrever_memoria(programa.memoria), 13, True)
            memoria.pack(side="right")
            nome = self.sem_final(programa.nome)
            tema.texto(linha, nome if len(nome) <= 20 else nome[:18] + "...", 13).pack(side="left", padx=(8, 0))
            self.linhas[programa.nome] = {"programa": programa, "memoria": memoria, "botao": botao}
        if not self.linhas:
            tema.texto(self.lista, "Nada pesado aberto.", 13, cor=tema.CINZA).pack(anchor="w", padx=8, pady=8)

    def sem_final(self, nome):
        return nome[:-4] if nome.lower().endswith(".exe") else nome

    def escrever_memoria(self, quanto):
        return f"{quanto / 1024**3:.1f} GB" if quanto >= 1024**3 else f"{quanto / 1024**2:.0f} MB"

    def fechar(self, nome):
        linha = self.linhas[nome]
        linha["botao"].configure(text="Fechando...", state="disabled")
        programas.pedir_para_fechar(linha["programa"])
        self.aba.after(3000, lambda: self.conferir_fechado(linha))

    def conferir_fechado(self, linha):
        if not linha["botao"].winfo_exists():
            return
        if programas.vivos(linha["programa"]):
            linha["botao"].configure(text="Forçar", state="normal", command=lambda: self.perguntar_forcar(linha))
        else:
            linha["botao"].configure(text="Fechado", state="disabled")
            linha["memoria"].configure(text="")

    def perguntar_forcar(self, linha):
        nome = self.sem_final(linha["programa"].nome)

        def sim():
            programas.forcar(linha["programa"])
            linha["botao"].configure(text="Fechando...", state="disabled")
            self.aba.after(1000, lambda: self.conferir_fechado(linha))

        tema.perguntar(self.janela, self.icone_da_janela, f"Forçar {nome} a fechar?", "O que não foi salvo nele vai se perder.", "Fechar mesmo assim", sim)

    # ----- Ajustes do Windows -----
    def criar_ajustes(self, dono):
        cartao = tema.cartao(dono)
        cartao.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        tema.titulo(cartao, "Ajustes do Windows", "ajustes").pack(anchor="w", padx=16, pady=(14, 6))
        self.itens = []
        for nome, _, _, tela in ajustes.conferir():
            linha = tema.vazio(cartao)
            linha.pack(fill="x", padx=16, pady=5)
            tema.botao(linha, "Abrir", lambda tela=tela: self.abrir_ajuste(tela), width=64, height=28, font=tema.letra(12)).pack(side="right")
            textos = tema.vazio(linha)
            textos.pack(side="left")
            tema.texto(textos, nome, 13).pack(anchor="w")
            situacao = tema.texto(textos, "", 12, height=16)
            situacao.pack(anchor="w")
            self.itens.append(situacao)

    def abrir_ajuste(self, tela):
        try:
            os.startfile(tela)
        except OSError:
            pass  # essa versão do Windows não tem a tela

    # ----- Atualizar -----
    def ao_abrir(self):
        for situacao, (_, texto, bom, _) in zip(self.itens, ajustes.conferir()):
            situacao.configure(text=texto, text_color=tema.CINZA if bom is None else tema.VERDE if bom else tema.AMARELO)
        self.listar_programas()
        self.ler_perfil()

    def atualizar(self):
        self.ler_perfil()
        for nome, linha in self.linhas.items():
            if linha["botao"].cget("text") != "Fechado":
                numeros = [processo.pid for processo in linha["programa"].processos]
                quanto = sum(self.memorias.get(numero, 0) for numero in numeros if self.nomes.get(numero) == nome)
                linha["memoria"].configure(text=self.escrever_memoria(quanto) if quanto else "")
