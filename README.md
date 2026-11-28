# Conciertos en Zaragoza

Cada mañana, GitHub Actions recoge los conciertos futuros de Zaragoza, los clasifica por **género**
y **artista**, quita duplicados entre fuentes y actualiza `events.json`. La página `index.html`
(GitHub Pages) los muestra con:

- una franja de los próximos 14 días (pulsa un día para filtrar),
- pestañas *Todos · Próximos 7 días · Este fin de semana · Nuevos · Siguiendo*,
- filtro por género, buscador (artista, sala o género) y orden por fecha o por recién añadidos,
- vistas por **Artistas** y por **Salas**,
- estrella para **seguir artistas** (se guarda en tu navegador) y enlace «+ Calendario» (Google Calendar).

Cuando aparecen conciertos nuevos, el workflow comenta en el issue «Novedades de conciertos en Zaragoza»;
suscríbete a ese issue y GitHub te avisa por email o en la app.

## Fuentes

| Fuente | Qué aporta | Clave |
| --- | --- | --- |
| Agenda de Zaragoza (datos abiertos del Ayuntamiento) | ~200 conciertos: centros cívicos, Rock & Blues, Creedence, Zeta, Oasis, Auditorio… | No |
| La Ganzúa (agenda musical) | Giras y salas grandes, con género y foto del artista | No |
| Ticketmaster Discovery API | Opcional: más giras grandes | Secret `TM_KEY` |

Si una fuente falla un día, se conservan sus conciertos conocidos y el pie de la página lo indica.

## Puesta en marcha

1. Sube todos estos ficheros al repo (incluida la carpeta `.github`). Si ya tenías la versión anterior,
   sustitúyelos: el primer día de la versión nueva no manda avisos para no repetir toda la agenda.
2. *(Opcional)* Clave gratis en developer.ticketmaster.com → *Consumer Key* →
   **Settings → Secrets and variables → Actions → New repository secret** con el nombre `TM_KEY`.
3. **Settings → Pages**: «Deploy from a branch», rama `main`, carpeta `/ (root)`.
4. **Actions → Conciertos Zaragoza → Run workflow**.
5. En el log mira «N de Agenda Zaragoza» y «N de La Ganzúa». Si alguna sale con ERROR, pásame el log.

Pruebas sin red: `python3 test_scraper.py` (el workflow las ejecuta antes de cada pasada).
