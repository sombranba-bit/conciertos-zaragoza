"""Prueba sin red: python test_scraper.py"""
import datetime as dt, json, os, tempfile, urllib.parse
import scraper

hoy = dt.date.today()
fut = (hoy + dt.timedelta(days=10)).isoformat()
pas = (hoy - dt.timedelta(days=3)).isoformat()

# --- Agenda Zaragoza: estructura real (category id 16 = Música, subEvent.location, openingHours, price)
ZGZ = {"totalCount": 9, "result": [
    {"id": 1, "title": "Nuevas Mutaciones Tour 2026. Enrique Bunbury", "type": "Otras", "category": [{"id": 16, "title": "Música"}],
     "image": "//www.zaragoza.es/img.png", "price": [{"fareGroup": "General", "hasCurrencyValue": 30}],
     "subEvent": [{"id": 9, "startDate": fut + "T00:00:00", "endDate": fut + "T00:00:00",
                   "location": {"title": "Sala de Música. Rock and  Blues "}, "openingHours": [{"startTime": "21:00"}]}]},
    {"id": 6, "title": "Coro Ixena", "type": "Otras", "category": [{"id": 16}], "subEvent": [{"startDate": fut, "location": {"title": "Sala Zeta"}}]},
    {"id": 7, "title": "Bailes", "type": "Otras", "category": [{"id": 16}], "subEvent": [{"startDate": fut, "location": {"title": "Centro Cívico Delicias"}}]},
    {"id": 8, "title": "Grupo Tindaya", "type": "Exhibición, proyección, competición", "category": [{"id": 16}], "subEvent": [{"startDate": fut, "location": {"title": "Plaza del Pilar"}}]},
    {"id": 9, "title": "Federico Albanese", "type": "Exhibición, proyección, competición", "category": [{"id": 16}], "subEvent": [{"startDate": fut, "location": {"title": "Auditorio de Zaragoza"}}]},
    {"id": 5, "title": "Piano", "type": "Otras", "category": [{"id": 16}], "performer": [{"name": "IES"}],
     "subEvent": [{"startDate": pas, "endDate": (hoy + dt.timedelta(days=150)).isoformat(), "location": {"title": "IES"}}]},
    {"id": 2, "title": "Curso de guitarra", "type": "Cursos y talleres", "category": [{"id": 16}],
     "subEvent": [{"startDate": fut, "location": {"title": "CC Delicias"}}]},
    {"id": 3, "title": "Exposición", "category": [{"id": 19}], "subEvent": [{"startDate": fut, "location": {}}]},
    {"id": 4, "title": "Jazz pasado", "category": [{"id": 16}], "price": [{"hasCurrencyValue": 0}],
     "subEvent": [{"startDate": pas, "endDate": pas, "location": {"title": "Ver descripción"}}]},
]}

# --- La Ganzúa: JSON-LD MusicEvent + tarjeta <li id="c-ID"> con géneros en p.datosp
def ld(cid, nombre, fecha, sala, precio, estado="EventScheduled"):
    return json.dumps({"@context": "https://schema.org", "@type": "MusicEvent", "name": nombre,
                       "url": f"https://www.laganzua.net/conciertos/x-zaragoza-{cid}",
                       "image": "https://www.laganzua.net/f.jpg", "startDate": f"{fecha}T20:30:00+01:00",
                       "eventStatus": f"https://schema.org/{estado}", "offers": {"price": precio},
                       "performer": {"@type": "MusicGroup", "name": nombre},
                       "location": {"@type": "Place", "name": sala}})

GZ1 = f"""<script type="application/ld+json">{{"@graph":[]}}</script>
<script type="application/ld+json">{ld(101, "Bunbury", fut, "Pabellón Príncipe Felipe", 55)}</script>
<script type="application/ld+json">{ld(102, "Drugos", fut, "Sala López", 0)}</script>
<script type="application/ld+json">{ld(103, "Cancelados", fut, "X", 10, "EventCancelled")}</script>
<ul><li id="c-101" data-date="x"><div class="card"><h2><a href="#">Bunbury</a></h2><p class="datosp"> | Pop Rock</p></div></li>
<li id="c-102"><div class="card"><p class="datosp"> | Rock, Indie Rock</p></div></li></ul>"""

TM = {"_embedded": {"events": [
    {"id": "A", "name": "Gira grande", "dates": {"start": {"localDate": fut, "localTime": "21:00:00"}},
     "classifications": [{"genre": {"name": "Hip-Hop/Rap"}, "subGenre": {"name": "Undefined"}}],
     "_embedded": {"venues": [{"name": "Pabellón"}], "attractions": [{"name": "Rapero X"}]},
     "url": "https://tm/a", "priceRanges": [{"min": 25}]},
    {"id": "B", "name": "Cancelado", "dates": {"start": {"localDate": fut}, "status": {"code": "cancelled"}}, "url": "u"},
]}}


# Conciertos.Club: tarjeta tal como la sirve /search.php (con la tarjeta repetida, que el buscador a veces la duplica)
CC = f'''<ul><li itemscope itemprop="itemListElement" itemtype="https://schema.org/MusicEvent"> <div class="wrap"> <div class="time">S20/2/27<br />21:00</div>
<div class="img"><a href="/zaragoza/conciertos/128612-pignoise"><img class="lazy" data-src="https://doc.conciertos.club/doc/cp/p.jpg" src="/img/nofoto.jpg"></a></div>
<div class="datos"><div class="main"><a class="nombre" href="/zaragoza/conciertos/128612-pignoise" aria-label="Concierto de Pignoise en Zaragoza" >Pignoise</a>
<span class="estilo"> / Pop-rock/Indie</span></div><div class="secondary"><a class="local" href="/zaragoza/locales/sala-multiusos-de-epila" title="Sala Multiusos de Ëpila, Épila (Zaragoza)"><span class="icon_svg icon_local"><img src="/img/ico_local.svg"></span> Sala Multiusos de Ëpila. Épila (Zaragoza)</a>
<span class="precio_wrap"><span class="precio" title="Precio entrada desde 37&euro;">37&euro;</span></span></div></div>
<div class="microdatos"><meta itemprop="image" content="https://doc.conciertos.club/doc/c/2027/pignoise_20270220.jpg" /><meta itemprop="startDate" content="{fut}T21:00" /></div></div></li>'''
CC = CC + CC.replace("<ul>", "")


fut_ics = fut.replace("-", "")
AG = '<a href="https://auditoriozaragoza.com/programacion/pignoise/">x</a><a href="/programacion/otro-acto/">y</a>'
REST = [{"id": 14064, "slug": "pignoise", "link": "https://auditoriozaragoza.com/programacion/pignoise/", "mec_category": [169]},
        {"id": 5, "slug": "otro-acto", "link": "https://auditoriozaragoza.com/programacion/otro-acto/", "mec_category": [12]}]
ICS = f"BEGIN:VEVENT\r\nSUMMARY:PIGNOISE\r\nDTSTART:{fut_ics}T200000Z\r\nEND:VEVENT"  # UTC: en Zaragoza son las 21:00 o las 22:00 según la época

def sk(nombre, fecha, sala, hora="T19:00:00", estado="EventScheduled", n=1):
    return '<script type="application/ld+json">' + json.dumps({"@type": "MusicEvent", "name": f"{nombre} @ {sala}", "url": f"https://www.songkick.com/concerts/{n}-x?utm_medium=organic",
        "image": "https://images.sk-static.com/a.jpg", "eventStatus": "https://schema.org/" + estado, "startDate": fecha + hora,
        "location": {"@type": "Place", "name": sala}, "performer": [{"@type": "MusicGroup", "name": nombre}]}) + "</script>"

SK = "<script type=\"application/ld+json\">{\"@type\":\"WebPage\"}</script>" + sk("Pignoise", fut, "Sala Multiusos", n=11) + sk("Kosmetika", fut, "Sala Creedence", n=12) \
     + sk("Cancelados", fut, "X", estado="EventCancelled", n=13) + sk("Kosmetika", fut, "Sala Creedence", n=12)  # repetido: uno

def caja(slug, nombre, tag="Pop/Rock"):
    return (f'<div class="d-mosaic d-carousel"><div class="d-mosaic__box data-link " data-link="/entradas/{slug}?t10cityorder=Zaragoza"><div class="d-mosaic__thumb">'
            f'<img src="https://cd1.taquilla.com/{slug}.webp" loading="lazy"></div><div class="d-mosaic__content"><div class="d-mosaic__wp"><div class="d-mosaic__date">Del <span>02-12-2026</span></div>'
            f'<a href="/entradas/{slug}"><h3 class="d-mosaic__title">{nombre}</h3></a><div class="d-mosaic__w-btn"><div class="d-mosaic__bubble" style="background-color: #FFB347">{tag}</div></div></div></div></div></div>')

TQL = caja("mocedades", "Mocedades", "Autor/Folk") + caja("mocedades", "Mocedades", "Autor/Folk") + caja("sin-zgz", "Sin Zaragoza")
def tqp(*filas):
    return "<ul>" + "".join(f'<li><a href="#x-en-{c}">{ciudad}</a>: {sala} - {f}</li>' for c, ciudad, sala, f in filas) + "</ul>"
_f = dt.date.fromisoformat(fut)
_mes = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()[_f.month - 1].capitalize()
TQ = {"mocedades": tqp(("zaragoza", "Zaragoza", "Auditorio de Zaragoza", f"{_f.day} de {_mes} de {_f.year}"), ("madrid", "Madrid", "Teatro X", f"1 de {_mes} de {_f.year}")),
      "sin-zgz": tqp(("madrid", "Madrid", "Teatro X", f"1 de {_mes} de {_f.year}"))}


def fvp(nombre, ini, fin, sala, dias, precio=20.7):
    ld = {"@type": "Event", "name": nombre, "startDate": ini + "+01:00", "endDate": fin + "+01:00", "location": {"@type": "Place", "name": sala},
          "offers": [{"@type": "Offer", "price": precio}], "image": ["https://fv/img.jpg"]}
    return '<script type="application/ld+json">' + json.dumps(ld) + "</script>" + "".join(f'<fv-level-item fvkeyboarditem="" role="option" aria-label="{d}"></fv-level-item>' for d in dias)

FVL = '<a href="https://feverup.com/m/1?x=2">a</a><a href="/m/1">dup</a><a href="/m/2">b</a><a href="/m/3">c</a>'
FVP = {"1": fvp("Candlelight: Lo Mejor de Hans Zimmer", fut + "T18:30:00", fut + "T22:00:00", "Acuario de Zaragoza", [fut, (dt.date.fromisoformat(fut) + dt.timedelta(days=7)).isoformat()]),
       "2": fvp("Tarjeta regalo Candlelight - Zaragoza", fut + "T10:00:00", fut + "T11:00:00", "X", [fut]),
       "3": "<html>sin evento</html>"}


def fake_get(url, as_json=True, timeout=40):
    if "feverup" in url:
        return FVL if "conciertos-festivales" in url else FVP[url.rsplit("/", 1)[1]]
    if "taquilla" in url:
        return TQL if url.endswith("/conciertos/zaragoza") else TQ[url.rsplit("/", 1)[1]]
    if "songkick" in url:
        return SK if "page=1" in url else "<html></html>"
    if "auditoriozaragoza" in url:
        return ICS if "method=ical" in url else REST if "wp-json" in url else AG
    if "conciertos.club" in url:
        return CC
    if "ticketmaster" in url:
        return TM
    if "laganzua" in url:
        return GZ1 if url.endswith("/zaragoza") else "<html></html>"
    return ZGZ


scraper.get = fake_get

z = scraper.zaragoza()
assert [e["title"] for e in z] == ["Federico Albanese", "Nuevas Mutaciones Tour 2026. Enrique Bunbury"] or \
       sorted(e["title"] for e in z) == ["Federico Albanese", "Nuevas Mutaciones Tour 2026. Enrique Bunbury"], z  # fuera coro, centro cívico y plaza
z = [e for e in z if "Bunbury" in e["title"]]  # sin cursos, otras categorías ni pasados
assert z[0]["venue"] == "Sala Rock and Blues" and z[0]["time"] == "21:00" and z[0]["price"] == "30 €"
assert z[0]["img"].startswith("https://") and z[0]["artists"] == ["Nuevas Mutaciones Tour 2026"]
assert scraper.artistas_de_titulo("Bunbury - Gira 2026") == ["Bunbury"]
# fusión: artista dentro del título del otro, mismo día; distinto día no
assert scraper.mismo({"date": "d", "artists": ["Bunbury"], "title": "Bunbury"}, {"date": "d", "artists": ["Nuevas"], "title": "Gira. Enrique Bunbury"})
assert not scraper.mismo({"date": "d", "artists": ["Bunbury"], "title": "Bunbury"}, {"date": "e", "artists": ["Bunbury"], "title": "Bunbury"})
assert not scraper.mismo({"date": "d", "artists": ["Navidad"], "title": "Concierto de Navidad"}, {"date": "d", "artists": ["X"], "title": "Ronda de Navidad"})
assert not scraper.mismo({"date": "d", "time": "23:00", "artists": ["Shake-A-Round"], "title": "S"}, {"date": "d", "time": "21:00", "artists": ["Shake-A-Round Los Torontos"], "title": "S"})
assert not scraper.mismo({"date": "d", "artists": ["Ira"], "title": "Ira"}, {"date": "d", "artists": ["Mirador"], "title": "Mirador"})  # nombres cortos no

g = scraper.ganzua()
assert [e["title"] for e in g] == ["Bunbury", "Drugos"], g  # cancelado fuera, para en la página vacía
assert g[0]["genres"] == ["Rock", "Pop"] and g[0]["price"] == "desde 55 €" and g[0]["time"] == "20:30"
assert g[1]["genres"] == ["Rock", "Indie"] and g[1]["price"] == "" and g[1]["tags"] == ["Rock", "Indie Rock"]

# pasada la última página La Ganzúa responde 404: fin del listado, no fallo; en la página 1 sí es fallo
import urllib.error
def get_404(url, as_json=True, timeout=40):
    if "pagina-2" in url or ("laganzua" in url and url.endswith("/zaragoza") and get_404.p1):
        raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
    return fake_get(url, as_json, timeout)
get_404.p1 = False
scraper.get = get_404
assert [e["title"] for e in scraper.ganzua()] == ["Bunbury", "Drugos"]
get_404.p1 = True
try:
    scraper.ganzua(); raise AssertionError("un 404 en la página 1 debe ser error")
except urllib.error.HTTPError:
    pass
scraper.get = fake_get

t = scraper.ticketmaster("k")
assert len(t) == 1 and t[0]["genres"] == ["Urbano y rap"] and t[0]["tags"] == ["Hip-Hop/Rap"]
assert t[0]["artists"] == ["Rapero X"] and t[0]["price"] == "desde 25 €"

# tarjeta sin género no roba el de la siguiente; precios como texto
html2 = f'''<script defer type="application/ld+json">{ld(201, "Uno", fut, "S", "20")}</script>
<script type="application/ld+json">{ld(202, "Dos", fut, "S", 0)}</script>
<li id="c-201"><div class="card"><h2>Uno</h2></div></li><li id="c-202"><p class="datosp"> | Jazz</p></li>'''
u, d2 = scraper.ganzua_pagina(html2)
assert u["tags"] == [] and d2["tags"] == ["Jazz"] and u["price"] == "desde 20 €", (u, d2)
assert scraper.euros("12,5") == "12.5 €" and scraper.euros(None) == "" and scraper.euros(0, gratis=True) == "Gratis"

# fotos: coincidencia exacta, sin silueta, sin nombres ambiguos; caché y bloqueo a mano
DZ = {"Los Coronas": [{"name": "Los Coronas", "nb_fan": 2561, "nb_album": 13, "link": "https://deezer/1", "picture_xl": "https://x/images/artist/" + "a" * 32 + "/1000x1000.jpg"}],
      "Giulio": [{"name": "Giulio", "nb_fan": 400, "nb_album": 3, "picture_xl": "https://x/images/artist/6e4668158f7a9b64557567a7c3a337c0/1000x1000.jpg"}],
      "Evolution": [{"name": "Evolution", "nb_fan": 7000, "nb_album": 346, "picture_xl": "https://x/images/artist/" + "b" * 32 + "/x.jpg"}],
      "Jambass": [{"name": "Jambass", "nb_fan": 2, "nb_album": 5, "picture_xl": "https://x/images/artist/" + "c" * 32 + "/x.jpg"}],
      "Billywood Crackers": [{"name": "Billywood Crackers", "nb_fan": 0, "nb_album": 3, "picture_xl": "https://x/images/artist/" + "d" * 32 + "/x.jpg"}],
      "Seven": [{"name": "Seven", "nb_fan": 140, "nb_album": 20, "picture_xl": "https://x/images/artist/" + "f" * 32 + "/x.jpg"}],
      "Otro Grupo": [{"name": "Otro Grupo Distinto", "nb_fan": 99, "nb_album": 3, "picture_xl": "https://x/images/artist/" + "e" * 32 + "/x.jpg"}]}
llamadas = []
def get_dz(url, as_json=True):
    import urllib.parse as up
    q = up.parse_qs(up.urlparse(url).query)["q"][0]; llamadas.append(q)
    return {"data": DZ.get(q, [])}
scraper.get = get_dz
assert scraper.deezer("Los Coronas")["img"] and scraper.deezer("Billywood Crackers")["img"]  # fans o nombre distintivo
DZ["Maracaibo"] = [{"name": "Maracaibo", "nb_fan": 300, "nb_album": 4, "picture_xl": "https://x/images/artist/" + "9" * 32 + "/x.jpg"}]
for n in ("Giulio", "Evolution", "Jambass", "Otro Grupo", "Seven", "Maracaibo"):  # silueta, nombre compartido, palabra suelta con pocos fans, no exacto
    assert scraper.deezer(n)["img"] is None, n
os.chdir(tempfile.mkdtemp())
json.dump({"jambass": {"img": None, "bloqueada": True}}, open("fotos.json", "w"))
evs = [{"artists": ["Los Coronas"], "img": ""}, {"artists": ["Jambass"], "img": ""}, {"artists": ["Navidad"], "img": ""}]
evs += [{"artists": [f"X{i}"], "img": "https://banner"} for i in range(2)]  # misma imagen, artistas distintos
evs += [{"artists": ["Gira Larga"], "img": "https://gira"} for i in range(3)]  # mismo artista varias fechas: se queda
llamadas.clear()
scraper.poner_fotos(evs)
assert evs[0]["img"].startswith("https://x/") and evs[0]["img_credit"]["src"] == "Deezer"
assert evs[1]["img"] == "" and evs[2]["img"] == "" and evs[3]["img"] == ""  # bloqueada, genérico, cartel quitado
assert evs[5]["img"] == "https://gira"
assert "Jambass" not in llamadas and "Navidad" not in llamadas
n = len(llamadas); scraper.poner_fotos(evs); assert "Los Coronas" not in llamadas[n:]  # sale de la caché
c = json.load(open("fotos.json")); c["loscoronas"]["v"] = 1; json.dump(c, open("fotos.json", "w"))
n = len(llamadas); scraper.poner_fotos([{"artists": ["Los Coronas"], "img": ""}]); assert "Los Coronas" in llamadas[n:]  # versión vieja: se revisa
assert json.load(open("fotos.json"))["loscoronas"]["img"]
scraper.get = fake_get

# avisos de artistas seguidos: coincidencia, sin repetir, reintento si falla el correo
ev_a = [{"id": "a1", "artists": ["Los Enemigos"], "title": "Los Enemigos", "date": fut, "url": "u1", "venue": "Oasis", "time": "22:00", "price": ""},
        {"id": "a2", "artists": ["Nuevas Mutaciones Tour"], "title": "Nuevas Mutaciones Tour. Enrique Bunbury", "date": fut, "url": "u2"},
        {"id": "a3", "artists": ["Enemigos Íntimos"], "title": "Enemigos Íntimos", "date": fut, "url": "u3"}]
seg = [{"n": 7, "artista": "Los Enemigos"}, {"n": 8, "artista": "Bunbury"}]
assert [(s["n"], e["id"]) for s, e in scraper.pendientes(ev_a, seg, set())] == [(7, "a1"), (8, "a2")]
assert scraper.pendientes(ev_a, seg, {"7:a1", "8:a2"}) == []
assert "22:00" in scraper.texto_aviso(seg[0], ev_a[0]) and "u1" in scraper.texto_aviso(seg[0], ev_a[0])
os.chdir(tempfile.mkdtemp())
enviados = []
scraper.seguidos_github = lambda: seg
scraper._post = lambda url, datos, cab: enviados.append(url) or 201
os.environ.update(GITHUB_REPOSITORY="yo/repo", GH_TOKEN="t", NTFY_TOPIC="tema")
scraper.enviar_avisos(ev_a)
assert sum("issues/7/comments" in u for u in enviados) == 1 and sum("ntfy.sh/tema" in u for u in enviados) == 2
n = len(enviados); scraper.enviar_avisos(ev_a); assert len(enviados) == n  # no repite
def falla(url, datos, cab): raise OSError("caído")
scraper._post = falla; os.remove("avisados.json"); scraper.enviar_avisos(ev_a)
assert json.load(open("avisados.json")) == []  # correo caído: se reintenta mañana
# correo propio: sustituye al comentario de GitHub, con enlaces y sin HTML inyectable
correos = []
scraper.enviar_correo = lambda asunto, h, t: correos.append((asunto, h, t))
scraper._post = lambda url, datos, cab: enviados.append(url) or 201
os.environ.update(SMTP_USER="yo@gmail.com", SMTP_PASS="x"); os.environ.pop("NTFY_TOPIC"); os.remove("avisados.json")
n = len(enviados); scraper.enviar_avisos(ev_a)
assert len(correos) == 2 and len(enviados) == n, (correos, enviados[n:])  # correo propio, ningún comentario
asunto, h, t = scraper.correo_aviso({"n": 7, "artista": "Los <b>Enemigos"}, dict(ev_a[0], img="https://f/x.jpg", genres=["Rock"]), "yo/repo")
assert "<b>Enemigos" not in h and "&lt;b&gt;" in h and "https://f/x.jpg" in h and "yo.github.io/repo/#a1" in h
assert "github.com/yo/repo/issues/7" in h and "calendar.google.com" in h and "u1" in t and asunto.startswith("🎸 Los <b>Enemigos toca en Zaragoza")
cal = urllib.parse.parse_qs(urllib.parse.urlparse(scraper.enlaces({"n": 1}, {"date": "2026-12-12", "time": "23:00", "title": "X", "url": "u", "id": "i"}, "a/b")["calendario"]).query)["dates"][0]
assert cal == "20261212T230000/20261213T010000", cal
for k in ("GITHUB_REPOSITORY", "GH_TOKEN", "SMTP_USER", "SMTP_PASS"): os.environ.pop(k)
scraper.seguidos_github = lambda: []

# clasificador: límites de palabra
assert scraper.clasificar("Música popular") == ["Otros"] and scraper.clasificar("Rapsodia") == ["Otros"]
assert scraper.artistas_de_titulo("Concierto espejo Willowisp + El Bosque") == ["Willowisp", "El Bosque"]
assert scraper.artistas_de_titulo("Recital de Piano y Canto En clave de invierno.Zona Joven Valdespartera") == ["Piano y Canto En clave de invierno"]
assert scraper.artistas_de_titulo("INÉS DE LIS (Madrid).") == ["INÉS DE LIS"]
assert scraper.artistas_de_titulo("Atroz + Dr") == ["Atroz"] and scraper.artistas_de_titulo("Semohe + banda") == ["Semohe"]
assert scraper.artistas_de_titulo("Erik Romero DJ + animación") == ["Erik Romero DJ"]

os.chdir(tempfile.mkdtemp())
os.environ["TM_KEY"] = "k"
# events.json de la v1 (sin "sources"): no debe avisar de todo como nuevo
json.dump({"updated": "x", "events": [{"id": "zgz-1-x", "src": "Agenda Zaragoza", "title": "Viejo", "date": fut, "first_seen": "2000-01-01"}]},
          open("events.json", "w", encoding="utf-8"))
scraper.main()
assert open("new.txt", encoding="utf-8").read() == ""
os.remove("events.json")
scraper.main()
d = json.load(open("events.json", encoding="utf-8"))
titulos = [e["title"] for e in d["events"]]
assert len(d["events"]) == 9, titulos  # Bunbury de Zaragoza y de La Ganzúa fusionados
bun = next(e for e in d["events"] if e["artists"] == ["Bunbury"])
assert bun["src"] == "La Ganzúa" and bun["also"][0]["src"] == "Agenda Zaragoza"
assert d["sources"] == {"Agenda Zaragoza": 2, "La Ganzúa": 2, "Auditorio de Zaragoza": 1, "Conciertos.Club": 1, "Taquilla": 1, "Fever": 2, "Songkick": 2, "Ticketmaster": 1}, d["sources"]
pig = next(e for e in d["events"] if e["artists"] == ["Pignoise"])
assert pig["src"] == "Auditorio de Zaragoza" and pig["venue"] == "Auditorio de Zaragoza" and pig["time"] == "21:00", pig  # gana al dato erróneo de Épila
assert {a["src"] for a in pig["also"]} == {"Conciertos.Club", "Songkick"}  # Songkick (hora 19:00 no fiable) se funde igualmente
fv = sorted((e for e in d["events"] if e["src"] == "Fever"), key=lambda e: e["date"])
assert len(fv) == 2 and fv[0]["genres"][0] == "Candlelight" and fv[0]["venue"] == "Acuario de Zaragoza" and fv[0]["time"] == "18:30" and fv[1]["time"] == "", fv  # regalo y plan sin evento fuera
assert fv[0]["price"] == "desde 20.7 €" and fv[0]["img"] == "https://fv/img.jpg" and fv[0]["url"].endswith("/m/1")
mo = next(e for e in d["events"] if e["src"] == "Taquilla")
assert mo["title"] == "Mocedades" and mo["venue"] == "Auditorio de Zaragoza" and mo["date"] == fut and mo["tags"] == ["Autor/Folk"] and mo["img"].endswith("mocedades.webp"), mo  # solo la fecha de Zaragoza, no la de Madrid
ko = next(e for e in d["events"] if e["src"] == "Songkick")
assert ko["title"] == "Kosmetika" and ko["venue"] == "Sala Creedence" and ko["time"] == "" and ko["url"].endswith("12-x"), ko
assert open("new.txt", encoding="utf-8").read() == ""  # primera pasada no avisa

# segunda pasada: uno nuevo avisa; los conocidos conservan first_seen
for e in d["events"]:
    e["first_seen"] = "2000-01-01"
json.dump(d, open("events.json", "w", encoding="utf-8"))
TM["_embedded"]["events"].append({"id": "C", "name": "Nuevo", "dates": {"start": {"localDate": fut}}, "url": "u"})
scraper.main()
d2 = json.load(open("events.json", encoding="utf-8"))
assert sum(e["first_seen"] == "2000-01-01" for e in d2["events"]) == 9
assert "Nuevo" in open("new.txt", encoding="utf-8").read()
scraper.main()  # otra pasada el mismo día sin cambios: nada nuevo
assert open("new.txt", encoding="utf-8").read() == ""

# si una fuente cae, sus conciertos conocidos se conservan sin duplicarse
scraper.get = lambda url, as_json=True, timeout=40: (_ for _ in ()).throw(OSError("caído")) if "laganzua" in url else fake_get(url, as_json, timeout)
scraper.main()
d3 = json.load(open("events.json", encoding="utf-8"))
assert len(d3["events"]) == 10 and any(e["src"] == "La Ganzúa" for e in d3["events"]), [e["title"] for e in d3["events"]]
assert d3["sources"]["La Ganzúa"] is None
scraper.main()  # segundo día con la fuente caída: sin enlaces repetidos
bun = next(e for e in json.load(open("events.json", encoding="utf-8"))["events"] if e["artists"] == ["Bunbury"])
assert len(bun["also"]) == 1, bun["also"]
pig = next(e for e in json.load(open("events.json", encoding="utf-8"))["events"] if e["artists"] == ["Pignoise"])
assert pig["venue"] == "Auditorio de Zaragoza" and pig["price"] == "desde 37 €" and pig["src"] == "Auditorio de Zaragoza" and pig["img"].endswith("pignoise_20270220.jpg"), pig  # sala del Auditorio, precio y foto de Conciertos.Club
assert len(scraper.conciertos_club_pagina(CC)) == 1  # tarjeta duplicada = un concierto
print("OK")
