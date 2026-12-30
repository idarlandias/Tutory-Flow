// Videoaula do assunto: avisa o servidor de onde o video esta, para ele
// continuar do mesmo ponto em outro aparelho. Sem isto o video toca igual;
// so nao lembra onde parou.
(function () {
  'use strict';
  var api = null, ligados = new WeakSet(), tocando = [];

  function carregarApi() {
    if (api) return api;
    api = new Promise(function (pronto) {
      if (window.YT && window.YT.Player) return pronto();
      var antes = window.onYouTubeIframeAPIReady;
      window.onYouTubeIframeAPIReady = function () { if (antes) antes(); pronto(); };
      var s = document.createElement('script');
      s.src = 'https://www.youtube.com/iframe_api';
      s.onerror = function () { api = null; };
      document.head.appendChild(s);
    });
    return api;
  }

  function guardar(id, player, saindo) {
    var t, d;
    try { t = Math.floor(player.getCurrentTime()); d = Math.floor(player.getDuration() || 0); } catch (e) { return; }
    if (!(t >= 0)) return;
    var corpo = new URLSearchParams({ segundos: String(t), duracao: String(d) });
    var url = '/apoio/video/' + id + '/posicao';
    if (saindo && navigator.sendBeacon) { navigator.sendBeacon(url, corpo); return; }
    fetch(url, { method: 'POST', body: corpo, keepalive: true }).catch(function () {});
  }

  function ligar(quadro) {
    if (ligados.has(quadro)) return;
    ligados.add(quadro);
    var id = quadro.dataset.video, relogio = null, item = null;
    var player = new YT.Player(quadro, {
      events: {
        onStateChange: function (e) {
          clearInterval(relogio);
          if (e.data === YT.PlayerState.PLAYING) {
            item = item || { id: id, player: player };
            if (tocando.indexOf(item) < 0) tocando.push(item);
            relogio = setInterval(function () { guardar(id, player); }, 15000);
          } else if (e.data === YT.PlayerState.PAUSED || e.data === YT.PlayerState.ENDED) {
            guardar(id, player);
          }
        }
      }
    });
  }

  function procurar() {
    var quadros = document.querySelectorAll('iframe[data-video]');
    if (!quadros.length) return;
    carregarApi().then(function () { quadros.forEach(ligar); });
  }

  // trocar de aba ou fechar: guarda na hora, sem esperar os 15 segundos
  document.addEventListener('visibilitychange', function () {
    if (document.visibilityState !== 'hidden') return;
    tocando.forEach(function (x) { if (document.contains(x.player.getIframe())) guardar(x.id, x.player, true); });
  });
  document.addEventListener('htmx:afterSwap', procurar);
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', procurar); else procurar();
})();
