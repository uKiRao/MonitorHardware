"""Aba Guias: escolhe o jogo e mostra os guias da Steam, em português e em inglês."""
import webbrowser

import customtkinter as ctk

import capas
import config
import guias
import tema
from busca import BuscaDeJogos
from tema import CARTAO

CAPA = "https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/{}/header.jpg"
POPULARES = [
    (1245620, "ELDEN RING"), (730, "Counter-Strike 2"), (271590, "Grand Theft Auto V"), (413150, "Stardew Valley"), (367520, "Hollow Knight"), (1030300, "Hollow Knight: Silksong"),
    (105600, "Terraria"), (374320, "DARK SOULS III"), (1174180, "Red Dead Redemption 2"), (892970, "Valheim"), (381210, "Dead by Daylight"), (108600, "Project Zomboid"),
]
ASSUNTOS = ["Começo", "Build", "Chefes", "Conquistas", "Mapa"]
FOTO = (44, 44)


class AbaGuias(BuscaDeJogos):
    titulo_da_grade = "Escolha um jogo"

    def __init__(self, aba, recados):
        self.jogo = None  # (número na Steam ou None, nome, capa)
        self.lista = None  # onde ficam os guias, quando há um jogo escolhido
        guardados = config.ler().get("guias_recentes")
        self.recentes = [tuple(r) for r in guardados if isinstance(r, list) and len(r) == 3 and type(r[0]) is int and all(isinstance(p, str) for p in r[1:])][:4] if isinstance(guardados, list) else []
        super().__init__(aba, recados)

    # ----- Escolher o jogo -----
    def populares(self):
        usados = {numero for numero, *_ in self.recentes}
        return (self.recentes + [(numero, nome, CAPA.format(numero)) for numero, nome in POPULARES if numero not in usados])[:12]

    def limpar(self):
        super().limpar()
        self.jogo = self.lista = None

    def abrir(self, jogo):
        if isinstance(jogo, dict):  # da nossa lista de jogos fora da Steam
            escolhido = jogo.get("steam"), jogo["nome"], jogo.get("capa", "")
        else:
            escolhido = next(item for item in self.resultados + self.populares() if item[0] == jogo)
        self.cancelar_sugestoes("")
        if self.campo.get():
            self.campo.delete(0, "end")
            self.campo.winfo_toplevel().focus_set()  # sem o cursor, o "Nome do jogo" volta a aparecer
        self.limpar()
        self.jogo = escolhido
        if escolhido[0] is not None:
            self.recentes = ([escolhido] + [r for r in self.recentes if r[0] != escolhido[0]])[:4]
            config.salvar({"guias_recentes": self.recentes})
        self.montar()
        self.procurar()

    def trocar_jogo(self):
        self.cancelar_sugestoes("")  # os guias que ainda estiverem chegando não valem mais
        self.mostrar_populares()

    # ----- O jogo escolhido -----
    def montar(self):
        _, nome, capa = self.jogo
        cartao = tema.cartao(self.area)
        cartao.pack(fill="x")
        foto = ctk.CTkLabel(cartao, text="", image=self.imagem(capas.com_inicial(nome, capas.NO_RESULTADO), capas.NO_RESULTADO))
        foto.pack(side="left", padx=14, pady=14)
        self.carregar_capas([(foto, capa)], capas.NO_RESULTADO)
        lado = tema.vazio(cartao)
        lado.pack(side="left", fill="both", expand=True, padx=(0, 14), pady=12)
        topo = tema.vazio(lado)
        topo.pack(fill="x")
        tema.texto(topo, nome if len(nome) <= 40 else nome[:38] + "...", 17, True).pack(side="left")
        tema.botao(topo, "Trocar jogo", self.trocar_jogo, nome_do_icone="voltar", width=110, height=28).pack(side="right")
        linha = tema.vazio(lado)
        linha.pack(fill="x", pady=(8, 0))
        self.pergunta = ctk.CTkEntry(linha, placeholder_text="Procurar nos guias. Exemplo: build de mago", height=36, border_width=1, border_color=tema.BORDA, fg_color=tema.CARTAO_ALTO, text_color=tema.TEXTO, placeholder_text_color=tema.CINZA, font=tema.letra(14), corner_radius=9)
        self.pergunta.pack(side="left", fill="x", expand=True)
        self.pergunta.bind("<Return>", lambda evento: self.procurar())
        tema.botao(linha, "Procurar", self.procurar, True, width=100, height=36).pack(side="left", padx=(8, 0))

        assuntos = tema.vazio(self.area)
        assuntos.pack(fill="x", pady=(10, 8))
        tema.botao(assuntos, "YouTube", self.abrir_videos, nome_do_icone="video", width=96, height=30).pack(side="right")
        for assunto in ASSUNTOS:
            tema.botao(assuntos, assunto, lambda assunto=assunto: self.usar_assunto(assunto), width=84, height=30, corner_radius=15, fg_color=CARTAO, border_width=1, border_color=tema.BORDA).pack(side="left", padx=(0, 7))
        self.lista = tema.rolagem(self.area)
        self.lista.pack(fill="both", expand=True, pady=(0, 14))

    def usar_assunto(self, assunto):
        self.pergunta.delete(0, "end")
        self.pergunta.insert(0, assunto)
        self.procurar()

    def abrir_videos(self):
        webbrowser.open(guias.link_do_youtube(self.jogo[1], self.pergunta.get().strip()))

    # ----- Os guias -----
    def avisar(self, texto):
        if self.lista is None:
            super().avisar(texto)
            return
        self.limpar_lista()
        tema.texto(self.lista, texto, 14, cor=tema.CINZA, wraplength=680, justify="left").pack(anchor="w", padx=4, pady=6)

    def limpar_lista(self):
        for item in self.lista.winfo_children():
            item.destroy()
        self.lista._parent_canvas.yview_moveto(0)

    def procurar(self):
        numero, nome, _ = self.jogo
        pergunta = self.pergunta.get().strip()
        if numero is None:
            self.avisar("Este jogo não tem guias na Steam. Use o botão YouTube.")
            return
        self.avisar("Procurando guias...")

        def buscar():
            try:
                return guias.procurar(numero, pergunta, nome)
            except guias.Aviso as aviso:
                return aviso

        self.buscar_na_internet(buscar, lambda achados: self.mostrar_guias(achados, numero, pergunta))

    def mostrar_guias(self, achados, numero, pergunta):
        if isinstance(achados, guias.Aviso) or not achados:
            self.avisar(str(achados) if achados else f"Não achei nenhum guia sobre “{pergunta}”." if pergunta else "Não achei nenhum guia.")
            tema.botao(self.lista, "Ver na Steam", lambda: webbrowser.open(guias.endereco(numero, pergunta)), True, nome_do_icone="site").pack(anchor="w", padx=4, pady=8)
            return
        self.limpar_lista()
        fotos = []
        parte = None
        for guia in achados:
            idioma = "Em português" if guia.portugues else "Em inglês"
            if not pergunta:
                nova = idioma
            else:
                nova = "Também falam disso" if guia.citado else "Guias sobre isso"
            if nova != parte:
                tema.texto(self.lista, nova, 14, True).pack(anchor="w", padx=4, pady=(4 if parte is None else 10, 8))
                parte = nova
            titulo = guia.titulo if len(guia.titulo) <= 80 else guia.titulo[:78] + "..."
            resumo = f"Cita “{guia.citado}”" if guia.citado else guia.resumo[:64] + ("..." if len(guia.resumo) > 64 else "")
            detalhes = [texto for texto in ("★" * guia.estrelas, idioma if pergunta else "", resumo) if texto]
            botao = tema.botao(self.lista, f"{titulo}\n{'  •  '.join(detalhes)}", lambda guia=guia: webbrowser.open(guias.link_do_guia(guia)), image=self.imagem(capas.com_inicial(guia.titulo, FOTO), FOTO), anchor="w", height=60, corner_radius=12, border_width=1, border_color=tema.BORDA, fg_color=CARTAO)
            botao._text_label.configure(justify="left")
            botao.pack(fill="x", pady=(0, 7))
            fotos.append((botao, guia.foto))
        self.carregar_capas(fotos, FOTO)
