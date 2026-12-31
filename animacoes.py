"""Movimentos curtos da tela. Se a pessoa desligou os efeitos de animação no Windows, tudo muda na hora."""
import ctypes
import time
from tkinter import TclError

import customtkinter as ctk

QUADRO = 15  # milésimos de segundo entre um desenho e outro
MAIOR_PASSO = 0.04  # se o app ficar ocupado, o movimento continua de onde estava em vez de pular


def ligadas():
    resposta = ctypes.c_int(1)
    ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(resposta), 0)  # SPI_GETCLIENTAREAANIMATION
    return bool(resposta.value)


class animar:
    """Chama desenhar(parte), com a parte indo de 0 a 1: rápido no começo e devagar no fim."""

    def __init__(self, dono, desenhar, duracao=160):
        self.dono, self.desenhar, self.duracao = dono, desenhar, duracao / 1000
        self.andou, self.antes, self.espera = 0, None, None
        if dono.winfo_viewable() and ligadas():
            desenhar(0)
            self.espera = dono.after(QUADRO, self.passo)
        else:
            desenhar(1)

    def passo(self):
        self.espera = None
        agora = time.perf_counter()
        self.andou += QUADRO / 1000 if self.antes is None else min(MAIOR_PASSO, agora - self.antes)
        self.antes = agora
        parte = min(1, self.andou / self.duracao)
        try:
            if not self.dono.winfo_exists():
                return
            self.desenhar(1 - (1 - parte) ** 3)
            if parte < 1:
                self.espera = self.dono.after(QUADRO, self.passo)
        except TclError:
            pass  # a peça sumiu da tela no meio do movimento

    def parar(self):
        if self.espera is not None:
            self.dono.after_cancel(self.espera)
            self.espera = None

    def terminar(self):
        """Pula para o final, se ainda estiver andando."""
        if self.espera is not None:
            self.parar()
            self.desenhar(1)


def misturar(de, para, parte):
    """A cor que fica no caminho entre duas."""
    pares = [(int(de[i:i + 2], 16), int(para[i:i + 2], 16)) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(a + (b - a) * parte):02x}" for a, b in pares)


def surgir(janela):
    """Uma janelinha aparece aos poucos, já desenhada."""
    if not ligadas():
        return
    janela.attributes("-alpha", 0)
    janela.after(60, lambda: animar(janela, lambda parte: janela.attributes("-alpha", parte), 140))


class Botao(ctk.CTkButton):
    """O botão da biblioteca, mas a cor muda aos poucos."""
    pintado = None  # a cor que está na tela agora
    movimento = None

    def cor_normal(self):
        return self._apply_appearance_mode(self._bg_color if self._fg_color == "transparent" else self._fg_color)

    def pintar(self, cor):
        self.pintado = cor
        self._canvas.itemconfig("inner_parts", outline=cor, fill=cor)
        for rotulo in (self._text_label, self._image_label):
            if rotulo is not None:
                rotulo.configure(bg=cor)

    def ir_para(self, cor, duracao):
        if self.movimento is not None:
            self.movimento.parar()
        de = self.pintado or cor
        if de != cor:
            self.movimento = animar(self, lambda parte: self.pintar(misturar(de, cor, parte)), duracao)

    def _draw(self, no_color_updates=False):
        super()._draw(no_color_updates)
        if no_color_updates is False:
            if self.movimento is not None:
                self.movimento.parar()
            self.pintado = self.cor_normal()
        elif self.pintado is not None:
            self.pintar(self.pintado)  # mudou só o tamanho: continua com a cor em que estava

    def configure(self, require_redraw=False, **opcoes):
        antes = self.pintado
        super().configure(require_redraw, **opcoes)
        if "fg_color" in opcoes and antes is not None:
            self.pintar(antes)
            self.ir_para(self.cor_normal(), 160)

    def _on_enter(self, event=None):
        self._mouse_inside = True
        if self._hover and self._state == "normal":
            self.ir_para(self.cor_normal() if self._hover_color is None else self._apply_appearance_mode(self._hover_color), 110)

    def _on_leave(self, event=None):
        self._mouse_inside = False
        self._click_animation_running = False
        self.ir_para(self.cor_normal(), 160)


class Chave(ctk.CTkSwitch):
    """A chave da biblioteca, mas a bolinha desliza."""
    posicao = None  # de 0 a 1 durante o movimento
    movimento = None

    def _draw(self, no_color_updates=False):
        if self.posicao is None:
            super()._draw(no_color_updates)
            return
        # A biblioteca só sabe desenhar nas pontas, então trocamos a posição que ela pede.
        nome = "draw_rounded_slider_with_border_and_button"
        original = getattr(self._draw_engine, nome)
        setattr(self._draw_engine, nome, lambda *medidas: original(*medidas[:-2], self.posicao, medidas[-1]))
        try:
            super()._draw(no_color_updates)
        finally:
            delattr(self._draw_engine, nome)

    def toggle(self, event=None):
        if self._state != "normal":
            return
        if self.movimento is not None:
            self.movimento.parar()
        de = self.posicao if self.posicao is not None else float(self._check_state)
        self.posicao = de

        def deslizar(parte):
            self.posicao = None if parte == 1 else de + (float(self._check_state) - de) * parte
            self._draw(no_color_updates=True)

        super().toggle(event)
        if self.winfo_exists():
            self.movimento = animar(self, deslizar, 150)
