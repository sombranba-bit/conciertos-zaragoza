(() => {
  const c = document.getElementById('c'), d = new URLSearchParams(location.search).get('d');
  const agenda = '<a class="btn sec" href="taquilla.html">Volver a la agenda</a>';
  const pinta = (h, p, extra = '') => { c.innerHTML = `<h1 tabindex="-1">${h}</h1><p>${p}</p>${extra}`; c.querySelector('h1').focus(); };
  if (!d || !CZ.fb()) return pinta('Este enlace no está completo', 'Ábrelo desde el enlace «Darme de baja» del correo, sin cortarlo.', agenda);
  // un clic más en vez de borrar al abrir: los antivirus de correo abren los enlaces solos
  pinta('¿Dejar de recibir estos avisos?', 'No te volveremos a escribir sobre este artista y borraremos tu dirección.',
    '<button class="btn" id="si" type="button">Sí, darme de baja</button>');
  document.getElementById('si').onclick = async ev => {
    ev.target.disabled = true; ev.target.textContent = 'Un momento…';
    try { await CZ.estado(d, 'baja'); pinta('Listo, te hemos dado de baja', 'Tu dirección se borra en los próximos minutos. Si cambias de idea, puedes apuntarte otra vez desde la ficha del artista.', agenda); }
    catch { pinta('No hemos podido darte de baja', 'Puede que ya estuvieras dado de baja. Si te sigue llegando algún aviso, responde a ese correo y lo quitamos a mano.', agenda); }
  };
})();
