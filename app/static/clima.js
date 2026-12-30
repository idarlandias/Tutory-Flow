// Tempo na tela Hoje, com o ceu animado: sol, lua, nuvem, chuva, raio e as
// carnaubas balancando conforme o vento de verdade. Canvas 2D, sem biblioteca.
//
//   - previsao do Open-Meteo (gratis, sem chave), buscada pelo navegador e
//     guardada 20 minutos; a cidade fica so neste aparelho;
//   - fora da tela ou com a aba escondida, para de desenhar;
//   - quem pediu menos movimento ve um quadro parado;
//   - sem rede, mostra o ultimo dado do dia com a hora dele, ou avisa.
(function () {
  'use strict';

  var caixa = document.getElementById('clima');
  if (!caixa || !window.fetch) return;
  var LUGAR = 'tutory-clima-lugar', DADOS = 'tutory-clima-dados', VALE = 20 * 60 * 1000;
  var parte = {};
  caixa.querySelectorAll('[data-c]').forEach(function (n) { parte[n.dataset.c] = n; });
  var form = document.getElementById('clima-cidade'), botao = caixa.querySelector('.clima-trocar');

  function ler(chave) { try { return JSON.parse(localStorage.getItem(chave)); } catch (e) { return null; } }
  function guardar(chave, v) { try { localStorage.setItem(chave, JSON.stringify(v)); } catch (e) { /* navegacao privada */ } }

  /* ------------------------------------------------------------ dados */
  function pedir(endereco) {
    var corte = window.AbortController && new AbortController();
    var prazo = corte && setTimeout(function () { corte.abort(); }, 12000);
    return fetch(endereco, { signal: corte ? corte.signal : undefined, referrerPolicy: 'no-referrer' }).then(function (r) {
      if (!r.ok) throw new Error('previsao: ' + r.status);
      return r.json();
    }).finally(function () { clearTimeout(prazo); });
  }

  // codigo da Organizacao Meteorologica Mundial -> [o que dizer, cena]
  function ceuDe(c) {
    if (c === 0) return ['céu limpo', 'limpo'];
    if (c === 1) return ['poucas nuvens', 'limpo'];
    if (c === 2) return ['parcialmente nublado', 'nuvens'];
    if (c === 3) return ['nublado', 'nublado'];
    if (c === 45 || c === 48) return ['neblina', 'neblina'];
    if (c >= 51 && c <= 57) return ['garoa', 'garoa'];
    if (c >= 95) return ['trovoada', 'trovoada'];
    if (c >= 71 && c <= 77 || c === 85 || c === 86) return ['neve', 'garoa'];
    if (c === 65 || c === 67 || c === 82) return ['chuva forte', 'chuva'];
    if (c >= 61 && c <= 82) return ['chuva', 'chuva'];
    return ['tempo variável', 'nuvens'];
  }
  function nivelUv(n) { return n < 3 ? 'baixo' : n < 6 ? 'moderado' : n < 8 ? 'alto' : n < 11 ? 'muito alto' : 'extremo'; }

  function maiorDoDia(horas, valores, dia) {
    var melhor = null;
    horas.forEach(function (h, i) {
      if (h.slice(0, 10) === dia && valores[i] !== null && (!melhor || valores[i] > melhor.v)) melhor = { v: valores[i], h: +h.slice(11, 13) };
    });
    return melhor;
  }

  function resumir(r) {
    var a = r.current, d = r.daily, h = r.hourly, dia = a.time.slice(0, 10);
    var i = Math.max(0, d.time.indexOf(dia));
    var secas = h.relative_humidity_2m.filter(function (v, k) { return h.time[k].slice(0, 10) === dia && v !== null; });
    var quente = maiorDoDia(h.time, h.apparent_temperature, dia);
    var chuva = maiorDoDia(h.time, h.precipitation_probability, dia);
    return {
      dia: dia, hora: a.time.slice(11, 16), codigo: a.weather_code, claro: a.is_day === 1,
      agora: Math.round(a.temperature_2m), sente: Math.round(a.apparent_temperature),
      min: Math.round(d.temperature_2m_min[i]), max: Math.round(d.temperature_2m_max[i]),
      quente: quente && { v: Math.round(quente.v), h: quente.h }, chuva: chuva,
      umidade: Math.round(a.relative_humidity_2m), seca: secas.length ? Math.round(Math.min.apply(null, secas)) : null,
      vento: Math.round(d.wind_speed_10m_max[i]), sopra: a.wind_speed_10m,
      uv: Math.round(d.uv_index_max[i]), nasce: d.sunrise[i].slice(11, 16), poe: d.sunset[i].slice(11, 16)
    };
  }

  /* ----------------------------------------------- cores do app inteiro */
  // o que mais pesa la fora agora, nesta ordem; tempo ameno nao muda nada
  function humorDe(t) {
    var tipo = ceuDe(t.codigo)[1];
    if (tipo === 'trovoada') return 'trovoada';
    if (tipo === 'chuva' || tipo === 'garoa') return 'chuva';
    if (t.sente >= 35) return 'calor';
    if (t.umidade < 30) return 'seco';
    if (tipo === 'nublado' || tipo === 'neblina') return 'nublado';
    return '';
  }
  var DITO = { trovoada: 'trovoada', chuva: 'chuva', calor: 'calor', seco: 'ar seco', nublado: 'nublado', '': 'tempo ameno' };
  var chave = caixa.querySelector('.clima-cores input');
  function pintarApp() {
    var h = ler('tutory-clima-humor'), liga = chave.checked, raiz = document.documentElement;
    parte.humor.textContent = liga && h ? ': ' + DITO[h.nome] : '';
    if (liga && h && h.nome) raiz.setAttribute('data-clima', h.nome); else raiz.removeAttribute('data-clima');
  }
  try { chave.checked = localStorage.getItem('tutory-clima-cores') !== 'nao'; } catch (e) { /* fica ligado */ }
  chave.addEventListener('change', function () {
    try { localStorage.setItem('tutory-clima-cores', chave.checked ? 'sim' : 'nao'); } catch (e) { /* vale so nesta tela */ }
    pintarApp();
  });

  function dicas(t) {
    // de noite, nem sol nem protetor; de madrugada ainda valem para o dia
    var l = [], sol = t.claro || t.hora < t.nasce;
    if (t.codigo >= 95) l.push('trovoada: evite área aberta');
    if (t.chuva && t.chuva.v >= 50) l.push('leve guarda-chuva');
    if (sol && t.quente && t.quente.v >= 38) l.push('evite sol forte e beba bastante água');
    if (sol && t.uv >= 6) l.push('use protetor solar');
    // com calor forte, a agua ja foi dita
    if (t.seca !== null && t.seca < 30) l.push(sol && t.quente && t.quente.v >= 38 ? 'ar seco' : 'ar seco: beba água');
    var s = l.join(', ');
    return s && s.charAt(0).toUpperCase() + s.slice(1) + '.';
  }

  function mostrar(t, lugar, velho, em) {
    guardar('tutory-clima-humor', { nome: humorDe(t), em: em || Date.now() });
    pintarApp();
    var ceu = ceuDe(t.codigo);
    parte.lugar.textContent = lugar.nome;
    parte.agora.textContent = t.agora + '°';
    parte.resumo.textContent = ceu[0].charAt(0).toUpperCase() + ceu[0].slice(1) + ', sensação de ' + t.sente + '°';
    parte.faixa.textContent = t.min + '° a ' + t.max + '°' + (velho ? ' · dados das ' + t.hora + ', sem conexão' : '');
    parte.maxima.textContent = t.quente ? t.quente.v + '° às ' + t.quente.h + 'h' : 'sem dado';
    parte.chuva.textContent = !t.chuva ? 'sem dado' : t.chuva.v + '%' + (t.chuva.v ? ' às ' + t.chuva.h + 'h' : '');
    parte.umidade.textContent = t.umidade + '%' + (t.seca !== null ? ' (mínima ' + t.seca + '%)' : '');
    parte.vento.textContent = t.vento + ' km/h';
    parte.uv.textContent = t.uv + ' (' + nivelUv(t.uv) + ')';
    parte.sol.textContent = t.nasce + ' e ' + t.poe;
    parte.dica.textContent = dicas(t);
    parte.detalhes.hidden = false;
    cena.mudar({ tipo: ceu[1], claro: t.claro, vento: t.sopra, sol: alturaDoSol(t) });
  }

  // 0 no nascer, 1 no por do sol
  function alturaDoSol(t) {
    function m(x) { return +x.slice(0, 2) * 60 + +x.slice(3, 5); }
    return Math.max(0, Math.min(1, (m(t.hora) - m(t.nasce)) / Math.max(1, m(t.poe) - m(t.nasce))));
  }

  var pedido = 0;
  function carregar() {
    var lugar = ler(LUGAR);
    if (!lugar || !lugar.nome) return abrir(true);
    var antes = ler(DADOS);
    if (antes && antes.de !== lugar.lat + ',' + lugar.lon) antes = null;
    if (antes && Date.now() - antes.em < VALE) return mostrar(antes.t, lugar, false, antes.em);
    var este = ++pedido;
    parte.lugar.textContent = lugar.nome;
    if (!parte.agora.textContent) parte.resumo.textContent = 'Buscando a previsão...';
    pedir('https://api.open-meteo.com/v1/forecast?latitude=' + lugar.lat + '&longitude=' + lugar.lon +
      '&timezone=auto&forecast_days=1&current=temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,is_day,wind_speed_10m' +
      '&hourly=apparent_temperature,precipitation_probability,relative_humidity_2m' +
      '&daily=temperature_2m_max,temperature_2m_min,wind_speed_10m_max,uv_index_max,sunrise,sunset')
      .then(function (r) {
        if (este !== pedido) return;
        var t = resumir(r);
        guardar(DADOS, { de: lugar.lat + ',' + lugar.lon, em: Date.now(), t: t });
        mostrar(t, lugar);
      })
      .catch(function () {
        if (este !== pedido) return;
        // previsao de ontem nao serve: melhor dizer que nao deu
        if (antes && new Date(antes.em).toDateString() === new Date().toDateString()) return mostrar(antes.t, lugar, true, antes.em);
        parte.agora.textContent = parte.faixa.textContent = '';
        parte.detalhes.hidden = true;
        parte.resumo.textContent = 'Não consegui a previsão agora. Tento de novo em alguns minutos.';
      });
  }

  /* ----------------------------------------------------------- cidade */
  function abrir(primeira) {
    form.hidden = false;
    botao.setAttribute('aria-expanded', 'true');
    if (primeira) parte.resumo.textContent = 'Escolha a sua cidade para ver a previsão.';
    else form.cidade.focus();
  }
  function fechar() { form.hidden = true; botao.setAttribute('aria-expanded', 'false'); }

  botao.addEventListener('click', function () { if (form.hidden) abrir(); else fechar(); });
  form.addEventListener('submit', function (e) {
    e.preventDefault();
    var nome = form.cidade.value.trim();
    parte.opcoes.textContent = '';
    if (nome.length < 2) return;
    parte.erro.textContent = 'Buscando...';
    pedir('https://geocoding-api.open-meteo.com/v1/search?count=5&language=pt&countryCode=BR&name=' + encodeURIComponent(nome))
      .then(function (r) {
        var achadas = r.results || [];
        parte.erro.textContent = achadas.length ? 'Toque na sua:' : 'Não achei essa cidade. Confira o nome.';
        achadas.forEach(function (c) {
          var b = document.createElement('button');
          b.type = 'button';
          b.textContent = c.name + (c.admin1 ? ', ' + c.admin1 : '');
          b.addEventListener('click', function () {
            guardar(LUGAR, { nome: c.name, lat: +c.latitude.toFixed(2), lon: +c.longitude.toFixed(2) });
            form.reset();
            parte.opcoes.textContent = parte.erro.textContent = parte.agora.textContent = parte.faixa.textContent = '';
            parte.detalhes.hidden = true;
            fechar();
            botao.focus();
            carregar();
          });
          parte.opcoes.appendChild(b);
        });
      })
      .catch(function () { parte.erro.textContent = 'Sem conexão para buscar a cidade. Tente de novo.'; });
  });

  /* ------------------------------------------------------------- cena */
  var cena = (function () {
    var tela = caixa.querySelector('canvas'), g = tela.getContext('2d');
    var menos = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)');
    var L = 0, A = 0, quadro = 0, antes = 0, t = 0, visivel = true;
    var estado = { tipo: 'nuvens', claro: true, vento: 10, sol: .5 };
    var nuvens = [], gotas = [], estrelas = [], raio = 0, proximo = 3, risco = [];

    function sorte(a, b) { return a + Math.random() * (b - a); }

    function semear() {
      var n = { limpo: 2, nuvens: 5, nublado: 8, neblina: 5, garoa: 7, chuva: 8, trovoada: 9 }[estado.tipo];
      nuvens = [];
      for (var i = 0; i < n; i++) {
        var perto = i / n;
        nuvens.push({ x: (i + sorte(0, .8)) / n * (L + 200) - 100, y: sorte(.05, estado.tipo === 'limpo' ? .3 : .42) * A,
                      r: sorte(20, 30) * (1 + perto * .7), v: .5 + perto, fase: sorte(0, 6) });
      }
      var q = { garoa: .1, chuva: .3, trovoada: .38 }[estado.tipo] || 0;
      gotas = [];
      for (i = 0; i < Math.min(320, L * q); i++) gotas.push({ x: sorte(-40, L + 40), y: sorte(-A, A), z: sorte(.5, 1) });
      estrelas = [];
      for (i = 0; i < Math.min(90, L / 6); i++) estrelas.push({ x: sorte(0, L), y: sorte(0, A * .7), r: sorte(.5, 1.6), f: sorte(0, 6) });
    }

    function medir() {
      var l = tela.clientWidth, a = tela.clientHeight, dpr = Math.min(window.devicePixelRatio || 1, 2);
      if (!l || !a) return;
      tela.width = Math.round(l * dpr); tela.height = Math.round(a * dpr);
      g.setTransform(dpr, 0, 0, dpr, 0, 0);
      if (l !== L || a !== A) { L = l; A = a; semear(); }
    }

    function fundo() {
      var fechado = /nublado|garoa|chuva|trovoada|neblina/.test(estado.tipo), c;
      var baixo = Math.min(estado.sol, 1 - estado.sol) < .09;  // perto do nascer ou do por do sol
      if (!estado.claro) c = fechado ? ['#0b1524', '#26364a'] : ['#050d24', '#24427a'];
      else if (estado.tipo === 'trovoada') c = ['#25313f', '#5b6b7a'];
      else if (estado.tipo === 'chuva') c = ['#34495c', '#7d94a5'];
      else if (fechado) c = ['#4d6b83', '#a3b8c5'];
      else if (baixo) c = ['#3a3f86', '#ff9a56'];
      else c = ['#1267b3', '#8fd0f5'];
      var f = g.createLinearGradient(0, 0, 0, A);
      f.addColorStop(0, c[0]); f.addColorStop(1, c[1]);
      g.fillStyle = f; g.fillRect(0, 0, L, A);
    }

    function astro() {
      if (!estado.claro) {
        estrelas.forEach(function (e) {
          g.globalAlpha = (nuvens.length > 5 ? .25 : 1) * (.45 + .55 * Math.sin(t * 1.6 + e.f));
          if (g.globalAlpha <= 0) return;
          g.fillStyle = '#fff'; g.beginPath(); g.arc(e.x, e.y, e.r, 0, 7); g.fill();
        });
        g.globalAlpha = 1;
        var lx = L * .8, ly = A * .34 + Math.sin(t * .5) * 3, luz = g.createRadialGradient(lx, ly, 10, lx, ly, 90);
        luz.addColorStop(0, 'rgba(226,236,255,.42)'); luz.addColorStop(1, 'rgba(226,236,255,0)');
        g.fillStyle = luz; g.fillRect(lx - 90, ly - 90, 180, 180);
        g.fillStyle = '#eef3ff'; g.beginPath(); g.arc(lx, ly, 25, 0, 7); g.fill();
        g.fillStyle = '#cfd9ee';
        [[-8, -6, 5], [7, 4, 6], [-4, 10, 3]].forEach(function (k) { g.beginPath(); g.arc(lx + k[0], ly + k[1], k[2], 0, 7); g.fill(); });
        return;
      }
      if (!/limpo|nuvens|garoa/.test(estado.tipo)) return;
      // o sol anda da esquerda para a direita, na metade livre do texto
      var x = L * (.62 + .24 * estado.sol), y = A * (.74 - .4 * Math.sin(Math.PI * estado.sol));
      var fraco = estado.tipo === 'garoa' ? .5 : 1, pulso = 1 + Math.sin(t * 1.5) * .05;
      g.globalAlpha = fraco;
      var brilho = g.createRadialGradient(x, y, 12, x, y, 120 * pulso);
      brilho.addColorStop(0, 'rgba(255,232,140,.85)'); brilho.addColorStop(1, 'rgba(255,214,90,0)');
      g.fillStyle = brilho; g.fillRect(x - 130, y - 130, 260, 260);
      g.save(); g.translate(x, y); g.rotate(t * .16);
      g.fillStyle = '#ffd34d';
      for (var i = 0; i < 12; i++) {
        g.rotate(Math.PI / 6);
        var longe = 49 + Math.sin(t * 2.2 + i * 1.7) * 5;
        g.beginPath(); g.moveTo(-4.5, 35); g.lineTo(4.5, 35); g.lineTo(0, longe); g.fill();
      }
      g.restore();
      g.fillStyle = '#ffc52e'; g.beginPath(); g.arc(x, y, 28 * pulso, 0, 7); g.fill();
      g.fillStyle = '#ffe07a'; g.beginPath(); g.arc(x - 5, y - 5, 19 * pulso, 0, 7); g.fill();
      g.globalAlpha = 1;
    }

    function nuvem(n) {
      var tom = !estado.claro ? '#53647c' : estado.tipo === 'trovoada' ? '#6c7a88' : estado.tipo === 'chuva' ? '#a9b8c3' : '#ffffff';
      var y = n.y + Math.sin(t * .6 + n.fase) * 3, r = n.r;
      g.globalAlpha = estado.tipo === 'limpo' ? .75 : .88;
      g.fillStyle = tom; g.beginPath();
      [[0, 0, 1], [.95, .18, .76], [-.95, .22, .7], [.4, -.45, .8], [1.7, .42, .46], [-1.6, .45, .44]].forEach(function (b) {
        g.moveTo(n.x + (b[0] + b[2]) * r, y + b[1] * r); g.arc(n.x + b[0] * r, y + b[1] * r, b[2] * r, 0, 7);
      });
      g.fill(); g.globalAlpha = 1;
    }

    function morros() {
      var perto = estado.claro ? '#1d5a43' : '#0b2420', longe = estado.claro ? '#3c8563' : '#13352f';
      [[longe, .8, 13, .011, 0], [perto, .89, 8, .017, 2]].forEach(function (m) {
        g.fillStyle = m[0]; g.beginPath(); g.moveTo(0, A);
        for (var x = 0; x <= L + 12; x += 12) g.lineTo(x, A * m[1] + Math.sin(x * m[3] + m[4]) * m[2]);
        g.lineTo(L, A); g.fill();
      });
      var forca = Math.min(1, estado.vento / 40);
      [[.66, 58], [.93, 72], [.76, 42]].forEach(function (p, k) { carnauba(L * p[0], A * .93, p[1], perto, forca, k * 2); });
    }

    function carnauba(x, y, alto, cor, forca, fase) {
      var balanco = (.25 + forca) * 7 * Math.sin(t * (1 + forca) + fase) + forca * 7, tx = x + balanco, ty = y - alto;
      g.strokeStyle = cor; g.lineCap = 'round'; g.lineWidth = 4;
      g.beginPath(); g.moveTo(x, y + 8); g.quadraticCurveTo(x, y - alto * .5, tx, ty); g.stroke();
      g.lineWidth = 2;
      for (var i = 0; i < 13; i++) {
        var a = Math.PI * (.88 + i * .104) + Math.sin(t * 2.6 + i + fase) * (.03 + forca * .1), c = alto * .34;
        var px = tx + Math.cos(a) * c, py = ty + Math.sin(a) * c;
        g.beginPath(); g.moveTo(tx, ty); g.lineTo(px, py);
        g.moveTo(px, py); g.lineTo(px + Math.cos(a - .5) * c * .4, py + Math.sin(a - .5) * c * .4);
        g.moveTo(px, py); g.lineTo(px + Math.cos(a + .5) * c * .4, py + Math.sin(a + .5) * c * .4);
        g.stroke();
      }
    }

    function agua(dt) {
      if (!gotas.length) return;
      var garoa = estado.tipo === 'garoa', queda = garoa ? 260 : 560, lado = Math.min(.45, estado.vento / 90), comp = garoa ? 8 : 17;
      g.strokeStyle = 'rgba(214,236,255,.75)'; g.lineWidth = garoa ? 1.1 : 1.6; g.lineCap = 'round'; g.beginPath();
      gotas.forEach(function (o) {
        o.y += queda * o.z * dt; o.x += queda * o.z * lado * dt;
        var chao = A * (.84 + .13 * o.z);
        if (o.y > chao) {
          // respingo no chao, no lugar em que a gota caiu
          g.moveTo(o.x - 3, chao - 3); g.lineTo(o.x, chao); g.lineTo(o.x + 3, chao - 3);
          o.y = sorte(-60, 0); o.x = sorte(-A * lado - 20, L + 20);
        }
        g.moveTo(o.x, o.y); g.lineTo(o.x - comp * lado * o.z, o.y - comp * o.z);
      });
      g.stroke();
    }

    function trovao(dt) {
      if (estado.tipo !== 'trovoada') return;
      proximo -= dt;
      if (proximo < 0) {
        proximo = sorte(5, 10); raio = 1;
        var x = sorte(L * .6, L * .92); risco = [[x, A * .22]];
        for (var i = 1; i < 7; i++) risco.push([x += sorte(-15, 15), A * (.22 + i * .1)]);
      }
      if (raio <= 0) return;
      // um clarao so, fraco, que vai sumindo: nada de piscar
      g.fillStyle = 'rgba(235,242,255,' + (raio * .22).toFixed(3) + ')'; g.fillRect(0, 0, L, A);
      g.globalAlpha = raio; g.strokeStyle = '#fff3b8'; g.lineWidth = 3; g.lineJoin = 'round'; g.beginPath();
      risco.forEach(function (p, k) { if (k) g.lineTo(p[0], p[1]); else g.moveTo(p[0], p[1]); });
      g.stroke(); g.globalAlpha = 1; raio -= dt * 1.4;
    }

    function neblina() {
      if (estado.tipo !== 'neblina') return;
      for (var i = 0; i < 4; i++) {
        var y = A * (.4 + i * .14), x = Math.sin(t * .25 + i * 1.8) * 40;
        var f = g.createLinearGradient(0, y - 24, 0, y + 24);
        f.addColorStop(0, 'rgba(230,238,243,0)'); f.addColorStop(.5, 'rgba(230,238,243,.42)'); f.addColorStop(1, 'rgba(230,238,243,0)');
        g.fillStyle = f; g.fillRect(x - 60, y - 24, L + 120, 48);
      }
    }

    function pintar(dt) {
      if (!L) return;
      t += dt;
      fundo(); astro();
      nuvens.forEach(function (n) {
        n.x += (4 + estado.vento * .55) * n.v * dt;
        if (n.x - n.r * 2.4 > L) n.x = -n.r * 2.4;
        nuvem(n);
      });
      morros(); neblina(); agua(dt); trovao(dt);
    }

    function passo(agora) {
      quadro = 0;
      if (!caixa.isConnected || !visivel || document.hidden) return;
      if (agora - antes > 30) { pintar(Math.min(.06, (agora - antes) / 1000)); antes = agora; }
      acordar();
    }
    function acordar() {
      if (menos && menos.matches) return pintar(0);
      if (!quadro) quadro = requestAnimationFrame(passo);
    }

    function ligar() {
      if (window.ResizeObserver) new ResizeObserver(function () { medir(); acordar(); }).observe(tela);
      else window.addEventListener('resize', function () { medir(); acordar(); });
      if (window.IntersectionObserver) new IntersectionObserver(function (es) {
        visivel = es[es.length - 1].isIntersecting;
        if (visivel) acordar();
      }).observe(tela);
      medir(); acordar();
    }
    function mudar(novo) {
      var troca = novo.tipo !== estado.tipo;
      estado = novo;
      if (troca) semear();
      acordar();
    }
    return { ligar: ligar, mudar: mudar, acordar: acordar };
  })();

  caixa.hidden = false;
  cena.ligar();
  carregar();
  setInterval(function () { if (!document.hidden) carregar(); }, 5 * 60 * 1000);
  document.addEventListener('visibilitychange', function () { if (!document.hidden) { carregar(); cena.acordar(); } });
})();
