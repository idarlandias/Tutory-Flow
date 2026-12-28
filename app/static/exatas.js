// "Matematica na mao": o desenho acompanha o dedo. Sem este arquivo sobra o
// controle deslizante comum do navegador, e tudo continua funcionando.
(function () {
  'use strict';
  function escrever(caixa, v) {
    var casas = Number(caixa.dataset.casas);
    var n = v.toLocaleString('pt-BR', { minimumFractionDigits: casas, maximumFractionDigits: casas });
    return [caixa.dataset.antes, n + (caixa.dataset.depois === '%' ? '%' : ''),
            caixa.dataset.depois === '%' ? '' : caixa.dataset.depois].filter(Boolean).join(' ');
  }
  function acompanhar(dedo) {
    var caixa = dedo.closest('[data-maquina]');
    if (!caixa) return;
    var minimo = Number(caixa.dataset.minimo), maximo = Number(caixa.dataset.maximo), v = Number(dedo.value);
    var x = 320 * (v - minimo) / (maximo - minimo);
    var marca = caixa.querySelector('[data-marca]'), cheio = caixa.querySelector('[data-cheio]');
    if (marca) marca.setAttribute('transform', 'translate(' + (10 + x).toFixed(1) + ' 0)');
    if (cheio) cheio.setAttribute('width', x.toFixed(1));
    var dito = escrever(caixa, v);
    caixa.querySelector('[data-leitura]').textContent = dito;
    dedo.setAttribute('aria-valuetext', dito);
  }
  function ligar() {
    document.querySelectorAll('[data-maquina]').forEach(function (caixa) {
      caixa.classList.add('viva');
      acompanhar(caixa.querySelector('.dedo'));
    });
  }
  document.addEventListener('input', function (e) {
    if (e.target.classList.contains('dedo')) acompanhar(e.target);
  });
  document.addEventListener('htmx:afterSwap', ligar);
  ligar();
})();
