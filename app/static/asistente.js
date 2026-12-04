// Asistente virtual: botón flotante + panel. Solo LEE el resumen del servidor (/asistente/resumen); no cambia datos.
(function(){
  const btn=document.getElementById('asisBtn'), panel=document.getElementById('asisPanel'), body=document.getElementById('asisBody'); if(!btn||!panel) return;
  const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
  let datos=null;
  const saludo=()=>{const h=new Date().getHours();return h<12?'Buenos días':h<19?'Buenas tardes':'Buenas noches';};
  function hoy(){
    if(!datos) return '<div class="burbuja">No pude cargar las sugerencias. Intente de nuevo en un momento.</div>';
    let h=`<div class="burbuja">${saludo()}, <b>${esc(datos.nombre)}</b>. ${datos.sugerencias.length?'Esto es lo que le recomiendo revisar hoy:':'Revisé el taller y no hay nada urgente por ahora.'}</div>`;
    if(!datos.sugerencias.length) h+='<div class="asis-ok">✓ Todo en orden</div>';
    datos.sugerencias.forEach(i=>{h+=`<div class="asis-item ${esc(i.nivel)}"><b>${esc(i.titulo)}</b><p>${esc(i.detalle)}</p><a href="${esc(i.url)}">${esc(i.enlace)} →</a></div>`;});
    return h;
  }
  const como=()=>`<div class="burbuja"><b>¿Cómo funciona?</b><br>Reviso el histórico de órdenes del taller y lo comparo con lo que está pasando hoy. Con eso:<br>• Sugiero un plazo según órdenes parecidas.<br>• Aviso con un semáforo si una orden puede retrasarse.<br>• Calculo qué materiales conviene reponer.<br><br>Siempre explico el porqué. <b>Usted decide</b>: puede usar mi sugerencia o mantener la suya.</div>`;
  const puede=()=>{if(!datos) return hoy(); return `<div class="burbuja"><b>Lo que puedo hacer</b> (modelo: ${esc(datos.motor)})<br>${datos.funciones.map(f=>(f.activa?'✓ ':'✗ ')+esc(f.nombre)+(f.activa?'':' (desactivado por el Administrador)')).join('<br>')}<br><br>No uso datos personales de los clientes ni evalúo a las personas del taller.</div>`;};
  const crear=()=>`<div class="burbuja"><b>Crear una orden, paso a paso</b><br>1. Pulse <b>«Nueva orden»</b> en el menú.<br>2. Busque al cliente por nombre o identificación.<br>3. Elija el instrumento, el tipo de orden y la intervención.<br>4. Escriba la <b>fecha prometida</b> (es obligatoria). Yo le sugiero una según casos parecidos.<br>5. Pulse <b>«Registrar orden»</b>.<br><br>Si el cliente aún no existe, regístrelo primero en <b>Clientes</b>.</div>`;
  const avanzar=()=>`<div class="burbuja"><b>Avanzar una orden</b><br>1. Abra la orden desde el <b>Tablero</b> o desde <b>Órdenes</b>.<br>2. En el cuadro <b>«Avanzar la orden»</b> pulse el botón de la siguiente etapa.<br>3. Si se detiene en <b>Control de calidad</b>, complete antes la tarea de control en el cuadro <b>Tareas</b>.<br><br>Si algo está bloqueado, la pantalla explica el motivo: no es una falla.</div>`;
  function mostrar(q){body.innerHTML=(q==='como'?como():q==='puede'?puede():q==='crear'?crear():q==='avanzar'?avanzar():hoy());body.scrollTop=0;}
  function abrir(){panel.hidden=false;btn.setAttribute('aria-expanded','true');btn.classList.remove('pulse');mostrar('hoy');document.getElementById('asisX').focus();}
  function cerrar(){panel.hidden=true;btn.setAttribute('aria-expanded','false');btn.focus();}
  btn.addEventListener('click',()=>panel.hidden?abrir():cerrar());
  document.getElementById('asisX').addEventListener('click',cerrar);
  document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!panel.hidden)cerrar();});
  panel.querySelectorAll('.asis-q button').forEach(b=>b.addEventListener('click',()=>mostrar(b.dataset.q)));
  document.querySelectorAll('[data-abrir-asistente]').forEach(b=>b.addEventListener('click',abrir));
  fetch('/asistente/resumen',{credentials:'same-origin'}).then(r=>r.ok?r.json():null).then(d=>{datos=d;const n=document.getElementById('asisN');
    if(d&&d.sugerencias.length){n.textContent=d.sugerencias.length;n.hidden=false;btn.querySelector('small').textContent=d.sugerencias.length+' sugerencia(s) para hoy';}
    else if(d){btn.querySelector('small').textContent='Todo en orden';}
    if(!panel.hidden)mostrar('hoy');}).catch(()=>{});
})();
