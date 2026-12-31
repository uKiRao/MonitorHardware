"""Aba Partidas: o botão Gravar e os resumos guardados."""
import time
import tkinter as tk

import grafico
import partidas
import tema
from historico import CORES

COR_FPS = "#3b9eff"
VERMELHO_GRAVANDO = "#dc2626"


class AbaPartidas:
    def __init__(self, aba, janela, icone_da_janela, gravador):
        self.aba, self.janela, self.icone_da_janela, self.gravador = aba, janela, icone_da_janela, gravador
        self.todas = partidas.ler_todas()
        self.aberta = None
        self.botoes = {}

        topo = tema.cartao(aba, corner_radius=12)
        topo.pack(fill="x", pady=(0, 10))
        self.botao = tema.botao(topo, "", self.alternar, width=110)
        self.botao.pack(side="left", padx=12, pady=10)
        self.situacao = tema.texto(topo, "", 14, cor=tema.CINZA)
        self.situacao.pack(side="left", padx=4)
        baixo = tema.vazio(aba)
        baixo.pack(fill="both", expand=True)
        baixo.grid_columnconfigure(1, weight=1)
        baixo.grid_rowconfigure(0, weight=1)
        self.lista = tema.rolagem(baixo, width=196)
        self.lista.grid(row=0, column=0, sticky="nsew", padx=(0, 10), pady=(0, 16))
        self.cartao = tema.cartao(baixo)
        self.cartao.grid(row=0, column=1, sticky="nsew", pady=(0, 16))
        self.pintar_botao()
        self.mostrar_lista()

    # ----- Gravar -----
    def alternar(self):
        self.gravador.mudar(not self.gravador.ligado)
        self.pintar_botao()

    def pintar_botao(self):
        ligado = self.gravador.ligado
        self.botao.configure(text="Parar" if ligado else "Gravar", image=tema.icone("parar" if ligado else "gravar", 14, tema.TEXTO if ligado else tema.VERMELHO), fg_color=VERMELHO_GRAVANDO if ligado else tema.CARTAO_ALTO, hover_color="#b91c1c" if ligado else tema.ROXO_ESCURO)
        self.atualizar()

    def atualizar(self):
        atual = self.gravador.atual
        if atual is not None:
            minutos, segundos = divmod(int(atual.duracao), 60)
            self.situacao.configure(text=f"Gravando {atual.nome}  {minutos}:{segundos:02d}")
        else:
            self.situacao.configure(text="Esperando um jogo em tela cheia" if self.gravador.ligado else "Os resumos não estão sendo salvos")

    def salvou(self, resumo):
        self.todas = partidas.ler_todas()
        self.aberta = resumo["id"]
        self.mostrar_lista()

    # ----- Lista -----
    def mostrar_lista(self):
        for item in self.lista.winfo_children():
            item.destroy()
        self.botoes = {}
        for r in self.todas:
            nome = r["jogo"] if len(r["jogo"]) <= 22 else r["jogo"][:20] + "..."
            botao = tema.botao(self.lista, f"{nome}\n{time.strftime('%d/%m às %H:%M', time.localtime(r['id']))}", lambda r=r: self.mostrar(r), height=52, anchor="w", corner_radius=12, border_width=1, border_color=tema.BORDA)
            botao._text_label.configure(justify="left")
            botao.pack(fill="x", pady=(0, 7))
            self.botoes[r["id"]] = botao
        self.mostrar(next((r for r in self.todas if r["id"] == self.aberta), self.todas[0] if self.todas else None))

    # ----- Detalhes -----
    def mostrar(self, r):
        for item in self.cartao.winfo_children():
            item.destroy()
        self.aberta = r["id"] if r else None
        for codigo, botao in self.botoes.items():
            botao.configure(fg_color=tema.ROXO if codigo == self.aberta else tema.CARTAO)
        if r is None:
            tema.texto(self.cartao, "", image=tema.icone("partidas", 40, tema.ROXO_CLARO), height=48).pack(pady=(100, 10))
            tema.texto(self.cartao, "Nenhuma partida salva", 18, True).pack()
            tema.texto(self.cartao, "Clique em Gravar e jogue. O resumo aparece aqui.", 13, cor=tema.CINZA).pack(pady=4)
            return
        topo = tema.vazio(self.cartao)
        topo.pack(fill="x", padx=18, pady=(14, 0))
        tema.botao(topo, "", lambda: self.perguntar_apagar(r), nome_do_icone="apagar", width=34, height=30).pack(side="right")
        self.copiar = tema.botao(topo, "Copiar", lambda: self.copiar_texto(r), nome_do_icone="copiar", width=90, height=30)
        self.copiar.pack(side="right", padx=(8, 6))
        tema.texto(topo, r["jogo"] if len(r["jogo"]) <= 28 else r["jogo"][:26] + "...", 20, True).pack(side="left")
        quando = time.strftime("%d/%m/%Y às %H:%M", time.localtime(r["id"]))
        tema.texto(self.cartao, f"{quando}  •  {partidas.escrever_tempo(r['duracao'])}", 12, cor=tema.CINZA).pack(anchor="w", padx=18)

        linha = tema.vazio(self.cartao)
        linha.pack(fill="x", padx=13, pady=(10, 8))
        linha.grid_columnconfigure((0, 1, 2, 3), weight=1, uniform="numeros")
        principais = {tipo: (media, maior) for _, media, maior, tipo in r["temperaturas"] if tipo}
        quadros = [("FPS médio", self.escrever(r["fps"]), ""), ("FPS no pior 1%", self.escrever(r["fps_baixo"]), "")]
        for nome, tipo in [("Processador máx.", "cpu"), ("Placa máx.", "gpu")]:
            media, maior = principais.get(tipo, (None, None))
            quadros.append((nome, self.escrever(maior, "°C"), "" if media is None else f"média {media}°C"))
        for coluna, (nome, valor, detalhe) in enumerate(quadros):
            quadro = tema.cartao(linha, fg_color=tema.CARTAO_ALTO, border_width=0, corner_radius=10)
            quadro.grid(row=0, column=coluna, sticky="nsew", padx=5)
            tema.texto(quadro, nome, 12, cor=tema.CINZA).pack(anchor="w", padx=12, pady=(7, 0))
            tema.texto(quadro, valor, 20, True).pack(anchor="w", padx=12)
            tema.texto(quadro, detalhe, 11, cor=tema.CINZA, height=16).pack(anchor="w", padx=12, pady=(0, 7))

        if len(r["grafico"]) > 1:
            self.criar_graficos(r)
        usos = [f"{nome} {uso}%" for nome, uso in zip(("processador", "placa", "RAM"), r["usos"]) if uso is not None]
        tema.texto(self.cartao, "Uso médio: " + ", ".join(usos), 12, cor=tema.CINZA).pack(anchor="w", padx=18, pady=(4, 10))

    def escrever(self, numero, unidade=""):
        return "--" if numero is None else f"{numero}{unidade}"

    def criar_graficos(self, r):
        total = max(1, r["grafico"][-1][0])
        fim = partidas.escrever_tempo(r["duracao"])
        temperaturas = [(quando / total, cpu, gpu) for quando, cpu, gpu, _ in r["grafico"]]
        quadros = [(quando / total, valor) for quando, _, _, valor in r["grafico"]]
        limites = grafico.limites_de_temperatura([v for _, *par in temperaturas for v in par if v is not None])
        self.criar_grafico(temperaturas, [("Processador", CORES["cpu"]), ("Placa de vídeo", CORES["gpu"])], *limites, 20, "°", fim)
        valores = [v for _, v in quadros if v is not None]
        if valores:
            passo = next(p for p in (20, 30, 50, 100, 200, 500, 1000, 5000) if max(valores) <= p * 3 or p == 5000)
            self.criar_grafico(quadros, [("FPS", COR_FPS)], 0, passo * 3, passo, "", fim)

    def criar_grafico(self, pontos, series, menor, maior, passo, unidade, fim):
        quadro = tk.Canvas(self.cartao, bg=tema.CARTAO, highlightthickness=0, height=100)
        quadro.pack(fill="both", expand=True, padx=14, pady=(0, 4))
        quadro.bind("<Configure>", lambda evento: grafico.desenhar(quadro, pontos, series, menor, maior, passo, unidade, "Início", fim))

    # ----- Botões do resumo -----
    def copiar_texto(self, r):
        self.aba.clipboard_clear()
        self.aba.clipboard_append(partidas.em_texto(r))
        botao = self.copiar
        botao.configure(text="Copiado!")
        self.aba.after(2000, lambda: botao.winfo_exists() and botao.configure(text="Copiar"))

    def perguntar_apagar(self, r):
        def sim():
            partidas.apagar(r)
            self.todas = [outra for outra in self.todas if outra["id"] != r["id"]]
            self.mostrar_lista()

        tema.perguntar(self.janela, self.icone_da_janela, "Apagar este resumo?", "Não dá para desfazer.", "Apagar", sim)
