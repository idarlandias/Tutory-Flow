// Service worker minimo: existe so para o Android considerar o app instalavel.
//
// De proposito NAO faz cache: os dados vem todos do servidor no PC e uma copia
// velha de tela mostraria metas erradas. Se o app ficar offline, o navegador
// mostra o erro de rede normal — que e a verdade: sem o PC ligado, nao ha app.

self.addEventListener('install', () => self.skipWaiting());

self.addEventListener('activate', (evento) => {
  evento.waitUntil(self.clients.claim());
});

self.addEventListener('fetch', (evento) => {
  evento.respondWith(fetch(evento.request));
});
