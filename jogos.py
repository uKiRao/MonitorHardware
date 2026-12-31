"""Aba Jogos: pesquisa um jogo e estima se ele roda neste PC."""
import ctypes
import re
import threading
import webbrowser
from concurrent.futures import ThreadPoolExecutor

import customtkinter as ctk
import psutil

import animacoes
import capas
import forca
import outros
import steam
import tema
from tema import AMARELO, CARTAO, CINZA, VERDE, VERMELHO

ESPERA = 350  # milissegundos sem digitar até buscar as sugestões
FOLGA = 0.9  # as notas são aproximadas, então 10% abaixo ainda conta como igual

SITUACOES = {
    "bom": ("✓ Ótimo", VERDE),
    "minimo": ("! No mínimo", AMARELO),
    "abaixo": ("✗ Abaixo", VERMELHO),
    "libere": ("! Libere espaço", AMARELO),
    "?": ("? Não comparei", CINZA),
}


# ----- O que este PC tem -----
def ram_instalada():
    kb = ctypes.c_ulonglong()
    if ctypes.windll.kernel32.GetPhysicallyInstalledSystemMemory(ctypes.byref(kb)):
        return round(kb.value / 1024**2)
    return round(psutil.virtual_memory().total / 1024**3)


def disco_mais_livre():
    """Devolve (letra, GB livres) do disco com mais espaço."""
    discos = []
    for disco in psutil.disk_partitions():
        if "fixed" in disco.opts:
            try:
                discos.append((disco.mountpoint[:2], psutil.disk_usage(disco.mountpoint).free / 1024**3))
            except OSError:
                pass
    return max(discos, key=lambda item: item[1], default=("", 0))


# ----- Comparação -----
def situacao(meu, minimo, recomendado, folga=1):
    if meu is None:
        return "?"
    if minimo is not None and meu < minimo * folga:
        return "abaixo"
    if recomendado is not None and meu >= recomendado * folga:
        return "bom"
    return "?" if minimo is None else "minimo"


def comparar(pc, jogo):
    """Devolve (título, cor, explicação, linhas) para mostrar na tela."""
    minimo, recomendado = jogo["minimo"], jogo["recomendado"]
    linhas = []
    menores = []  # peças que ficaram mesmo abaixo do recomendado

    def comparar_peca(nome, campo, texto_do_pc, meu, ler, folga):
        ideal = ler(recomendado.get(campo))
        estado = situacao(meu, ler(minimo.get(campo)), ideal, folga)
        if meu is not None and ideal is not None and meu < ideal * folga:
            menores.append(nome)
        linhas.append((nome, texto_do_pc, minimo.get(campo), recomendado.get(campo), estado))
        return estado

    estados = [
        comparar_peca("Processador", "cpu", pc["cpu"], forca.nota_do_processador(pc["cpu"]), forca.nota_do_processador, FOLGA),
        comparar_peca("Placa de vídeo", "gpu", pc["gpu"], forca.nota_da_placa(pc["gpu"]), forca.nota_da_placa, FOLGA),
    ]
    ram = comparar_peca("Memória RAM", "ram", f"{pc['ram']} GB", pc["ram"], steam.em_gb, 1)
    if minimo.get("ram") or recomendado.get("ram"):
        estados.append(ram)

    precisa = steam.em_gb(recomendado.get("disco")) or steam.em_gb(minimo.get("disco"))
    letra, livre = pc["disco"]
    disco = "?" if precisa is None else "bom" if livre >= precisa else "libere"
    linhas.append(("Espaço livre", f"{livre:.0f} GB no {letra}", minimo.get("disco"), recomendado.get("disco"), disco))

    if "abaixo" in estados:
        return "Abaixo do mínimo", VERMELHO, "Uma ou mais peças são mais fracas do que o jogo pede. Ele pode travar ou nem abrir.", linhas
    if "?" in estados:
        return "Não deu para comparar tudo", CINZA, "O que consegui comparar está dentro do mínimo. Confira as peças marcadas com ?.", linhas
    if "minimo" not in estados:
        return "Deve rodar bem", VERDE, "Seu PC alcança o que o jogo recomenda.", linhas
    if not menores:
        motivo = "Não deu para comparar tudo com o recomendado." if recomendado else "O jogo não informa os requisitos recomendados."
        return "Atende ao mínimo", AMARELO, "Seu PC passa do mínimo. " + motivo, linhas
    return "Deve rodar, com ajustes", AMARELO, "Seu PC passa do mínimo, mas não alcança tudo que o jogo recomenda. Talvez precise baixar os gráficos.", linhas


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
class AbaJogos:
    def __init__(self, aba, recados, cpu, gpu):
        self.recados = recados
        self.pc = {"cpu": cpu, "gpu": gpu, "ram": ram_instalada(), "disco": ("", 0)}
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

    def mostrar_populares(self):
        self.limpar()
        self.resultados = []
        tema.texto(self.area, "Populares", 15, True).pack(anchor="w", pady=(2, 8))
        grade = tema.vazio(self.area)
        grade.pack(fill="x")
        grade.grid_columnconfigure((0, 1, 2, 3), weight=1, uniform="capas")
        fotos = []
        for i, jogo in enumerate(outros.JOGOS):
            cartao = animacoes.Botao(grade, text=jogo["nome"].split(":")[0] if "Honkai" not in jogo["nome"] else jogo["nome"], compound="top", font=tema.letra(13), image=self.imagem(capas.com_inicial(jogo["nome"], capas.NO_RESULTADO), capas.NO_RESULTADO), command=lambda jogo=jogo: self.abrir(jogo), fg_color=CARTAO, hover_color=tema.ROXO_ESCURO, border_width=1, border_color=tema.BORDA, corner_radius=12, text_color=tema.TEXTO, height=128)
            cartao.grid(row=i // 4, column=i % 4, sticky="nsew", padx=(0 if i % 4 == 0 else 5, 0 if i % 4 == 3 else 5), pady=(0, 10))
            fotos.append((cartao, jogo.get("capa", "")))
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

    def abrir(self, jogo):
        """Recebe um jogo da nossa lista ou o número de um jogo da Steam."""
        self.cancelar_sugestoes(self.campo.get().strip())
        da_lista = isinstance(jogo, dict)
        site = jogo["site"] if da_lista else f"https://store.steampowered.com/app/{jogo}"
        self.avisar("Comparando com o seu PC...")

        def buscar():
            self.pc["disco"] = disco_mais_livre()
            return jogo if da_lista else steam.requisitos(jogo)

        self.buscar_na_internet(buscar, lambda dados: self.mostrar_jogo(dados, site, da_lista))

    def mostrar_jogo(self, jogo, site, da_lista):
        if jogo is None or not (jogo["minimo"] or jogo["recomendado"]):
            self.avisar("A Steam não informa os requisitos deste jogo.")
            return
        self.limpar()
        titulo, cor, explicacao, linhas = comparar(self.pc, jogo)

        resposta = tema.cartao(self.area)
        resposta.pack(fill="x")
        foto = ctk.CTkLabel(resposta, text="", image=self.imagem(capas.com_inicial(jogo["nome"], capas.NO_RESULTADO), capas.NO_RESULTADO))
        foto.pack(side="right", padx=14, pady=14)
        self.carregar_capas([(foto, jogo.get("capa", ""))], capas.NO_RESULTADO)
        tema.texto(resposta, jogo["nome"], 13, cor=CINZA).pack(anchor="w", padx=18, pady=(14, 0))
        tema.texto(resposta, titulo, 24, True, cor, height=34).pack(anchor="w", padx=18)
        tema.texto(resposta, explicacao, 13, wraplength=500, justify="left").pack(anchor="w", padx=18, pady=(0, 12))

        fim = tema.vazio(self.area)
        fim.pack(side="bottom", fill="x", pady=(0, 16))
        tema.botao(fim, "Voltar", self.voltar, nome_do_icone="voltar", width=90).pack(side="left")
        tema.botao(fim, "Ver site do jogo" if da_lista else "Ver na Steam", lambda: webbrowser.open(site), nome_do_icone="site").pack(side="left", padx=8)
        tema.texto(fim, "Requisitos de dez/2026. É uma estimativa, não garante FPS." if da_lista else "É uma estimativa, não garante FPS.", 12, cor=CINZA).pack(side="right")

        moldura = tema.cartao(self.area)
        moldura.pack(fill="both", expand=True, pady=12)
        tabela = tema.rolagem(moldura)
        tabela.pack(fill="both", expand=True, padx=8, pady=8)
        tabela.grid_columnconfigure((0, 1, 2), weight=1, uniform="textos")
        for coluna, conteudo in enumerate(["Seu PC", "Mínimo", "Recomendado", ""]):
            tema.texto(tabela, conteudo, 12, True, CINZA).grid(row=0, column=coluna, sticky="w", padx=8)
        for i, (peca, meu, minimo, recomendado, estado) in enumerate(linhas):
            linha = i * 3 + 1
            ctk.CTkFrame(tabela, height=2, corner_radius=0, fg_color=tema.BORDA).grid(row=linha, column=0, columnspan=4, sticky="ew", padx=8, pady=(6, 6))
            tema.texto(tabela, peca, 12, cor=CINZA, height=17).grid(row=linha + 1, column=0, sticky="w", padx=8)
            for coluna, conteudo in enumerate([meu, minimo, recomendado]):
                conteudo = conteudo or "Não informado"
                if len(conteudo) > 90:
                    conteudo = conteudo[:88] + "..."
                tema.texto(tabela, conteudo, 13, coluna == 0, wraplength=185, justify="left").grid(row=linha + 2, column=coluna, sticky="nw", padx=8)
            conteudo, cor = SITUACOES[estado]
            tema.texto(tabela, conteudo, 13, True, cor).grid(row=linha + 2, column=3, sticky="nw", padx=8)

    def voltar(self):
        if self.resultados:
            self.mostrar_resultados(self.resultados)
        else:
            self.mostrar_populares()
