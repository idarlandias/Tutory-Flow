// Telas da base visual nova: tema claro/escuro, relogio da prova e troca de
// questao sem recarregar a pagina.
//
// Tudo funciona sem este arquivo: os botoes sao formularios e links comuns.
// Ele so acrescenta:
//   <form data-troca>  envia por fetch e troca o #palco pela resposta
//   <a data-troca>     a mesma coisa, por GET
//   data-confirmar="pergunta"  pede confirmacao antes de enviar
//   #relogio[data-restante]    conta para tras; no zero envia #fim-do-tempo
//   teclas A a E (ou 1 a 5)    marcam; Enter segue para a proxima
(function () {
  'use strict';
  var ocupado = false;
  var fim = 0;

  // ------------------------------------------------------------- tema
  window.alternarTema = function () {
    var raiz = document.documentElement;
    var claro = raiz.getAttribute('data-tema') === 'claro';
    if (claro) raiz.removeAttribute('data-tema'); else raiz.setAttribute('data-tema', 'claro');
    try { localStorage.setItem('tutory-tema', claro ? 'escuro' : 'claro'); } catch (e) { /* so nesta pagina */ }
    document.dispatchEvent(new Event('tutory:tema'));
  };

  // ------------------------------------------------------------- troca
  function recado(texto) {
    var velho = document.getElementById('recado');
    if (velho) velho.remove();
    var r = document.createElement('p');
    r.id = 'recado';
    r.className = 'recado';
    r.setAttribute('role', 'alert');
    r.textContent = texto;
    document.body.appendChild(r);
    setTimeout(function () { r.remove(); }, 6000);
  }

  function trocar(endereco, opcoes, solto) {
    if (ocupado) return;
    ocupado = true;
    var ficar = opcoes && opcoes.ficar;
    var rolagem = window.scrollY;
    fetch(endereco, opcoes && opcoes.envio).then(function (r) {
      return r.text().then(function (html) {
        var nova = new DOMParser().parseFromString(html, 'text/html');
        var palco = nova.getElementById('palco');
        if (!r.ok || !palco) { location.href = r.ok ? r.url : location.href; return; }
        document.dispatchEvent(new Event('htmx:beforeSwap'));  // ouvir.js para de falar
        document.getElementById('palco').replaceWith(palco);
        document.title = nova.title;
        document.body.className = nova.body.className;
        document.body.dataset.temaQuiz = nova.body.dataset.temaQuiz || '';
        history.replaceState(null, '', r.url);
        if (palco.dataset.nova) palco.classList.add('nova');
        window.scrollTo(0, ficar ? rolagem : 0);
        chegou(true);
      });
    }).catch(function () {
      // a gravacao nao foi confirmada: nada muda na tela
      recado('Sem conexão agora. A resposta não foi gravada. Toque de novo quando a internet voltar.');
    }).then(function () {
      ocupado = false;
      if (solto) solto();
    });
  }

  document.addEventListener('submit', function (e) {
    var f = e.target, b = e.submitter;
    var pergunta = f.dataset.confirmar;
    if (pergunta && !window.confirm(pergunta)) { e.preventDefault(); return; }
    if (!f.hasAttribute('data-troca') || !window.fetch || !window.DOMParser) return;
    e.preventDefault();
    var dados = new URLSearchParams(new FormData(f));
    if (b && b.name) dados.set(b.name, b.value);
    if (b) b.classList.add('esperando');
    trocar((b && b.getAttribute('formaction')) || f.getAttribute('action'),
           { envio: { method: 'POST', body: dados }, ficar: f.hasAttribute('data-ficar') },
           function () { if (b) b.classList.remove('esperando'); });
  });

  document.addEventListener('click', function (e) {
    var a = e.target.closest && e.target.closest('a[data-troca]');
    if (!a || e.ctrlKey || e.metaKey || e.shiftKey || !window.fetch) return;
    e.preventDefault();
    trocar(a.href);
  });

  document.addEventListener('keydown', function (e) {
    if (e.ctrlKey || e.metaKey || e.altKey || /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName)) return;
    var i = 'ABCDE'.indexOf(e.key.toUpperCase());
    if (i < 0) i = '12345'.indexOf(e.key);
    var alternativas = document.querySelectorAll('button.alt');
    if (e.key.length === 1 && i >= 0 && alternativas[i]) { alternativas[i].click(); return; }
    if (e.key === 'Enter' && !/^(BUTTON|A|SUMMARY)$/.test(e.target.tagName)) {
      var segue = document.querySelector('[data-segue]');
      if (segue) segue.click();
    }
  });

  // ----------------------------------------------------------- relogio
  function dois(n) { return (n < 10 ? '0' : '') + n; }
  function pintar() {
    var visor = document.getElementById('relogio');
    if (!visor || !fim) return;
    var s = Math.max(0, Math.round((fim - Date.now()) / 1000));
    visor.textContent = Math.floor(s / 3600) + ':' + dois(Math.floor(s % 3600 / 60)) + ':' + dois(s % 60);
    visor.classList.toggle('pouco', s <= 300);
    var gasto = document.getElementById('gasto');
    if (gasto) gasto.style.width = Math.min(100, 100 - s * 100 / Number(visor.dataset.duracao)) + '%';
    if (s <= 0) {
      fim = 0;
      var f = document.getElementById('fim-do-tempo');
      if (f) f.submit();
    }
  }
  setInterval(pintar, 1000);
  document.addEventListener('visibilitychange', pintar);

  // ------------------------------------------------- a cada tela que chega
  function chegou(trocada) {
    // conta pela hora do aparelho, e nao de "menos um a cada segundo": aba em
    // segundo plano atrasa o intervalo, mas nao a hora
    var visor = document.getElementById('relogio');
    fim = visor ? Date.now() + Number(visor.dataset.restante) * 1000 : 0;
    pintar();
    if (window.TutoryCena) window.TutoryCena.ligar();
    if (trocada) {
      var foco = document.querySelector('#palco [data-foco]');
      if (foco) foco.focus({ preventScroll: true });
      document.dispatchEvent(new Event('htmx:afterSwap'));
    }
  }
  chegou(false);

  // o menu "Mais" fecha ao tocar fora dele
  document.addEventListener('click', function (e) {
    document.querySelectorAll('details.menu-mais[open]').forEach(function (d) {
      if (!d.contains(e.target)) d.open = false;
    });
  });
})();
