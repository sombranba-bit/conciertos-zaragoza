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
| Agenda de Zaragoza (datos abiertos del Ayuntamiento) | ~120 conciertos y festivales: Rock & Blues, Creedence, Zeta, Oasis, Auditorio, Inverfest… (sin coros, villancicos ni actos de centros cívicos) | No |
| La Ganzúa (agenda musical) | Giras y salas grandes, con género y foto del artista | No |
| Ticketmaster Discovery API | Opcional: más giras grandes | Secret `TM_KEY` |

Si una fuente falla un día, se conservan sus conciertos conocidos y el pie de la página lo indica.

## Fotos de artistas

Si un concierto no trae foto, se busca la del artista en Deezer (solo nombres exactos y poco ambiguos).
`fotos.json` es la caché: para vetar una foto equivocada pon `"img": null, "bloqueada": true` en ese artista.

## Avisos de tus artistas (correo, WhatsApp, push)

1. En la web pulsa **Seguir** y luego **«Avisarme por correo o WhatsApp»**: se abre un issue con la etiqueta
   `seguir` y el artista como título; confírmalo. (También puedes crearlo a mano.)
2. Cada mañana, si ese artista tiene fecha en Zaragoza, te llega un aviso:
   - **Correo propio con diseño** (rojo y blanco, foto del artista, botones de entradas y calendario) si configuras Gmail:
     activa la verificación en dos pasos en tu cuenta de Google, crea una *contraseña de aplicación* en
     https://myaccount.google.com/apppasswords y guarda los secrets `SMTP_USER` (tu Gmail) y `SMTP_PASS` (esa contraseña,
     sin espacios). Opcional: `AVISOS_EMAIL` si quieres recibirlo en otra dirección.
   - Si no configuras Gmail, se comenta en el issue del artista y **GitHub te manda su correo genérico**.
3. **WhatsApp** (opcional, gratis con CallMeBot, solo a tu número): guarda el contacto +34 644 81 58 78, mándale
   «I allow callmebot to send me messages», y con la clave que te responde crea los secrets
   `WHATSAPP_PHONE` (ej. `+34600111222`) y `WHATSAPP_APIKEY`.
4. **Notificación push** (opcional): instala la app ntfy, suscríbete a un tema con nombre difícil de adivinar
   y créalo como secret `NTFY_TOPIC`.

Cada concierto se avisa una vez (`avisados.json`). Para dejar de seguir a alguien, cierra su issue.

## Puesta en marcha

1. Sube todos estos ficheros al repo (incluida la carpeta `.github`). Si ya tenías la versión anterior,
   sustitúyelos: el primer día de la versión nueva no manda avisos para no repetir toda la agenda.
2. *(Opcional)* Clave gratis en developer.ticketmaster.com → *Consumer Key* →
   **Settings → Secrets and variables → Actions → New repository secret** con el nombre `TM_KEY`.
3. **Settings → Pages**: «Deploy from a branch», rama `main`, carpeta `/ (root)`.
4. **Actions → Conciertos Zaragoza → Run workflow**.
5. En el log mira «N de Agenda Zaragoza» y «N de La Ganzúa». Si alguna sale con ERROR, pásame el log.

Pruebas sin red: `python3 test_scraper.py` (el workflow las ejecuta antes de cada pasada).
