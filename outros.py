"""Jogos populares que não estão na Steam, com requisitos copiados à mão.

Conferidos em dezembro de 2026. Para adicionar um jogo, copie um bloco e troque os textos.
"apelidos" são outros nomes que a pessoa pode digitar na pesquisa.
"capa" é o endereço de uma imagem oficial (do site ou da loja). Sem ela, aparece a inicial do jogo.
"""
import unicodedata

LOL = {
    "minimo": {"cpu": "Intel Core i3-530 ou AMD FX-4100", "gpu": "Intel HD 4600, GeForce série 400 ou AMD HD 6570", "ram": "2 GB", "disco": "16 GB"},
    "recomendado": {"cpu": "Intel Core i5-8250 ou AMD Ryzen 3 1200", "gpu": "Intel UHD 630, GeForce 560 ou Radeon HD 6950", "ram": "4 GB", "disco": "16 GB (SSD)"},
    "site": "https://support.riotgames.com/pt-br/league-of-legends/performance/minimum-and-recommended-system-requirements-league-of-legends",
}

JOGOS = [
    {
        "nome": "VALORANT", "apelidos": "vava riot",
        "capa": "https://cmsassets.rgpub.io/sanity/images/dsfx7636/news/cbf4460132cdfeb2a97fad5f9dd25ba0bc058f76-128x128.png",
        "minimo": {"cpu": "Intel i3-540 ou AMD Athlon 200GE", "gpu": "Intel HD 4000 ou AMD Radeon R5 220", "ram": "4 GB"},
        "recomendado": {"cpu": "Intel i3-4150 ou AMD Ryzen 3 1200", "gpu": "GeForce GT 730 ou AMD Radeon R7 240", "ram": "4 GB"},
        "site": "https://support.riotgames.com/en-us/valorant/support-tools/minimum-recommended-pc-specs",
    },
    {"nome": "League of Legends", "apelidos": "lol riot", "capa": "https://cmsassets.rgpub.io/sanity/images/dsfx7636/content_organization_live/bdc123b2cae1ff76fea465b287240cab8f3208a7-1200x630.jpg", **LOL},
    {"nome": "Teamfight Tactics", "apelidos": "tft riot", "capa": "https://cmsassets.rgpub.io/sanity/images/dsfx7636/news_live/d63adacd93e313c1e61bbeb2eb37d8c4ca85848d-1920x1080.jpg", **LOL},
    {
        "nome": "Fortnite", "apelidos": "epic",
        "capa": "https://store-images.s-microsoft.com/image/apps.63981.70702278257994163.d090ab68-ae28-4297-8757-a73a0626a1c2.e8e938ed-965a-42f1-9bf5-92eaa2bff57d?w=600",
        "minimo": {"cpu": "Intel Core i3-3225", "gpu": "Intel HD 4000 ou AMD Radeon Vega 8", "ram": "8 GB"},
        "recomendado": {"cpu": "Intel Core i5-7300U ou AMD Ryzen 3 3300U", "gpu": "GeForce GTX 960 ou AMD R9 280", "ram": "16 GB"},
        "site": "https://www.epicgames.com/help/c-202300000001636/a202300000012731",
    },
    {
        "nome": "Rocket League", "apelidos": "epic", "steam": 252950,  # saiu da loja, mas os guias continuam lá
        "capa": "https://store-images.s-microsoft.com/image/apps.28938.65187692735347017.cfcf06d0-506a-450c-833b-93f1ec288265.59c2aca9-8be9-4889-b4d5-927dee5deaa8?w=600",
        "minimo": {"cpu": "Dual Core de 2.5 GHz", "gpu": "GeForce GTX 760 ou AMD Radeon R9 270X", "ram": "4 GB", "disco": "20 GB"},
        "recomendado": {"cpu": "Quad Core de 3.0 GHz", "gpu": "GeForce GTX 1060 ou AMD Radeon RX 470", "ram": "8 GB", "disco": "20 GB"},
        "site": "https://www.epicgames.com/help/c-202300000001622/a202300000018086",
    },
    {
        "nome": "Minecraft: Java Edition", "apelidos": "mine",
        "capa": "https://www.minecraft.net/content/dam/minecraftnet/franchise/logos/minecraft-creeper-face.jpg",
        "minimo": {"cpu": "Intel Core i3-10100 ou AMD Ryzen 3 3100", "gpu": "GeForce GTX 950, Radeon RX 460 ou Arc A310", "ram": "8 GB"},
        "recomendado": {"cpu": "Intel Core i5-12400 ou AMD Ryzen 5 5600", "gpu": "GeForce RTX 2060, Radeon RX 5600 XT ou Arc A580", "ram": "16 GB"},
        "site": "https://www.minecraft.net/pt-br/article/minecraft-java-edition-system-requirements",
    },
    {
        "nome": "Roblox", "apelidos": "",
        "capa": "https://store-images.s-microsoft.com/image/apps.44575.68327322396008232.ddd32983-30da-4856-a0ef-70bb8840e88d.e3fe50de-224a-4cfc-be7b-d31b3a0a1780?w=600",
        "minimo": {"cpu": "Processador de 1.6 GHz", "gpu": "Placa com DirectX 10", "ram": "1 GB", "disco": "300 MB"},
        "recomendado": {},
        "site": "https://en.help.roblox.com/hc/articles/203312800",
    },
    {
        "nome": "World of Warcraft: Midnight", "apelidos": "wow blizzard",
        "capa": "https://blz-contentstack-images.akamaized.net/v3/assets/blt9c12f249ac15c7ec/bltb5a24e5ab1e2cfb0/6a88e3589b942efdb6f74110/wow-thumbnail-homepage.jpg",
        # A Blizzard fala em gerações e núcleos. Aqui está um modelo equivalente de cada uma.
        "minimo": {"cpu": "Intel Core i5-8400 ou AMD Ryzen 5 3600", "gpu": "GeForce GTX 1050 Ti, Radeon RX 5500 ou Intel Iris Xe", "ram": "8 GB", "disco": "128 GB (SSD)"},
        "recomendado": {"cpu": "Intel Core Ultra 7 265K ou AMD Ryzen 7 9700X", "gpu": "Placa com 8 GB de memória", "ram": "16 GB", "disco": "128 GB (SSD)"},
        "site": "https://support.blizzard.com/en/article/7682",
    },
    {
        "nome": "Genshin Impact", "apelidos": "hoyoverse",
        "capa": "https://upload-static.hoyoverse.com/hk4e/upload/fb/common.jpg",
        "minimo": {"cpu": "Intel Core i5-4460 ou AMD Ryzen 5 1600", "gpu": "GeForce GT 1030 ou AMD Radeon RX 550", "ram": "8 GB", "disco": "100 GB"},
        "recomendado": {"cpu": "Intel Core i7-6700 ou AMD Ryzen 5 3600", "gpu": "GeForce GTX 1060 6 GB ou AMD Radeon RX 580", "ram": "16 GB", "disco": "150 GB"},
        "site": "https://genshin.hoyoverse.com/",
    },
    {
        "nome": "Honkai: Star Rail", "apelidos": "hsr hoyoverse",
        "capa": "https://fastcdn.hoyoverse.com/mi18n/hkrpg_global/m20261207hy2iaujbpc/upload/ef7a76de039336ae9317846ebcb0c9dd_954302827568409072.jpg",
        "minimo": {"cpu": "Intel Core i3", "gpu": "GeForce GTX 650", "ram": "6 GB", "disco": "60 GB"},
        "recomendado": {"cpu": "Intel Core i7", "gpu": "GeForce GTX 1060", "ram": "8 GB", "disco": "60 GB"},
        "site": "https://hsr.hoyoverse.com/",
    },
    {
        "nome": "Alan Wake 2", "apelidos": "ii epic",
        "capa": "https://www.alanwake.com/wp-content/uploads/2023/05/aw2-standard.png",
        "minimo": {"cpu": "Intel i5-7600K", "gpu": "GeForce GTX 1070 ou Radeon RX 5600 XT", "ram": "16 GB", "disco": "90 GB (SSD)"},
        "recomendado": {"cpu": "AMD Ryzen 7 3700X", "gpu": "GeForce RTX 3060 ou Radeon RX 6600 XT", "ram": "16 GB", "disco": "90 GB (SSD)"},
        "site": "https://www.alanwake.com/",
    },
    {
        "nome": "FiveM", "apelidos": "five m gta rp cfx",
        "capa": "https://github.com/citizenfx.png",
        "minimo": {"cpu": "Intel Core 2 Quad Q6600 ou AMD Phenom 9850", "gpu": "GeForce 9800 GT ou AMD HD 4870", "ram": "8 GB", "disco": "4 GB, além do GTA V"},
        "recomendado": {"cpu": "Intel Core i5-3470 ou AMD FX-8350", "gpu": "GeForce GTX 660 ou AMD HD 7870", "ram": "16 GB", "disco": "10 GB, além do GTA V"},
        "site": "https://docs.fivem.net/docs/client-manual/system-requirements/",
    },
]


def simplificar(texto):
    """Tira acentos, pontuação e maiúsculas: "Honkai: Star Rail" vira ["honkai", "star", "rail"]."""
    texto = unicodedata.normalize("NFKD", texto.lower())
    texto = "".join(letra for letra in texto if not unicodedata.combining(letra))
    return "".join(letra if letra.isalnum() else " " for letra in texto).split()


def pesquisar(nome):
    """Devolve os jogos da lista em que toda palavra digitada começa alguma palavra do nome."""
    digitadas = simplificar(nome)
    if len("".join(digitadas)) < 2:
        return []
    achados = []
    for jogo in JOGOS:
        palavras = simplificar(jogo["nome"] + " " + jogo["apelidos"])
        if all(any(palavra.startswith(d) for palavra in palavras) for d in digitadas):
            achados.append(jogo)
    return achados
