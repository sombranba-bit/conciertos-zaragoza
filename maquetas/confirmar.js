(() => {
  const c = document.getElementById('c'), q = new URLSearchParams(location.search), d = q.get('d'), t = q.get('t');
  const agenda = '<a class="btn sec" href="taquilla.html">Ver la agenda</a>';
  const pinta = (h, p, extra = '') => { c.innerHTML = `<h1 tabindex="-1">${h}</h1><p>${p}</p>${extra}`; c.querySelector('h1').focus(); };
  if (!d || !t || !CZ.fb()) return pinta('Este enlace no está completo', 'Ábrelo desde el botón del correo que te enviamos, sin cortarlo.', agenda);
  // confirmar con un clic y no al abrir: los antivirus de correo abren los enlaces por su cuenta
  pinta('Un último paso', 'Pulsa el botón y te avisaremos cada vez que anuncie fecha en Zaragoza.', '<button class="btn" id="si" type="button">Sí, avisadme</button>');
  document.getElementById('si').onclick = async ev => {
    ev.target.disabled = true; ev.target.textContent = 'Un momento…';
    try { await CZ.estado(d, 'confirmada', t); pinta('¡Hecho! Ya estás apuntado', 'Te escribiremos con la sala, la hora y el enlace a las entradas. Cada correo trae un enlace para darte de baja.', agenda); }
    catch { pinta('No hemos podido confirmarlo', 'Puede que el enlace haya caducado (dura 7 días) o que ya estuviera confirmado. Si no te llegan avisos, apúntate otra vez desde la ficha del artista.', agenda); }
  };
})();
