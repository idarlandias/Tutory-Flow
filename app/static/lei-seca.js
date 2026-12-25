/* Modo Lei seca, passo 3 e tabela de infracoes. Sem biblioteca: funciona se
   o CDN cair.

   Passo 3 — cada palavra escondida e um botao com tres estados:
     escondida -> "sabia" (mostra, verde) -> "errei" (mostra, vermelho) -> "sabia"...
   So envia quando todas foram abertas: palavra nao vista nao pode contar. */
(function () {
  'use strict';

  var form = document.querySelector('[data-lembrar]');
  if (form) {
    var lacunas = Array.prototype.slice.call(document.querySelectorAll('[data-lacuna]'));
    var enviar = form.querySelector('[data-enviar]');
    var placar = document.querySelector('[data-placar]');

    var pintar = function (b, estado) {
      b.dataset.estado = estado;
      b.textContent = b.dataset.palavra;
      b.setAttribute('aria-label', b.dataset.palavra + (estado === 'errei' ? ', errei' : ', sabia'));
    };
    var atualizar = function () {
      var faltam = lacunas.filter(function (b) { return !b.dataset.estado; }).length;
      var erros = lacunas.filter(function (b) { return b.dataset.estado === 'errei'; }).length;
      enviar.disabled = faltam > 0;
      placar.textContent = faltam
        ? (faltam === 1 ? 'Falta abrir 1 palavra' : 'Faltam abrir ' + faltam + ' palavras')
        : (lacunas.length - erros) + ' de ' + lacunas.length + ' lembradas';
    };
    lacunas.forEach(function (b) {
      b.addEventListener('click', function () {
        pintar(b, b.dataset.estado === 'sabia' ? 'errei' : 'sabia');
        atualizar();
      });
    });
    var naoSei = form.querySelector('[data-nao-sei]');
    if (naoSei) naoSei.addEventListener('click', function () {
      lacunas.forEach(function (b) { if (!b.dataset.estado) pintar(b, 'errei'); });
      atualizar();
    });
    form.addEventListener('submit', function () {
      form.querySelectorAll('input[name="erradas"]').forEach(function (i) { i.remove(); });
      lacunas.forEach(function (b) {
        if (b.dataset.estado !== 'errei') return;
        var campo = document.createElement('input');
        campo.type = 'hidden'; campo.name = 'erradas'; campo.value = b.dataset.lacuna;
        form.appendChild(campo);
      });
    });
    // voltar do navegador restaura a pagina: recontar em vez de confiar
    window.addEventListener('pageshow', atualizar);
    atualizar();
  }

  var tabela = document.querySelector('[data-infracoes]');
  if (tabela) {
    document.querySelectorAll('[data-esconder]').forEach(function (botao) {
      botao.addEventListener('click', function () {
        var ligar = botao.getAttribute('aria-pressed') !== 'true';
        document.querySelectorAll('[data-esconder]').forEach(function (b) {
          b.setAttribute('aria-pressed', 'false');
        });
        tabela.querySelectorAll('.aberta').forEach(function (c) { c.classList.remove('aberta'); });
        if (ligar) botao.setAttribute('aria-pressed', 'true');
        tabela.setAttribute('data-coluna', ligar ? botao.dataset.esconder : '');
      });
    });
    tabela.addEventListener('click', function (e) {
      var celula = e.target.closest('td[data-c]');
      if (celula && celula.dataset.c === tabela.getAttribute('data-coluna')) celula.classList.toggle('aberta');
    });
  }
})();
