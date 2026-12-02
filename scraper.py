"""Recoge conciertos futuros en Zaragoza y actualiza events.json.

Fuentes:
  - Agenda de Zaragoza (API de datos abiertos del Ayuntamiento), sin clave.
  - La Ganzúa (agenda musical; lee el JSON-LD MusicEvent de su listado).
  - Auditorio de Zaragoza (WordPress/MEC: API pública + iCal de cada acto).
  - Conciertos.Club (buscador por provincia: cubre pueblos como Épila, Calatayud o Tarazona).
  - Ticketmaster Discovery API (opcional, secret TM_KEY).
Solo librería estándar. Escribe new.txt con los conciertos nuevos de esta pasada.
"""
import concurrent.futures, zoneinfo
import datetime as dt, html, json, os, re, smtplib, sys, unicodedata, urllib.error, urllib.parse, urllib.request
from email.message import EmailMessage

HOY = dt.date.today().isoformat()
UA = "Mozilla/5.0 (compatible; conciertos-zaragoza/2.0; +https://github.com)"

# Géneros normalizados para los filtros de la página: (nombre, regex sobre texto sin tildes)
GENEROS = [(g, re.compile(r)) for g, r in [
    ("Candlelight", r"\bcandlelight"),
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


def get(url, as_json=True, timeout=40):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json" if as_json else "text/html"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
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


# Agenda centrada en conciertos y festivales: fuera la programación sociocultural municipal
NO_CONCIERTO = re.compile(r"\bcoro|\bcoral\b|\bcorales\b|villancic|\bronda|rondalla|\btuna\b|zambomb|aguinaldo|bailes? latinos|"
                          r"\btalento\b|escuela de|\balumn|\binfantil|\bmayores\b|\bbelen\b|comenzamos la navidad")
LUGAR_NO = re.compile(r"centro civico|centro de convivencia|zona joven|casa de juventud|transeuntes|parroquia|socioeducativo|"
                      r"casa de las culturas|grancasa|puerto venecia|\bbarrio\b|caja rural|colegio|\bi\.?e\.?s\b|biblioteca|"
                      r"residencia|varios lugares")
LUGAR_MUSICA = re.compile(r"\bsala\b|auditorio|teatro|pabellon|palacio de congresos|caixaforum|lata de bombillas|estadio")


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
            if NO_CONCIERTO.search(plano(e.get("title"))):  # coros, villancicos, rondas: actos culturales, no conciertos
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
                lugar = plano((s.get("location") or {}).get("title"))
                if LUGAR_NO.search(lugar):
                    continue  # centros cívicos, de mayores, zonas jóvenes...: programación sociocultural
                if e.get("type") == "Exhibición, proyección, competición" and not LUGAR_MUSICA.search(lugar):
                    continue  # la programación municipal en plazas (Navidad en el Pilar), no conciertos de sala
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


# ---------------------------------------------------------------- Auditorio de Zaragoza
def ical_auditorio(txt):
    """Un VEVENT de MEC -> campos básicos. La hora viene en UTC (acabada en Z) y se pasa a hora de Madrid."""
    campo = lambda k: (re.search(r"^%s[^:\r\n]*:(.*)$" % k, txt, re.M) or [None, ""])[1].strip()
    ini = re.match(r"(\d{4})(\d\d)(\d\d)T(\d\d)(\d\d)", campo("DTSTART"))
    if not ini:
        return None
    d = dt.datetime(*map(int, ini.groups()))
    if campo("DTSTART").endswith("Z"):
        d = d.replace(tzinfo=dt.timezone.utc).astimezone(zoneinfo.ZoneInfo("Europe/Madrid"))
    return {"title": html.unescape(campo("SUMMARY").replace("\\,", ",")), "date": d.strftime("%Y-%m-%d"), "time": d.strftime("%H:%M")}


def auditorio():
    """La agenda lista los próximos actos; la API de WordPress da id y categoría (solo «Concierto» = 169)."""
    base = "https://auditoriozaragoza.com"
    slugs = sorted(set(re.findall(r'/programacion/([a-z0-9-]+)/', get(base + "/agenda/", as_json=False))))
    conciertos = []
    for i in range(0, len(slugs), 40):
        lote = get(f"{base}/wp-json/wp/v2/mec-events?per_page=100&_fields=id,slug,link,mec_category&slug=" + ",".join(slugs[i:i + 40]))
        conciertos += [e for e in lote if 169 in (e.get("mec_category") or [])]
    # la agenda solo muestra lo más próximo: se añaden los últimos 200 conciertos publicados (los de más adelante)
    for pag in (1, 2):
        try:
            conciertos += [e for e in get(f"{base}/wp-json/wp/v2/mec-events?per_page=100&page={pag}&mec_category=169&orderby=date&order=desc&_fields=id,slug,link,mec_category")
                           if 169 in (e.get("mec_category") or [])]
        except Exception as ex:
            print("  ! auditorio lista", pag, ex)
    conciertos = list({e["id"]: e for e in conciertos}.values())

    def uno(e):
        try:
            return e, ical_auditorio(get(f"{e['link']}?method=ical&id={e['id']}", as_json=False, timeout=12))
        except Exception as ex:  # un acto roto o lento no tumba los demás
            print("  ! auditorio", e["slug"], ex)
            return e, None

    out = []
    with concurrent.futures.ThreadPoolExecutor(8) as pool:  # shortcut: sin límite global, 12 s por acto y 8 a la vez bastan
        for e, v in pool.map(uno, conciertos):
            if not v or v["date"] < dt.date.today().isoformat():
                continue
            t = v["title"].title() if v["title"].isupper() else v["title"]
            out.append({"id": f"au-{e['id']}", "src": "Auditorio de Zaragoza", "title": t, "artists": artistas_de_titulo(t) or [t],
                        "genres": clasificar(t), "tags": [], "date": v["date"], "time": v["time"],
                        "venue": "Auditorio de Zaragoza", "price": "", "url": e["link"], "img": ""})
    return out


# ---------------------------------------------------------------- JSON-LD MusicEvent (Songkick, Bandsintown)
def jsonld_musica(body, src, prefijo, hora):
    """MusicEvent del JSON-LD de la página. `hora`: usar la que traiga (Bandsintown) u omitirla (Songkick, no es fiable)."""
    out = []
    for blob in re.findall(r'<script type="application/ld\+json">(.*?)</script>', body, re.S):
        try:
            j = json.loads(blob)
        except ValueError:
            continue
        for e in (j if isinstance(j, list) else [j]):
            if not isinstance(e, dict) or "Event" not in str(e.get("@type")) or str(e.get("eventStatus", "")).endswith("EventCancelled"):
                continue
            m = re.match(r"(\d{4}-\d\d-\d\d)(?:T(\d\d:\d\d))?", e.get("startDate") or "")
            url = (e.get("url") or "").split("?")[0]
            if not m or url in {x["url"] for x in out}:
                continue
            loc = e.get("location") or {}
            perf = e.get("performer") or []
            perf = [p.get("name") for p in (perf if isinstance(perf, list) else [perf]) if isinstance(p, dict) and p.get("name")]
            titulo = html.unescape((e.get("name") or "").split(" @ ")[0]).strip()
            out.append({"id": prefijo + ((re.search(r"/(?:concerts|e)/(\d+)", url) or [None, url])[1]), "src": src, "title": titulo,
                        "artists": [html.unescape(a) for a in perf] or [titulo], "genres": clasificar(titulo), "tags": [],
                        "date": m[1], "time": (m[2] or "") if hora and m[2] != "00:00" else "", "venue": html.unescape(loc.get("name") or ""),
                        "price": "", "url": url, "img": e.get("image") if isinstance(e.get("image"), str) else ""})
    return out


def songkick():
    """~50 por página. La hora no es fiable (Pignoise sale a las 19:00 y es a las 21:00): se omite."""
    out, vistos = [], set()
    for pag in range(1, 7):
        nuevos = [e for e in jsonld_musica(get(f"https://www.songkick.com/en/metro-areas/28809-spain-zaragoza?page={pag}", as_json=False), "Songkick", "sk-", False)
                  if e["url"] not in vistos]
        vistos |= {e["url"] for e in nuevos}
        out += nuevos
        if not nuevos:
            break
    return out


# ---------------------------------------------------------------- Taquilla.com (artistas con fecha en Zaragoza)
MES_ES = {m: i + 1 for i, m in enumerate("enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split())}


def taquilla():
    """El listado /conciertos/zaragoza da los artistas; la página de cada uno lista «Zaragoza: Sala - 2 de Diciembre de 2026»."""
    base = "https://www.taquilla.com"
    cajas = re.findall(r'<div class="d-mosaic__box[^"]*"\s+data-link="/entradas/([\w-]+)[^"]*">(.*?)<h3 class="d-mosaic__title">([^<]+)</h3>(.*?)(?=<div class="d-mosaic__box|$)',
                       get(base + "/conciertos/zaragoza", as_json=False), re.S)
    artistas = {}
    for slug, antes, nombre, despues in cajas:
        img = re.search(r'<img src="(https://[^"]+)"', antes)
        tag = re.search(r'd-mosaic__bubble[^>]*>([^<]+)<', despues)
        artistas.setdefault(slug, (html.unescape(nombre).strip(), img[1] if img else "", html.unescape(tag[1]).strip() if tag else ""))

    def uno(item):
        slug, (nombre, img, tag) = item
        try:
            body = get(f"{base}/entradas/{slug}", as_json=False, timeout=15)
        except Exception as ex:  # un artista roto o lento no tumba los demás
            print("  ! taquilla", slug, ex)
            return []
        out = []
        for sala, d, mes, a in re.findall(r'<li><a href="#[^"]*-en-zaragoza">Zaragoza</a>:\s*(.+?)\s+-\s+(\d{1,2}) de (\w+) de (\d{4})\s*</li>', body):
            if mes.lower() not in MES_ES:
                continue
            fecha = f"{a}-{MES_ES[mes.lower()]:02d}-{int(d):02d}"
            out.append({"id": f"tq-{slug}-{fecha}", "src": "Taquilla", "title": nombre, "artists": [nombre], "genres": clasificar(nombre, tag),
                        "tags": [tag] if tag else [], "date": fecha, "time": "", "venue": html.unescape(sala).strip(), "price": "",
                        "url": f"{base}/entradas/{slug}", "img": img})
        return out

    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        return [e for lote in pool.map(uno, artistas.items()) for e in lote]


# ---------------------------------------------------------------- Fever (listado de conciertos + JSON-LD de cada plan)
def fever():
    """El listado trae los planes (/m/ID); cada plan tiene un Event (sala, precio, primera y última sesión) y un selector con los días."""
    base = "https://feverup.com"
    ids = list(dict.fromkeys(re.findall(r'href="(?:https://feverup\.com)?/m/(\d+)', get(base + "/es/zaragoza/conciertos-festivales", as_json=False))))

    def uno(pid):
        try:
            body = get(f"{base}/m/{pid}", as_json=False, timeout=20)
        except Exception as ex:  # un plan roto o lento no tumba los demás
            print("  ! fever", pid, ex)
            return []
        ev = None
        for blob in re.findall(r'<script type="application/ld\+json">(.*?)</script>', body, re.S):
            try:
                j = json.loads(blob)
            except ValueError:
                continue
            if isinstance(j, dict) and "Event" in str(j.get("@type")):
                ev = j
                break
        if not ev or re.search(r"(?i)tarjeta regalo|gift card", ev.get("name") or ""):
            return []
        ini = re.match(r"(\d{4}-\d\d-\d\d)T(\d\d:\d\d)", ev.get("startDate") or "")
        if not ini:
            return []
        fin = (ev.get("endDate") or "")[:10]
        dias = list(dict.fromkeys(re.findall(r'<fv-level-item[^>]*aria-label="(20\d\d-\d\d-\d\d)"', body))) or list(dict.fromkeys([ini[1], fin] if fin else [ini[1]]))
        precios = [o.get("price") for o in ev.get("offers") or [] if isinstance(o, dict) and o.get("price") is not None]
        img = ev.get("image")
        img = img[0] if isinstance(img, list) and img else img if isinstance(img, str) else ""
        titulo = html.unescape(ev.get("name") or "").strip()
        sala = html.unescape((ev.get("location") or {}).get("name") or "")
        return [{"id": f"fv-{pid}-{d}", "src": "Fever", "title": titulo, "artists": [titulo], "genres": clasificar(titulo), "tags": [],
                 "date": d, "time": ini[2] if d == ini[1] else "", "venue": sala, "price": ("desde " + euros(min(precios))) if precios and min(precios) else "",
                 "url": f"{base}/m/{pid}", "img": img} for d in dias]

    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        return [e for lote in pool.map(uno, ids) for e in lote]


# ---------------------------------------------------------------- Conciertos.Club (provincia de Zaragoza)
def _meta(bloque, nombre):
    m = re.search(r'itemprop="%s"\s+content="([^"]*)"|content="([^"]*)"\s+itemprop="%s"' % (nombre, nombre), bloque)
    return html.unescape(m[1] or m[2]) if m else ""


def conciertos_club_pagina(body):
    """Tarjetas <li> del buscador: título, estilo y sala del HTML; fecha, foto y precio de los microdatos."""
    out, vistos = [], set()
    for li in re.findall(r'<li[^>]*>\s*<div class="wrap">.*?</li>', body, re.S):
        m = re.search(r'<a class="nombre" href="/(?:\w+)/conciertos/(\d+)-[^"]*"[^>]*>([^<]+)</a>', li)
        fecha = _meta(li, "startDate")
        if not m or m[1] in vistos or not re.match(r"\d{4}-\d\d-\d\d", fecha):
            continue
        vistos.add(m[1])
        estilo = (re.search(r'<span class="estilo">\s*/?\s*([^<]*)', li) or [None, ""])[1].strip()
        lugar = html.unescape((re.search(r'<a class="local"[^>]*>(?:(?!</a>).)*?</span>\s*([^<]*)', li, re.S) or [None, ""])[1]).strip()
        sala_, _, pueblo = lugar.rpartition(". ")  # "Sala Multiusos de Ëpila. Épila (Zaragoza)"
        pueblo = re.sub(r"\s*\(.*", "", pueblo).strip()
        precio = (re.search(r'class="precio"[^>]*>\s*([^<]*)', li) or [None, ""])[1]
        nums = re.findall(r"\d+(?:,\d+)?", precio)
        out.append({
            "id": "cc-" + m[1],
            "src": "Conciertos.Club",
            "title": html.unescape(m[2]).strip(),
            "artists": [html.unescape(m[2]).strip()],
            "genres": clasificar(estilo),
            "tags": [estilo] if estilo else [],
            "date": fecha[:10],
            "time": fecha[11:16],
            # fuera de la capital se añade el pueblo para que se vea de un vistazo
            "venue": sala(sala_ or lugar) + (f" ({pueblo})" if pueblo and plano(pueblo) != "zaragoza" else ""),
            "price": "desde " + euros(nums[0]) if nums and euros(nums[0]) else "",
            "url": "https://conciertos.club" + re.search(r'href="([^"?]*)"', li)[1],
            "img": _meta(li, "image"),
        })
    return out


def conciertos_club():
    desde = dt.date.today()
    q = urllib.parse.urlencode({"artist_id": "", "local_id": "", "provin_id": 5, "estilo_id": "",
                                "fecha1": desde.strftime("%d/%m/%Y"), "fecha2": (desde + dt.timedelta(days=400)).strftime("%d/%m/%Y")})
    return conciertos_club_pagina(get("https://conciertos.club/search.php?" + q, as_json=False))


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


# ---------------------------------------------------------------- avisos de artistas seguidos
def _post(url, datos, cabeceras):
    req = urllib.request.Request(url, data=datos, headers={"User-Agent": UA, **cabeceras}, method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.status


def seguidos_github():
    """Issues abiertos con la etiqueta 'seguir': el título es el artista. Sin token (en local), lista vacía."""
    tok, repo = os.environ.get("GH_TOKEN"), os.environ.get("GITHUB_REPOSITORY")
    if not tok or not repo:
        return []
    req = urllib.request.Request(f"https://api.github.com/repos/{repo}/issues?labels=seguir&state=open&per_page=100",
                                 headers={"User-Agent": UA, "Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return [{"n": i["number"], "artista": i["title"].strip()} for i in json.load(r) if "pull_request" not in i]


def es_de(artista, e):
    c = _compacto(artista)
    return len(c) >= 3 and (any(_compacto(a) == c for a in e.get("artists") or []) or (len(c) >= 5 and c in _compacto(e["title"])))


def pendientes(eventos, seguidos, avisados):
    """(seguido, concierto) aún no avisados."""
    return [(s, e) for s in seguidos for e in eventos if es_de(s["artista"], e) and f'{s["n"]}:{e["id"]}' not in avisados]


def texto_aviso(s, e):
    cuando = dt.date.fromisoformat(e["date"]).strftime("%d/%m/%Y") + (f' a las {e["time"]}' if e.get("time") else "")
    return f'🎸 {s["artista"]} en Zaragoza: {e["title"]}, {cuando}, {e.get("venue") or "lugar por confirmar"}' + \
           (f' ({e["price"]})' if e.get("price") else "") + f'. Entradas: {e["url"]}'


DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


def fecha_larga(d):
    d = dt.date.fromisoformat(d)
    return f"{DIAS[d.weekday()]} {d.day} de {MESES[d.month - 1]}"


def enlaces(s, e, repo):
    """Entradas, calendario, ficha en la agenda y dejar de seguir."""
    usuario, nombre = (repo or "/").split("/", 1)
    ini = e["date"].replace("-", "") + (f'T{e["time"].replace(":", "")}00' if re.match(r"^\d\d:\d\d$", e.get("time") or "") else "")
    if "T" in ini:
        h = dt.datetime.strptime(ini, "%Y%m%dT%H%M%S") + dt.timedelta(hours=2)
        fin = h.strftime("%Y%m%dT%H%M%S")
    else:
        fin = (dt.date.fromisoformat(e["date"]) + dt.timedelta(days=1)).strftime("%Y%m%d")
    cal = "https://calendar.google.com/calendar/render?" + urllib.parse.urlencode({
        "action": "TEMPLATE", "text": e["title"], "dates": f"{ini}/{fin}", "ctz": "Europe/Madrid",
        "location": (e.get("venue") + ", " if e.get("venue") else "") + "Zaragoza", "details": e["url"]})
    return {"entradas": e["url"], "calendario": cal,
            "ficha": f"https://{usuario}.github.io/{nombre}/#{urllib.parse.quote(e['id'])}" if repo else e["url"],
            "dejar": f"https://github.com/{repo}/issues/{s['n']}" if repo else ""}


def correo_aviso(s, e, repo, baja=""):
    """(asunto, html, texto) del correo personalizado de un artista seguido."""
    esc = html.escape
    L = enlaces(s, e, repo)
    if baja:  # suscriptor por correo: su enlace de baja en vez del issue
        L["dejar"] = baja
    cuando = fecha_larga(e["date"]).capitalize() + (f' · {e["time"]} h' if e.get("time") else "")
    lugar = e.get("venue") or "Lugar por confirmar"
    asunto = f'🎸 {s["artista"]} toca en Zaragoza · {fecha_larga(e["date"])}'
    foto = e.get("img") if str(e.get("img", "")).startswith("https://") else ""
    estilos = ", ".join(g for g in e.get("genres") or [] if g != "Otros")
    boton = 'display:inline-block;padding:14px 24px;border-radius:999px;font:600 16px Helvetica,Arial,sans-serif;text-decoration:none'
    # Paleta de la bandera de Zaragoza: carmesí y blanco; tinta casi negra para leer cómodo
    ROJO, ROJO_OSC, TINTA, GRIS = "#d21a2b", "#9a0a1a", "#0d1313", "#625b57"
    cuerpo = f"""<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light"><title>{esc(asunto)}</title></head>
<body style="margin:0;padding:0;background:#f2ebe3">
<div style="display:none;max-height:0;overflow:hidden">{esc(cuando)} en {esc(lugar)}{' · ' + esc(e['price']) if e.get('price') else ''}</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f2ebe3"><tr><td align="center" style="padding:24px 12px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:560px;background:#fbf8f4;border-radius:22px;overflow:hidden">
<tr><td style="background:{ROJO};padding:18px 24px">
<div style="font:800 17px Helvetica,Arial,sans-serif;color:#ffffff;letter-spacing:-.01em">Conciertos Zaragoza</div>
<div style="font:600 13px Helvetica,Arial,sans-serif;color:#ffffff;opacity:.9;margin-top:4px;text-transform:uppercase;letter-spacing:.04em">Viene alguien que sigues</div></td></tr>
{f'<tr><td style="padding:20px 24px 0"><a href="{esc(L["ficha"])}"><img src="{esc(foto)}" alt="{esc(s["artista"])}" width="512" style="display:block;width:100%;max-width:512px;height:auto;border-radius:12px;border:0"></a></td></tr>' if foto else ''}
<tr><td style="padding:20px 24px 0;font:800 40px/1.02 Helvetica,Arial,sans-serif;color:{TINTA};letter-spacing:-.03em">{esc(s["artista"])}</td></tr>
{f'<tr><td style="padding:8px 24px 0;font:400 15px Helvetica,Arial,sans-serif;color:{GRIS}">{esc(e["title"])}</td></tr>' if e["title"].strip().lower() != s["artista"].strip().lower() else ''}
<tr><td style="padding:18px 24px 0;font:400 17px/1.6 Helvetica,Arial,sans-serif;color:{TINTA}">
<b style="color:{ROJO_OSC}">{esc(cuando)}</b><br>{esc(lugar)}, Zaragoza{f'<br><span style="color:{GRIS}">{esc(e["price"])}</span>' if e.get("price") else ''}{f'<br><span style="color:{GRIS}">{esc(estilos)}</span>' if estilos else ''}</td></tr>
<tr><td style="padding:24px 24px 0"><a href="{esc(L["entradas"])}" style="{boton};background:{ROJO};color:#ffffff">Entradas</a>&nbsp;
<a href="{esc(L["calendario"])}" style="{boton};background:#fbf8f4;color:#0d1313;border:2px solid #ddd3c8;padding:12px 22px">Al calendario</a></td></tr>
<tr><td style="padding:22px 24px 24px;font:400 14px Helvetica,Arial,sans-serif;color:{GRIS}">
<a href="{esc(L["ficha"])}" style="color:{ROJO_OSC};font-weight:600">Ver en la agenda</a>{f' · <a href="{esc(L["dejar"])}" style="color:{GRIS}">Dejar de seguir a {esc(s["artista"])}</a>' if L["dejar"] else ''}</td></tr>
<tr><td style="height:10px;background:#9a0a1a;font-size:0;line-height:0">&nbsp;</td></tr>
</table>
<p style="font:400 12px Helvetica,Arial,sans-serif;color:#7a7a7a;margin:16px 0 0">Te llega porque sigues a {esc(s["artista"])} en tu agenda de conciertos de Zaragoza.</p>
</td></tr></table></body></html>"""
    texto = (f'{s["artista"]} toca en Zaragoza\n\n{e["title"]}\n{cuando}\n{lugar}' + (f'\n{e["price"]}' if e.get("price") else "") +
             f'\n\nEntradas: {L["entradas"]}\nAl calendario: {L["calendario"]}\nVer en la agenda: {L["ficha"]}' +
             (f'\nDejar de seguir: {L["dejar"]}' if L["dejar"] else ""))
    return asunto, cuerpo, texto


def enviar_correo(asunto, cuerpo_html, texto, para=None, baja=""):
    """Correo propio por SMTP (Gmail con contraseña de aplicación). Destino: 'para', AVISOS_EMAIL o la misma cuenta."""
    env = os.environ
    m = EmailMessage()
    m["Subject"], m["From"], m["To"] = asunto, f'Conciertos Zaragoza <{env["SMTP_USER"]}>', para or env.get("AVISOS_EMAIL") or env["SMTP_USER"]
    if baja:
        m["List-Unsubscribe"] = f"<{baja}>"  # botón "darse de baja" de Gmail/Outlook
    m.set_content(texto)
    m.add_alternative(cuerpo_html, subtype="html")
    with smtplib.SMTP_SSL(env.get("SMTP_HOST", "smtp.gmail.com"), int(env.get("SMTP_PORT", "465")), timeout=30) as c:
        c.login(env["SMTP_USER"], env["SMTP_PASS"])
        c.send_message(m)


def enviar_avisos(eventos, ruta="avisados.json"):
    try:
        with open(ruta, encoding="utf-8") as f:
            avisados = set(json.load(f))
    except FileNotFoundError:
        avisados = set()
    try:
        seguidos = seguidos_github()
    except Exception as ex:
        print(f"Aviso: no pude leer los artistas seguidos: {ex}", file=sys.stderr)
        return
    env = os.environ
    for s, e in pendientes(eventos, seguidos, avisados):
        msg, ok = texto_aviso(s, e), True
        if env.get("SMTP_USER") and env.get("SMTP_PASS"):  # correo propio con diseño, en lugar del de GitHub
            try:
                enviar_correo(*correo_aviso(s, e, env.get("GITHUB_REPOSITORY", "")))
            except Exception as ex:
                ok = False
                print(f"Aviso: correo {s['artista']}: {ex}", file=sys.stderr)
        else:
            try:  # sin Gmail configurado: comentario en el issue del artista (GitHub lo envía por email)
                _post(f'https://api.github.com/repos/{env["GITHUB_REPOSITORY"]}/issues/{s["n"]}/comments',
                      json.dumps({"body": msg}).encode(), {"Authorization": f'Bearer {env["GH_TOKEN"]}', "Content-Type": "application/json"})
            except Exception as ex:
                ok = False
                print(f"Aviso: comentario {s['artista']}: {ex}", file=sys.stderr)
        if env.get("WHATSAPP_PHONE") and env.get("WHATSAPP_APIKEY"):  # WhatsApp a tu propio número (CallMeBot)
            try:
                get("https://api.callmebot.com/whatsapp.php?" + urllib.parse.urlencode(
                    {"phone": env["WHATSAPP_PHONE"], "apikey": env["WHATSAPP_APIKEY"], "text": msg}), as_json=False)
            except Exception as ex:
                print(f"Aviso: WhatsApp {s['artista']}: {ex}", file=sys.stderr)
        if env.get("NTFY_TOPIC"):  # notificación push (app ntfy)
            try:
                _post(f'https://ntfy.sh/{env["NTFY_TOPIC"]}', msg.encode(),
                      {"Title": f'{s["artista"]} toca en Zaragoza'.encode("latin-1", "ignore").decode("latin-1"),  # cabecera HTTP: latin-1
                       "Click": e["url"], "Tags": "guitar"})
            except Exception as ex:
                print(f"Aviso: ntfy {s['artista']}: {ex}", file=sys.stderr)
        if ok:  # si el correo falló, se reintenta mañana
            avisados.add(f'{s["n"]}:{e["id"]}')
            print(f"Avisado: {s['artista']} · {e['date']}")
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(sorted(avisados), f, indent=0)


# ---------------------------------------------------------------- fusión
PRIORIDAD = {"La Ganzúa": 0, "Ticketmaster": 1, "Agenda Zaragoza": 2, "Auditorio de Zaragoza": 3, "Conciertos.Club": 4, "Taquilla": 5, "Fever": 6, "Songkick": 7}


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
    fuentes = [("Agenda Zaragoza", zaragoza), ("La Ganzúa", ganzua), ("Auditorio de Zaragoza", auditorio), ("Conciertos.Club", conciertos_club), ("Taquilla", taquilla), ("Fever", fever), ("Songkick", songkick)]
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
    enviar_avisos(eventos)


if __name__ == "__main__":
    main()
