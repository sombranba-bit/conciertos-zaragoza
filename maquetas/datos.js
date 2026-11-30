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

  // Un color por género para los carteles sin foto (sólidos, sin degradados)
  const GENEROS = {
    'Rock': '#e0283c', 'Pop': '#ff3d8b', 'Indie': '#11896a', 'Metal y punk': '#262626', 'Urbano y rap': '#0a5bd8',
    'Electrónica': '#008fb0', 'Flamenco': '#a8001f', 'Jazz, blues y soul': '#f2b705', 'Clásica': '#4f6272',
    'Folk y autor': '#6b7d1f', 'Latina': '#ff7a00', 'Tributos': '#d81b60', 'Navidad': '#13804a', 'Otros': '#4f6272'
  };
  const VARIOS = ['#e0283c', '#11896a', '#0a5bd8', '#008fb0', '#f2b705', '#a8001f', '#d81b60', '#ff7a00', '#13804a', '#6b7d1f'];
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
      ev.forEach(e => e.peso = (e.img ? 3 : 0) + (/desde/.test(e.price) ? 2 : 0) + (e.src === 'La Ganzúa' ? 2 : 0) + (e.also?.length ? 1 : 0) + (CZ.sigue(e) ? 5 : 0));
      CZ.updated = d.updated; CZ.sources = d.sources || {};
      return ev;
    },
    busca(ev, q) { const w = norm(q).split(/\s+/).filter(Boolean); return w.length ? ev.filter(e => w.every(x => e._q.includes(x))) : ev; },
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
    credito(e) { return e.img_credit ? `Foto: <a href="${CZ.esc(CZ.safe(e.img_credit.url))}" target="_blank" rel="noopener">${CZ.esc(e.img_credit.src)}</a>` : ''; },
    fuentes(e) { return [{ src: e.src, url: e.url }, ...(e.also || [])].filter((x, i, a) => x.url && a.findIndex(y => y.url === x.url) === i); },
    // Recuperar el foco tras repintar: busca el control equivalente por su data-*
    conFoco(pinta) {
      const a = document.activeElement, k = a?.dataset && Object.keys(a.dataset)[0], v = k && a.dataset[k];
      pinta();
      if (k) document.querySelector(`[data-${k.replace(/[A-Z]/g, m => '-' + m.toLowerCase())}="${CSS.escape(v)}"]`)?.focus();
    },
  };
  console.assert(CZ.calDates({ date: '2026-12-12', time: '23:00' }) === '20261212T230000/20261213T010000', 'calDates medianoche');
  console.assert(CZ.calDates({ date: '2026-12-12', time: '' }) === '20261212/20261213', 'calDates día completo');
  console.assert(tinta('#f2b705') === '#111' && tinta('#0a5bd8') === '#fff', 'tinta legible');
  console.assert(CZ.finde().length === 3 && new Date(CZ.finde()[0] + 'T12:00').getDay() === 5, 'finde empieza en viernes');
  window.CZ = CZ;
})();
