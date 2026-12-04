// Gráfico de dona: órdenes abiertas por estado (Chart.js, incluido en el proyecto). La tabla de barras debajo es la alternativa accesible.
(function(){
  const c=document.getElementById('gEstados'); if(!c||!window.Chart) return;
  const d=JSON.parse(c.dataset.d||'{}'), k=Object.keys(d); if(!k.length) return;
  const col={'Recibida':'#7fb2e5','En diagnóstico':'#4f8fd6','En proceso':'#1d4f91','En espera':'#e0a82e','Control de calidad':'#6b74d6','Lista para entrega':'#2a9d6a'};
  new Chart(c,{type:'doughnut',data:{labels:k,datasets:[{data:k.map(x=>d[x]),backgroundColor:k.map(x=>col[x]||'#9db3d0'),borderWidth:2,borderColor:getComputedStyle(document.body).getPropertyValue('--panel')||'#fff'}]},
    options:{responsive:true,maintainAspectRatio:false,cutout:'62%',plugins:{legend:{position:'right',labels:{boxWidth:12,font:{family:'Inter, Segoe UI, sans-serif',size:13}}}}}});
})();
