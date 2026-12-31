"""Aba Início: as temperaturas escolhidas e o uso do PC."""
import functools

import customtkinter as ctk

import animacoes
import desenhos
import tema
from temperaturas import escrever

POR_LINHA = 4
MINUTOS_DO_GRAFICO = 5


@functools.lru_cache(maxsize=64)  # os mesmos números voltam o tempo todo
def imagem_do_anel(porcento):
    return ctk.CTkImage(desenhos.anel(porcento, tema.ROXO, "#33333f", 88), size=(88, 88))


class AbaInicio:
    def __init__(self, aba, temperaturas, historico, pecas, abrir_temperaturas, abrir_driver, copiar_diagnostico):
        self.aba, self.temperaturas, self.historico = aba, temperaturas, historico
        self.abrir_temperaturas = abrir_temperaturas
        self.quadros = {}  # chave da temperatura: as partes do cartão dela
        self.montar_depois = None

        topo = tema.vazio(aba)
        topo.pack(fill="x", pady=(0, 8))
        tema.texto(topo, "Temperaturas", 15, True).pack(side="left")
        tema.botao(topo, "Escolher", abrir_temperaturas, nome_do_icone="temperatura", width=100, height=30).pack(side="right")
        self.area = tema.vazio(aba)
        self.area.pack(fill="x")

        self.aviso = tema.cartao(aba, border_color="#5b4a1c")
        ctk.CTkLabel(self.aviso, text="", image=tema.icone("aviso", 20, tema.AMARELO)).pack(side="left", padx=(16, 10), pady=12)
        tema.texto(self.aviso, "Para ver a temperatura do processador, instale o driver gratuito PawnIO e abra o app de novo.", 13, wraplength=430, justify="left").pack(side="left", pady=10)
        tema.botao(self.aviso, "Abrir site", abrir_driver, True, width=100).pack(side="right", padx=14)

        self.titulo_uso = tema.texto(aba, "Uso do PC", 15, True)
        self.titulo_uso.pack(anchor="w", pady=(16, 8))
        linha = tema.vazio(aba)
        linha.pack(fill="x")
        linha.grid_columnconfigure((0, 1, 2), weight=1, uniform="uso")
        self.medidores = [self.criar_medidor(linha, i, *peca) for i, peca in enumerate(pecas)]

        self.botao_diagnostico = tema.botao(aba, "Copiar diagnóstico", copiar_diagnostico, nome_do_icone="copiar", height=30)
        self.botao_diagnostico.pack(side="bottom", anchor="e", pady=(0, 16))

        temperaturas.ao_mudar_escolhas.append(self.mudou)
        temperaturas.ao_mudar_lista.append(self.montar)
        self.area.bind("<Configure>", lambda evento: self.desenhar_graficos())
        self.montar()

    # ----- Uso do PC -----
    def criar_medidor(self, linha, coluna, nome, detalhe):
        cartao = tema.cartao(linha)
        cartao.grid(row=0, column=coluna, sticky="nsew", padx=(0 if coluna == 0 else 6, 0 if coluna == 2 else 6))
        anel = ctk.CTkLabel(cartao, text="--", font=tema.letra(20, True), text_color=tema.TEXTO, compound="center")
        anel.pack(side="left", padx=(14, 10), pady=14)
        textos = tema.vazio(cartao)
        textos.pack(side="left", fill="x", expand=True, padx=(0, 10))
        tema.texto(textos, nome, 14, True).pack(anchor="w")
        rotulo = tema.texto(textos, detalhe, 12, cor=tema.CINZA, wraplength=110, justify="left")
        rotulo.pack(anchor="w", pady=(2, 0))
        return {"anel": anel, "detalhe": rotulo, "ultimo": None, "na_tela": 0, "movimento": None}

    def mostrar_uso(self, usos, detalhe_ram):
        self.medidores[2]["detalhe"].configure(text=detalhe_ram)
        for medidor, uso in zip(self.medidores, usos):
            novo = None if uso is None else round(uso)
            if medidor["ultimo"] == (novo,):
                continue  # igual ao que já está na tela
            medidor["ultimo"] = (novo,)
            self.mover_anel(medidor, novo)

    def mover_anel(self, medidor, novo):
        if medidor["movimento"] is not None:
            medidor["movimento"].parar()
        if novo is None:
            medidor["anel"].configure(image=imagem_do_anel(None), text="--")
            return
        de = medidor["na_tela"]
        desenhado = None

        def desenhar(parte):
            nonlocal desenhado
            agora = round(de + (novo - de) * parte)
            if agora != desenhado:
                desenhado = medidor["na_tela"] = agora
                medidor["anel"].configure(image=imagem_do_anel(agora), text=f"{agora}%")

        medidor["movimento"] = animacoes.animar(medidor["anel"], desenhar, 400)

    # ----- Temperaturas -----
    def mudou(self):
        """A pessoa trocou algo na aba Temperaturas. Espera um pouco para o clique dela não travar."""
        if self.montar_depois is None and [t.chave for t in self.temperaturas.visiveis("app")] != list(self.quadros):
            self.montar_depois = self.aba.after(300, self.montar)

    def montar(self):
        if self.montar_depois is not None:
            self.aba.after_cancel(self.montar_depois)
            self.montar_depois = None
        for item in self.area.winfo_children():
            item.destroy()
        self.quadros = {}
        visiveis = self.temperaturas.visiveis("app")
        if not visiveis:
            vazio = tema.cartao(self.area)
            vazio.pack(fill="x", pady=(0, 10))
            tema.texto(vazio, "Nenhuma temperatura escolhida.", 14, cor=tema.CINZA).pack(side="left", padx=18, pady=22)
            tema.botao(vazio, "Escolher temperaturas", self.abrir_temperaturas, True).pack(side="right", padx=18)
            return
        # Com mais de duas linhas, a parte das temperaturas ganha rolagem.
        dono = self.area
        if len(visiveis) > POR_LINHA * 2:
            dono = tema.rolagem(self.area, height=262)
            dono.pack(fill="x")
        else:
            dono = tema.vazio(self.area)
            dono.pack(fill="x")
        colunas = min(len(visiveis), POR_LINHA)
        dono.grid_columnconfigure(tuple(range(colunas)), weight=1, uniform="temperaturas")
        for i, item in enumerate(visiveis):
            coluna = i % colunas
            cartao = tema.cartao(dono)
            cartao.grid(row=i // colunas, column=coluna, sticky="nsew", padx=(0 if coluna == 0 else 5, 0 if coluna == colunas - 1 else 5), pady=(0, 10))
            tema.texto(cartao, item.nome, 13, cor=tema.CINZA).pack(anchor="w", padx=16, pady=(12, 0))
            linha = tema.vazio(cartao)
            linha.pack(fill="x", padx=16)
            valor = tema.texto(linha, "--", 30, True, height=42)
            valor.pack(side="left")
            maxima = tema.texto(linha, "", 12, cor=tema.CINZA)
            maxima.pack(side="right", anchor="s", pady=(0, 6))
            grafico = ctk.CTkLabel(cartao, text="", height=34)
            grafico.pack(fill="x", padx=3, pady=(2, 8))
            self.quadros[item.chave] = {"item": item, "valor": valor, "maxima": maxima, "grafico": grafico}
        self.atualizar()

    def atualizar(self):
        if self.montar_depois is not None:
            self.montar()  # termina chamando atualizar() de novo
            return
        for quadro in self.quadros.values():
            item = quadro["item"]
            quadro["valor"].configure(text=escrever(item), text_color=self.temperaturas.cor(item))
            quadro["maxima"].configure(text="" if item.maxima is None else f"máx {item.maxima:.0f}°")
        principal = self.temperaturas.principal("cpu")
        if principal is None or principal.valor is None:
            if not self.aviso.winfo_manager():
                self.aviso.pack(fill="x", pady=(2, 0), before=self.titulo_uso)
        else:
            self.aviso.pack_forget()
        self.desenhar_graficos()

    def desenhar_graficos(self):
        if not self.aba.winfo_viewable():
            return
        for quadro in self.quadros.values():
            item, rotulo = quadro["item"], quadro["grafico"]
            escala = ctk.ScalingTracker.get_widget_scaling(rotulo)
            largura, altura = int(rotulo.winfo_width() / escala), 34
            if largura < 40:
                continue
            pontos = self.historico.ultimos(item.chave, MINUTOS_DO_GRAFICO * 60)
            valores = [v for _, v in pontos if v is not None]
            trechos = [[]]
            if valores:
                # Pelo menos 10 graus de altura, para uma variação pequena não parecer enorme.
                meio, metade = (max(valores) + min(valores)) / 2, max(5, (max(valores) - min(valores)) / 2)
                for parte, valor in pontos:
                    if valor is None:
                        trechos.append([])
                    else:
                        trechos[-1].append((2 + parte * (largura - 4), 3 + (meio + metade - valor) / (2 * metade) * (altura - 8)))
            desenho = desenhos.linhas((largura * 2, altura * 2), [(self.temperaturas.cor(item), [[(x * 2, y * 2) for x, y in t] for t in trechos])], 90, 3, 1)
            rotulo.configure(image=ctk.CTkImage(desenho, size=(largura, altura)))
