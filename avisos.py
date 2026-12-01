"""Suscripciones por correo para cualquier visitante (se ejecuta cada 15 minutos en GitHub Actions).

Firestore, colección "suscripciones" (la web solo puede crear, confirmar o dar de baja; nadie puede leer):
  email, artista, clave, estado ("pendiente" | "confirmada" | "baja"), prueba (código que trae el enlace)
  y desde aquí: conf_enviada, token (código secreto del correo de confirmación), avisados[]
Flujo: alta pendiente → correo de confirmación → confirmada → aviso de cada fecha de ese artista → baja con un clic.
Secrets: FIREBASE_SA (JSON de la cuenta de servicio), SMTP_USER y SMTP_PASS (Gmail de envío).
"""
import datetime as dt, html, json, os, re, secrets, sys, urllib.parse, urllib.request
import scraper

COL = "suscripciones"
MAX_CORREOS = 120  # por pasada; Gmail admite ~500 al día
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


# ---------------------------------------------------------------- Firestore (REST)
def _enc(v):
    if isinstance(v, bool):
        return {"booleanValue": v}
    if isinstance(v, list):
        return {"arrayValue": {"values": [_enc(x) for x in v]}}
    return {"stringValue": str(v)}


def _dec(v):
    if "arrayValue" in v:
        return [_dec(x) for x in v["arrayValue"].get("values", [])]
    return next(iter(v.values()))


class Firestore:
    def __init__(self, info):
        from google.oauth2 import service_account  # solo en Actions (pip install google-auth requests)
        from google.auth.transport.requests import Request
        self._creds = service_account.Credentials.from_service_account_info(info, scopes=["https://www.googleapis.com/auth/datastore"])
        self._refresh = lambda: self._creds.refresh(Request())
        self.base = f"https://firestore.googleapis.com/v1/projects/{info['project_id']}/databases/(default)/documents/{COL}"

    def _req(self, metodo, url, cuerpo=None):
        if not self._creds.valid:
            self._refresh()
        req = urllib.request.Request(url, method=metodo, data=json.dumps(cuerpo).encode() if cuerpo is not None else None,
                                     headers={"Authorization": f"Bearer {self._creds.token}", "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read() or b"{}")

    def listar(self):
        docs, tok = [], ""
        while True:
            d = self._req("GET", f"{self.base}?pageSize=300" + (f"&pageToken={urllib.parse.quote(tok)}" if tok else ""))
            for x in d.get("documents", []):
                docs.append({"id": x["name"].rsplit("/", 1)[1], "creado": x.get("createTime", ""),
                             **{k: _dec(v) for k, v in x.get("fields", {}).items()}})
            tok = d.get("nextPageToken")
            if not tok:
                return docs

    def actualizar(self, id_, campos):
        mask = "&".join("updateMask.fieldPaths=" + k for k in campos)
        self._req("PATCH", f"{self.base}/{id_}?{mask}&currentDocument.exists=true", {"fields": {k: _enc(v) for k, v in campos.items()}})

    def borrar(self, id_):
        self._req("DELETE", f"{self.base}/{id_}")


# ---------------------------------------------------------------- correos
def correo_confirmacion(artista, url_confirmar, url_baja):
    esc = html.escape
    ROJO, TINTA, GRIS = "#d21a2b", "#0d1313", "#625b57"
    asunto = f"Confirma tus avisos de {artista}"
    cuerpo = f"""<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{esc(asunto)}</title></head>
<body style="margin:0;padding:0;background:#f2ebe3">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f2ebe3"><tr><td align="center" style="padding:24px 12px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:560px;background:#fbf8f4;border-radius:22px;overflow:hidden">
<tr><td style="background:{ROJO};padding:18px 24px;font:800 17px Helvetica,Arial,sans-serif;color:#ffffff">Conciertos Zaragoza</td></tr>
<tr><td style="padding:28px 24px 0;font:800 30px/1.1 Helvetica,Arial,sans-serif;color:{TINTA};letter-spacing:-.02em">¿Te avisamos cuando {esc(artista)} toque en Zaragoza?</td></tr>
<tr><td style="padding:14px 24px 0;font:400 17px/1.55 Helvetica,Arial,sans-serif;color:{TINTA}">Confirma con un clic y te escribiremos cada vez que anuncie fecha, con la sala, la hora y el enlace a las entradas.</td></tr>
<tr><td style="padding:24px 24px 0"><a href="{esc(url_confirmar)}" style="display:inline-block;padding:15px 28px;border-radius:999px;font:600 17px Helvetica,Arial,sans-serif;text-decoration:none;background:{ROJO};color:#ffffff">Sí, avisadme</a></td></tr>
<tr><td style="padding:22px 24px 26px;font:400 14px/1.5 Helvetica,Arial,sans-serif;color:{GRIS}">Si no lo has pedido tú, ignora este correo: sin confirmar no recibirás nada y tu dirección se borra en 7 días.
<br><a href="{esc(url_baja)}" style="color:{GRIS}">Borrar mi dirección ahora</a></td></tr>
<tr><td style="height:10px;background:#9a0a1a;font-size:0;line-height:0">&nbsp;</td></tr>
</table></td></tr></table></body></html>"""
    texto = (f"¿Te avisamos cuando {artista} toque en Zaragoza?\n\nConfirma aquí: {url_confirmar}\n\n"
             f"Si no lo has pedido tú, ignora este correo (se borra en 7 días) o bórralo ya: {url_baja}")
    return asunto, cuerpo, texto


# ---------------------------------------------------------------- proceso
def procesar(fs, eventos, base, repo, enviar=scraper.enviar_correo, ahora=None):
    ahora = ahora or dt.datetime.now(dt.timezone.utc)
    caduca = (ahora - dt.timedelta(days=7)).isoformat()
    docs = fs.listar()
    confirmadas = {(d.get("email", "").lower(), d.get("clave")) for d in docs if d.get("estado") == "confirmada"}
    vistas, enviados, res = set(), 0, {"confirmaciones": 0, "avisos": 0, "borradas": 0}

    def borrar(d):
        fs.borrar(d["id"]); res["borradas"] += 1

    for d in sorted(docs, key=lambda d: d.get("creado", "")):
        email, artista, estado = d.get("email", "").strip(), d.get("artista", "").strip(), d.get("estado")
        par = (email.lower(), d.get("clave"))
        if estado == "baja" or not EMAIL.match(email) or not artista:
            borrar(d); continue
        url_baja = f"{base}/maquetas/baja.html?d={urllib.parse.quote(d['id'])}"
        if estado == "pendiente":
            if d.get("creado", "") < caduca or par in confirmadas:  # sin confirmar en 7 días, o ya suscrito
                borrar(d); continue
            if not d.get("conf_enviada") and enviados < MAX_CORREOS:
                token = secrets.token_urlsafe(18)  # solo viaja en el correo: quien dio de alta el correo no puede confirmarlo
                try:
                    enviar(*correo_confirmacion(artista, f"{base}/maquetas/confirmar.html?d={urllib.parse.quote(d['id'])}&t={token}", url_baja), para=email, baja=url_baja)
                except Exception as ex:  # se reintenta en la próxima pasada
                    print(f"Aviso: confirmación de {artista}: {ex}", file=sys.stderr)
                    continue
                fs.actualizar(d["id"], {"conf_enviada": True, "token": token})
                enviados += 1; res["confirmaciones"] += 1
            continue
        if estado != "confirmada":
            continue
        if not d.get("token") or d.get("prueba") != d.get("token"):  # confirmada sin el código del correo: no vale
            borrar(d); continue
        if par in vistas:  # misma persona y artista dos veces
            borrar(d); continue
        vistas.add(par)
        avisados, nuevos = set(d.get("avisados") or []), []
        for e in eventos:
            if enviados >= MAX_CORREOS:
                break
            if e["id"] in avisados or not scraper.es_de(artista, e):
                continue
            try:
                enviar(*scraper.correo_aviso({"artista": artista, "n": 0}, e, repo, baja=url_baja), para=email, baja=url_baja)
            except Exception as ex:  # se reintenta en la próxima pasada
                print(f"Aviso: correo a una suscripción de {artista}: {ex}", file=sys.stderr)
                break
            nuevos.append(e["id"]); enviados += 1; res["avisos"] += 1
        if nuevos:
            fs.actualizar(d["id"], {"avisados": sorted(avisados | set(nuevos))})
    return res


def main():
    env = os.environ
    if not (env.get("FIREBASE_SA") and env.get("SMTP_USER") and env.get("SMTP_PASS")):
        print("Suscripciones sin configurar (faltan FIREBASE_SA, SMTP_USER o SMTP_PASS): nada que hacer")
        return
    repo = env.get("GITHUB_REPOSITORY", "")
    usuario, nombre = repo.split("/", 1)
    with open("events.json", encoding="utf-8") as f:
        eventos = [e for e in json.load(f)["events"] if e["date"] >= dt.date.today().isoformat()]
    res = procesar(Firestore(json.loads(env["FIREBASE_SA"])), eventos, f"https://{usuario}.github.io/{nombre}", repo)
    print(f"Suscripciones: {res}")


if __name__ == "__main__":
    main()
