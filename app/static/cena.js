// Cenario com profundidade: a imagem 3D e o mapa de distancia dela viram uma
// cena que se mexe um pouco quando voce inclina o celular, passa o dedo ou o
// mouse. WebGL puro, sem biblioteca, uma textura de cada.
//
// A imagem parada ja esta no fundo do elemento (visual.css). Aqui so se poe um
// canvas por cima; se qualquer coisa faltar, a imagem parada fica:
//   - pedido de menos movimento, economia de dados, aparelho com pouca memoria
//     ou sem WebGL: nem comeca;
//   - some da tela, troca de aba ou fica uns segundos sem gesto: para de
//     desenhar, para nao gastar bateria.
(function () {
  'use strict';

  var VERTICE = 'attribute vec2 p;varying vec2 v;void main(){v=p*.5+.5;gl_Position=vec4(p,0.,1.);}';
  // Anda alguns passos na direcao do movimento, medindo a distancia a cada um:
  // o que esta perto desloca mais que o fundo, sem rasgar a borda dos objetos.
  var PONTO =
    'precision mediump float;varying vec2 v;uniform sampler2D cor,prof;uniform vec2 mov,esc,ini;' +
    'void main(){vec2 u=ini+vec2(v.x,1.-v.y)*esc;vec2 q=u;' +
    'for(int i=0;i<6;i++){float d=texture2D(prof,q).r;q=u+mov*(d-.35);}' +
    'gl_FragColor=texture2D(cor,clamp(q,.002,.998));}';
  var FORCA = 0.022;    // quanto a cena anda, em fracao da imagem
  var DESCANSO = 9000;  // ms sem gesto ate parar de desenhar

  function pode() {
    if (!window.matchMedia || matchMedia('(prefers-reduced-motion: reduce)').matches) return false;
    var rede = navigator.connection || {};
    if (rede.saveData || /(^|-)2g$/.test(rede.effectiveType || '')) return false;
    if (navigator.deviceMemory && navigator.deviceMemory < 2) return false;
    return !!window.WebGLRenderingContext;
  }

  function imagem(endereco) {
    return new Promise(function (sim, nao) {
      var i = new Image();
      i.onload = function () { sim(i); };
      i.onerror = nao;
      i.src = endereco;
    });
  }

  function programa(gl) {
    var p = gl.createProgram();
    [[gl.VERTEX_SHADER, VERTICE], [gl.FRAGMENT_SHADER, PONTO]].forEach(function (par) {
      var s = gl.createShader(par[0]);
      gl.shaderSource(s, par[1]);
      gl.compileShader(s);
      gl.attachShader(p, s);
    });
    gl.linkProgram(p);
    return gl.getProgramParameter(p, gl.LINK_STATUS) ? p : null;
  }

  function textura(gl, unidade, img) {
    gl.activeTexture(gl.TEXTURE0 + unidade);
    gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
    [[gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE],
     [gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR]]
      .forEach(function (x) { gl.texParameteri(gl.TEXTURE_2D, x[0], x[1]); });
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, img);
  }

  function montar(no, img, prof) {
    var tela = document.createElement('canvas');
    var gl = tela.getContext('webgl', { alpha: false, antialias: false, powerPreference: 'low-power' });
    var p = gl && programa(gl);
    if (!p) return;
    gl.useProgram(p);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
    var lugar = gl.getAttribLocation(p, 'p');
    gl.enableVertexAttribArray(lugar);
    gl.vertexAttribPointer(lugar, 2, gl.FLOAT, false, 0, 0);
    textura(gl, 0, img);
    textura(gl, 1, prof);
    gl.uniform1i(gl.getUniformLocation(p, 'cor'), 0);
    gl.uniform1i(gl.getUniformLocation(p, 'prof'), 1);
    var uMov = gl.getUniformLocation(p, 'mov');

    // mesmo recorte do CSS: cobre tudo, centrado, colado embaixo. A cena entra
    // um pouco ampliada, para a borda da imagem nao aparecer quando ela anda.
    function medir() {
      var l = no.clientWidth, a = no.clientHeight, dpr = Math.min(window.devicePixelRatio || 1, 1.75);
      if (!l || !a) return;
      tela.width = Math.round(l * dpr);
      tela.height = Math.round(a * dpr);
      gl.viewport(0, 0, tela.width, tela.height);
      var f = Math.max(l / img.naturalWidth, a / img.naturalHeight) * 1.03;
      var ex = l / (img.naturalWidth * f), ey = a / (img.naturalHeight * f);
      gl.uniform2f(gl.getUniformLocation(p, 'esc'), ex, ey);
      gl.uniform2f(gl.getUniformLocation(p, 'ini'), (1 - ex) / 2, (1 - ey) * 0.98);
    }

    var alvo = [0, 0], atual = [0, 0], base = null;
    var comeco = performance.now(), gesto = comeco, visivel = true, quadro = 0, antes = 0;

    function desenhar(agora) {
      quadro = 0;
      if (!no.isConnected) return desligar();
      if (!visivel || document.hidden) return;
      if (agora - antes > 30) {  // 30 quadros por segundo bastam
        antes = agora;
        var t = (agora - comeco) / 1000, solto = Math.max(0, 1 - t / 7);
        var x = alvo[0] + Math.sin(t * 1.1) * solto, y = alvo[1] + Math.sin(t * .8) * .4 * solto;
        atual[0] += (x - atual[0]) * .09;
        atual[1] += (y - atual[1]) * .09;
        gl.uniform2f(uMov, atual[0] * FORCA, atual[1] * FORCA * .6);
        gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
        tela.className = 'viva';
      }
      if (agora - gesto < DESCANSO) acordar();
    }
    function acordar() { if (!quadro) quadro = requestAnimationFrame(desenhar); }
    function mexer(x, y) {
      alvo = [Math.max(-1, Math.min(1, x)), Math.max(-1, Math.min(1, y))];
      gesto = performance.now();
      acordar();
    }
    function dedo(e) { mexer(1 - 2 * e.clientX / innerWidth, 1 - 2 * e.clientY / innerHeight); }
    function rolar() { mexer(alvo[0], Math.min(1, scrollY / 300)); }
    function inclinar(e) {
      if (e.gamma === null) return;
      if (!base) base = [e.gamma, e.beta];
      var x = (e.gamma - base[0]) / 22, y = (e.beta - base[1]) / 26;
      // tremor da mao nao conta como gesto
      if (Math.abs(x - alvo[0]) + Math.abs(y - alvo[1]) > .06) mexer(x, y);
    }
    function redimensionar() { medir(); gesto = performance.now(); acordar(); }
    function voltar() { if (!document.hidden) redimensionar(); }

    var eventos = [[no, 'pointermove', dedo], [window, 'scroll', rolar], [window, 'deviceorientation', inclinar],
                   [window, 'resize', redimensionar], [document, 'visibilitychange', voltar]];
    function desligar() {
      eventos.forEach(function (x) { x[0].removeEventListener(x[1], x[2]); });
      if (olho) olho.disconnect();
    }
    eventos.forEach(function (x) { x[0].addEventListener(x[1], x[2], { passive: true }); });
    var olho = window.IntersectionObserver && new IntersectionObserver(function (es) {
      visivel = es[es.length - 1].isIntersecting;
      if (visivel) acordar();
    });
    if (olho) olho.observe(no);
    // aparelho tomou a placa de video de volta: fica a imagem parada
    tela.addEventListener('webglcontextlost', function () { desligar(); tela.remove(); });

    no.appendChild(tela);
    medir();
    acordar();
  }

  function ligar() {
    if (!pode()) return;
    document.querySelectorAll('.cena[data-prof]').forEach(function (no) {
      if (no.dataset.ligada) return;
      no.dataset.ligada = '1';
      var fundo = /url\("?([^")]+)"?\)/.exec(getComputedStyle(no).backgroundImage);
      if (!fundo) return;
      var larga = no.classList.contains('larga') && matchMedia('(min-width: 700px)').matches;
      Promise.all([imagem(fundo[1]), imagem(larga ? no.dataset.profLarga : no.dataset.prof)])
        .then(function (r) { montar(no, r[0], r[1]); })
        .catch(function () { /* sem a imagem, fica o fundo parado */ });
    });
  }

  window.TutoryCena = { ligar: ligar };
  if (document.readyState === 'complete') ligar(); else window.addEventListener('load', ligar);
  // tema trocado: a cena de dia e a de noite sao imagens diferentes
  document.addEventListener('tutory:tema', function () {
    document.querySelectorAll('.cena canvas').forEach(function (c) { c.remove(); });
    document.querySelectorAll('.cena[data-ligada]').forEach(function (n) { delete n.dataset.ligada; });
    ligar();
  });
})();
