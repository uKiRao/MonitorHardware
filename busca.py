"""A pesquisa de jogos com capas, usada nas abas Jogos e Guias."""
import re
import threading
from concurrent.futures import ThreadPoolExecutor

import customtkinter as ctk

import animacoes
import capas
import outros
import steam
import tema
from tema import CARTAO, CINZA

ESPERA = 350  # milissegundos sem digitar até buscar as sugestões


# ----- Pesquisa -----
TRILHA = re.compile(r"soundtrack|trilha sonora|banda sonora", re.IGNORECASE)  # não são jogos


def pesquisar(nome):
    """Junta a nossa lista com a Steam: [(jogo da lista ou número da Steam, nome, capa), ...]."""
    nossos = [(jogo, jogo["nome"], jogo.get("capa", "")) for jogo in outros.pesquisar(nome)]
    try:
        da_steam = [item for item in steam.pesquisar(nome) if not TRILHA.search(item[1])]
        return nossos + da_steam
    except Exception:
        if nossos:
            return nossos  # sem a Steam, ainda dá para mostrar os nossos
        raise


# ----- Tela -----
class BuscaDeJogos:
    """O campo de pesquisa e a lista de jogos. Quem herda diz o que fazer em abrir(jogo)."""
    titulo_da_grade = "Populares"

    def __init__(self, aba, recados):
        self.recados = recados
        self.pedido = 0  # ignora a resposta de uma pesquisa antiga
        self.resultados = []
        self.digitado = ""  # o último texto que gerou sugestões
        self.espera = None  # a busca marcada para quando a pessoa parar de digitar
        self.lembrados = {}  # pesquisas já feitas, para não pedir de novo à Steam

        topo = tema.cartao(aba, corner_radius=12)
        topo.pack(fill="x", pady=(0, 12))
        ctk.CTkLabel(topo, text="", image=tema.icone("pesquisar", 16, CINZA)).pack(side="left", padx=(14, 4), pady=8)
        self.campo = ctk.CTkEntry(topo, placeholder_text="Nome do jogo", height=34, border_width=0, fg_color=CARTAO, text_color=tema.TEXTO, placeholder_text_color=CINZA, font=tema.letra(14))
        self.campo.pack(side="left", fill="x", expand=True, pady=6)
        self.campo.bind("<Return>", lambda evento: self.pesquisar())
        self.campo.bind("<KeyRelease>", lambda evento: self.digitou())
        tema.botao(topo, "Pesquisar", self.pesquisar, True, width=110).pack(side="left", padx=8)
        self.area = tema.vazio(aba)
        self.area.pack(fill="both", expand=True)

    def ao_abrir(self):
        """Na primeira vez que a aba abre, mostra os jogos populares."""
        if not self.area.winfo_children():
            self.mostrar_populares()

    def limpar(self):
        for item in self.area.winfo_children():
            item.destroy()

    def avisar(self, texto):
        self.limpar()
        tema.texto(self.area, texto, 14, cor=CINZA, wraplength=680, justify="left").pack(anchor="w", padx=4, pady=6)

    def populares(self):
        """[(jogo da lista ou número da Steam, nome, capa), ...]"""
        return [(jogo, jogo["nome"], jogo.get("capa", "")) for jogo in outros.JOGOS]

    def mostrar_populares(self):
        self.limpar()
        self.resultados = []
        tema.texto(self.area, self.titulo_da_grade, 15, True).pack(anchor="w", pady=(2, 8))
        grade = tema.vazio(self.area)
        grade.pack(fill="x")
        grade.grid_columnconfigure((0, 1, 2, 3), weight=1, uniform="capas")
        fotos = []
        for i, (jogo, nome, capa) in enumerate(self.populares()):
            curto = nome if len(nome) <= 24 else nome.split(":")[0][:24]
            cartao = animacoes.Botao(grade, text=curto, compound="top", font=tema.letra(13), image=self.imagem(capas.com_inicial(nome, capas.NO_RESULTADO), capas.NO_RESULTADO), command=lambda jogo=jogo: self.abrir(jogo), fg_color=CARTAO, hover_color=tema.ROXO_ESCURO, border_width=1, border_color=tema.BORDA, corner_radius=12, text_color=tema.TEXTO, height=128)
            cartao.grid(row=i // 4, column=i % 4, sticky="nsew", padx=(0 if i % 4 == 0 else 5, 0 if i % 4 == 3 else 5), pady=(0, 10))
            fotos.append((cartao, capa))
        self.carregar_capas(fotos, capas.NO_RESULTADO)

    def buscar_na_internet(self, funcao, quando_chegar):
        """Roda a busca fora da janela, para ela não travar, e entrega o resultado depois."""
        self.pedido += 1
        numero = self.pedido

        def trabalhar():
            try:
                resultado = funcao()
            except Exception:
                resposta = lambda: self.avisar("Não consegui falar com a Steam. Veja sua internet e tente de novo.")
            else:
                resposta = lambda: quando_chegar(resultado)
            self.recados.put(lambda: resposta() if numero == self.pedido else None)

        threading.Thread(target=trabalhar, daemon=True).start()

    def digitou(self):
        """Marca as sugestões para daqui a pouco. Cada letra nova desmarca e marca de novo."""
        nome = self.campo.get().strip()
        if nome == self.digitado:
            return  # foi uma seta, um Shift ou o Enter
        self.cancelar_sugestoes(nome)
        if len(nome) < 2:
            self.mostrar_populares()
        else:
            self.espera = self.campo.after(ESPERA, lambda: self.buscar(nome))

    def cancelar_sugestoes(self, nome):
        self.digitado = nome
        self.pedido += 1  # o que ainda estiver chegando não vale mais
        if self.espera:
            self.campo.after_cancel(self.espera)
            self.espera = None

    def pesquisar(self):
        nome = self.campo.get().strip()
        if nome:
            self.cancelar_sugestoes(nome)
            self.avisar("Pesquisando...")
            self.buscar(nome)

    def buscar(self, nome):
        self.espera = None
        chave = nome.lower()
        if chave in self.lembrados:
            self.mostrar_resultados(self.lembrados[chave])
            return

        def chegou(resultados):
            self.lembrados[chave] = resultados
            self.mostrar_resultados(resultados)

        self.buscar_na_internet(lambda: pesquisar(nome), chegou)

    def mostrar_resultados(self, resultados):
        self.resultados = resultados[:8]
        if not self.resultados:
            self.avisar("Não encontrei esse jogo na Steam nem na lista de jogos de fora dela. Confira o nome.")
            return
        self.limpar()
        fotos = []
        for jogo, nome, capa in self.resultados:
            botao = animacoes.Botao(self.area, text="  " + nome, image=self.imagem(capas.com_inicial(nome, capas.NA_LISTA), capas.NA_LISTA), anchor="w", height=48, font=tema.letra(14), corner_radius=12, border_width=1, border_color=tema.BORDA, command=lambda jogo=jogo: self.abrir(jogo), fg_color=CARTAO, hover_color=tema.ROXO_ESCURO, text_color=tema.TEXTO)
            botao.pack(fill="x", pady=(0, 7))
            fotos.append((botao, capa))
        self.carregar_capas(fotos, capas.NA_LISTA)

    def imagem(self, foto, tamanho):
        return ctk.CTkImage(foto, size=tamanho)

    def carregar_capas(self, fotos, tamanho):
        """Baixa as capas fora da janela e troca cada uma quando chegar."""
        def trocar(item, foto):
            if foto and item.winfo_exists():
                item.configure(image=self.imagem(foto, tamanho))

        def baixar(par):
            foto = capas.baixar(par[1], tamanho)
            self.recados.put(lambda: trocar(par[0], foto))

        def trabalhar():
            with ThreadPoolExecutor(4) as ajudantes:
                list(ajudantes.map(baixar, faltam))

        faltam = []
        for item, endereco in fotos:
            if (endereco, tamanho) in capas.guardadas:
                trocar(item, capas.guardadas[endereco, tamanho])
            elif endereco:
                faltam.append((item, endereco))
        if faltam:
            threading.Thread(target=trabalhar, daemon=True).start()

    def voltar(self):
        if self.resultados:
            self.mostrar_resultados(self.resultados)
        else:
            self.mostrar_populares()
