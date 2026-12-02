/* Capa de datos común a las cuatro maquetas: carga, normalización, seguir artistas, calendario. */
(function () {
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const safe = u => /^https?:\/\//i.test(u || '') ? u : '#'; // los datos vienen de fuera: nada de javascript:
  const norm = s => String(s || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim();
  const iso = d => d.toLocaleDateString('sv');
  const HOY = new Date(), hoy = iso(HOY);
  const addDays = (n, base = HOY) => { const d = new Date(base); d.setDate(d.getDate() + n); return iso(d); };
  const store = {
    get(k, d) { try { return JSON.parse(localStorage.getItem(k)) ?? d } catch { return d } },
    set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)) } catch { } }
  };

  // Un color por género para los carteles sin foto: sólidos, apagados, de la familia papel/tinta/rojo
  const GENEROS = {
    'Rock': '#c8202f', 'Pop': '#b4436c', 'Indie': '#1a5a52', 'Metal y punk': '#1d2424', 'Urbano y rap': '#2b4a7e',
    'Electrónica': '#23707e', 'Flamenco': '#8f1222', 'Jazz, blues y soul': '#c48a1b', 'Clásica': '#55606b',
    'Folk y autor': '#5f6f2a', 'Latina': '#c4622a', 'Tributos': '#7d3a5f', 'Navidad': '#2c6b3a', 'Candlelight': '#b8791f', 'Otros': '#6b6461'
  };
  const VARIOS = ['#c8202f', '#1a5a52', '#2b4a7e', '#23707e', '#c48a1b', '#8f1222', '#7d3a5f', '#c4622a', '#2c6b3a', '#5f6f2a'];
  const hash = s => [...String(s)].reduce((h, c) => (h * 31 + c.charCodeAt(0)) >>> 0, 7);
  // sin género: color estable por nombre (siempre el mismo para cada artista), no un gris uniforme
  const colorDe = e => { const g = (e.genres || [])[0]; return g && g !== 'Otros' ? GENEROS[g] || VARIOS[hash(g) % 10] : VARIOS[hash(e.artists?.[0] || e.title) % 10]; };
  // tinta legible sobre ese color (negro sobre amarillo/naranja, blanco sobre el resto)
  const tinta = hex => { const [r, g, b] = [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16) / 255).map(c => c <= .03928 ? c / 12.92 : ((c + .055) / 1.055) ** 2.4); return .2126 * r + .7152 * g + .0722 * b > .3 ? '#111' : '#fff'; };

  // fin de semana: viernes a domingo de esta semana (si hoy es lunes-jueves, el próximo)
  function finde(offsetSemanas = 0) {
    const wd = HOY.getDay(); // 0 dom
    const aViernes = wd === 0 ? -2 : wd === 6 ? -1 : 5 - wd;
    const vie = addDays(aViernes + 7 * offsetSemanas);
    return [vie, addDays(1, new Date(vie + 'T12:00')), addDays(2, new Date(vie + 'T12:00'))];
  }

  const sigo = new Set(store.get('sigo', []));
  const plan = new Set(store.get('plan', []));
  const CZ = {
    esc, safe, norm, iso, hoy, HOY, addDays, finde, GENEROS, colorDe, tinta, sigo, plan, store,
    fecha: (d, o) => new Date(d + 'T12:00').toLocaleDateString('es-ES', o),
    cap: s => s ? s[0].toUpperCase() + s.slice(1) : s,
    sigue: e => e.artists.some(a => sigo.has(norm(a))),
    toggleSigo(nombre) { const k = norm(nombre); sigo.has(k) ? sigo.delete(k) : sigo.add(k); store.set('sigo', [...sigo]); return sigo.has(k); },
    togglePlan(id) { plan.has(id) ? plan.delete(id) : plan.add(id); store.set('plan', [...plan]); return plan.has(id); },
    async load() {
      try {
      const r = await fetch((window.CZ_DATOS || 'events.json') + '?' + Date.now()); // en /maquetas/ apunta a ../events.json
      if (!r.ok) throw new Error('events.json ' + r.status);
      const d = await r.json();
      const usos = {}; d.events.forEach(e => e.img && (usos[e.img] ??= new Set()).add(norm((e.artists || [e.title])[0]))); // misma imagen con artistas distintos = cartel de programa
      const alta = d.events.reduce((m, e) => e.first_seen < m ? e.first_seen : m, '9999'); // carga inicial: no es novedad
      const hace7 = addDays(-7);
      const ev = d.events.filter(e => e.date >= hoy).map(e => ({
        ...e,
        artists: e.artists?.length ? e.artists : [e.title],
        genres: e.genres?.length ? e.genres : ['Otros'],
        img: usos[e.img]?.size > 1 ? '' : (e.img || ''),
        nuevo: e.first_seen !== alta && e.first_seen >= hace7,
        _q: norm([e.title, e.venue, ...(e.artists || []), ...(e.genres || []), ...(e.tags || [])].join(' ')),
      }));
      // relevancia para destacar: con foto, con precio (sala de pago) y con sello de ticketera pesan más
      const civico = e => /plaza del pilar|centro c[ií]vico|casa de cultura|biblioteca|centro de historias|plaza|parque|junta|auditorio municipal|centro de mayores/i.test(e.venue || '') && !/desde/.test(e.price || '');
      ev.forEach(e => e.civico = civico(e));
      ev.forEach(e => e.peso = (e.civico ? -2 : 0) + (e.img ? 3 : 0) + (/desde/.test(e.price) ? 2 : 0) + (e.src === 'La Ganzúa' ? 2 : 0) + (e.also?.length ? 1 : 0) + (CZ.sigue(e) ? 5 : 0));
      CZ.updated = d.updated; CZ.sources = d.sources || {};
      return ev;
      } finally { dispatchEvent(new Event('cz:listo')); } // la intro se retira cuando la agenda ya está pintada
    },
    busca(ev, q) { const pn = t => norm(t).replace(/[^a-z0-9]+/g, ' ').trim(), w = pn(q).split(' ').filter(Boolean); return w.length ? ev.filter(e => { const t = e._p ??= pn(e._q); return w.every(x => t.includes(x)) || t.replace(/ /g, '').includes(w.join('')); }) : ev; }, // sin tildes ni signos: «ac dc» encuentra AC/DC
    calDates(e) { // con hora: 2 h; sin hora: día completo
      const t = /^\d\d:\d\d$/.test(e.time) ? e.time : '';
      const f = d => iso(d).replace(/-/g, '') + (t ? 'T' + d.toTimeString().slice(0, 5).replace(':', '') + '00' : '');
      const ini = new Date(e.date + 'T' + (t || '00:00'));
      return f(ini) + '/' + f(new Date(ini.getTime() + (t ? 2 * 36e5 : 864e5)));
    },
    calUrl(e) {
      return `https://calendar.google.com/calendar/render?action=TEMPLATE&text=${encodeURIComponent(e.title)}&dates=${CZ.calDates(e)}&ctz=Europe/Madrid&location=${encodeURIComponent((e.venue ? e.venue + ', ' : '') + 'Zaragoza')}&details=${encodeURIComponent(e.url)}`;
    },
    ics(lista) { // fichero .ics con varios conciertos (plan del finde)
      const l = s => String(s).replace(/[\\,;]/g, m => '\\' + m).replace(/\n/g, ' ');
      const out = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//conciertos-zaragoza//ES'];
      for (const e of lista) {
        const [a, b] = CZ.calDates(e).split('/');
        const dia = !a.includes('T');
        out.push('BEGIN:VEVENT', `UID:${e.id}@conciertos-zaragoza`, `DTSTAMP:${new Date().toISOString().replace(/[-:]/g, '').slice(0, 15)}Z`,
          dia ? `DTSTART;VALUE=DATE:${a}` : `DTSTART;TZID=Europe/Madrid:${a}`, dia ? `DTEND;VALUE=DATE:${b}` : `DTEND;TZID=Europe/Madrid:${b}`,
          `SUMMARY:${l(e.title)}`, `LOCATION:${l((e.venue ? e.venue + ', ' : '') + 'Zaragoza')}`, `URL:${e.url}`, 'END:VEVENT');
      }
      out.push('END:VCALENDAR');
      return new Blob([out.join('\r\n')], { type: 'text/calendar' });
    },
    // imagen o cartel tipográfico de respaldo (mismo marcado, cada maqueta le da su estilo)
    portada(e, cls = '', tam = 800) {
      const alt = CZ.esc(e.artists[0]);
      const c = colorDe(e), largo = e.artists[0].length > 22 ? ' largo' : e.artists[0].length > 14 ? ' medio' : '';
      const cartel = `<div class="cartel${largo} ${cls}" style="--g:${c};color:${tinta(c)}" role="img" aria-label="${alt}"><span>${CZ.esc(e.artists[0])}</span><small>${CZ.esc(e.genres[0] === 'Otros' ? 'Directo' : e.genres[0])}</small></div>`;
      if (!e.img) return cartel;
      const src = e.img.replace(/1000x1000/, `${tam}x${tam}`);
      return `<img class="foto ${cls}" src="${CZ.esc(CZ.safe(src))}" alt="${alt}" loading="lazy" decoding="async" referrerpolicy="no-referrer" data-cartel="${CZ.esc(cartel)}" onerror="this.outerHTML=this.dataset.cartel">`;
    },
    // Titular corto: el artista; el título largo municipal ("X. Casa de...") queda como subtítulo
    titular(e) {
      const a = e.artists.join(' + '), ca = norm(a).replace(/[^a-z0-9]/g, ''), ct = norm(e.title).replace(/[^a-z0-9]/g, '');
      return ca.length >= 3 && ct.includes(ca) && e.title.length > a.length + 6 ? { h: a, sub: e.title } : { h: e.title, sub: '' };
    },
    credito(e) { return e.img_credit ? `Foto: <a href="${CZ.esc(CZ.safe(e.img_credit.url))}" target="_blank" rel="noopener">${CZ.esc(e.img_credit.src)}</a>` : ''; },
    fuentes(e) { return [{ src: e.src, url: e.url }, ...(e.also || [])].filter((x, i, a) => x.url && a.findIndex(y => y.url === x.url) === i); },
    // Repo de GitHub a partir de la URL de Pages (usuario.github.io/repo)
    repo() { const h = location.hostname, r = location.pathname.split('/')[1]; return h.endsWith('github.io') && r ? `${h.split('.')[0]}/${r}` : ''; },
    // Alta del aviso: issue con la etiqueta "seguir" y el artista como título (GitHub pide confirmar)
    avisoUrl(artista) {
      const r = CZ.repo(); if (!r) return '';
      return `https://github.com/${r}/issues/new?labels=seguir&title=${encodeURIComponent(artista)}&body=${encodeURIComponent('Avísame cuando ' + artista + ' toque en Zaragoza (correo de GitHub, y WhatsApp o push si están configurados).')}`;
    },
    async compartir(e) {
      const url = location.href.split('#')[0] + '#' + encodeURIComponent(e.id);
      const datos = { title: e.title, text: `${e.title} · ${CZ.fecha(e.date, { weekday: 'short', day: 'numeric', month: 'short' })}${e.venue ? ' · ' + e.venue : ''}`, url };
      try { if (navigator.share) { await navigator.share(datos); return 'ok'; } } catch (x) { if (x.name === 'AbortError') return 'cancelado'; }
      try { await navigator.clipboard.writeText(datos.text + ' ' + url); return 'copiado'; } catch { return 'error'; }
    },
    // Abre la ficha si la URL trae #id (enlaces compartidos)
    abrirHash(ev, abrir) { const id = decodeURIComponent(location.hash.slice(1)); if (id && ev.some(e => e.id === id)) abrir(id); },
    // Hoja inferior en móvil: arrastrar hacia abajo desde arriba la cierra
    hoja(dlg) {
      let y0 = null, dy = 0;
      dlg.addEventListener('pointerdown', ev => { if (ev.pointerType !== 'touch' || dlg.scrollTop > 0 || ev.target.closest('a,button,input,select')) return; y0 = ev.clientY; dy = 0; });
      dlg.addEventListener('pointermove', ev => { if (y0 == null) return; dy = Math.max(0, ev.clientY - y0); dlg.style.transform = dy ? `translateY(${dy}px)` : ''; }, { passive: true });
      const fin = () => { if (y0 == null) return; y0 = null; dlg.style.transition = 'transform .2s ease-out'; if (dy > 110) dlg.close(); dlg.style.transform = ''; setTimeout(() => dlg.style.transition = '', 220); };
      dlg.addEventListener('pointerup', fin); dlg.addEventListener('pointercancel', fin);
      // "Atrás" (Android, gesto de iOS) cierra la ficha en vez de salir de la página
      dlg.addEventListener('close', () => { if (history.state?.ficha) history.back(); else if (location.hash) history.replaceState(null, '', location.pathname + location.search); });
      addEventListener('popstate', () => { if (dlg.open && !history.state?.ficha) dlg.close(); });
      dlg.addEventListener('click', e => { if (e.target === dlg) dlg.close(); }); // tocar fuera cierra
    },
    marcar(id) { // al abrir una ficha: entrada en el historial con #id (enlace compartible y botón atrás)
      if (history.state?.ficha === id) return;
      if (history.state?.ficha) history.replaceState({ ficha: id }, '', '#' + encodeURIComponent(id));
      else history.pushState({ ficha: id }, '', '#' + encodeURIComponent(id));
    },
    // ---- Avisos por correo para cualquiera (Firestore por REST, sin SDK). Config en firebase-config.js
    fb() { const c = window.CZ_FB; return c && c.projectId && c.apiKey ? c : null; },
    _doc(id, q = '') { const c = CZ.fb(); return `https://firestore.googleapis.com/v1/projects/${c.projectId}/databases/(default)/documents/suscripciones${id ? '/' + encodeURIComponent(id) : ''}?key=${c.apiKey}${q}`; },
    async suscribir(email, artista) {
      const id = [...crypto.getRandomValues(new Uint8Array(16))].map(b => b.toString(16).padStart(2, '0')).join('');
      const f = { email, artista, clave: norm(artista).replace(/[^a-z0-9]/g, ''), estado: 'pendiente' };
      const r = await fetch(CZ._doc('', '&documentId=' + id), { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ fields: Object.fromEntries(Object.entries(f).map(([k, v]) => [k, { stringValue: v }])) }) });
      if (!r.ok) throw new Error('alta ' + r.status);
    },
    async estado(id, estado, prueba) { // confirmar (con el código del correo) o dar de baja
      const campos = { estado: { stringValue: estado }, ...(prueba ? { prueba: { stringValue: prueba } } : {}) };
      const q = Object.keys(campos).map(k => '&updateMask.fieldPaths=' + k).join('') + '&currentDocument.exists=true';
      const r = await fetch(CZ._doc(id, q), { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ fields: campos }) });
      if (!r.ok) throw new Error('estado ' + r.status);
    },
    // Formulario de aviso para la ficha (sin Firebase configurado: enlace al issue de GitHub, solo útil para el dueño)
    formAviso(artista, seguido, plegado) {
      if (!CZ.fb()) { const u = seguido && CZ.avisoUrl(artista); return u ? `<a class="aviso" href="${esc(u)}" target="_blank" rel="noopener">Avisarme cuando vuelva ${esc(artista)} →</a>` : ''; }
      const id = 'av' + (CZ._n = (CZ._n || 0) + 1); // único aunque el artista salga en varias tarjetas
      if (plegado) return `<details class="avisod"><summary>Avisarme por correo</summary>${CZ.formAviso(artista, seguido).replace(/<label for="[^"]*">[\s\S]*?<\/label>/, m => m.replace(/>[^<]*</, '>Te escribimos cuando anuncie fecha<'))}</details>`;
      return `<form class="avisar" data-avisar="${esc(artista)}" novalidate>
        <label for="${id}">Te avisamos por correo cuando ${esc(artista)} anuncie fecha en Zaragoza</label>
        <div class="fila"><input id="${id}" type="email" name="email" required autocomplete="email" inputmode="email" enterkeyhint="send" autocapitalize="none" autocorrect="off" spellcheck="false" placeholder="tu@correo.com" value="${esc(store.get('email', ''))}">
        <button type="submit">Avisarme</button></div>
        <input class="hp" name="web" tabindex="-1" autocomplete="off" aria-hidden="true">
        <p class="estado" role="status" aria-live="polite"></p></form>`;
    },
    // Sala: la misma con nombres distintos ("Rock & Blues" / "Rock and Blues", "Lata de Bombillas") cuenta como una
    claveSala(v) { return norm(v).replace(/&/g, ' and ').replace(/\b(sala|la|el|los|las|de|del|the|zaragoza)\b/g, '').replace(/[^a-z0-9]/g, ''); },
    salas(ev) {
      const m = {};
      ev.filter(e => e.venue && !/varios lugares/i.test(e.venue)).forEach(e => {
        const k = CZ.claveSala(e.venue), s = (m[k] ??= { k, nombres: {}, ev: [] });
        s.nombres[e.venue] = (s.nombres[e.venue] || 0) + 1; s.ev.push(e);
      });
      return Object.values(m).map(s => ({ k: s.k, nombre: Object.entries(s.nombres).sort((a, b) => b[1] - a[1])[0][0].replace(/(?!^)\b(De|Del|La|Las|Los|El|Y|En)\b/g, w => w.toLowerCase()), ev: s.ev.sort((a, b) => (a.date + a.time).localeCompare(b.date + b.time)) }))
        .sort((a, b) => b.ev.length - a.ev.length || a.nombre.localeCompare(b.nombre));
    },
    llegar(e) { return e.venue ? `https://www.google.com/maps/dir/?api=1&destination=${encodeURIComponent(e.venue + ', Zaragoza')}&travelmode=transit` : ''; },
    gratis: e => /gratis|gratuit|libre/i.test(e.price || '') || /entrada libre|gratuit/i.test(e.title || ''),
    euros(e) { const m = String(e.price || '').match(/(\d+(?:[.,]\d+)?)\s*€/); return m ? +m[1].replace(',', '.') : null; },
    hora: e => /^\d\d:\d\d$/.test(e.time || '') ? e.time : '',
    // Cuenta atrás grande ("3 H", "45 MIN", "2 DÍAS") y frase corta, con la hora de ahora
    cuenta(e, ahora = new Date()) {
      const t = CZ.hora(e), ini = new Date(e.date + 'T' + (t || '12:00'));
      const min = Math.round((ini - ahora) / 6e4), dias = Math.round((new Date(e.date + 'T12:00') - new Date(iso(ahora) + 'T12:00')) / 864e5);
      if (dias === 0 && t) {
        if (min > 90) return { n: Math.round(min / 60), u: 'H', txt: `Empieza en ${Math.round(min / 60)} h` };
        if (min > 0) return { n: min, u: 'MIN', txt: `Empieza en ${min} min` };
        if (min > -150) return { n: 'YA', u: '', txt: 'Está empezando' };
        return { n: 'HOY', u: '', txt: 'Hoy' };
      }
      if (dias === 0) return { n: 'HOY', u: '', txt: 'Hoy' };
      if (dias === 1) return { n: 1, u: 'DÍA', txt: 'Mañana' };
      return { n: dias, u: 'DÍAS', txt: `Dentro de ${dias} días` };
    },
    // Dibujo de línea de Zaragoza (Pilar y Puente de Piedra) para las cabeceras, decorativo
    I: {
  pin:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M12 21s-7-6.2-7-11a7 7 0 0 1 14 0c0 4.8-7 11-7 11z"/><circle cx="12" cy="10" r="2.5"/></svg>',
  star:'<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m12 3.5 2.6 5.3 5.9.9-4.3 4.1 1 5.8L12 16.9l-5.2 2.7 1-5.8L3.5 9.7l5.9-.9z" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/></svg>',
  heart:'<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10z" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/></svg>',
  cal:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><rect x="4" y="5" width="16" height="15" rx="2"/><path d="M4 10h16M9 3v4M15 3v4"/></svg>',
  ruta:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="6" cy="18" r="2.5"/><circle cx="18" cy="6" r="2.5"/><path d="M8.5 18H15a3 3 0 0 0 0-6H9a3 3 0 0 1 0-6h6.5"/></svg>',
  share:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M12 15V3M7 8l5-5 5 5M5 13v6a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-6"/></svg>',
  ticket:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M4 7h16v3a2 2 0 0 0 0 4v3H4v-3a2 2 0 0 0 0-4z"/></svg>',
  walk:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="13" cy="4" r="2"/><path d="m9 21 2-6 3 2v4M7 12l3-4 4 2 3 3"/></svg>',
  x:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg>',
  hoy:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M4 7h16v3a2 2 0 0 0 0 4v3H4v-3a2 2 0 0 0 0-4z"/><path d="M14 7v10" stroke-dasharray="2 2"/></svg>',
  salas:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M3 21h18M5 21V9l7-5 7 5v12M9 21v-6h6v6"/></svg>',
  mis:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="m12 3.5 2.6 5.3 5.9.9-4.3 4.1 1 5.8L12 16.9l-5.2 2.7 1-5.8L3.5 9.7l5.9-.9z" stroke-linejoin="round"/></svg>',
},
    toast(txt, deshacer) { // aviso breve con "Deshacer" (necesita <div class="toast" id="toast">)
      const t = document.getElementById('toast'); if (!t) return;
      t.querySelector('span').textContent = txt; const b = t.querySelector('button');
      b.textContent = deshacer ? 'Deshacer' : ''; b.onclick = () => { deshacer && deshacer(); t.classList.remove('ver') };
      t.classList.add('ver'); clearTimeout(CZ._tt); CZ._tt = setTimeout(() => t.classList.remove('ver'), 3800);
    },
    fichaHTML(e, EV) { // contenido de la hoja de detalle, compartido por las maquetas
      const I = CZ.I, { esc, safe } = CZ;
      const corto = d => CZ.fecha(d, { weekday: 'short', day: 'numeric', month: 'short' }).replace(/\./g, '');
      const precio = x => CZ.gratis(x) ? 'Gratis' : CZ.euros(x) != null ? ('desde ' + String(CZ.euros(x)).replace('.', ',') + ' €') : '';
      const orden = l => [...l].sort((a, b) => (a.date + (CZ.hora(a) || '99')).localeCompare(b.date + (CZ.hora(b) || '99')));
      const s = CZ.sigue(e), g = CZ.plan.has(e.id), T = CZ.titular(e), c = CZ.cuenta(e), p = precio(e);
      const misma = orden(EV.filter(x => x.id !== e.id && e.venue && CZ.claveSala(x.venue || '') === CZ.claveSala(e.venue))).slice(0, 4);
      const dia = EV.filter(x => x.id !== e.id && x.date === e.date).sort((a, b) => b.peso - a.peso).slice(0, 4);
      return `<span class="asa" aria-hidden="true"></span>
    <div class="f-bar"><button class="cerrar" data-cerrar>Cerrar</button><span class="mono">${esc(corto(e.date))}${CZ.hora(e)?' · '+esc(CZ.hora(e)):''}</span><button class="ib" data-compartir="${esc(e.id)}" aria-label="Compartir">${I.share}</button></div>
    <div class="f-in">
      <div class="f-media">${CZ.portada(e,'',1000)}</div>
      <article class="billete f-b"><div class="arr">
        <div class="cab"><span class="mono">${I.ticket.replace('<svg','<svg width="14" height="14" style="vertical-align:-2px;margin-right:6px"')}Entrada · ${esc(e.genres.join(' / ').replace('Otros','Directo'))}</span>${p?`<span class="caja"><small>${CZ.gratis(e)?'ENTRADA':'DESDE'}</small><b class="num">${esc(CZ.gratis(e)?'0 €':String(CZ.euros(e)).replace('.',',')+' €')}</b></span>`:''}</div>
        <h2 class="rot" id="f-t">${esc(T.h)}</h2>${T.sub?`<p class="sub">${esc(T.sub)}</p>`:''}
        <div class="cuando"><b class="num">${esc(String(c.n))}${c.u?`<span style="font-size:.4em;margin-left:4px">${c.u}</span>`:''}</b><span>${esc(CZ.cap(CZ.fecha(e.date,{weekday:'long',day:'numeric',month:'long'})))}<br>${CZ.hora(e)?esc(CZ.hora(e))+' h':'Hora por confirmar'}</span></div>
      </div>
      <div class="talon"><div><small>SALA</small><b>${esc(e.venue||'Por confirmar')}</b></div>${e.artists.length>1?`<div><small>ARTISTAS</small><b>${esc(e.artists.slice(0,3).join(', '))}</b></div>`:`<div><small>ESTILO</small><b>${esc(e.genres.join(', ').replace('Otros','Directo'))}</b></div>`}<div><small>PRECIO</small><b>${esc(p||'En la web')}</b></div></div></article>
      ${CZ.gratis(e)?`<p class="ok-pie">${I.walk}Entrada libre: llega con tiempo, el aforo manda.</p>`:''}
      <div class="f-acts">
        <a class="btn btn-r" href="${esc(safe(e.url))}" target="_blank" rel="noopener">${I.ticket}${CZ.gratis(e)?'Ver la ficha oficial':'Entradas'}</a>
        <button class="btn" data-plan="${esc(e.id)}" aria-pressed="${g}">${I.star}${g?'Guardado':'Guardar'}</button>
        <button class="btn" data-fav="${esc(e.artists[0])}" aria-pressed="${s}">${I.heart}${s?'Siguiendo':'Seguir'}</button>
        <a class="btn" href="${esc(CZ.calUrl(e))}" target="_blank" rel="noopener">${I.cal}Calendario</a>
        ${CZ.llegar(e)?`<a class="btn" href="${esc(CZ.llegar(e))}" target="_blank" rel="noopener" style="grid-column:span 3">${I.ruta}Cómo llegar en tranvía o bus</a>`:''}
      </div>
      ${e.artists[0]?CZ.formAviso(e.artists[0],s):''}
      ${misma.length?`<div class="led"><div class="cab"><span>Más en <b>${esc(e.venue)}</b></span><span>${misma.length}</span></div><ol>${misma.map(x=>`<li><button class="fila" data-ver="${esc(x.id)}"><span class="h num">${esc(CZ.fecha(x.date,{day:'2-digit',month:'2-digit'}))}</span><span class="a">${esc(x.artists[0])}<span class="s">${esc(CZ.hora(x)||'')}</span></span><span class="p">${esc(CZ.gratis(x)?'GRATIS':CZ.euros(x)!=null?String(CZ.euros(x)).replace('.',',')+' €':'')}</span></button></li>`).join('')}</ol></div>`:''}
      ${dia.length?`<div class="led"><div class="cab"><span>Ese mismo día</span><span>${dia.length}</span></div><ol>${dia.map(x=>`<li><button class="fila" data-ver="${esc(x.id)}"><span class="h num">${esc(CZ.hora(x)||'—')}</span><span class="a">${esc(x.artists[0])}<span class="s">${esc(x.venue||'')}</span></span><span class="p"></span></button></li>`).join('')}</ol></div>`:''}
      <small class="fu">Información: ${CZ.fuentes(e).map(f=>`<a href="${esc(safe(f.url))}" target="_blank" rel="noopener">${esc(f.src)}</a>`).join(' · ')}${CZ.credito(e)?' · '+CZ.credito(e):''}</small>
    </div>`;
    },
    skyline(cls = 'skyline') {
      const cup = (x, r, h) => `M${x - r} 62 Q${x - r} ${62 - h} ${x} ${62 - h} Q${x + r} ${62 - h} ${x + r} 62 M${x} ${62 - h} v-7 M${x - 3} ${55 - h} h6`;
      const torre = x => `M${x} 100 V34 h18 V100 M${x + 2} 34 V22 h14 V34 M${x + 4} 22 V12 h10 V22 M${x + 9} 12 V0 M${x + 5} 46 h8 v10 h-8z M${x + 5} 66 h8 v10 h-8z`;
      const arcos = [0, 1, 2, 3, 4, 5, 6].map(i => `M${60 + i * 70} 132 Q${95 + i * 70} 100 ${130 + i * 70} 132`).join(' ');
      const d = [torre(34), torre(548), 'M52 100 H548 M52 62 H548', cup(116, 20, 18), cup(176, 20, 18), cup(236, 22, 20), cup(300, 34, 34), cup(364, 22, 20), cup(424, 20, 18), cup(484, 20, 18),
        'M80 100 v-24 M520 100 v-24', [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11].map(i => `M${86 + i * 38} 96 v-18 a5 5 0 0 1 10 0 v18`).join(' '), 'M0 100 H600 M20 108 H580', arcos, 'M0 132 H600'].join(' ');
      return `<svg class="${cls}" viewBox="0 0 600 140" aria-hidden="true" focusable="false" preserveAspectRatio="xMidYMax meet"><path d="${d}" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
    },
    vibra() { try { navigator.vibrate?.(12); } catch { } }, // Android; iOS lo ignora
    // Recuperar el foco tras repintar: busca el control equivalente por su data-*
    conFoco(pinta) {
      const a = document.activeElement, k = a?.dataset && Object.keys(a.dataset)[0], v = k && a.dataset[k];
      pinta();
      if (k) document.querySelector(`[data-${k.replace(/[A-Z]/g, m => '-' + m.toLowerCase())}="${CSS.escape(v)}"]`)?.focus();
    },
  };
  document.addEventListener('toggle', ev => { if (ev.target.matches?.('details.avisod') && ev.target.open) ev.target.querySelector('input[type=email]')?.focus({ preventScroll: true }); }, true);
  // envío del formulario de aviso (vale para las tres maquetas)
  document.addEventListener('submit', async ev => {
    const f = ev.target.closest?.('form.avisar'); if (!f) return;
    ev.preventDefault();
    const est = f.querySelector('.estado'), btn = f.querySelector('button'), inp = f.querySelector('input[type=email]'), email = inp.value.trim();
    if (f.web.value || btn.disabled) return; // trampa para robots / doble envío
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) { est.textContent = 'Escribe un correo válido, por ejemplo nombre@gmail.com'; inp.setAttribute('aria-invalid', 'true'); inp.focus(); return; }
    inp.removeAttribute('aria-invalid'); btn.disabled = true; btn.textContent = 'Enviando…'; est.textContent = '';
    try {
      await CZ.suscribir(email, f.dataset.avisar); store.set('email', email);
      f.classList.add('hecho'); btn.textContent = 'Apuntado'; CZ.vibra();
      est.textContent = `Hecho. En unos minutos te llega un correo a ${email}: confírmalo y empezarán los avisos.`;
    } catch { est.textContent = 'No se ha podido guardar. Revisa la conexión e inténtalo otra vez.'; btn.disabled = false; btn.textContent = 'Avisarme'; }
  });
  console.assert(CZ.calDates({ date: '2026-12-12', time: '23:00' }) === '20261212T230000/20261213T010000', 'calDates medianoche');
  console.assert(CZ.calDates({ date: '2026-12-12', time: '' }) === '20261212/20261213', 'calDates día completo');
  console.assert(tinta('#f2b705') === '#111' && tinta('#0a5bd8') === '#fff', 'tinta legible');
  console.assert(CZ.titular({ artists: ['La Parranda Sentimiento Canario'], title: 'La Parranda Sentimiento Canario. Casa de Canarias en Aragón.' }).h === 'La Parranda Sentimiento Canario', 'titular corto');
  console.assert(CZ.finde().length === 3 && new Date(CZ.finde()[0] + 'T12:00').getDay() === 5, 'finde empieza en viernes');
  console.assert(CZ.claveSala('Sala Rock & Blues') === CZ.claveSala('Sala Rock and Blues') && CZ.claveSala('Sala La Lata De Bombillas') === CZ.claveSala('Lata de Bombillas'), 'salas unificadas');
  console.assert(CZ.cuenta({ date: '2026-12-12', time: '21:00' }, new Date('2026-12-12T18:00')).txt === 'Empieza en 3 h' && CZ.cuenta({ date: '2026-12-14', time: '' }, new Date('2026-12-12T18:00')).n === 2, 'cuenta atrás');
  console.assert(CZ.euros({ price: 'desde 27.5 €' }) === 27.5 && CZ.gratis({ price: 'Gratis' }), 'precio');
  window.CZ = CZ;
})();
