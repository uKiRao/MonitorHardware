"""Procura guias de jogos na Comunidade Steam, só em português. É de graça e não pede conta."""
import collections
import html
import re
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from outros import simplificar

Guia = collections.namedtuple("Guia", "numero titulo resumo estrelas foto")
LIMITE = 3_000_000  # bytes
MOSTRAR = 12

# Palavras que não ajudam a achar o guia
SOBRANDO = set("""a o as os um uma uns umas de do da dos das em no na nos nas por pelo pela para pra pro com sem e ou que qual quais quem quando onde como
eu ele ela me meu minha meus minhas se te seu sua ao aos esse essa este esta isso ser ter ta esta estou posso quero preciso consigo fazer faco faz faz-se
passar passo vencer venco matar mato derrotar derroto ganhar ganho achar acho encontrar encontro pegar pego conseguir usar uso jogar jogo jogos guia guias
melhor melhores bom boa bons boas""".split())
# Palavras comuns de cada idioma, para saber em qual o guia está escrito.
IDIOMAS = {
    "portugues": set("de do da dos das em no na nos nas para pra como voce nao com todos todas os um uma seu sua que por mais este esse guia conquista conquistas pt br ptbr portugues brasil sao fazer tudo sobre".split()),
    "ingles": set("the of to in on and for you your this is are with how all a an guide will from at it that i do be get make every best tips by or".split()),
    "espanhol": set("el los las del una un con de en y para como guia juego tu muy todos todas logros es lo que por mas este esta todo la al se su sobre".split()),
}


# ----- A pergunta -----
def palavras_da_pergunta(pergunta):
    """"como fazer build de mago" vira ["build", "mago"]."""
    todas = simplificar(pergunta)
    return [p for p in todas if p not in SOBRANDO] or todas


# ----- A Steam -----
def endereco(jogo, texto, brasileiro):
    ordem = "textsearch" if texto else "toprated"
    dados = {"searchText": texto, "browsefilter": ordem, "browsesort": ordem}
    if brasileiro:
        dados["requiredtags[]"] = "Brazilian"
    return f"https://steamcommunity.com/app/{jogo}/guides/?{urllib.parse.urlencode(dados)}"


def pedir(link):
    pedido = urllib.request.Request(link, headers={"User-Agent": "MonitorHardware"})
    with urllib.request.urlopen(pedido, timeout=15) as resposta:
        return resposta.read(LIMITE).decode("utf-8", "replace")


def limpar(texto):
    texto = html.unescape(re.sub(r"<[^>]+>", " ", texto))
    texto = "".join(letra if letra.isprintable() and letra not in "\u3164\u2800\u200b" else " " for letra in texto)
    return " ".join(texto.split())


class PedeIdade(Exception):
    """A Steam quer que a pessoa confirme a idade antes de mostrar os guias desse jogo."""


def ler_pagina(pagina, brasileiro=False):
    guias = []
    if "workshopItemCollectionContainer" not in pagina and re.search("agecheck|age_gate|contentcheck", pagina):
        raise PedeIdade
    for pedaco in pagina.split('class="workshopItemCollectionContainer"')[1:]:
        def achar(padrao):
            achado = re.search(padrao, pedaco, re.DOTALL)
            return achado[1] if achado else ""

        numero, titulo = achar(r'data-publishedfileid="(\d+)"'), limpar(achar(r'workshopItemTitle">(.*?)</div>'))
        if not numero or not any(letra.isalnum() for letra in titulo):
            continue
        resumo = limpar(achar(r'workshopItemShortDesc">(.*?)</div>')).strip(". ")
        if not em_portugues(f"{titulo} {resumo}", brasileiro):
            continue
        estrelas = achar(r'fileRating"\s+src="[^"]*/(\d)-star')
        guias.append(Guia(numero, titulo, resumo, int(estrelas or 0), html.unescape(achar(r'workshopItemPreviewImage[^"]*"\s+src="(https://[^"]+)"'))))
    return guias


def em_portugues(texto, brasileiro=False):
    palavras = simplificar(texto)
    vezes = {idioma: sum(p in comuns for p in palavras) for idioma, comuns in IDIOMAS.items()}
    vezes["portugues"] += 3 * len(re.findall(r"[ãõ]|ç", texto.lower()))
    vezes["espanhol"] += 3 * len(re.findall(r"[ñ¿¡]", texto.lower()))
    if vezes["portugues"] == vezes["espanhol"]:
        return brasileiro and vezes["portugues"] > vezes["ingles"]  # frase curta: vale a etiqueta de quem escreveu
    return vezes["portugues"] > max(vezes["ingles"], vezes["espanhol"])


# ----- Escolher os melhores -----
def combina(palavra, texto):
    """Ignora o final, para "conquistas" achar "conquista"."""
    comeco = palavra[:max(4, len(palavra) - 2)]
    return any(outra == palavra or len(comeco) >= 4 and outra.startswith(comeco) for outra in texto)


def nota(guia, palavras):
    titulo, resumo = simplificar(guia.titulo), simplificar(guia.resumo)
    pontos = guia.estrelas * 5 - (12 if len(guia.resumo) < 15 else 0)
    if palavras:
        no_titulo = sum(combina(p, titulo) for p in palavras) / len(palavras)
        no_resumo = sum(combina(p, resumo) for p in palavras) / len(palavras)
        pontos += 60 * no_titulo + 25 * no_resumo
        if not no_titulo and not no_resumo:
            pontos -= 30  # a palavra só aparece lá dentro do guia
    return pontos


def procurar(jogo, pergunta=""):
    """Os melhores guias em português para a pergunta. Sem pergunta, os mais bem avaliados do jogo."""
    palavras = palavras_da_pergunta(pergunta)
    # Nem todo brasileiro coloca a etiqueta de idioma, então procura com e sem ela.
    with ThreadPoolExecutor(2) as ajudantes:
        listas = list(ajudantes.map(lambda brasileiro: ler_pagina(pedir(endereco(jogo, " ".join(palavras), brasileiro)), brasileiro), (True, False)))
    melhores = {}
    for guia in sorted((guia for lista in listas for guia in lista), key=lambda guia: nota(guia, palavras), reverse=True):
        melhores.setdefault(" ".join(simplificar(guia.titulo)), guia)  # o mesmo guia às vezes foi publicado de novo
    return list(melhores.values())[:MOSTRAR]


def link_do_guia(guia):
    return f"https://steamcommunity.com/sharedfiles/filedetails/?id={guia.numero}"


def link_do_youtube(jogo, pergunta):
    return "https://www.youtube.com/results?" + urllib.parse.urlencode({"search_query": f"{jogo} {pergunta or 'guia'}".strip()})
