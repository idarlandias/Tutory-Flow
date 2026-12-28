// Botao "Ouvir": le o texto em voz alta com a voz do proprio navegador
// (window.speechSynthesis). Nao chama API nenhuma e nao custa nada.
//
// Contrato, usado por qualquer tela:
//   <button type="button" data-ouvir="#seletor">Ouvir</button>
// le o texto do elemento apontado. Clicar de novo no mesmo botao para; clicar
// em outro troca a leitura. Dentro do alvo, o que tiver data-ouvir-pular nao
// e lido (numero do bloco, o proprio botao). A velocidade vem de qualquer
// <select data-ouvir-velocidade> e a voz de qualquer <select data-ouvir-voz>;
// as duas escolhas ficam guardadas no aparelho.
//
// O clique e ouvido no documento, e nao em cada botao: o flashcard e trocado
// por HTMX a cada resposta e o botao novo precisa funcionar sem religar nada.
(function (raiz) {
  'use strict';

  // ------------------------------------------------------------ texto
  var ORDINAIS = ['', 'primeiro', 'segundo', 'terceiro', 'quarto', 'quinto',
                  'sexto', 'sétimo', 'oitavo', 'nono'];

  // A voz le "art." como "arte" e soletra "CTB". Aqui a abreviacao de lei
  // vira a palavra que se fala. Funcao pura: recebe texto, devolve texto
  // (tests/test_ouvir.py roda estes casos pelo node).
  function normalizar(texto) {
    var t = String(texto == null ? '' : texto).replace(/\s+/g, ' ');

    t = t.replace(/§§\s*/g, 'parágrafos ');
    t = t.replace(/§\s*(\d+)\s*[ºo°]?(?![\wÀ-ÿ])/g, function (_, n) {
      var i = parseInt(n, 10);
      return 'parágrafo ' + (i >= 1 && i <= 9 ? ORDINAIS[i] : n);
    });
    t = t.replace(/§\s*/g, 'parágrafo ');

    t = t.replace(/\barts\.\s*/gi, 'artigos ');
    t = t.replace(/\bart\.\s*/gi, 'artigo ');
    t = t.replace(/\barts\s+(?=\d)/gi, 'artigos ');
    t = t.replace(/\bart\s+(?=\d)/gi, 'artigo ');

    t = t.replace(/\bincs\.\s*/gi, 'incisos ');
    t = t.replace(/\binc\.\s*/gi, 'inciso ');
    t = t.replace(/\bn\.?\s?[º°]\s*/gi, 'número ');
    t = t.replace(/\bc\/c\b/gi, 'combinado com');
    t = t.replace(/\bp\.\s*ex\./gi, 'por exemplo');

    t = t.replace(/\bCTB\b/g, 'Código de Trânsito Brasileiro');
    t = t.replace(/\bCF\/(?:19)?88\b/g, 'Constituição Federal de 1988');
    t = t.replace(/\bCF\b/g, 'Constituição Federal');

    t = t.replace(/(\d)\s*km\/h\b/gi, '$1 quilômetros por hora');
    t = t.replace(/\bkm\/h\b/gi, 'quilômetros por hora');

    return t.replace(/\s+/g, ' ').trim();
  }

  function cortar(texto, padrao) {
    var pedacos = [], inicio = 0, achado;
    while ((achado = padrao.exec(texto))) {
      pedacos.push(texto.slice(inicio, padrao.lastIndex));
      inicio = padrao.lastIndex;
    }
    if (inicio < texto.length) pedacos.push(texto.slice(inicio));
    return pedacos;
  }

  // O Chrome corta a fala que passa de uns 15 segundos. Cada frase vira uma
  // fala; frase comprida demais quebra na virgula e, em ultimo caso, na
  // palavra. O ponto de "9.503" nao quebra: so vale ponto seguido de espaco.
  function frases(texto, limite) {
    limite = limite || 220;
    var saida = [];
    cortar(String(texto || ''), /[.!?;]+(?=\s|$)/g).forEach(function (frase) {
      frase = frase.trim();
      if (!frase) return;
      if (frase.length <= limite) { saida.push(frase); return; }
      empacotar(cortar(frase, /,(?=\s)/g), limite).forEach(function (parte) {
        if (parte.length <= limite) { saida.push(parte); return; }
        saida.push.apply(saida, empacotar(parte.split(' '), limite));
      });
    });
    return saida;
  }

  // Junta pedacos vizinhos enquanto couberem no limite.
  function empacotar(pedacos, limite) {
    var prontos = [], atual = '';
    pedacos.forEach(function (pedaco) {
      pedaco = pedaco.trim();
      if (!pedaco) return;
      if (atual && (atual + ' ' + pedaco).length > limite) { prontos.push(atual); atual = ''; }
      atual = atual ? atual + ' ' + pedaco : pedaco;
    });
    if (atual) prontos.push(atual);
    return prontos;
  }

  // ------------------------------------------------------------ voz
  // Cada aparelho traz vozes diferentes para o mesmo idioma, e a primeira da
  // lista costuma ser a mais robotica. A nota abaixo poe na frente as que
  // soam como gente: as "Natural"/"Neural" (Edge, Windows), as do Google
  // (Chrome, Android) e as "Enhanced"/"Premium" (iPhone). Funcoes puras.
  function idiomaDe(v) { return String((v && v.lang) || '').replace('_', '-').toLowerCase(); }
  function chaveDe(v) { return String((v && (v.voiceURI || v.name)) || ''); }

  function notaDaVoz(v) {
    var nome = String((v && v.name) || '').toLowerCase();
    var nota = idiomaDe(v) === 'pt-br' ? 100 : 0;
    if (/natural|neural/.test(nome)) nota += 50;
    if (/google/.test(nome)) nota += 30;
    if (/enhanced|premium|aprimorad/.test(nome)) nota += 25;
    if (/online/.test(nome)) nota += 10;
    if (/compact|espeak/.test(nome)) nota -= 30;
    if (/thalita/.test(nome)) nota += 5;  // a preferida do dono, quando o aparelho tem
    return nota;
  }

  // Vozes em portugues, da melhor para a pior. A ordem do aparelho desempata.
  function vozesEmPortugues(todas) {
    return (todas || []).map(function (v, i) { return { v: v, i: i, n: notaDaVoz(v) }; })
      .filter(function (x) { return idiomaDe(x.v).indexOf('pt') === 0; })
      .sort(function (a, b) { return b.n - a.n || a.i - b.i; })
      .map(function (x) { return x.v; });
  }

  // `preferida` e a chave da voz que a pessoa escolheu; se o aparelho nao a
  // tem mais, vale a melhor. `soLocal` deixa de fora as que dependem de rede.
  function melhorVoz(todas, preferida, soLocal) {
    var lista = vozesEmPortugues(todas);
    if (soLocal) lista = lista.filter(function (v) { return v.localService; });
    for (var i = 0; preferida && i < lista.length; i++) {
      if (chaveDe(lista[i]) === preferida) return lista[i];
    }
    return lista[0] || null;
  }

  function nomeDaVoz(v) {
    var nome = String(v.name || '').replace(/^Microsoft\s+/i, '').replace(/\s+-\s+.*$/, '')
      .replace(/\s*\((Brazil|Brasil|Portugal)\)\s*/i, ' ').replace(/\s+/g, ' ').trim();
    return idiomaDe(v) === 'pt-br' ? nome : nome + ' (Portugal)';
  }

  raiz.TutoryOuvir = { normalizar: normalizar, frases: frases, notaDaVoz: notaDaVoz,
                       vozesEmPortugues: vozesEmPortugues, melhorVoz: melhorVoz, nomeDaVoz: nomeDaVoz };
  if (typeof document === 'undefined') return;  // node: so as funcoes de texto

  // ------------------------------------------------------------ navegador
  var voz = raiz.speechSynthesis;
  if (!voz || typeof raiz.SpeechSynthesisUtterance === 'undefined') {
    // sem voz no navegador: o CSS esconde botoes e controle (style.css)
    document.documentElement.classList.add('sem-voz');
    return;
  }

  var CHAVE = 'tutory-ouvir-velocidade';
  var CHAVE_VOZ = 'tutory-ouvir-voz';
  var VELOCIDADES = [0.8, 0.9, 1, 1.1, 1.25, 1.5, 1.75, 2];
  var BLOCOS = 'p, li, h1, h2, h3, h4, blockquote, summary, dt, dd, td, th';
  var botaoAtivo = null;
  var rodada = 0;  // cancel() dispara onend das falas antigas; a rodada as ignora

  var escolhida = 0;  // vale quando o localStorage nao esta disponivel

  function velocidade() {
    var v = escolhida;
    try { v = parseFloat(localStorage.getItem(CHAVE)) || v; } catch (e) { /* navegacao privada */ }
    return VELOCIDADES.indexOf(v) >= 0 ? v : 1;
  }

  // getVoices() chega vazio na primeira chamada em varios navegadores; a
  // lista so vem no evento voiceschanged. Por isso a voz e escolhida na hora
  // de falar, e nao na carga da pagina.
  var vozEscolhida = '';  // vale quando o localStorage nao esta disponivel
  var semRede = false;    // uma voz que depende de rede falhou nesta pagina

  function vozPreferida() {
    var v = vozEscolhida;
    try { v = localStorage.getItem(CHAVE_VOZ) || v; } catch (e) { /* navegacao privada */ }
    return v;
  }
  function vozBrasileira() {
    var todas = voz.getVoices() || [];
    return (semRede && melhorVoz(todas, vozPreferida(), true)) || melhorVoz(todas, vozPreferida(), false);
  }

  // Lista de vozes para a pessoa trocar. So aparece quando ha o que escolher.
  function acertarVozes() {
    var lista = vozesEmPortugues(voz.getVoices() || []);
    var preferida = vozPreferida();
    document.querySelectorAll('select[data-ouvir-voz]').forEach(function (s) {
      var caixa = s.closest('[data-ouvir-vozes]') || s;
      caixa.hidden = lista.length < 2;
      s.textContent = '';
      var auto = document.createElement('option');
      auto.value = ''; auto.textContent = 'Melhor do aparelho';
      s.appendChild(auto);
      lista.forEach(function (v) {
        var o = document.createElement('option');
        o.value = chaveDe(v); o.textContent = nomeDaVoz(v);
        s.appendChild(o);
      });
      s.value = lista.some(function (v) { return chaveDe(v) === preferida; }) ? preferida : '';
    });
  }
  if (voz.addEventListener) voz.addEventListener('voiceschanged', acertarVozes);
  acertarVozes();

  // Texto do alvo, bloco a bloco, com ponto no fim de cada um: sem isso os
  // itens de uma lista saem emendados numa frase so.
  function textoDe(alvo) {
    var copia = alvo.cloneNode(true);
    copia.querySelectorAll('[data-ouvir], [data-ouvir-pular], [data-ouvir-controle], script, style, form')
      .forEach(function (no) { no.remove(); });
    var blocos = Array.prototype.filter.call(copia.querySelectorAll(BLOCOS), function (no) {
      return !no.querySelector(BLOCOS);
    });
    if (!blocos.length) blocos = [copia];
    return blocos.map(function (no) {
      var t = (no.textContent || '').replace(/\s+/g, ' ').trim();
      return t && !/[.!?;:]$/.test(t) ? t + '.' : t;
    }).filter(Boolean).join(' ');
  }

  function pintar(botao, falando) {
    botao.setAttribute('aria-pressed', falando ? 'true' : 'false');
    var rotulo = botao.querySelector('[data-ouvir-rotulo]');
    // botao simples, so com texto: troca o texto dele. Com filhos (icone) e
    // sem rotulo marcado, fica so o aria-pressed para nao apagar o icone.
    if (!rotulo && !botao.children.length) rotulo = botao;
    if (!rotulo) return;
    if (!botao.dataset.ouvirTexto) botao.dataset.ouvirTexto = rotulo.textContent.trim() || 'Ouvir';
    rotulo.textContent = falando ? 'Parar' : botao.dataset.ouvirTexto;
  }

  function parar() {
    rodada += 1;
    voz.cancel();
    if (botaoAtivo) pintar(botaoAtivo, false);
    botaoAtivo = null;
  }

  function falar(botao) {
    var alvo = null;
    try { alvo = document.querySelector(botao.getAttribute('data-ouvir')); } catch (e) { /* seletor invalido */ }
    if (!alvo) return;
    var fila = frases(normalizar(textoDe(alvo)));
    if (!fila.length) return;

    parar();
    var minha = rodada;
    botaoAtivo = botao;
    pintar(botao, true);

    // Uma fala por vez, a proxima so no fim da anterior: a velocidade
    // escolhida no meio da leitura ja vale na frase seguinte.
    function dizer(frase) {
      var fala = new raiz.SpeechSynthesisUtterance(frase);
      var brasileira = vozBrasileira();
      if (brasileira) fala.voice = brasileira;
      fala.lang = 'pt-BR';
      fala.rate = velocidade();
      fala.onend = proxima;
      fala.onerror = function () {
        if (minha !== rodada) return;
        // Voz boa costuma depender de rede. Sem internet ela falha: a frase
        // e repetida uma vez com a voz que mora no aparelho.
        if (brasileira && !brasileira.localService && !semRede) { semRede = true; dizer(frase); return; }
        parar();
      };
      voz.speak(fala);
    }
    function proxima() {
      if (minha !== rodada) return;
      var frase = fila.shift();
      if (frase === undefined) { parar(); return; }
      dizer(frase);
    }
    // o Chrome engole a fala emitida no mesmo instante de um cancel()
    setTimeout(proxima, 60);
  }

  document.addEventListener('click', function (evento) {
    var botao = evento.target.closest ? evento.target.closest('[data-ouvir]') : null;
    if (!botao) return;
    evento.preventDefault();
    if (botao === botaoAtivo) { parar(); } else { falar(botao); }
  });

  // ------------------------------------------------------------ velocidade
  function acertarSeletores() {
    var atual = String(velocidade());
    document.querySelectorAll('select[data-ouvir-velocidade]').forEach(function (s) { s.value = atual; });
  }
  document.addEventListener('change', function (evento) {
    var s = evento.target;
    if (!s.matches || !s.matches('select[data-ouvir-velocidade]')) return;
    escolhida = parseFloat(s.value) || 1;
    try { localStorage.setItem(CHAVE, s.value); } catch (e) { /* vale so nesta pagina */ }
    acertarSeletores();
  });
  acertarSeletores();

  // ------------------------------------------------------------ troca de voz
  document.addEventListener('change', function (evento) {
    var s = evento.target;
    if (!s.matches || !s.matches('select[data-ouvir-voz]')) return;
    vozEscolhida = s.value;
    semRede = false;
    try {
      if (s.value) localStorage.setItem(CHAVE_VOZ, s.value); else localStorage.removeItem(CHAVE_VOZ);
    } catch (e) { /* vale so nesta pagina */ }
    acertarVozes();
  });

  // Troca de trecho por HTMX: o texto que estava sendo lido saiu da tela.
  document.addEventListener('htmx:beforeSwap', parar);
  document.addEventListener('htmx:afterSwap', function () { acertarSeletores(); acertarVozes(); });
  // a fala continua depois de sair da pagina se ninguem mandar parar
  raiz.addEventListener('pagehide', parar);
})(typeof window !== 'undefined' ? window : globalThis);
