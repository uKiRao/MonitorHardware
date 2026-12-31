"""Sobreposição: os números que aparecem por cima do jogo e a aba que configura."""
import ctypes
import tkinter as tk

import customtkinter as ctk
from PIL import Image, ImageTk

import config
import tema
from temperaturas import escrever

FUNDO_AO_MOVER = "#2b1a52"
MENOR, MAIOR, NORMAL = 10, 40, 14  # tamanhos da letra
MARGEM = 20  # distância da borda quando está em um canto
ESPIAR = 2000  # milissegundos que ela aparece ao mudar algo com "Mostrar no jogo" desligado

# Cada canto é (lado, altura): 0 = esquerda ou em cima, 1 = direita ou embaixo
CANTOS = {"Em cima, esquerda": (0, 0), "Em cima, direita": (1, 0), "Embaixo, esquerda": (0, 1), "Embaixo, direita": (1, 1)}

user32 = ctypes.WinDLL("user32")
user32.GetAncestor.restype = ctypes.c_void_p
user32.GetAncestor.argtypes = [ctypes.c_void_p, ctypes.c_uint]
user32.GetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int]
user32.SetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_long]
ESTILO = -20  # GWL_EXSTYLE
CLIQUE_ATRAVESSA = 0x20 | 0x08000000  # WS_EX_TRANSPARENT e WS_EX_NOACTIVATE


def deixar_clique_passar(janela, passar=True):
    """Faz o mouse ignorar a janela, para ela não roubar cliques do jogo."""
    janela.update_idletasks()
    numero = user32.GetAncestor(janela.winfo_id(), 2)
    estilo = user32.GetWindowLongW(numero, ESTILO)
    novo = estilo | CLIQUE_ATRAVESSA if passar else estilo & ~CLIQUE_ATRAVESSA
    if novo != estilo:
        user32.SetWindowLongW(numero, ESTILO, novo)


def entre(valor, menor, maior):
    return max(menor, min(maior, valor))


class Sobreposicao:
    def __init__(self, janela, aba, temperaturas, abrir_temperaturas):
        self.aba, self.temperaturas = aba, temperaturas
        self.numeros = {"fps": None, "ram": None}
        self.linhas = []  # (temperatura, "fps" ou "ram", rótulo do nome, rótulo do valor)
        self.papel_de_parede = None
        self.movendo = False  # a pessoa está arrastando na tela de verdade
        self.pegou = None  # onde o mouse pegou o quadrinho
        self.esconder_depois = None
        self.ler_escolhas()

        # ----- Janela que aparece no jogo -----
        self.janela = tk.Toplevel(janela)
        self.janela.overrideredirect(True)
        self.janela.attributes("-topmost", True)
        self.janela.configure(bg="black")
        self.janela.attributes("-transparentcolor", "black")
        self.janela.withdraw()
        self.ligar_mouse(self.janela)

        # ----- Aba: o que mostrar e tamanho -----
        aba.grid_columnconfigure(0, weight=1)
        aba.grid_columnconfigure(1, weight=0)
        esquerda = tema.cartao(aba)
        esquerda.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        tema.titulo(esquerda, "O que mostrar", "sobreposicao").pack(anchor="w", padx=18, pady=(16, 6))
        self.chave_mostrar = self.criar_chave(esquerda, "Mostrar no jogo", "mostrar")
        self.chave_fps = self.criar_chave(esquerda, "FPS", "fps")
        self.chave_ram = self.criar_chave(esquerda, "RAM em uso", "ram")
        tema.botao(esquerda, "Escolher temperaturas", abrir_temperaturas, nome_do_icone="temperatura").pack(fill="x", padx=18, pady=(8, 0))
        self.texto_tamanho = tema.texto(esquerda, "", 14)
        self.texto_tamanho.pack(anchor="w", padx=18, pady=(22, 2))
        self.barra = tema.barra(esquerda, MENOR, MAIOR, self.mudar_tamanho)
        self.barra.set(self.tamanho)
        self.barra.pack(fill="x", padx=14, pady=(0, 18))
        self.barra.bind("<ButtonRelease-1>", lambda evento: self.salvar())

        # ----- Aba: onde fica -----
        direita = tema.cartao(aba)
        direita.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        tema.titulo(direita, "Onde fica", "mover").pack(anchor="w", padx=18, pady=(16, 0))
        tema.texto(direita, "Arraste o quadrinho roxo ou clique em um canto", 13, cor=tema.CINZA).pack(anchor="w", padx=18, pady=(2, 8))
        moldura = ctk.CTkFrame(direita, width=424, height=242, fg_color="#08080b", border_width=3, border_color="#3f3f4e", corner_radius=12)
        moldura.pack(padx=18)
        moldura.pack_propagate(False)
        self.tela = tk.Canvas(moldura, bg="#08080b", highlightthickness=0)
        self.tela.pack(fill="both", expand=True, padx=6, pady=6)
        self.tela.bind("<Configure>", lambda evento: self.desenhar())
        self.tela.bind("<Button-1>", self.clicar_na_miniatura)
        self.tela.bind("<B1-Motion>", self.arrastar_na_miniatura)
        self.tela.bind("<ButtonRelease-1>", self.soltar_na_miniatura)
        self.botao_mover = tema.botao(direita, "Arrastar direto na tela", self.alternar_mover, nome_do_icone="mover")
        self.botao_mover.pack(anchor="w", padx=18, pady=(12, 18))
        temperaturas.ao_mudar_escolhas.append(self.aplicar)
        temperaturas.ao_mudar_lista.append(self.aplicar)
        self.aplicar()

    # ----- Partes repetidas -----
    def ligar_mouse(self, parte):
        parte.bind("<Button-1>", self.pegar_na_tela)
        parte.bind("<B1-Motion>", self.arrastar_na_tela)
        parte.bind("<ButtonRelease-1>", self.soltar_na_tela)

    def criar_chave(self, dono, texto, nome):
        chave = tema.chave(dono, texto, self.mudar_chave)
        chave.pack(anchor="w", padx=18, pady=8)
        if self.ligadas[nome]:
            chave.select()
        return chave

    # ----- Lembrar das escolhas -----
    def ler_escolhas(self):
        guardado = config.ler().get("sobreposicao")
        if not isinstance(guardado, dict):
            guardado = {}

        def numero(nome, padrao, menor, maior):
            valor = guardado.get(nome)
            return entre(valor, menor, maior) if type(valor) in (int, float) else padrao

        self.ligadas = {nome: bool(guardado.get(nome, padrao)) for nome, padrao in [("mostrar", False), ("fps", True), ("ram", False)]}
        # Escolhas da versão 1.4, que continuam guardadas junto.
        self.antigas = {nome: guardado[nome] for nome in ("cpu", "gpu") if isinstance(guardado.get(nome), bool)}
        self.tamanho = int(numero("tamanho", NORMAL, MENOR, MAIOR))
        # A posição livre vai de 0 a 1, assim continua certa em outra resolução.
        self.x, self.y = numero("x", 0, 0, 1), numero("y", 0, 0, 1)
        self.canto = guardado.get("canto", "Em cima, esquerda")
        if self.canto is not None and self.canto not in list(CANTOS):
            self.canto = "Em cima, esquerda"

    def salvar(self):
        config.salvar({"sobreposicao": self.antigas | self.ligadas | {"tamanho": self.tamanho, "canto": self.canto, "x": round(self.x, 4), "y": round(self.y, 4)}})

    # ----- Mostrar e posicionar -----
    def medidas(self):
        """Devolve (largura da tela, altura da tela, largura da sobreposição, altura dela)."""
        self.janela.update_idletasks()
        return self.janela.winfo_screenwidth(), self.janela.winfo_screenheight(), self.janela.winfo_reqwidth(), self.janela.winfo_reqheight()

    def posicionar(self):
        tela_l, tela_a, largura, altura = self.medidas()
        sobra_x, sobra_y = max(1, tela_l - largura), max(1, tela_a - altura)
        if self.canto:
            lado, fim = CANTOS[self.canto]
            x = sobra_x - MARGEM if lado else MARGEM
            y = sobra_y - MARGEM if fim else MARGEM
            self.x, self.y = entre(x / sobra_x, 0, 1), entre(y / sobra_y, 0, 1)
        else:
            x, y = round(self.x * sobra_x), round(self.y * sobra_y)
        self.janela.geometry(f"+{x}+{y}")
        self.desenhar()

    def aplicar(self):
        """Refaz as linhas: o FPS, uma para cada temperatura escolhida, e a RAM no fim."""
        for _, nome, valor in self.linhas:
            nome.destroy()
            valor.destroy()
        itens = [(item, item.curto) for item in self.temperaturas.visiveis("jogo")]
        if self.ligadas["fps"]:
            itens.insert(0, ("fps", "FPS"))
        if self.ligadas["ram"]:
            itens.append(("ram", "RAM"))
        fundo = FUNDO_AO_MOVER if self.movendo else "black"
        self.linhas = []
        for i, (item, curto) in enumerate(itens):
            partes = []
            for coluna, conteudo in enumerate([curto, "--"]):
                rotulo = tk.Label(self.janela, text=conteudo, font=("Segoe UI", self.tamanho, "bold"), bg=fundo, fg="white", cursor="fleur" if self.movendo else "", bd=0, padx=3, pady=0)
                rotulo.grid(row=i, column=coluna, sticky="w" if coluna == 0 else "e")
                self.ligar_mouse(rotulo)
                partes.append(rotulo)
            self.linhas.append((item, *partes))
        self.texto_tamanho.configure(text=f"Tamanho: {self.tamanho}")
        self.escrever_linhas()
        self.posicionar()
        self.mostrar_ou_esconder()

    def escrever_linhas(self):
        for item, _, valor in self.linhas:
            if isinstance(item, str):
                numero = self.numeros[item]
                valor.configure(text="--" if numero is None else f"{numero:.0f}" + ("%" if item == "ram" else ""))
            else:
                valor.configure(text=escrever(item), fg=self.temperaturas.cor(item))

    def atualizar(self, ram):
        self.numeros["ram"] = ram
        self.escrever_linhas()
        self.posicionar()

    def quer_fps(self):
        return self.ligadas["mostrar"] and self.ligadas["fps"]

    def mostrar_fps(self, fps):
        if fps != self.numeros["fps"]:
            self.numeros["fps"] = fps
            self.escrever_linhas()
            self.posicionar()

    def espiar_escolha(self):
        self.espiar()
        self.mostrar_ou_esconder()

    def mostrar_ou_esconder(self):
        if self.ligadas["mostrar"] or self.movendo or self.esconder_depois:
            if self.janela.state() == "withdrawn":
                self.janela.deiconify()
            deixar_clique_passar(self.janela, not self.movendo)
        else:
            self.janela.withdraw()

    def espiar(self):
        """Com "Mostrar no jogo" desligado, aparece um pouco para a pessoa ver a mudança."""
        if self.esconder_depois:
            self.janela.after_cancel(self.esconder_depois)
        self.esconder_depois = self.janela.after(ESPIAR, self.parar_de_espiar)

    def parar_de_espiar(self):
        self.esconder_depois = None
        self.mostrar_ou_esconder()

    # ----- Mudanças feitas na aba -----
    def mudar_chave(self):
        self.ligadas = {"mostrar": bool(self.chave_mostrar.get()), "fps": bool(self.chave_fps.get()), "ram": bool(self.chave_ram.get())}
        self.aplicar()
        self.salvar()

    def mudar_tamanho(self, valor):
        self.tamanho = round(valor)
        self.espiar()
        for _, nome, valor in self.linhas:
            nome.configure(font=("Segoe UI", self.tamanho, "bold"))
            valor.configure(font=("Segoe UI", self.tamanho, "bold"))
        self.texto_tamanho.configure(text=f"Tamanho: {self.tamanho}")
        self.posicionar()
        self.mostrar_ou_esconder()

    def ir_para(self, x, y):
        """Posição livre, de 0 a 1."""
        self.canto = None
        self.x, self.y = entre(x, 0, 1), entre(y, 0, 1)
        self.espiar()
        self.posicionar()
        self.mostrar_ou_esconder()

    def escolher_canto(self, nome):
        self.canto = nome
        self.espiar()
        self.posicionar()
        self.mostrar_ou_esconder()
        self.salvar()

    # ----- Miniatura da tela -----
    def quadrinho(self):
        """Onde fica o quadrinho roxo na miniatura: (esquerda, cima, largura, altura)."""
        tela_l, tela_a, largura, altura = self.medidas()
        mini_l, mini_a = self.tela.winfo_width(), self.tela.winfo_height()
        l = entre(largura / tela_l * mini_l, 16, mini_l)
        a = entre(altura / tela_a * mini_a, 10, mini_a)
        return self.x * (mini_l - l), self.y * (mini_a - a), l, a

    def lugar_do_canto(self, nome):
        mini_l, mini_a = self.tela.winfo_width(), self.tela.winfo_height()
        l, a = mini_l * 0.24, mini_a * 0.24
        lado, fim = CANTOS[nome]
        x, y = (mini_l - l if lado else 0), (mini_a - a if fim else 0)
        return x, y, x + l, y + a

    def desenhar(self):
        if self.tela.winfo_width() < 50:
            return  # a aba ainda não apareceu
        self.tela.delete("all")
        tamanho = self.tela.winfo_width(), self.tela.winfo_height()
        if self.papel_de_parede is None or (self.papel_de_parede.width(), self.papel_de_parede.height()) != tamanho:
            descendo = Image.linear_gradient("L").resize(tamanho)
            degrade = Image.blend(descendo, Image.linear_gradient("L").rotate(90).resize(tamanho), 0.5)  # na diagonal
            self.papel_de_parede = ImageTk.PhotoImage(Image.composite(Image.new("RGB", tamanho, "#0b0b12"), Image.new("RGB", tamanho, "#2c1d55"), degrade), master=self.tela)
        self.tela.create_image(0, 0, image=self.papel_de_parede, anchor="nw")
        for nome in CANTOS:
            aqui = nome == self.canto
            self.tela.create_rectangle(*self.lugar_do_canto(nome), outline=tema.ROXO_CLARO if aqui else "#5d5773", width=1, dash=() if aqui else (4, 4))
        x, y, l, a = self.quadrinho()
        self.tela.create_rectangle(x, y, x + l - 1, y + a - 1, fill=tema.ROXO, outline="white")

    def clicar_na_miniatura(self, evento):
        x, y, l, a = self.quadrinho()
        if x - 4 <= evento.x <= x + l + 4 and y - 4 <= evento.y <= y + a + 4:
            self.pegou = (evento.x - x, evento.y - y)
            return
        for nome in CANTOS:
            x1, y1, x2, y2 = self.lugar_do_canto(nome)
            if x1 <= evento.x <= x2 and y1 <= evento.y <= y2:
                self.escolher_canto(nome)
                return
        # Clicou no meio: o quadrinho vai para lá e já dá para arrastar.
        self.pegou = (l / 2, a / 2)
        self.arrastar_na_miniatura(evento)

    def arrastar_na_miniatura(self, evento):
        if self.pegou:
            _, _, l, a = self.quadrinho()
            sobra_x, sobra_y = max(1, self.tela.winfo_width() - l), max(1, self.tela.winfo_height() - a)
            self.ir_para((evento.x - self.pegou[0]) / sobra_x, (evento.y - self.pegou[1]) / sobra_y)

    def soltar_na_miniatura(self, evento):
        if self.pegou:
            self.pegou = None
            self.salvar()

    # ----- Arrastar na tela de verdade -----
    def alternar_mover(self):
        self.movendo = not self.movendo
        fundo = FUNDO_AO_MOVER if self.movendo else "black"
        for parte in [self.janela] + [rotulo for _, *rotulos in self.linhas for rotulo in rotulos]:
            parte.configure(bg=fundo, cursor="fleur" if self.movendo else "")
        self.botao_mover.configure(text="Arraste a caixa roxa e solte" if self.movendo else "Arrastar direto na tela", fg_color=tema.ROXO if self.movendo else tema.CARTAO_ALTO)
        self.pegou = None
        self.espiar()
        self.mostrar_ou_esconder()

    def pegar_na_tela(self, evento):
        if self.movendo:
            self.pegou = (evento.x_root - self.janela.winfo_x(), evento.y_root - self.janela.winfo_y())

    def arrastar_na_tela(self, evento):
        if self.movendo and self.pegou:
            tela_l, tela_a, largura, altura = self.medidas()
            self.ir_para((evento.x_root - self.pegou[0]) / max(1, tela_l - largura), (evento.y_root - self.pegou[1]) / max(1, tela_a - altura))

    def soltar_na_tela(self, evento):
        if self.movendo and self.pegou:
            self.alternar_mover()
            self.salvar()
