"""Prueba sin red de avisos.py: python test_avisos.py"""
import datetime as dt
import avisos

ahora = dt.datetime(2026, 12, 1, 10, tzinfo=dt.timezone.utc)
reciente, viejo = "2026-11-30T10:00:00Z", "2026-11-20T10:00:00Z"
EV = [{"id": "gz-1", "artists": ["Bunbury"], "title": "Bunbury", "date": "2026-12-12", "time": "20:30", "venue": "Pabellón", "url": "https://e/1", "img": "https://f/b.jpg", "genres": ["Rock"]},
      {"id": "gz-2", "artists": ["Otro"], "title": "Otro", "date": "2026-12-13", "url": "https://e/2"}]


class FakeFS:
    def __init__(self, docs): self.docs = {d["id"]: dict(d) for d in docs}
    def listar(self): return [dict(d) for d in self.docs.values()]
    def actualizar(self, i, campos): self.docs[i].update(campos)
    def borrar(self, i): self.docs.pop(i)


fs = FakeFS([
    {"id": "p1" * 10, "email": "ana@hotmail.com", "artista": "Bunbury", "clave": "bunbury", "estado": "pendiente", "creado": reciente},
    {"id": "c1" * 10, "email": "Luis@Yahoo.es", "artista": "Bunbury", "clave": "bunbury", "estado": "confirmada", "creado": viejo, "token": "T", "prueba": "T"},
    {"id": "h1" * 10, "email": "victima@gmail.com", "artista": "Bunbury", "clave": "bunbury", "estado": "confirmada", "creado": viejo},  # confirmada sin código: trampa
    {"id": "c2" * 10, "email": "luis@yahoo.es", "artista": "Bunbury", "clave": "bunbury", "estado": "confirmada", "creado": reciente, "token": "U", "prueba": "U"},  # duplicada
    {"id": "d1" * 10, "email": "luis@yahoo.es", "artista": "Bunbury", "clave": "bunbury", "estado": "pendiente", "creado": reciente},  # ya suscrito
    {"id": "v1" * 10, "email": "vieja@gmail.com", "artista": "X", "clave": "x", "estado": "pendiente", "creado": viejo},  # caducada
    {"id": "b1" * 10, "email": "baja@gmail.com", "artista": "Bunbury", "clave": "bunbury", "estado": "baja", "creado": viejo},
    {"id": "m1" * 10, "email": "no-es-correo", "artista": "Bunbury", "clave": "bunbury", "estado": "pendiente", "creado": reciente},
])
correos = []
enviar = lambda asunto, h, t, para=None, baja="": correos.append((para, asunto, h, baja))
r = avisos.procesar(fs, EV, "https://yo.github.io/repo", "yo/repo", enviar=enviar, ahora=ahora)
assert r == {"confirmaciones": 1, "avisos": 1, "borradas": 6}, r
assert not any(c[0] == "victima@gmail.com" for c in correos)
assert sorted(fs.docs) == ["c1" * 10, "p1" * 10], sorted(fs.docs)
conf = [c for c in correos if c[0] == "ana@hotmail.com"][0]
tok = fs.docs["p1" * 10]["token"]
assert len(tok) >= 20 and f"confirmar.html?d={'p1' * 10}&amp;t={tok}" in conf[2], conf[2][:300]
assert conf[1] == "Confirma tus avisos de Bunbury" and "confirmar.html?d=" + "p1" * 10 in conf[2] and conf[3].endswith("baja.html?d=" + "p1" * 10)
aviso = [c for c in correos if c[0] == "Luis@Yahoo.es"][0]
assert "Bunbury toca en Zaragoza" in aviso[1] and "baja.html?d=" + "c1" * 10 in aviso[2] and "github.com/yo/repo/issues" not in aviso[2]
assert fs.docs["c1" * 10]["avisados"] == ["gz-1"] and fs.docs["p1" * 10]["conf_enviada"] is True

# segunda pasada: nada repetido
correos.clear()
r = avisos.procesar(fs, EV, "https://yo.github.io/repo", "yo/repo", enviar=enviar, ahora=ahora)
assert correos == [] and r == {"confirmaciones": 0, "avisos": 0, "borradas": 0}, (r, correos)

# Ana confirma y aparece una fecha nueva: le llega el aviso; si el correo falla, se reintenta luego
fs.docs["p1" * 10].update(estado="confirmada", prueba=tok)
r = avisos.procesar(fs, EV, "https://yo.github.io/repo", "yo/repo", enviar=enviar, ahora=ahora)
assert [c[0] for c in correos] == ["ana@hotmail.com"] and fs.docs["p1" * 10]["avisados"] == ["gz-1"]
def falla(*a, **k): raise OSError("smtp caído")
EV.append({"id": "gz-3", "artists": ["Bunbury"], "title": "Bunbury", "date": "2027-01-10", "url": "https://e/3"})
avisos.procesar(fs, EV, "https://yo.github.io/repo", "yo/repo", enviar=falla, ahora=ahora)
assert "gz-3" not in fs.docs["c1" * 10]["avisados"]

fs.docs["n1" * 10] = {"id": "n1" * 10, "email": "eva@outlook.com", "artista": "Bunbury", "clave": "bunbury", "estado": "pendiente", "creado": reciente}
avisos.procesar(fs, EV, "https://yo.github.io/repo", "yo/repo", enviar=falla, ahora=ahora)  # no rompe la pasada
assert not fs.docs["n1" * 10].get("conf_enviada")

# codificación Firestore
assert avisos._enc(["a", "b"]) == {"arrayValue": {"values": [{"stringValue": "a"}, {"stringValue": "b"}]}}
assert avisos._dec(avisos._enc(["a"])) == ["a"] and avisos._dec(avisos._enc(True)) is True
print("OK")
