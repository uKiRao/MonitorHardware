"""Aba Discos: o uso, a velocidade e o espaço de cada disco do PC."""
import customtkinter as ctk

import tema
from discos import CHEIO, escrever_tamanho, escrever_uso, escrever_velocidade
from inicio import imagem_do_anel


class AbaDiscos:
    def __init__(self, aba, discos, ao_escolher_no_jogo):
        self.discos, self.ao_escolher_no_jogo = discos, ao_escolher_no_jogo
        self.quadros = []
        self.area = tema.rolagem(aba)
        self.area.pack(fill="both", expand=True, pady=(0, 16))
        self.area.grid_columnconfigure((0, 1), weight=1, uniform="discos")
        discos.ao_mudar_lista.append(self.montar)
        self.montar()

    def montar(self):
        for item in self.area.winfo_children():
            item.destroy()
        self.quadros = [self.criar_cartao(i, disco) for i, disco in enumerate(self.discos.lista)]
        if not self.quadros:
            tema.texto(self.area, "Procurando os discos...", 14, cor=tema.CINZA).grid(row=0, column=0, sticky="w", pady=8)
        self.atualizar()

    def criar_cartao(self, i, disco):
        cartao = tema.cartao(self.area)
        cartao.grid(row=i // 2, column=i % 2, sticky="nsew", padx=(0, 6) if i % 2 == 0 else (6, 0), pady=(0, 12))
        topo = tema.vazio(cartao)
        topo.pack(fill="x", padx=18, pady=(14, 0))
        tema.titulo(topo, disco.nome, "discos").pack(side="left")
        tema.texto(topo, disco.tipo, 12, True, cor=tema.ROXO_CLARO).pack(side="right")
        tema.texto(cartao, disco.modelo, 12, cor=tema.CINZA).pack(anchor="w", padx=18)

        meio = tema.vazio(cartao)
        meio.pack(fill="x", padx=18, pady=(8, 4))
        anel = ctk.CTkLabel(meio, text="--", font=tema.letra(20, True), text_color=tema.TEXTO, compound="center")
        anel.pack(side="left", padx=(0, 16))
        textos = tema.vazio(meio)
        textos.pack(side="left", fill="x", expand=True)
        tema.texto(textos, "Uso agora", 14, True).pack(anchor="w")
        velocidades = tema.texto(textos, "", 12, cor=tema.CINZA, justify="left", height=36)
        velocidades.pack(anchor="w", pady=(2, 0))

        espacos = {}
        for parte in disco.partes:
            linha = tema.vazio(cartao)
            linha.pack(fill="x", padx=18, pady=(8, 0))
            tema.texto(linha, "Espaço" if len(disco.letras) == 1 else f"Espaço no {parte.letra}", 13, True).pack(side="left")
            livre = tema.texto(linha, "", 12, cor=tema.CINZA)
            livre.pack(side="right")
            barra = ctk.CTkProgressBar(cartao, height=8, corner_radius=4, fg_color="#33333f", progress_color=tema.ROXO)
            barra.pack(fill="x", padx=18, pady=(4, 0))
            espacos[parte.letra] = livre, barra

        chave = tema.chave(cartao, "Mostrar na sobreposição", lambda: self.escolheu(disco, chave))
        chave.pack(side="bottom", anchor="w", padx=18, pady=(14, 16))
        if self.discos.aparece(disco):
            chave.select()
        return {"disco": disco, "anel": anel, "velocidades": velocidades, "espacos": espacos}

    def escolheu(self, disco, chave):
        self.discos.escolher(disco, bool(chave.get()))
        self.ao_escolher_no_jogo()

    def atualizar(self):
        for quadro in self.quadros:
            disco = quadro["disco"]
            quadro["anel"].configure(image=imagem_do_anel(None if disco.uso is None else round(disco.uso)), text=escrever_uso(disco))
            quadro["velocidades"].configure(text=f"Lendo {escrever_velocidade(disco.lendo)}\nGravando {escrever_velocidade(disco.gravando)}")
            for parte in disco.partes:
                if parte.letra in quadro["espacos"]:
                    livre, barra = quadro["espacos"][parte.letra]
                    cheio = parte.usado / parte.total >= CHEIO
                    texto = f"{escrever_tamanho(parte.total - parte.usado)} livres de {escrever_tamanho(parte.total)}"
                    livre.configure(text="Quase cheio: " + texto if cheio else texto)
                    barra.configure(progress_color=tema.VERMELHO if cheio else tema.ROXO)
                    barra.set(parte.usado / parte.total)
