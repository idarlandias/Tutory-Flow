// Cronometro por meta: conta o tempo real e prefixa o formulario de conclusao.
//
// O tempo decorrido e salvo no localStorage a cada tique, entao fechar a aba
// (ou o Android matar a pagina em segundo plano) nao perde a contagem. Ao
// reabrir, o cronometro volta PAUSADO no tempo em que parou — de proposito:
// contar as horas em que a aba esteve fechada daria numeros absurdos.

const PREFIXO = 'tutory:cron:';
const VALIDADE_MS = 24 * 60 * 60 * 1000; // contagem de ontem nao serve mais

// localStorage pode lancar (aba anonima, storage bloqueado): nunca deixe
// a excecao derrubar o cronometro.
function ler(chave) {
  try {
    const cru = localStorage.getItem(chave);
    return cru ? JSON.parse(cru) : null;
  } catch (e) {
    return null;
  }
}

function gravar(chave, valor) {
  try {
    localStorage.setItem(chave, JSON.stringify(valor));
  } catch (e) {
    /* sem persistencia: o cronometro ainda funciona na sessao atual */
  }
}

function apagar(chave) {
  try {
    localStorage.removeItem(chave);
  } catch (e) {
    /* idem */
  }
}

// Varre contagens velhas para o storage nao virar lixeira de metas antigas.
function limparAntigos() {
  try {
    for (const chave of Object.keys(localStorage)) {
      if (!chave.startsWith(PREFIXO)) continue;
      const valor = ler(chave);
      if (!valor || Date.now() - (valor.atualizadoEm || 0) > VALIDADE_MS) {
        apagar(chave);
      }
    }
  } catch (e) {
    /* idem */
  }
}

window.tutoryLimparCronometro = function (metaId) {
  apagar(PREFIXO + metaId);
};

// Limpa a contagem quando a meta e concluida ou pulada.
//
// O listener fica no document de proposito: um `hx-on` no proprio formulario
// seria destruido pelo swap do HTMX antes de rodar, e a limpeza falhava.
document.addEventListener('htmx:afterRequest', (evento) => {
  const caminho = evento.detail?.pathInfo?.requestPath || '';
  const alvo = caminho.match(/^\/metas\/(\d+)\/(concluir|pular)$/);
  if (alvo && evento.detail.successful) {
    apagar(PREFIXO + alvo[1]);
  }
});

// ---------------------------------------------------------------------------
// Arrastar e soltar na agenda
//
// SortableJS e nao drag-and-drop nativo do HTML5: o nativo simplesmente nao
// existe em toque, e a agenda precisa funcionar no celular. No toque o arrasto
// so comeca depois de segurar 200ms, senao o gesto de rolar a pagina viraria
// arrasto sem querer.
// ---------------------------------------------------------------------------

function avisarAgenda(texto, erro = false) {
  const alvo = document.getElementById('agenda-status');
  if (!alvo) return;
  alvo.textContent = texto;
  alvo.className = erro
    ? 'mb-6 h-4 text-xs text-amber-400'
    : 'mb-6 h-4 text-xs text-slate-500';
}

async function moverMeta(metaId, dia, ordem) {
  const corpo = new URLSearchParams({ data: dia, ordem: String(ordem) });
  const resposta = await fetch(`/metas/${metaId}/mover`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    body: corpo,
  });

  if (!resposta.ok) {
    throw new Error(`${resposta.status}`);
  }
  return resposta.text();
}

function ligarArrastar() {
  const grade = document.getElementById('agenda-dias');
  if (!grade || typeof Sortable === 'undefined') return;

  grade.querySelectorAll('.coluna-dia').forEach((coluna) => {
    Sortable.create(coluna, {
      group: 'agenda',
      animation: 150,
      draggable: '.bloco-meta',
      filter: '.bloco-travado', // concluida e historico: nao se move
      ghostClass: 'opacity-30',
      chosenClass: 'ring-1',
      delay: 200,
      delayOnTouchOnly: true,
      fallbackOnBody: true,
      // forceFallback tira o drag-and-drop nativo do HTML5 do caminho: no
      // toque o Sortable ja usa esta implementacao propria, entao o desktop
      // passa a se comportar igual ao celular em vez de depender do arrasto
      // nativo (que ainda traz imagem-fantasma e selecao de texto no meio).
      forceFallback: true,
      fallbackTolerance: 3,

      onEnd: async (evento) => {
        const metaId = evento.item.dataset.metaId;
        const dia = evento.to.dataset.dia;
        const mesmoLugar =
          evento.from === evento.to && evento.oldIndex === evento.newIndex;
        if (!metaId || !dia || mesmoLugar) return;

        avisarAgenda('Salvando...');
        try {
          const html = await moverMeta(metaId, dia, evento.newIndex);
          // o servidor devolve a semana inteira: cargas, alertas de estouro e
          // contadores voltam corretos sem recarregar a pagina
          grade.innerHTML = html;
          ligarArrastar();
          avisarAgenda('Movido.');
        } catch (e) {
          avisarAgenda('Nao deu para mover — recarregando a semana.', true);
          window.location.reload();
        }
      },
    });
  });
}

document.addEventListener('DOMContentLoaded', ligarArrastar);

// Registra o service worker para o app poder ser instalado na tela inicial.
// So funciona em HTTPS ou localhost — pelo tunel do Cloudflare e HTTPS.
if ('serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js').catch(() => {
      /* sem service worker o app continua funcionando, so nao instala */
    });
  });
}

document.addEventListener('alpine:init', () => {
  Alpine.data('cronometro', (estimado, metaId) => ({
    chave: PREFIXO + metaId,
    segundos: 0,
    rodando: false,
    restaurado: false,
    abrirForm: false,
    minutosGastos: estimado,
    timer: null,

    init() {
      limparAntigos();
      const salvo = ler(this.chave);
      if (salvo && salvo.segundos > 0) {
        this.segundos = salvo.segundos;
        this.minutosGastos = this.emMinutos();
        this.restaurado = true;
      }
    },

    emMinutos() {
      return Math.max(1, Math.round(this.segundos / 60));
    },

    persistir() {
      gravar(this.chave, { segundos: this.segundos, atualizadoEm: Date.now() });
    },

    alternar() {
      this.rodando = !this.rodando;
      this.restaurado = false;

      if (this.rodando) {
        this.timer = setInterval(() => {
          this.segundos += 1;
          this.minutosGastos = this.emMinutos();
          this.persistir();
        }, 1000);
      } else {
        clearInterval(this.timer);
        this.persistir();
      }
    },

    zerar() {
      clearInterval(this.timer);
      this.rodando = false;
      this.restaurado = false;
      this.segundos = 0;
      this.minutosGastos = estimado;
      apagar(this.chave);
    },

    formatado() {
      const m = String(Math.floor(this.segundos / 60)).padStart(2, '0');
      const s = String(this.segundos % 60).padStart(2, '0');
      return `${m}:${s}`;
    },

    destroy() {
      clearInterval(this.timer);
    },
  }));
});
