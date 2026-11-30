"""Recoge conciertos futuros en Zaragoza y actualiza events.json.

Fuentes:
  - Agenda de Zaragoza (API de datos abiertos del Ayuntamiento), sin clave.
  - La Ganzúa (agenda musical; lee el JSON-LD MusicEvent de su listado).
  - Ticketmaster Discovery API (opcional, secret TM_KEY).
Solo librería estándar. Escribe new.txt con los conciertos nuevos de esta pasada.
"""
import datetime as dt, html, json, os, re, sys, unicodedata, urllib.error, urllib.parse, urllib.request

HOY = dt.date.today().isoformat()
UA = "Mozilla/5.0 (compatible; conciertos-zaragoza/2.0; +https://github.com)"

# Géneros normalizados para los filtros de la página: (nombre, regex sobre texto sin tildes)
GENEROS = [(g, re.compile(r)) for g, r in [
    ("Rock", r"\brock|\bgrunge"),
    ("Pop", r"\bpop\b"),
    ("Indie", r"\bindie|\balternativ"),
    ("Metal y punk", r"\bmetal|\bpunk|\bhardcore|\bthrash"),
    ("Urbano y rap", r"\burban|\bhip[ -]?hop|\brap\b|\btrap\b|\breggaet"),
    ("Electrónica", r"\belectr[oó]ni|\btechno|\bhouse\b|\bdjs?\b|\bdance\b"),
    ("Flamenco", r"\bflamenc|\brumba"),
    ("Jazz, blues y soul", r"\bjazz|\bblues|\bswing|\bsoul\b|\bfunk|\bgospel|\blindy"),
    ("Clásica", r"\bclasic|\bclassical|\borquesta|\bsinfon|\bopera\b|\bcoral\b|\bcoros?\b|\bde camara|\bzarzuela|\bbanda de musica"),
    ("Folk y autor", r"\bmusica de autor|\bfolk|\bjota|\bcantautor|\bamericana|\bcountry|\bworld\b"),
    ("Latina", r"\blatin|\bsalsa\b|\bcumbia|\bbachata|\btango|\bbolero"),
    ("Tributos", r"\btributo|\btribute|\bhomenaje a"),
    ("Navidad", r"\bvillancico|\bnavide|\bnavidad"),
]]


def plano(s):
    """minúsculas y sin tildes, para comparar."""
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode()
    return " " + re.sub(r"\s+", " ", s.lower()) + " "


def clasificar(*textos):
    t = plano(" ".join(textos))
    return [g for g, rx in GENEROS if rx.search(t)] or ["Otros"]


def sin_html(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def get(url, as_json=True):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json" if as_json else "text/html"})
    with urllib.request.urlopen(req, timeout=40) as r:
        body = r.read().decode("utf-8", "replace")
    return json.loads(body) if as_json else body


def artistas_de_titulo(t):
    t = re.split(r"\s+[-–:|]\s+|[.:]\s+|\.(?=[A-ZÁÉÍÓÚÑ])|\s*\(", t)[0]
    t = re.sub(r"(?i)^\s*(gran\s+)?(concierto|recital)(s|es)?\s+(de\s+|del\s+|espejo\s+)?|\s+en zaragoza$", "", t.strip())
    partes = [a.strip(" '\"«».") for a in re.split(r"\s+\+\s+|\s+/\s+", t) if a.strip(" .")]
    # "Atroz + Dr", "Semohe + banda", "Erik Romero DJ + animación": restos que no son artistas
    return [a for a in partes if len(_compacto(a)) >= 3 and _compacto(a) not in RELLENO] or partes[:1]


RELLENO = {"banda", "animacion", "invitados", "invitado", "dj", "djs", "amigos", "yamigos", "mas", "masinvitados", "sorpresa"}


def euros(v, gratis=False):
    """Precio como texto; acepta número o cadena ("20", "20,5"). 0 es gratis solo donde la fuente lo dice."""
    try:
        n = float(str(v).replace(",", "."))
    except (TypeError, ValueError):
        return ""
    return ("Gratis" if gratis else "") if n == 0 else f"{n:g} €"


def sala(nombre):
    n = re.sub(r"\s+", " ", nombre or "").strip()
    if n.lower() == "ver descripción":
        return ""
    return re.sub(r"^Sala de Música\. (?!Sala )", "Sala ", n).replace("Sala de Música. ", "")


# ---------------------------------------------------------------- Agenda de Zaragoza
def zaragoza():
    out, start, total = [], 0, 1
    while start < total and start < 10000:
        d = get(f"https://www.zaragoza.es/sede/servicio/cultura/evento/list.json?rows=500&start={start}")
        total = int(d.get("totalCount", 0))
        for e in d.get("result") or []:
            if not any(c.get("id") == 16 for c in e.get("category") or []):  # 16 = Música
                continue
            if e.get("type") == "Cursos y talleres":  # clases de guitarra, etc.
                continue
            pr = (e.get("price") or [{}])[0]
            precio = euros(pr.get("hasCurrencyValue"), gratis=True)
            img = e.get("image") or ""
            desc = sin_html(e.get("description"))[:400]
            for s in e.get("subEvent") or []:
                ini, fin = str(s.get("startDate", ""))[:10], str(s.get("endDate") or s.get("startDate", ""))[:10]
                if not ini or fin < HOY:
                    continue
                if (dt.date.fromisoformat(fin) - dt.date.fromisoformat(ini)).days > 31:
                    continue  # cursos y programaciones de meses ("Piano", "Sala Oasis - Programación"), no conciertos
                horas = s.get("openingHours") or [{}]
                out.append({
                    "id": f"zgz-{e['id']}-{s.get('id', ini)}",
                    "src": "Agenda Zaragoza",
                    "title": e.get("title", "").strip(),
                    "artists": artistas_de_titulo(e.get("title", "")),  # "performer" trae el organizador, no el artista
                    "genres": clasificar(e.get("title", ""), desc),
                    "date": max(ini, HOY),  # ciclos ya empezados cuentan desde hoy
                    "time": horas[0].get("startTime", ""),
                    "venue": sala((s.get("location") or {}).get("title")),
                    "price": precio,
                    "url": f"https://www.zaragoza.es/sede/servicio/cultura/evento/{e['id']}",
                    "img": "https:" + img if img.startswith("//") else img,
                })
        start += 500
    return out


# ---------------------------------------------------------------- La Ganzúa
def ganzua_pagina(body):
    """Extrae los MusicEvent del JSON-LD y les añade los géneros de la tarjeta del listado."""
    generos = {m[0]: [g.strip() for g in m[1].split(",") if g.strip()]
               for m in re.findall(r'<li id="c-(\d+)"(?:(?!</li>).)*?class="datosp">\s*\|?\s*([^<]*)</p>', body, re.S)}
    out = []
    for bloque in re.findall(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', body, re.S):
        try:
            e = json.loads(bloque)
        except ValueError:
            continue
        if not isinstance(e, dict) or e.get("@type") != "MusicEvent" or "Cancelled" in str(e.get("eventStatus")):
            continue
        cid = (re.search(r"-(\d+)(?:#|$)", e.get("url", "")) or [None, ""])[1]
        perf = e.get("performer") or []
        perf = perf if isinstance(perf, list) else [perf]
        crudos = generos.get(cid, [])
        precio = euros((e.get("offers") or {}).get("price"))
        out.append({
            "id": "gz-" + cid,
            "src": "La Ganzúa",
            "title": html.unescape(e.get("name", "")),
            "artists": [html.unescape(p["name"]) for p in perf if isinstance(p, dict) and p.get("name")] or [html.unescape(e.get("name", ""))],
            "genres": clasificar(" ".join(crudos), e.get("description", "")) if crudos else clasificar(e.get("description", "")),
            "tags": crudos,
            "date": e.get("startDate", "")[:10],
            "time": e.get("startDate", "")[11:16],
            "venue": html.unescape((e.get("location") or {}).get("name", "")),
            "price": "desde " + precio if precio else "",
            "url": e.get("url", ""),
            "img": e.get("image", "") if isinstance(e.get("image"), str) else "",
        })
    return out


def ganzua():
    out = []
    for n in range(1, 11):  # el listado tiene ~4 páginas; 10 de tope
        url = "https://www.laganzua.net/conciertos/zaragoza" + (f"-pagina-{n}" if n > 1 else "")
        try:
            pagina = ganzua_pagina(get(url, as_json=False))
        except urllib.error.HTTPError as ex:
            if ex.code == 404 and n > 1:  # pasada la última página responde 404, no una página vacía
                break
            raise
        if not pagina:
            break
        out += pagina
    return out


# ---------------------------------------------------------------- Ticketmaster
def ticketmaster(key):
    q = urllib.parse.urlencode({"apikey": key, "city": "Zaragoza", "countryCode": "ES",
                                "classificationName": "music", "size": 200, "sort": "date,asc"})
    out = []
    for e in get("https://app.ticketmaster.com/discovery/v2/events.json?" + q).get("_embedded", {}).get("events", []):
        st = e.get("dates", {}).get("start", {})
        if e.get("dates", {}).get("status", {}).get("code") == "cancelled":
            continue
        cl = (e.get("classifications") or [{}])[0]
        crudos = [cl.get(k, {}).get("name", "") for k in ("genre", "subGenre")]
        crudos = [c for c in crudos if c and c != "Undefined"]
        pr = (e.get("priceRanges") or [{}])[0]
        imgs = sorted(e.get("images") or [], key=lambda i: -i.get("width", 0))
        emb = e.get("_embedded", {})
        out.append({
            "id": "tm-" + e["id"],
            "src": "Ticketmaster",
            "title": e.get("name", ""),
            "artists": [a["name"] for a in emb.get("attractions", []) if a.get("name")] or [e.get("name", "")],
            "genres": clasificar(" ".join(crudos), e.get("name", "")),
            "tags": crudos,
            "date": st.get("localDate", ""),
            "time": (st.get("localTime") or "")[:5],
            "venue": (emb.get("venues") or [{}])[0].get("name", ""),
            "price": f"desde {pr['min']:g} €" if pr.get("min") else "",
            "url": e.get("url", ""),
            "img": imgs[0]["url"] if imgs else "",
        })
    return out


# ---------------------------------------------------------------- fotos de artistas (Deezer)
FOTOS_V = 2  # sube este número si cambian las reglas: la caché se vuelve a comprobar
SILUETA = {"", "d41d8cd98f00b204e9800998ecf8427e", "6e4668158f7a9b64557567a7c3a337c0"}  # Deezer sin foto


def deezer(nombre):
    """Foto del artista solo si el nombre coincide exacto y no es ambiguo; si no, None."""
    d = get("https://api.deezer.com/search/artist?limit=5&q=" + urllib.parse.quote(nombre))
    for a in d.get("data") or []:
        if _compacto(a.get("name")) != _compacto(nombre):
            continue
        h = (re.search(r"/artist/([0-9a-f]*)/", a.get("picture_xl") or "") or [None, ""])[1]
        palabras = len(nombre.split())
        fiable = (h not in SILUETA and a.get("nb_album", 0) <= 40  # >40 álbumes = varios artistas con el mismo nombre
                  and (palabras >= 2 and (len(_compacto(nombre)) >= 8 or a.get("nb_fan", 0) >= 20)  # nombre distintivo
                       or palabras == 1 and len(_compacto(nombre)) >= 6 and a.get("nb_fan", 0) >= 1000))  # palabra suelta ("Maracaibo"): solo si es muy conocida
        if fiable:
            return {"img": a["picture_xl"], "link": a.get("link", ""), "t": HOY, "v": FOTOS_V}
        break
    return {"img": None, "t": HOY, "v": FOTOS_V}


def poner_fotos(eventos, ruta="fotos.json", max_consultas=150):
    """Quita carteles genéricos y busca la foto de los artistas que no la traen.
    fotos.json es la caché y el sitio para corregir a mano: {"img": null, "bloqueada": true} veta una foto."""
    artistas_por_img = {}
    for e in eventos:
        if e.get("img"):
            artistas_por_img.setdefault(e["img"], set()).add(_compacto((e.get("artists") or [e["title"]])[0]))
    for e in eventos:
        if len(artistas_por_img.get(e.get("img"), ())) > 1:  # la misma imagen con artistas distintos = cartel de un programa
            e["img"] = ""
    try:
        with open(ruta, encoding="utf-8") as f:
            cache = json.load(f)
    except FileNotFoundError:
        cache = {}
    reintentar = (dt.date.today() - dt.timedelta(days=30)).isoformat()
    consultas = 0
    for e in eventos:
        if e.get("img") or not e.get("artists"):
            continue
        k = _compacto(e["artists"][0])
        if len(k) < 4 or k in GENERICOS:
            continue
        c = cache.get(k)
        caducada = c is not None and not c.get("bloqueada") and (c.get("v") != FOTOS_V or (not c.get("img") and c.get("t", "") < reintentar))
        if (c is None or caducada) and consultas < max_consultas:
            try:
                c = cache[k] = deezer(e["artists"][0])
                consultas += 1
            except Exception as ex:  # Deezer caído: seguimos sin fotos nuevas, sin ensuciar la caché
                print(f"Aviso fotos: {ex}", file=sys.stderr)
                max_consultas = 0
                continue
        if c and c.get("img") and not c.get("bloqueada"):
            e["img"] = c["img"]
            e["img_credit"] = {"src": "Deezer", "url": c.get("link", "")}
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(dict(sorted(cache.items())), f, ensure_ascii=False, indent=1)
    print(f"Fotos: {consultas} consultas a Deezer, {sum(1 for e in eventos if e.get('img'))}/{len(eventos)} conciertos con foto")


# ---------------------------------------------------------------- fusión
PRIORIDAD = {"La Ganzúa": 0, "Ticketmaster": 1, "Agenda Zaragoza": 2}


GENERICOS = {"navidad", "concierto", "conciertos", "villancicos", "festival", "openmic", "jam", "jamsession", "recital", "gala", "musica", "tributo"}


def _compacto(s):
    return re.sub(r"[^a-z0-9]", "", plano(s))


def mismo(a, b):
    """Mismo día y (mismo primer artista, o el artista de uno aparece en el título del otro)."""
    if a["date"] != b["date"]:
        return False
    ha, hb = a.get("time") or "", b.get("time") or ""
    if re.match(r"\d\d:\d\d", ha) and re.match(r"\d\d:\d\d", hb) and abs(int(ha[:2]) * 60 + int(ha[3:5]) - int(hb[:2]) * 60 - int(hb[3:5])) > 60:
        return False  # mismo nombre a horas distintas: dos pases o dos salas
    for x, y in ((a, b), (b, a)):
        for art in x.get("artists") or []:
            c = _compacto(art)
            if len(c) >= 4 and c not in GENERICOS and (c[:14] == _compacto((y.get("artists") or [""])[0])[:14] or c in _compacto(y["title"])):
                return True
    return False


def fusionar(viejos, nuevos):
    previo = {e["id"]: e.get("first_seen", HOY) for e in viejos}
    por_dia = {}
    for e in sorted(nuevos, key=lambda e: PRIORIDAD.get(e["src"], 9)):
        if not e.get("date") or e["date"] < HOY:
            continue
        dia = por_dia.setdefault(e["date"], [])
        base = next((x for x in dia if mismo(x, e)), None)
        if base:  # duplicado: rellena huecos del que ya tenemos
            for campo in ("img", "price", "time", "venue"):
                base[campo] = base.get(campo) or e.get(campo, "")
            otra = {"src": e["src"], "url": e["url"]}
            if otra not in base.setdefault("also", []) and e["url"] != base["url"]:
                base["also"].append(otra)
            if base["genres"] == ["Otros"]:
                base["genres"] = e["genres"]
            base["first_seen"] = min(base["first_seen"], previo.get(e["id"], HOY))
            continue
        e["first_seen"] = previo.get(e["id"], HOY)
        e.setdefault("tags", [])
        dia.append(e)
    return sorted((e for d in por_dia.values() for e in d), key=lambda e: (e["date"], e.get("time") or "99"))


def main():
    try:
        with open("events.json", encoding="utf-8") as f:
            anterior = json.load(f)
    except FileNotFoundError:
        anterior = {}
    viejos = anterior.get("events", [])
    # sin datos previos, o datos de la v1 (otros ids): no avisar de todo como "nuevo"
    primera = not viejos or "sources" not in anterior
    fuentes = [("Agenda Zaragoza", zaragoza), ("La Ganzúa", ganzua)]
    if os.environ.get("TM_KEY"):
        fuentes.append(("Ticketmaster", lambda: ticketmaster(os.environ["TM_KEY"])))
    recogidos, fallos, resumen = [], [], {}
    for nombre, fn in fuentes:
        try:
            r = fn()
            print(f"{len(r)} de {nombre}")
            resumen[nombre] = len(r)
            recogidos += r
        except Exception as ex:  # una fuente caída no debe borrar las demás
            print(f"ERROR {nombre}: {ex}", file=sys.stderr)
            fallos.append(nombre)
            resumen[nombre] = None
    if not recogidos:
        sys.exit("Ninguna fuente devolvió conciertos; no toco events.json")
    # los conciertos conocidos de una fuente caída se conservan (se deduplican igual)
    rescatar = [dict(e) for e in viejos if e["src"] in fallos]
    eventos = fusionar(viejos, recogidos + rescatar)
    poner_fotos(eventos)
    with open("events.json", "w", encoding="utf-8") as f:
        json.dump({"updated": dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes"),
                   "sources": resumen, "events": eventos}, f, ensure_ascii=False, indent=1)
    vistos = {e["id"] for e in viejos} | {x["url"] for e in viejos for x in e.get("also", [])} | {e.get("url") for e in viejos}
    vistos -= {"", None}
    # nuevo = no estaba en la pasada anterior (ni como fuente principal ni como duplicado), aunque haya dos pasadas el mismo día
    nuevos = [] if primera else [e for e in eventos if e["id"] not in vistos and e["url"] not in vistos
                                 and not any(x["url"] in vistos for x in e.get("also", []))]
    with open("new.txt", "w", encoding="utf-8") as f:
        for e in nuevos:
            f.write(f"- **{e['date']}** {e['title']} · {e['venue']} · {', '.join(e['genres'])} ([info]({e['url']}))\n")
    print(f"{len(eventos)} conciertos, {len(nuevos)} nuevos")


if __name__ == "__main__":
    main()
