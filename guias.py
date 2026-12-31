"""Procura guias de jogos na Comunidade Steam, em português e em inglês. É de graça e não pede conta."""
import collections
import html
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from outros import simplificar

Guia = collections.namedtuple("Guia", "numero titulo resumo estrelas portugues foto citado")
LIMITE = 3_000_000  # bytes
MOSTRAR = 10  # de cada idioma

# Palavras que não ajudam a achar o guia
SOBRANDO = set("""a o as os um uma uns umas de do da dos das em no na nos nas por pelo pela para pra pro com sem e ou que qual quais quem quando onde como
eu ele ela me meu minha meus minhas se te seu sua ao aos esse essa este esta isso ser ter ta esta estou posso quero preciso consigo fazer faco faz faz-se
passar passo vencer venco matar mato derrotar derroto ganhar ganho achar acho encontrar encontro pegar pego conseguir usar uso jogar jogo jogos guia guias
melhor melhores bom boa bons boas fica ficam tem existe chego chegar sobre""".split())
# O começo da palavra em português: a palavra em inglês. "mag" não entra porque pegaria "magma".
TRADUCOES = {
    "mago": "mage", "maga": "mage", "magia": "magic", "feitic": "spell", "guerreir": "warrior", "arqueir": "archer", "ladin": "rogue", "ladra": "thief", "assassin": "assassin",
    "paladin": "paladin", "clerig": "cleric", "cavaleir": "knight", "samura": "samurai", "tanque": "tank", "curandeir": "healer", "classe": "class", "personage": "character",
    "chefe": "boss", "chefao": "boss", "chefoes": "boss", "inimig": "enemy", "arma": "weapon", "espada": "sword", "arco": "bow", "cajado": "staff", "escudo": "shield", "lanca": "spear", "machado": "axe",
    "armadura": "armor", "roupa": "outfit", "anel": "ring", "aneis": "ring", "talism": "talisman", "item": "item", "itens": "items", "comec": "beginner", "inici": "beginner", "iniciante": "beginner", "novato": "beginner", "dica": "tips",
    "conquista": "achievement", "trofeu": "achievement", "mapa": "map", "segred": "secret", "escondid": "hidden", "missao": "quest", "missoes": "quest", "historia": "story", "final": "ending", "finais": "ending",
    "dinheir": "money", "ouro": "gold", "experienc": "xp", "nivel": "level", "habilidade": "skill", "atribut": "stats", "mira": "crosshair", "recuo": "recoil", "fumaca": "smoke", "granada": "grenade", "sensibilidade": "sensitivity",
    "configurac": "settings", "travan": "stutter", "travament": "crash", "desempenh": "performance", "otimiz": "optimization", "fazenda": "farm", "peixe": "fish", "pesca": "fishing", "pescar": "fishing", "semente": "seed", "plantac": "crop",
    "casa": "house", "constru": "building", "receita": "recipe", "criac": "crafting", "minerio": "ore", "mina": "mine", "presente": "gift", "casament": "marriage", "casar": "marriage", "carro": "car", "veicul": "vehicle",
    "sobreviv": "survival", "assassino": "killer", "caverna": "cave", "chave": "key", "porta": "door", "portal": "portal", "armadilh": "trap", "enigma": "puzzle", "quebracabeca": "puzzle", "forte": "strong", "rapido": "fast", "gelo": "ice", "fogo": "fire", "raio": "lightning", "sangue": "bleed", "veneno": "poison",
    "expans": "dlc", "lendari": "legendary", "secret": "secret", "raro": "rare", "local": "location", "onde": "where", "ordem": "order", "todos": "all", "todas": "all", "lista": "list", "servidor": "server", "amigo": "coop", "cooperativ": "coop",
}
# Palavras comuns de cada idioma, para saber em qual o guia está escrito.
IDIOMAS = {
    "portugues": set("de do da dos das em no na nos nas para pra como voce nao com todos todas os um uma seu sua que por mais este esse guia conquista conquistas pt br ptbr portugues brasil sao fazer tudo sobre onde pegar conseguir fica melhor melhores muito jogo jogos meu minha chefe chefes dica dicas iniciantes missao missoes tambem ganhar voces ate isso ele ela rapido".split()),
    "ingles": set("the of to in on and for you your this is are with how all a an guide will from at it that i do be get make every best tips by or".split()),
    "espanhol": set("el los las del una un con de en y para como guia juego tu muy todos todas logros es lo que por mas este esta todo la al se su sobre".split()),
    # Polonês, francês, italiano, alemão e turco: o app não mostra.
    "outros": set("w z sie jest jak dla oraz po polsku poradnik pl wszystkie gry na do le les du des et pour une dans vous fr il di che per gli della sono der die das und ist mit ein fur von ve bir icin nasil tum tr".split()),
}


# ----- A pergunta -----
def principal(pergunta, jogo=""):
    """"como pego a Rios de Sangue no Elden Ring" vira "Rios de Sangue"."""
    palavras = re.findall(r"[\w'-]+", pergunta)
    sobrando = SOBRANDO | set(simplificar(jogo))

    def sobra(palavra):
        return all(parte in sobrando for parte in simplificar(palavra))

    inicio, fim = 0, len(palavras)
    while inicio < fim and sobra(palavras[inicio]):
        inicio += 1
    while fim > inicio and sobra(palavras[fim - 1]):
        fim -= 1
    return " ".join(palavras[inicio:fim] or palavras)


def traduzir(palavra):
    # Vale o começo mais comprido que combinar, para "assassino" não virar "assassin".
    comecos = [c for c in TRADUCOES if palavra.startswith(c) and (len(c) >= 5 or len(palavra) - len(c) <= 2)]
    return TRADUCOES[max(comecos, key=len)] if comecos else palavra


def traduzir_nome(nome):
    """Nomes de itens e lugares não cabem na lista acima, então pergunta a um tradutor gratuito."""
    busca = urllib.parse.urlencode({"q": nome, "langpair": "pt-br|en"})
    try:
        traducao = json.loads(pedir(f"https://api.mymemory.translated.net/get?{busca}"))["responseData"]["translatedText"]
        palavras = re.findall(r"\w[\w'-]*", traducao.lower().replace("’", "'"))
    except (OSError, ValueError, KeyError, TypeError):
        return nome
    return " ".join(palavras[1:] if palavras[:1] == ["the"] else palavras) or nome


# ----- A Steam -----
def endereco(jogo, texto, etiqueta=""):
    ordem = "textsearch" if texto else "toprated"
    dados = {"searchText": texto, "browsefilter": ordem, "browsesort": ordem}
    if etiqueta:
        dados["requiredtags[]"] = etiqueta
    return f"https://steamcommunity.com/app/{jogo}/guides/?{urllib.parse.urlencode(dados)}"


def pedir(link):
    pedido = urllib.request.Request(link, headers={"User-Agent": "MonitorHardware"})
    with urllib.request.urlopen(pedido, timeout=15) as resposta:
        return resposta.read(LIMITE).decode("utf-8", "replace")


def limpar(texto):
    texto = html.unescape(re.sub(r"<[^>]+>", " ", texto))
    texto = "".join(letra if letra.isprintable() and letra not in "\u3164\u2800\u200b" else " " for letra in texto)
    return " ".join(texto.split())


class Aviso(Exception):
    """Algo que a pessoa precisa saber, já escrito para ela."""


def ler_pagina(pagina, etiqueta=""):
    guias = []
    if "workshopItemCollectionContainer" not in pagina and re.search("agecheck|age_gate|contentcheck", pagina):
        raise Aviso("A Steam pede para confirmar a idade antes de mostrar os guias deste jogo.")
    for pedaco in pagina.split('class="workshopItemCollectionContainer"')[1:]:
        def achar(padrao):
            achado = re.search(padrao, pedaco, re.DOTALL)
            return achado[1] if achado else ""

        numero, titulo = achar(r'data-publishedfileid="(\d+)"'), limpar(achar(r'workshopItemTitle">(.*?)</div>'))
        if not numero or not any(letra.isalnum() for letra in titulo):
            continue
        resumo = limpar(achar(r'workshopItemShortDesc">(.*?)</div>')).strip(". ")
        portugues = em_portugues(f"{titulo} {resumo}", etiqueta == "Brazilian")
        if not portugues and (etiqueta != "English" or not em_ingles(f"{titulo} {resumo}")):
            continue
        estrelas = achar(r'fileRating"\s+src="[^"]*/(\d)-star')
        guias.append(Guia(numero, titulo, resumo, int(estrelas or 0), portugues, html.unescape(achar(r'workshopItemPreviewImage[^"]*"\s+src="(https://[^"]+)"')), ""))
    return guias


def contar_idiomas(texto):
    palavras = simplificar(texto)
    vezes = {idioma: sum(p in comuns for p in palavras) for idioma, comuns in IDIOMAS.items()}
    vezes["portugues"] += 3 * len(re.findall(r"[ãõ]|ç", texto.lower()))
    vezes["espanhol"] += 3 * len(re.findall(r"[ñ¿¡]", texto.lower()))
    vezes["outros"] += 3 * len(re.findall(r"[ąęłśżźćńğışœßøåæäöüùèì]", texto.lower()))
    return vezes


def em_portugues(texto, brasileiro=False):
    vezes = contar_idiomas(texto)
    if vezes["portugues"] == vezes["espanhol"]:
        return brasileiro and vezes["portugues"] > max(vezes["ingles"], vezes["outros"])  # frase curta: vale a etiqueta de quem escreveu
    return vezes["portugues"] > max(vezes["ingles"], vezes["espanhol"], vezes["outros"])


def em_ingles(texto):
    """Para guias com a etiqueta de inglês: tem gente que marca todos os idiomas, até em guia russo."""
    vezes = contar_idiomas(texto)
    letras = [letra for letra in texto if letra.isalpha()]
    return vezes["ingles"] >= max(vezes["espanhol"], vezes["outros"]) and sum(letra.isascii() for letra in letras) >= len(letras) * 0.9


# ----- Escolher os melhores -----
def combina(palavra, texto):
    """Ignora o final, para "conquistas" achar "conquista"."""
    comeco = palavra[:max(4, len(palavra) - 2)]
    return any(outra == palavra or len(comeco) >= 4 and outra.startswith(comeco) for outra in texto)


def nota(guia, pares):
    """pares = [(palavra em português, em inglês), ...]."""
    titulo, resumo = simplificar(guia.titulo), simplificar(guia.resumo)
    pontos = guia.estrelas * 5 - (12 if len(guia.resumo) < 15 else 0)
    if pares:
        no_titulo = sum(any(combina(p, titulo) for p in par) for par in pares) / len(pares)
        no_resumo = sum(any(combina(p, resumo) for p in par) for par in pares) / len(pares)
        pontos += 60 * no_titulo + 25 * no_resumo
    return pontos


def fala_de(guia, palavras):
    """Todas as palavras aparecem no título ou no resumo."""
    texto = simplificar(f"{guia.titulo} {guia.resumo}")
    return all(combina(palavra, texto) for palavra in palavras)


def buscar(jogo, frase, etiqueta):
    """Entre aspas, a Steam só devolve os guias que têm a frase igualzinha. Sem aspas, basta uma palavra."""
    exata = " " in frase
    guias = ler_pagina(pedir(endereco(jogo, f'"{frase}"' if exata else frase, etiqueta)), etiqueta)
    palavras = [p for p in simplificar(frase) if p not in SOBRANDO and p not in ("of", "the")]
    if exata and not guias:  # ninguém escreveu desse jeito: vale quem tem todas as palavras no título ou no resumo
        guias = [guia for guia in ler_pagina(pedir(endereco(jogo, " ".join(palavras), etiqueta)), etiqueta) if fala_de(guia, palavras)]
    # Quando o assunto só aparece dentro do guia, a lista avisa.
    return [guia if not frase or fala_de(guia, palavras) else guia._replace(citado=frase) for guia in guias]


feitas = {}  # buscas já feitas, para não pedir de novo à Steam


def procurar(jogo, pergunta="", nome=""):
    """Os melhores guias para a pergunta. Sem pergunta, os mais bem avaliados do jogo."""
    frase = principal(pergunta, nome).lower()
    if (jogo, frase) in feitas:
        return feitas[jogo, frase]
    palavras = [p for p in simplificar(frase) if p not in SOBRANDO]
    pares = [(palavra, traduzir(palavra)) for palavra in palavras]
    if all(p != en or not p.isalpha() for p, en in pares):
        ingles = " ".join(en for _, en in pares)
    else:
        ingles = traduzir_nome(frase)
        pares = pares + [(p, p) for p in simplificar(ingles) if p not in ("of", "the")]
    buscas = [(frase, ""), (ingles, "English")]
    if " " not in frase:
        buscas.insert(0, (frase, "Brazilian"))  # com uma palavra só vem muita coisa, e a etiqueta ajuda
    try:
        with ThreadPoolExecutor(3) as ajudantes:
            listas = list(ajudantes.map(lambda busca: buscar(jogo, *busca), buscas))
    except urllib.error.HTTPError as erro:
        if erro.code in (403, 429):
            raise Aviso("A Steam pediu para esperar. Tente de novo daqui a alguns minutos.") from erro
        raise
    melhores = {}
    for guia in sorted((guia for lista in listas for guia in lista), key=lambda guia: nota(guia, pares), reverse=True):
        melhores.setdefault(" ".join(simplificar(guia.titulo)), guia)  # o mesmo guia às vezes foi publicado de novo
    if len(feitas) > 100:
        feitas.clear()
    # Primeiro os guias sobre o assunto, depois os que só citam ele. Em cada parte, português na frente.
    feitas[jogo, frase] = [
        guia for so_cita in (False, True) for portugues in (True, False)
        for guia in [g for g in melhores.values() if bool(g.citado) == so_cita and g.portugues == portugues][:5 if so_cita else MOSTRAR]
    ]
    return feitas[jogo, frase]


def link_do_guia(guia):
    link = f"https://steamcommunity.com/sharedfiles/filedetails/?id={guia.numero}"
    if guia.citado:  # o navegador já desce até a parte que fala do assunto
        link += "#:~:text=" + urllib.parse.quote(guia.citado).replace("-", "%2D")
    return link


def link_do_youtube(jogo, pergunta):
    return "https://www.youtube.com/results?" + urllib.parse.urlencode({"search_query": f"{jogo} {pergunta or 'guia'}".strip()})
