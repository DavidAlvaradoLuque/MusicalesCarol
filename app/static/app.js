// Asistente en "Nueva orden": pide la sugerencia al servidor cada vez que cambian los datos.
(function(){
  const f=document.getElementById('forden'); if(!f) return;
  const box=document.getElementById('ia'), $=n=>f.elements[n];
  const hoy=new Date(f.dataset.hoy+'T00:00:00');
  let ult=null;
  function dias(){const v=$('fecha_prometida').value; if(!v) return ''; return Math.round((new Date(v+'T00:00:00')-hoy)/86400000);}
  function esc(s){return String(s).replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));}
  async function act(){
    const ins=$('instrumento_id'); const inst=ins.options[ins.selectedIndex]?.dataset.tipo||'';
    if(!$('tipo_orden').value||!$('intervencion').value||!inst){box.innerHTML='<p class="mut small">Elija tipo de orden, intervención e instrumento para ver la sugerencia.</p>';return;}
    const q=new URLSearchParams({tipo:$('tipo_orden').value,interv:$('intervencion').value,inst:inst,dias:dias()});
    const r=await (await fetch('/asistente/sugerencia?'+q)).json(); ult=r;
    let h='';
    if(r.plazo.disponible){
      h+=`<h4>Asistente · plazo sugerido</h4><p><b>${r.plazo.dias} días</b> (entrega hacia el ${r.plazo.fecha_txt}) ${r.plazo.rango?' · rango habitual '+r.plazo.rango[0]+'–'+r.plazo.rango[1]+' días':''}</p><p class="small">${esc(r.plazo.mensaje)}</p><p class="small mut">Modelo: ${esc(r.plazo.motor||'')}</p><p class="small"><b>Es solo una sugerencia:</b> su fecha no cambia hasta que pulse «Usar fecha sugerida».</p>
      <button type="button" class="btn sm" id="usar">Usar fecha sugerida</button> <button type="button" class="btn sm sec" id="mio">Mantener la mía</button>`;
      f.elements['sugerida'].value=r.plazo.fecha;
    } else h+=`<h4>Asistente</h4><p class="small">${esc(r.plazo.mensaje)}</p>`;
    if(r.riesgo&&r.riesgo.disponible){h+=`<p style="margin-top:10px">Riesgo de retraso con su fecha: <span class="tag ${r.riesgo.nivel}">${r.riesgo.nivel}</span></p><ul class="small">${r.riesgo.factores.map(x=>'<li>'+esc(x)+'</li>').join('')}</ul><p class="small mut">${esc(r.riesgo.mensaje)}</p>`;}
    f.elements['riesgo_visto'].value=(r.riesgo&&r.riesgo.disponible)?r.riesgo.nivel:'';
    box.innerHTML=h;
    const u=document.getElementById('usar'); if(u) u.onclick=()=>{$('fecha_prometida').value=r.plazo.fecha;act();};
    const m=document.getElementById('mio'); if(m) m.onclick=()=>{m.textContent='✓ Se mantiene su fecha';};
  }
  ['tipo_orden','intervencion','instrumento_id','fecha_prometida'].forEach(n=>$(n).addEventListener('change',act));
  // H-02: si la persona cambia la fecha después de ver un riesgo, se registra que actuó sobre el aviso
  $('fecha_prometida').addEventListener('change',()=>{if(f.elements['riesgo_visto'].value) f.elements['riesgo_ajusto'].value='1';});
  $('tipo_orden').addEventListener('change',()=>{const t=$('tipo_orden').value;[...$('intervencion').options].forEach(o=>{o.hidden=!!o.dataset.t&&!o.dataset.t.split('|').includes(t);});$('intervencion').value='';});
  act();
})();
