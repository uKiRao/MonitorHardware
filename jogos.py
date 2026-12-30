"""Aba Jogos: pesquisa um jogo e estima se ele roda neste PC."""
import ctypes
import re
import threading
import webbrowser
from concurrent.futures import ThreadPoolExecutor

import customtkinter as ctk
import psutil

import capas
import forca
import outros
import steam

ESPERA = 350  # milissegundos sem digitar até buscar as sugestões
FOLGA = 0.9  # as notas são aproximadas, então 10% abaixo ainda conta como igual
CARTAO = "#26262e"
CINZA = "#b4b4be"
VERDE, AMARELO, VERMELHO = "#4ade80", "#fbbf24", "#f87171"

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
    def __init__(self, aba, recados, cpu, gpu, cor_destaque, cor_destaque_escura):
        self.recados = recados
        self.pc = {"cpu": cpu, "gpu": gpu, "ram": ram_instalada(), "disco": ("", 0)}
        self.cor, self.cor_escura = cor_destaque, cor_destaque_escura
        self.pedido = 0  # ignora a resposta de uma pesquisa antiga
        self.resultados = []
        self.digitado = ""  # o último texto que gerou sugestões
        self.espera = None  # a busca marcada para quando a pessoa parar de digitar
        self.lembrados = {}  # pesquisas já feitas, para não pedir de novo à Steam

        topo = ctk.CTkFrame(aba, fg_color="transparent")
        topo.pack(fill="x", padx=6, pady=(0, 10))
        self.campo = ctk.CTkEntry(topo, placeholder_text="Nome do jogo", height=36, fg_color=CARTAO, border_color="#3f3f4a", text_color="white")
        self.campo.pack(side="left", fill="x", expand=True)
        self.campo.bind("<Return>", lambda evento: self.pesquisar())
        self.campo.bind("<KeyRelease>", lambda evento: self.digitou())
        ctk.CTkButton(topo, text="Pesquisar", width=110, height=36, command=self.pesquisar, fg_color=cor_destaque, hover_color=cor_destaque_escura).pack(side="left", padx=(8, 0))
        self.area = ctk.CTkFrame(aba, fg_color="transparent")
        self.area.pack(fill="x", padx=6)

    def limpar(self):
        for item in self.area.winfo_children():
            item.destroy()

    def avisar(self, texto):
        self.limpar()
        ctk.CTkLabel(self.area, text=texto, font=("Segoe UI", 13), text_color=CINZA, wraplength=620, justify="left").pack(anchor="w", pady=4)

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
            self.limpar()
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
            botao = ctk.CTkButton(self.area, text="  " + nome, image=self.imagem(capas.com_inicial(nome, capas.NA_LISTA), capas.NA_LISTA), anchor="w", height=41, command=lambda jogo=jogo: self.abrir(jogo), fg_color=CARTAO, hover_color=self.cor_escura, text_color="white")
            botao.pack(fill="x", pady=2)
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

        resposta = ctk.CTkFrame(self.area, fg_color=CARTAO, corner_radius=12)
        resposta.pack(fill="x")
        foto = ctk.CTkLabel(resposta, text="", image=self.imagem(capas.com_inicial(jogo["nome"], capas.NO_RESULTADO), capas.NO_RESULTADO))
        foto.pack(side="right", padx=12, pady=8)
        self.carregar_capas([(foto, jogo.get("capa", ""))], capas.NO_RESULTADO)
        ctk.CTkLabel(resposta, text=jogo["nome"], font=("Segoe UI", 13), text_color=CINZA, height=20).pack(anchor="w", padx=16, pady=(8, 0))
        ctk.CTkLabel(resposta, text=titulo, font=("Segoe UI", 22, "bold"), text_color=cor, height=32).pack(anchor="w", padx=16)
        ctk.CTkLabel(resposta, text=explicacao, font=("Segoe UI", 12), text_color="white", wraplength=430, justify="left", height=20).pack(anchor="w", padx=16, pady=(0, 10))

        tabela = ctk.CTkScrollableFrame(self.area, fg_color=CARTAO, corner_radius=12, height=222)
        tabela.pack(fill="x", pady=8)
        tabela.grid_columnconfigure((0, 1, 2), weight=1, uniform="textos")
        for coluna, texto in enumerate(["Seu PC", "Mínimo", "Recomendado", ""]):
            ctk.CTkLabel(tabela, text=texto, font=("Segoe UI", 12, "bold"), text_color=CINZA, height=20).grid(row=0, column=coluna, sticky="w", padx=6)
        for i, (peca, meu, minimo, recomendado, estado) in enumerate(linhas):
            ctk.CTkLabel(tabela, text=peca, font=("Segoe UI", 11), text_color=CINZA, height=16).grid(row=i * 2 + 1, column=0, sticky="w", padx=6, pady=(6, 0))
            for coluna, texto in enumerate([meu, minimo, recomendado]):
                texto = texto or "Não informado"
                if len(texto) > 90:
                    texto = texto[:88] + "..."
                ctk.CTkLabel(tabela, text=texto, font=("Segoe UI", 12), text_color="white", wraplength=165, justify="left", height=18).grid(row=i * 2 + 2, column=coluna, sticky="nw", padx=6)
            texto, cor = SITUACOES[estado]
            ctk.CTkLabel(tabela, text=texto, font=("Segoe UI", 12, "bold"), text_color=cor, height=18).grid(row=i * 2 + 2, column=3, sticky="nw", padx=6)

        fim = ctk.CTkFrame(self.area, fg_color="transparent")
        fim.pack(fill="x")
        ctk.CTkButton(fim, text="Voltar", width=80, command=lambda: self.mostrar_resultados(self.resultados), fg_color=CARTAO, hover_color=self.cor_escura).pack(side="left")
        ctk.CTkButton(fim, text="Ver site do jogo" if da_lista else "Ver na Steam", width=110, command=lambda: webbrowser.open(site), fg_color=CARTAO, hover_color=self.cor_escura).pack(side="left", padx=8)
        ctk.CTkLabel(fim, text="Requisitos de dez/2026. É uma estimativa, não garante FPS." if da_lista else "É uma estimativa, não garante FPS.", font=("Segoe UI", 12), text_color=CINZA).pack(side="right")
