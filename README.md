# Tutory-Flow

![Tutory-Flow - tela de apostas](assets/capa.png)


Organizador pessoal de estudos para concursos: gera um plano a partir do edital e do
tempo que voce realmente tem, entrega metas diarias com cronometro, registra acertos,
agenda ciclos de revisao e reorganiza a semana com um clique quando voce atrasa.

Uso pessoal, single-user. **No ar em Cloud Run + Neon Postgres**, com as instancias
locais apontando para o mesmo banco — uma verdade so, tres portas de entrada:

| Entrada | Endereco | Senha |
|---|---|---|
| Link (celular, qualquer lugar) | `tutory-flow-…run.app` | sim |
| Atalho da area de trabalho | abre o mesmo link em janela de app | sim |

O PC nao roda mais servidor nenhum: sobrou so a tarefa de backup das 22h. O atalho
virou um lancador do link da nuvem. A instancia local e o tunel Cloudflare foram
aposentados — os dois liam o mesmo banco e custavam um processo ligado o tempo todo.

## Stack

| Camada | Tecnologia |
|---|---|
| Back-end | FastAPI + SQLAlchemy 2 |
| Banco | Postgres (Neon) na nuvem · SQLite em arquivo no modo local |
| Front | Jinja2 + HTMX + Alpine.js + Tailwind (CDN) — sem build step |
| Graficos | Chart.js |
| Agendador | APScheduler (lembrete diario de lei seca) |
| Deploy | Docker Compose, porta 8600 |

## Rodando

### Local (venv)

```bash
python -m venv .venv && .venv/Scripts/pip install -r requirements.txt
```

```bash
cp .env.example .env && .venv/Scripts/python -m uvicorn app.main:app --reload --port 8600
```

### Docker

```bash
cp .env.example .env && docker compose up -d
```

Abra <http://localhost:8600>. Na primeira execucao os editais em `seeds/*.yaml` sao
importados automaticamente e voce cai na tela de criacao de plano.

## Testes

```bash
.venv/Scripts/python -m pytest -q
```

81 testes cobrindo os tres motores (geracao do plano, ciclos de revisao,
replanejamento) e um smoke de ponta a ponta pela API.

## Como funciona

### 1. Geracao do plano (`app/services/planner.py`)

Cada assunto vira blocos de teoria de ate 60 min + um bloco de exercicio de 45 min.
As disciplinas sao intercaladas pela regra do menor custo acumulado (`consumo / peso`):
uma disciplina peso 2 aparece com o dobro da frequencia de uma peso 1, sem virar um
bloco macico da mesma materia. Os blocos entao sao encaixados dia a dia respeitando os
minutos disponiveis em cada dia da semana, ate a data da prova.

Se o edital nao tiver data de prova futura, o plano usa um horizonte de 180 dias e a
tela Hoje avisa que a data precisa ser atualizada no YAML.

### 2. Ciclos de revisao (`app/services/revisao.py`)

Ao concluir uma meta de teoria ou exercicio, tres revisoes sao agendadas. O intervalo
se adapta ao que voce registrou:

| Taxa de acerto | Intervalos |
|---|---|
| < 60% | D+1, D+4, D+12 |
| 60–85% ou sem questoes | D+1, D+7, D+30 |
| >= 85% | D+2, D+10, D+40 |

A revisao procura o primeiro dia com folga numa janela de 7 dias; se nao houver, cai
no dia alvo mesmo assim e a agenda marca o dia em amarelo (acima da capacidade).

### 3. Replanejamento (`app/services/scheduler.py`)

O botao **Replanejar** pega todas as metas pendentes (atrasadas e futuras), preserva a
ordem pedagogica e redistribui a partir de hoje respeitando a capacidade diaria. Metas
ja concluidas nunca sao movidas. Se sobrar coisa que nao cabe ate a prova, o aviso diz
quantas — sinal de reduzir escopo ou aumentar as horas.

### 4. Cronometro persistente (`app/static/app.js`)

O tempo decorrido vai para o `localStorage` a cada segundo, entao fechar a aba (ou o
Android matar a pagina em segundo plano) nao perde a contagem. Ao reabrir, o cronometro
volta **pausado** no tempo em que parou, marcado como "tempo retomado" — contar as horas
em que a aba esteve fechada daria numeros absurdos. Contagens com mais de 24h sao
descartadas, e concluir ou pular a meta limpa a chave.

### 5. Painel da tela Hoje (`app/services/stats.py`)

A faixa de KPIs traz seis numeros: minutos de hoje, sequencia de dias seguidos
estudando, carga da semana contra a meta configurada, taxa de acerto, cobertura do
edital ponderada por pontos e a projecao (ou a contagem regressiva, quando ha data de
prova). A coluna lateral mostra a carga dos proximos dias e **Pontos a conquistar** —
disciplinas ordenadas por `pontos x (1 - cobertura)`, ou seja, onde a prova mais paga e
voce ainda nao estudou. Uma disciplina de 40 pontos zerada aparece antes de uma de 5
pontos com desempenho ruim.

A faixa se recarrega sozinha a cada meta concluida: a resposta do `POST /metas/{id}/...`
traz o cabecalho `HX-Trigger: metaConcluida` e o bloco escuta esse evento. O gatilho fica
no servidor de proposito — um `hx-on` no formulario e destruido pelo swap antes de rodar.

### 5.1 Visual (`app/templates/base.html`, `app/static/style.css`)

A identidade visual mora em dois lugares, e so neles:

- **`tailwind.config` em `base.html`**: a fonte (Plus Jakarta Sans) e os tons de
  fundo (`slate`, puxado para o azul-marinho) e de destaque (`sky`). Como os
  templates usam as classes do Tailwind, mudar um tom ali muda o app inteiro.
- **`style.css`**: o `@font-face`, os gradientes dos cartoes de destaque, o anel
  do dia e o tema claro, que continua sendo um remapeamento das classes escuras
  (`tests/test_tema.py` cobra que toda cor nova tenha par no claro).
  No claro, os acentos (azul, verde, ambar, vermelho) mantem o matiz e descem para o tom
  700/800, o cinza de legenda e mais escuro e botao de cor cheia tem sempre texto branco:
  todo texto passa de 4.5:1 (o mesmo teste faz a conta do contraste).

A fonte vai junto com o app, em `app/static/fonts/` (arquivo unico, variavel,
27 KB; licenca SIL OFL no mesmo diretorio). Nada e pedido a servidor de fonte de
terceiro.

Regras de cor que as telas seguem:

- barra de progresso e anel sao sempre azuis: e quantidade. A cor da disciplina
  fica na bolinha ou na tarja, sempre com o nome escrito ao lado;
- verde, ambar e vermelho sao estado (feito, atencao, atraso) e vem com icone e
  palavra — nunca so a cor.

No celular a tela Hoje segue esta ordem: anel do dia com a contagem das provas,
"Estude agora", o atraso e os flashcards que vencem, a lista de metas e, por
fim, onde voce esta na trilha e a semana. A barra de baixo tem Hoje, Trilha,
Estudo, Erros e Concursos; a Agenda fica na barra de cima.


**Acentos na tela (`app/services/acentos.py`, filtro `|pt`).** O banco e os seeds guardam os
nomes sem acento ("Infracoes de transito") e eles nao podem ser renomeados: o progresso de
um plano para o outro e casado pelo nome. O acento entra so na hora de mostrar:

```
{{ assunto.nome|pt }}   ->   Infrações de trânsito
```

- Use `|pt` em todo nome que vem do banco ou dos seeds e aparece como texto. Nunca em
  `value=`, `href=`, `name=` ou atributo HTMX/Alpine (ha teste que barra).
- Texto fixo de template e mensagem do Python sao escritos ja com acento.
- O filtro so troca palavra de leitura unica (sufixos -cao/-coes/-ao/-oes e um dicionario).
  "e"/"é", "esta"/"está", "tem"/"têm", "as"/"às" dependem da frase e ficam como estao: em
  texto longo vindo dos seeds (descricao de evento do cronograma) ainda pode faltar um "é".
- Valor gravado nao muda: motivo do erro e titulo de revisao continuam sem acento no banco.

**Base visual nova** (`visual_base.html`, `partials/quiz.html`, `app/static/visual.css`,
`cena.js`, `quiz.js`). Estudo, assunto, quiz, resultado e simulados usam esta base; as
outras telas seguem na `base.html` ate serem convertidas. Ela nao usa Tailwind nem CDN de
estilo. Cada materia tem um **tema** (`app/services/temas.py`): cor do topo, icone e um
cenario 3D de dia e de noite, conforme o tema claro ou escuro. As imagens
(`app/static/cenas/`, 1,5 MB no total, cerca de 60 KB por tela) saem dos modelos em
`assets/cenas/`. `cena.js` da profundidade ao cenario com WebGL quando o celular inclina; em
aparelho fraco, com economia de dados ou com "reduzir movimento" ligado, fica a imagem parada.
`quiz.js` troca de questao sem recarregar; sem JavaScript, tudo funciona com formularios e links.

**Quiz na tela Hoje.** O cartao do topo leva, nesta ordem, ao quiz que ficou pela metade, ao
do assunto do dia, ao que chegou agora ou ao proximo da fila (`app/services/quiz.py`).

### 6. Agenda da semana

Os sete dias aparecem lado a lado (uma coluna por dia em telas largas, empilhados no
celular), com a carga de cada dia em amarelo quando passa da capacidade configurada.
Abaixo, duas leituras da semana: **distribuicao por disciplina** — que mostra na pratica
o rodizio por peso funcionando — e **tipo de estudo**, a divisao entre teoria, exercicio,
revisao e lei seca.

**Arrastar e soltar:** blocos podem ser movidos entre dias e reordenados dentro do dia.
No celular, segure 200ms antes de arrastar (sem isso, rolar a tela viraria arrasto). Cada
solta grava via `POST /metas/{id}/mover` e o servidor devolve a semana inteira redesenhada,
entao cargas, alerta de estouro e contadores voltam certos sem recarregar a pagina.

Metas ja concluidas ou puladas nao se movem — o historico fica onde aconteceu. Mover nao
valida capacidade de proposito: se voce arrastou para la, e porque quis; o dia que estourar
fica em ambar, e o **Replanejar** continua disponivel para arrumar tudo de uma vez.

### 7. Desempenho (`app/services/stats.py`)

Taxa de acerto por disciplina e por assunto, cobertura do edital (assuntos com teoria
concluida), minutos por tipo de estudo, serie diaria dos ultimos 30 dias e projecao de
pontos na prova (`pontos da disciplina x taxa de acerto`) comparada com a nota minima.

### 8. Botao Ouvir (`app/static/ouvir.js`)

Le em voz alta com a voz do proprio navegador (`speechSynthesis`), em pt-BR:
nao chama API e nao custa nada. O contrato e um atributo — qualquer
`<button type="button" data-ouvir="#seletor">` le o texto do elemento
apontado; clicar de novo para, clicar em outro troca. Hoje esta em cada bloco
do resumo, na frente e no verso do flashcard e em cada comentario do gabarito
do mini-simulado. As macros de `partials/ouvir.html` padronizam o botao e o
controle de velocidade (0,8x a 1,5x, guardada no aparelho).

- Antes de falar o texto e normalizado: "art. 165" vira "artigo 165", "§ 1º"
  vira "paragrafo primeiro", "CTB" vira "Codigo de Transito Brasileiro" etc.
  A funcao e pura (`window.TutoryOuvir.normalizar`) e `tests/test_ouvir.py` a
  roda pelo `node`; sem `node` no PATH esses dois testes sao pulados.
- Texto longo e falado frase a frase: o Chrome corta a fala comprida.
- Navegador sem voz: os botoes somem (classe `sem-voz`, em `style.css`).
- A qualidade da voz depende do aparelho. Se nao houver voz pt-BR instalada,
  o navegador le com a que tiver.

### 9. Mapa das provas (`/mapa`, menu Mais)

Linha do tempo dos editais (o que passou fica apagado, o proximo destacado,
com os dias que faltam), o minimo por materia de cada prova, como IDIB e
Consulpam cobram, as seis trocas de palavra e os dois checklists. Os dados
ficam em `app/dados/mapa_das_provas.yaml`, lido uma vez por
`app/services/mapa.py`.

O arquivo e gerado a partir do pacote da pagina de estudos, que nao entra no
repositorio (tem links do Drive):

```bash
.venv/Scripts/python -m scripts.importar_mapa caminho/para/conteudo.json
```

O script so leva datas, bancas e o cabecalho das provas, e para se achar um
link no que vai gravar. As frases de exemplo das seis trocas vem marcadas
como nao conferidas com a lei, e a tela avisa.

### Matematica na mao (`app/exatas`, `/exatas`)

Contas geradas por codigo, sem API: a mesma semente da sempre a mesma conta, em
fracao exata, com cinco alternativas em que cada errada nasce de um erro comum.

- `nucleo.py`: numero exato, passo, alternativa, atalho e o sorteio.
- `barra.py`, `circulos.py`, `casos.py`, `contagens.py`: um arquivo por desenho.
- `catalogo.py`: as 20 habilidades, em que ordem e para qual prova.
- `app/services/exatas.py`: a ajuda some em cinco degraus e volta quando a pessoa
  tropeca. Dominar e acertar 4 das 5 ultimas "como na prova"; volta em 7 dias.
- `tests/test_exatas_contas.py`: refaz cada conta so pelo enunciado, por outro
  caminho. Habilidade nova so entra com o seu juiz la.

## Editais disponiveis

| Arquivo | Edital | Data da prova |
|---|---|---|
| `seeds/pprn-2026.yaml` | PPRN — Policial Penal RN (Instituto Avalia) | 13/09/2026 (realizada) |
| `seeds/consulpam-2026-transito.yaml` | Consulpam — Agente de Transito (Morada Nova / Alto Santo) | a definir |
| `seeds/consulpam-2026-guarda.yaml` | Consulpam — Guarda Municipal (Morada Nova / Alto Santo) | a definir |

Os pesos e quantitativos do PPRN vem do edital 002/2026. **Os dois arquivos da
Consulpam sao estimativa** montada a partir do perfil de provas municipais do Ceara e
dos topicos de alta incidencia do vault — confira o edital quando sair e ajuste
`peso`, `questoes` e `pontos`.

`data_prova` em branco e valido: o plano usa horizonte de 180 dias e a tela Hoje avisa
que a data precisa ser preenchida. Assim da pra comecar a estudar antes do edital sair.

## Cadastrando outro concurso

Todo o trabalho repetivel virou comando em `scripts/concurso.py`. O que **nao** e
automatico — e nao da para prometer que seja — e escrever o YAML: ler um edital
exige julgamento, e um seed gerado por extracao automatica parece certo e esta
errado, que e o pior resultado possivel aqui. Depois que o YAML existe, o resto
e um comando.

### 1. Copie o modelo

```bash
cp seeds/_MODELO.yaml seeds/banca-2027-cargo-cidade.yaml
```

`_MODELO.yaml` esta comentado item a item e e ignorado no boot — arquivos
comecados com `_` nao viram edital.

### 2. Preencha lendo o edital

A regra que vale mais que todas: **separe o que voce leu do que voce supos**, e
escreva a suposicao em comentario ao lado do numero. As disciplinas tem que
somar exatamente `total_questoes` e `total_pontos`.

O bloco `cronograma` copia o anexo de atividades item a item. O campo `acao`
separa o que exige algo de voce do que e so divulgacao — e ele que decide quais
prazos ficam vermelhos. O `checklist` de cada evento vira providencias
marcaveis na aba Cronograma.

Os campos `incidencia`, `provas` e `tendencia` so existem se voce tiver contado
provas anteriores (veja `analise/README.md`). Sem contagem, deixe de fora: selo
vazio e honesto, selo chutado nao.

### 3. Importe, gere o plano e confira

```bash
python scripts/concurso.py importar seeds/banca-2027-cargo-cidade.yaml
python scripts/concurso.py plano --edital "Cidade" --nome "Reta final" \
    --inicio 2027-01-10 --limite 2027-03-10 --semana 180,180,180,180,180,240,120
python scripts/concurso.py conferir
```

`--semana` sao os minutos de cada dia, de segunda a domingo. Se algum bloco nao
couber na janela, o comando diz quantos e quais — nao entrega plano pela metade
em silencio. `--limite` reserva os ultimos dias antes da prova para revisao;
sem ele o plano vai ate a data da prova.

`conferir` checa o que ja deu errado de verdade aqui: totais que nao fecham,
incidencias que nao somam 100%, itens do cronograma fora de sequencia e assunto
do edital sem meta no plano.

### Comandos

| comando | o que faz |
|---|---|
| `listar` | editais, planos, quantas metas e quantas ja mexidas |
| `importar <arquivo>` | le o YAML para o banco, preservando o checklist marcado |
| `plano` | gera o plano de estudo e avisa o que nao coube |
| `conferir` | valida os seeds e a cobertura do plano |

### Duas protecoes que valem saber

**`importar` nao apaga o que voce marcou.** Reimportar recria o edital inteiro,
mas o progresso do checklist e salvo e reaplicado, chaveado pelo titulo do item.
Mudar o titulo de uma providencia ja marcada perde aquela marcacao — e o unico
jeito de perder progresso por ali.

**`plano` se recusa a apagar historico.** Se o plano atual tiver metas
concluidas ou puladas, o comando para e explica, em vez de refazer por cima.
Use `--forcar` so quando for mesmo essa a intencao.

## Gerenciando planos

A aba **Planos** lista tudo que voce ja criou. So um fica ativo por vez; criar um novo
arquiva o anterior com o historico intacto. Da para **ativar** um arquivado (retoma de
onde parou) ou **excluir** — excluir leva as metas junto e nao da para desfazer, por isso
o plano ativo nunca pode ser excluido direto: ative outro antes.

Logo apos criar, a tela Hoje confirma com um aviso verde dizendo quantas metas foram
geradas e em que periodo. Sem esse aviso a tela ficava identica a de antes e parecia que
a criacao tinha falhado.

### Ordem de estudo: rodizio ou trilha

Ao criar o plano voce escolhe a ordem (`app/services/planner.py`):

- **Rodizio** (padrao): intercala as disciplinas pelo peso. Um pouco de cada toda semana.
- **Trilha**: uma disciplina por vez, na ordem em que estao no edital. Serve a quem tem
  menos tempo do que materia — o que nao couber e o fim da lista, e nao um pedaco de cada
  disciplina. Disciplinas cujo nome comeca com `Minimo` ou `Paralelo` ficam fora dessa
  fila e correm em paralelo, com cota fixa: 1h por semana para cada ponto de `peso`
  (`Minimo - Informatica` com peso 1 = 1h; `Paralelo - Lingua Portuguesa` com peso 3 = 3h).
  Somadas, nao passam de 60% da materia nova da semana. Serve para nao zerar disciplina
  eliminatoria. Desmarcando a cota semanal, elas vao para o fim.

No terminal: `scripts/concurso.py plano ... --ordem trilha [--sem-minimo] [--revisao enxuta]`.

### Revisoes: completas ou enxutas

As revisoes nascem a cada meta concluida e disputam o mesmo tempo do dia. Ao criar o plano
voce escolhe quanto elas pesam:

- **Completas** (padrao): tres revisoes (D+1, D+7, D+30) para cada bloco concluido.
- **Enxutas**: so o bloco de exercicio gera revisao, ou seja, tres revisoes por assunto.

Simulacao dia a dia do edital da trilha, do zero, a 3h por dia por 79 dias (cerca de 220h).
Assuntos com a teoria fechada ate a vespera da primeira prova:

| Revisoes | Tempo em revisao | Materia nova | CTB | Direito comum | Resolucoes | Portugues | Logica |
|---|---|---|---|---|---|---|---|
| Completas | 114h (51%) | 90h | 9 de 20 | 0 de 7 | 0 de 21 | 6 de 18 | 6 de 11 |
| Enxutas | 45h (20%) | 160h | 20 de 20 | 6 de 7 | 0 de 21 | 11 de 18 | 9 de 11 |

Nos dois casos Resolucoes, Guarda e o resto do Direito, as ultimas da fila, nao entram. Na
trilha desse edital, Portugues (3h por semana) e Logica (2h) correm em paralelo por serem
ponto fraco de quem vai fazer a prova e eliminatorias em Itaitinga; mudar a cota e mudar o
`peso` no seed.

A fila principal e: 1. CTB, 2. os 7 assuntos de Direito que caem nas tres provas,
3. Resolucoes, 4. Guarda, 5. o resto do Direito. O Direito comum subiu porque cada hora
nele vale para as tres provas. O preco: com as Resolucoes em 2o lugar cabiam 9 das 21
resolucoes (e nenhum Direito); agora cabem 6 dos 7 de Direito e nenhuma resolucao. Trocar
de volta e trocar a ordem das disciplinas no seed.

A escolha fica guardada no plano (tabela `opcoes_plano`) porque vale a cada meta concluida,
nao so na criacao.

**Lugar guardado para as revisoes.** Plano criado com essa escolha ja reserva, nos dias
futuros, o tempo das revisoes que cada bloco vai gerar (`guardar_lugar_das_revisoes` em
`app/services/planner.py`; o replanejamento faz o mesmo). Consequencias:

- quem estuda exatamente o combinado nao aparece em atraso (antes a revisao chegava por cima
  de um dia ja cheio de materia nova, e a simulacao acima pedia de 10 a 21 replanejamentos);
- a conta de "assuntos que nao cabem ate a prova" da tela Trilha passa a incluir as revisoes;
- na Agenda, dia futuro aparece com menos minutos que a sua capacidade: o resto e o lugar das
  revisoes, que so viram meta quando o bloco de origem e concluido;
- a cota semanal das disciplinas paralelas e medida sobre a materia nova que cabe na semana,
  e nao sobre a semana inteira (`CARGA_DE_REVISAO`).

Plano antigo, sem linha em `opcoes_plano`, segue como era: revisoes completas e nenhum lugar
guardado. No terminal o mesmo vale para `plano` sem `--revisao`. `tests/test_ritmo.py` estuda
o plano dia a dia com as regras do app e cobra tudo isso.

### Trocar de plano sem perder o estudo

Com **Trazer o que ja estudei** marcado, o plano novo recebe uma copia do historico do
plano ativo (`app/services/migracao.py`): metas concluidas com tempo e acertos, revisoes
ja agendadas e o caderno de erros. O par e achado pelo **nome do assunto**; assunto que so
existe no plano antigo fica guardado la, e a tela avisa quantos foram. O plano antigo nao
e alterado.

## Trilha e Concursos

- **Trilha** (`/trilha`, `app/services/trilha.py`): cada disciplina e uma etapa, com os
  assuntos e o estado de cada um. *Dominado* exige teoria concluida **e** pelo menos 10
  questoes registradas no assunto com 80% de acerto; quem so leu fica em *Falta treinar*,
  e quem treinou abaixo de 80% fica em *Reforcar*. Onde ha mini-simulado no app, quem
  decide e o ultimo entregue (secao Estudo, abaixo). Assunto que nao cabe ate a prova
  aparece como *fora do prazo*.
- **Concursos** (`/concursos`, `app/services/concursos.py`): um cartao por prova com
  contagem regressiva, vagas, salario, estrutura e nota minima por disciplina; os proximos
  prazos dos cronogramas; e o que e materia comum ou exclusiva de cada banca. Os dados
  do cartao vem do bloco `ficha:` do seed (tabela `fichas_concurso`, criada sozinha no
  boot). O comum x exclusivo vem das etiquetas `[J+T+G]` no comeco de `material_nota`
  dos assuntos da trilha.

No celular, as cinco telas do dia a dia (Hoje, Trilha, Agenda, Erros, Concursos) ficam
numa barra fixa embaixo.

## Estudo: resumo, flashcards e mini-simulado

`/estudo` traz o conteudo do proprio app para os assuntos que ja tem arquivo em
`app/conteudo/`. Cada assunto tem tres passos:

1. **Resumo** (`/estudo/<chave>`): blocos curtos, com o artigo ao lado de cada ponto e a
   fonte oficial no rodape, com a data em que foi conferida.
2. **Flashcards** (`/estudo/<chave>/cartoes`): repeticao espacada em caixas. *Errei* traz
   o cartao de volta no mesmo dia; *Dificil* mantem o intervalo; *Acertei* aumenta. Os
   intervalos sao 1, 3, 7, 14 e 30 dias. A tela Hoje avisa quando ha cartao vencido, e
   `/estudo/revisar` junta os vencidos de todos os assuntos.
3. **Quiz** (o mini-simulado): 10 questoes sorteadas, com as alternativas embaralhadas a
   cada tentativa. Tocou, corrigiu: a tela mostra o porque de **cada** alternativa, a base
   legal e a citacao da lei. Por isso a primeira resposta e a que vale. Passa com 80% (8 de
   10). No resultado, *Refazer as que errei* abre uma rodada so com elas (tipo `erros` em
   `provas_estudo`), que treina e nao conta para o dominado. Cada erro vai para o caderno de
   erros com a resposta certa. Aberto a partir de uma meta de exercicio ou de revisao, o
   resultado conclui a meta com um toque.

Na Trilha, onde o assunto tem mini-simulado vale o **ultimo** que foi entregue: 80% ou
mais (com a teoria concluida) e *Dominado*; menos que isso e *Reforcar*. Sem nenhum mini
entregue, continua valendo a regra das questoes registradas, entao o historico trazido
de outro plano nao se perde.

O que mora onde:

- `app/conteudo/*.yaml`: o conteudo (resumo, cartoes, questoes). Vai junto com o codigo e
  nao e copiado para o banco. Formato e regras em `app/conteudo/_LEIAME.md`.
- `app/services/conteudo.py`: le e valida os arquivos. Arquivo fora do formato derruba o
  boot com a mensagem do que esta errado, em vez de publicar gabarito quebrado.
- `app/services/estudo.py`: as caixas dos flashcards e a correcao do mini-simulado.
- Tabelas novas, criadas sozinhas no boot: `cartoes_estudo`, `provas_estudo` e
  `respostas_estudo`. Nenhuma tabela antiga muda. Nao ha chamada a API paga.
- `quiz_pacotes` (criada no boot): quiz que chega **pelo banco**, sem publicar o app. Mesmo
  formato, em JSON, validado por `app/services/pacotes.py` na entrada e a cada leitura. Ver
  `app/conteudo/_LEIAME.md`, "Quiz pelo banco", e `scripts/quiz_pacote.py`. No Postgres, o
  boot liga o Row Level Security nas tabelas do app que estiverem sem ele.

**De onde vem o conteudo.** Do texto oficial da lei, escrito em portugues simples. As
questoes sao originais; nada e copiado de banco de questoes, curso ou prova anterior.
Toda questao cita artigo, paragrafo e inciso. Antes de publicar:

```
python scripts/conferir_conteudo.py app/conteudo/<arquivo>.yaml <pagina-oficial-baixada.htm>
```

O script confirma que cada citacao esta, literalmente, dentro do artigo citado (ou da
Base citada, no Acordo Ortografico; ou do item citado, no Manual de Redacao da Presidencia —
PDF passa antes por `pdftotext -layout`). Os testes (`tests/test_conteudo.py`) nao confiam no
arquivo e refazem o gabarito:

- lei (CTB), Acordo Ortografico e Manual de Redacao: repetem a conferencia contra o trecho
  guardado em `tests/fontes/` ou `app/leis/fontes/`;
- infracoes (CTB, arts. 161 a 255): a gravidade, a multa, a suspensao e a medida
  administrativa de cada alternativa sao relidas no artigo guardado; so a do gabarito pode
  bater com a lei;
- pontuacao: nas questoes "qual frase esta certa", as cinco alternativas sao a mesma frase
  e a certa e remontada pela regra do Manual;
- ortografia e acentuacao: a palavra do gabarito tem de ser exemplo dado pelo proprio
  Acordo, e a grafia das alternativas erradas nao pode existir nele;
- logica: tabela-verdade; problemas, regra de tres, porcentagem, conjuntos numericos e
  estatistica: a conta e refeita e so a alternativa do gabarito fecha (as contas usadas no
  resumo tambem);
- concordancia e regencia: a forma que o Manual manda usar e procurada nas cinco
  alternativas e so pode aparecer na do gabarito; as questoes sobre o que o Manual admite
  (duas formas certas) ficam so com a citacao conferida;
- interpretacao: a base de cada questao existe no texto de apoio.

Assuntos com conteudo escrito aqui, com citacao conferida (23 dos 131 da trilha):

| Assunto | Fonte | Cartoes | Questoes |
|---|---|---|---|
| CTB, arts. 1 a 25 (Sistema Nacional de Transito) | CTB compilado, Planalto | 18 | 20 |
| CTB, arts. 26 a 67 (normas de circulacao e conduta) | CTB compilado, Planalto | 16 | 18 |
| CTB, arts. 161 a 255 (infracoes de transito) | CTB compilado, Planalto | 20 | 20 |
| CTB Anexo II (sinalizacao, gestos e apitos) | Res. Contran 973/2022 e MBST II a VI; gestos: Res. 160/2004 (revogada) | 12 | 12 |
| Portugues: interpretacao de textos | textos escritos para o app | 14 | 15 |
| Portugues: ortografia, acentuacao e crase | Acordo Ortografico (Decreto 6.583/2008), Planalto | 20 | 20 |
| Portugues: pontuacao | Manual de Redacao da Presidencia da Republica, 3a ed. (2018), gov.br | 19 | 16 |
| Portugues: concordancia nominal e verbal | Manual de Redacao da Presidencia, item 11.7 | 20 | 17 |
| Portugues: regencia de nomes e verbos | Manual de Redacao da Presidencia, item 11.8 | 19 | 17 |
| Portugues: termos da oracao, coordenacao e subordinacao | Manual de Redacao da Presidencia, itens 11.1 a 11.4 | 16 | 16 |
| Logica: nocoes de logica | definicoes usuais, provadas nos testes | 14 | 16 |
| Logica: resolucao de problemas | aritmetica, conta refeita nos testes | 15 | 16 |
| Logica: regra de tres simples e porcentagem | aritmetica, conta refeita nos testes | 17 | 16 |
| Logica: conjuntos numericos e operacoes fundamentais | aritmetica, conta refeita nos testes | 17 | 16 |
| Logica: fundamentos de estatistica | aritmetica, conta refeita nos testes | 15 | 16 |
| Direito: Estado, Governo e Administracao Publica | CF e DL 200/1967, Planalto; conceitos de doutrina "a conferir" | 13 | 12 |
| Direito: invalidacao, anulacao, revogacao e prescricao | Lei 9.784/1999, LINDB, Decreto 20.910/1932, Sumula 473 do STF | 12 | 12 |
| Direito: jurisdicao e competencia | CPP e CF, Planalto | 12 | 12 |
| Portugues: coesao, coerencia e progressao tematica | gramatica, questoes originais | 12 | 12 |
| Portugues: formacao de palavras | gramatica, questoes originais | 12 | 12 |
| Portugues: fonologia | gramatica, fonemas recontados nos testes | 12 | 12 |
| Portugues: producao textual | gramatica, questoes originais | 11 | 12 |
| Informatica: nocoes de banco de dados | conceitos usuais, SQL executado nos testes | 12 | 12 |

### Conteudo de pacote (importado da pagina de estudos)

Alem dos 23 acima, `app/conteudo/pacote-*.yaml` traz os 64 assuntos da pagina "Estudo
transito e guarda" (582 questoes, 910 cartoes), gerados por
`scripts/importar_pacote.py conteudo.json`. Com eles, **os 131 assuntos da trilha**
tem conteudo.

O que muda em relacao ao conteudo escrito aqui:

- **nao tem citacao literal** (`trecho`). As questoes citam a fonte e passaram por segunda
  leitura, mas ninguem conferiu o texto contra a lei baixada. Por isso cada arquivo leva
  `origem: pacote` e um `aviso` que aparece na tela do assunto. Nenhum `trecho` foi inventado;
- **um arquivo cobre varios assuntos** do edital (`assunto` + `tambem`). O erro do
  mini-simulado vai para o assunto da meta de onde a prova saiu ou, sem meta, para o primeiro
  que o plano tiver;
- **pode dividir assunto** com o conteudo escrito aqui. Quando os dois existem, a meta abre o
  daqui; o de pacote fica no indice de Estudo, com o titulo proprio (`nome`);
- os 11 assuntos de Jaguaribe (`pacote-j*`) tem **4 alternativas**; os demais, 5;
- o `conteudo.json` nao esta no repositorio (traz links do Drive). Os tres simulados completos
  do pacote viram `app/simulados/*.yaml` (secao abaixo).

### Simulado completo (`/simulado`, `app/services/simulado.py`)

A prova inteira feita dentro do app, com o relogio do edital. As seis provas do pacote moram
em `app/simulados/<id>.yaml`, geradas pelo mesmo `scripts/importar_pacote.py`:

| Arquivo | Prova | Questoes | Alternativas | Tempo | Para passar |
|---|---|---|---|---|---|
| `sim-t` | Itaitinga, agente de transito (IDIB) | 50 | 5 | 4h | 35 de 70 pontos e o minimo em cada materia |
| `sim-g` | Itaitinga, guarda municipal (IDIB) | 50 | 5 | 4h | 35 de 70 pontos e o minimo em cada materia |
| `sim-j` | Jaguaribe, agente de transito (Consulpam) | 40 | 4 | 3h | 50 de 100 pontos e pelo menos 1 acerto em cada grupo |
| `sim-it1` a `sim-it3` | Treino so da materia Itaitinga | 15 | 5 | 30min | 8 de 15 (meta de dominio: 12) |

- **Ordem fixa.** Diferente do mini-simulado, nada e sorteado nem embaralhado: questoes e
  alternativas ficam na ordem da prova. A quebra de linha e o destaque do enunciado sao
  mantidos (`**termo**` no arquivo vira negrito sublinhado na tela).
- **Relogio do servidor.** Tempo usado = (agora - inicio) - pausas. Pausar para o relogio e
  esconde a questao. Fechar o navegador nao para nada: a tentativa fica aberta e e retomada
  em "Continuar a prova". Quando o tempo acaba, a prova e entregue sozinha, no proximo pedido
  ou pelo aviso do navegador, com a hora em que o tempo acabou.
- **Aprovacao.** Precisa do minimo de pontos no total **e** do minimo de acertos em cada
  materia da regra. Em Jaguaribe a regra so tem dois grupos (gerais e especificos); a materia
  original de cada questao fica em `area`.
- **Tela.** `/simulado/<chave>` e a largada, com a regra e um botao; o relogio so liga em
  "Comecar". Marcar fica na questao, "Entregar" passa antes pelo mapa (`?confirma=1`).
- **Gabarito comentado.** Alternativa certa, a marcada, o porque de cada uma, comentario, dica, fonte, botao Ouvir e
  link para o conteudo do assunto (`/estudo/pacote-<assunto>`). As questoes 17, 20, 27, 31 e
  33 do `sim-j` levam o selo "sem segunda conferencia" (`conferido: false`).
- **Caderno de erros.** Questao errada entra quando o assunto dela esta no plano ativo. Em
  branco so entra quando voce mesmo entregou: prova entregue pelo relogio nao despeja no
  caderno o que nem foi lido.
- **Banco.** Tentativas em duas tabelas novas, `simulados_feitos` e `respostas_simulado`
  (`app/models/simulado.py`). Nenhuma tabela existente ganhou coluna: a producao so recebe
  `create_all`.

A tela **Simulados** (`/simulados`) continua servindo para registrar prova feita fora do app;
o simulado feito aqui aparece em Desempenho (quadro "Simulados completos") e em `/api/desempenho`, com a nota por materia; nao entra na taxa de acerto nem na projecao do plano.

Crase: a lei so da a definicao (Base XII do Acordo: preposicao `a` + artigo `a`). Os casos
praticos (horas, "de ... a", nomes de lugar) saem dela pela gramatica usada em prova; essas
questoes nao tem prova automatica, so a citacao conferida.

Concordancia e regencia: so os casos e os verbos que o Manual traz (itens 11.7 e 11.8). Casos
de gramatica que ele nao trata ("e proibido", "meio", "bastante"; verbos como chegar, esquecer,
pagar) nao entram, porque nao ha fonte oficial para citar. Classes de palavras e colocacao
pronominal vem antes na trilha, mas o Manual nao cobre: ficam sem conteudo ate haver fonte.

Pontuacao: a fonte e o Manual de Redacao da Presidencia (itens 10.1, 10.4, 10.5 e 11.9). Ele
nao detalha todos os casos de virgula da gramatica (virgula antes de "e", oracoes deslocadas)
nem trata de reticencias; o resumo avisa isso e nao ensina o que a fonte nao traz. As questoes
de conceito ("as virgulas separam um aposto") valem pela citacao conferida, sem prova automatica.

Infracoes: o resumo cobre os artigos que mais diferenciam uma infracao da outra, nao os 95.
Varios artigos ainda escrevem "apreensao do veiculo" como penalidade, embora o inciso do
art. 256 que a previa tenha sido revogado pela Lei 13.281/2016; as questoes seguem o texto do
artigo citado e o aviso do assunto diz isso.

**O que isso nao garante.** A conferencia pega citacao inventada e artigo trocado. Nao
pega enunciado ambiguo. E a lei muda: se a data de conferencia de um assunto estiver
antiga, rode o script de novo contra a pagina atual. O resumo tambem nao substitui a
leitura da lei nem o seu material; ele e o roteiro e o treino.

### Lei seca (`/lei-seca`, `app/services/lei_seca.py`)

Bloco do dia com 5 a 10 artigos do CTB, em quatro passos: certo ou errado antes de ler, texto
literal com destaques e Ouvir, o mesmo texto com as palavras escondidas, e a caca a um detalhe
trocado. A meta de lei seca da tela Hoje abre o bloco.

- **Fonte**: `app/leis/fontes/`, tirada da pagina compilada do Planalto (arts. 26 a 67, 161 a 255 e
  269 a 279-A). Nada e resumido: juntar os dispositivos devolve o artigo inteiro, e o teste cobra.
  Texto novo entra ali; o que nao esta ali aparece como "nao conferido".
- **Versao alterada** (passos 1 e 4) nasce so de `trocas()`, em `app/leis/texto.py`, e vem rotulada.
- **Nota do artigo**: media dos passos 3 e 4 na ultima rodada; dominado com 80% ou mais.
- **Erro** vira cartao na fila de `/estudo/revisar`: 1, 3, 7, 14 e 30 dias. O cartao e montado do
  texto; se a lei mudar na fonte, o cartao antigo some.
- **Tabela de infracoes** (`/lei-seca/infracoes`): arts. 162 a 255, com coluna para esconder.
- Tabela nova no banco: `lei_seca_tentativas`.

### Sessao do dia, licoes e voltas (`/sessao`, `/licoes`, `/voltas`)

O metodo do app, tirado de pesquisa sobre como se aprende para prova. As fontes, com numero, limite
e endereco, estao em `app/dados/metodo_fontes.yaml` e na tela `/metodo`.

- **Sessao** (`app/services/metodo.py`): voce escolhe 25, 50 ou 90 minutos e o app leva de um passo ao
  outro: o que vence hoje, materia nova e um fechamento misturado de 10 questoes. Materia nova comeca
  pela pergunta (licao, ou quiz e depois so o que faltou). A ordem e a da fila, com no maximo um bloco
  de apoio por sessao.
- **Comece por aqui** (`/licoes`): a licao da vez, o motivo e o que vem depois. A fila e uma so
  (`metodo.fila`): a sessao abre por ela e a tela Hoje diz com o que. Dentro da materia, primeiro o que
  mais vale ponto, pela contagem de `app/dados/o_que_cai.yaml` (`app/services/o_que_cai.py`). Contou
  mais provas? Mude os numeros la, e a ordem e o motivo mudam juntos.
- **Licao** (`app/licoes/`, `app/services/licoes.py`): um bloco de lei em 3 a 7 ideias. Caso para
  tentar, regra em portugues claro com desenho, letra da lei, a troca da banca, macete quando ha um
  bom, e um mapa que volta com buracos. Formato e regras em `app/licoes/_LEIAME.md`. Entra tambem pelo
  banco (`quiz_pacotes`, tipo `licao`).
- **Voltas** (`app/services/voltas.py`): cada resposta leva um grau de certeza. Errou, volta amanha, e
  o erro dito com certeza passa na frente. Acertou sem certeza, volta em 2 dias. Tres acertos com
  certeza em dias diferentes, aprendida. Nada e marcado para depois da prova.
- **Dose**: os blocos ate a prova se repartem por ponto do edital, com um bloco no minimo por assunto,
  para nenhuma disciplina zerar. Abaixo de 50% a disciplina ganha peso; com 80% e a quota feita, o
  assunto sai da fila. Em `/metodo` da para trocar o plano ativo por um montado assim; o antigo fica
  guardado e nada muda sem a confirmacao na tela.
- Tabelas novas, criadas sozinhas no boot: `voltas`, `respostas_metodo` e `sessoes_metodo`. Nenhuma
  tabela antiga muda. Nao ha chamada a API paga.

## Estrutura

```
app/
  main.py          # FastAPI, lifespan, seed automatico, agendador
  config.py        # settings via .env
  database.py      # engine + sessao SQLite
  models/          # Edital, Disciplina, Assunto, Plano, Meta, Sessao
  schemas/         # pydantic (API JSON)
  routers/         # paginas, planos, metas, desempenho
  services/        # planner, scheduler, revisao, stats, seed, conteudo, estudo
  conteudo/        # resumo, flashcards e questoes por assunto (YAML)
  licoes/          # licoes de lei: caso, regra, desenho e mapa (YAML)
  templates/       # Jinja2 + HTMX
  static/          # cronometro (Alpine) e css
seeds/             # editais em YAML
tests/             # pytest
data/              # tutory.db (gitignored)
```

## Acesso de fora do PC (celular, outro computador)

O app nao vai pro Firebase: o plano Spark (gratuito, sem cartao) so hospeda arquivos
estaticos + Firestore — Cloud Functions e App Hosting exigem o plano Blaze. E SQLite
nao sobrevive em serverless, onde o disco e efemero.

A rota gratuita e **manter o app no PC e abrir um tunel**.

### Passo 1 (obrigatorio): ligar a senha

Sem isso, qualquer pessoa com o link le e escreve seus dados. No `.env`:

```
TUTORY_USUARIO=idarlan
TUTORY_SENHA=uma-senha-longa-aqui
```

Com `TUTORY_SENHA` preenchido, todo request pede HTTP Basic. Vazio, o app roda aberto
(uso local em localhost). Apenas `/health` e `/static/` ficam livres.

### Passo 2a: tunel rapido (sem conta, sem dominio)

```bash
powershell -ExecutionPolicy Bypass -File scripts/tunel-rapido.ps1
```

Sobe o app (se preciso) e publica numa URL `*.trycloudflare.com`. O script se recusa a
abrir o tunel se a senha estiver vazia. A URL e temporaria: muda a cada execucao e cai
quando voce fecha a janela. Bom para usar no celular durante o dia.

### Passo 2b: tunel nomeado + Cloudflare Access (precisa de dominio)

Se voce tiver um dominio no Cloudflare, da pra ter URL fixa e login Google em vez de
senha — o Cloudflare Access e gratuito ate 50 usuarios e voce libera so o seu e-mail:

```bash
cloudflared tunnel login && cloudflared tunnel create tutory-flow
```

Depois aponte o hostname para `http://localhost:8600`, crie uma policy de Access
permitindo apenas `idarlandias@gmail.com` e instale o tunel como servico do Windows
(`cloudflared service install`) para subir junto com o PC.

Limitacao dos dois casos: o PC precisa estar ligado. Para URL 24/7 seria Cloud Run +
Postgres gerenciado — ai entra cartao no GCP e migracao do SQLite.

## Instalar no celular

O app tem manifest e icones proprios, entao da para salvar na tela inicial e abrir sem
barra de navegador. Pelo tunel (HTTPS), no Chrome do Android: menu > **Instalar app**
ou **Adicionar a tela inicial**. No iPhone: Safari > Compartilhar > **Adicionar a Tela
de Inicio**.

Os icones sao gerados por `scripts/gerar_icones.py` (precisa do Pillow, que nao e
dependencia do app). Mude o desenho la e rode o script para regerar os PNGs.

O `sw.js` e um service worker de proposito minimo: passa tudo direto para a rede, sem
cache. Cachear telas aqui mostraria metas desatualizadas, e sem o PC ligado nao existe
app para servir de qualquer jeito.

## Simulados e questoes avulsas

A aba **Simulados** registra o desempenho que acontece fora do plano:

- **Lista avulsa** — resolveu questoes soltas de uma disciplina no Radar, lanca ali.
- **Simulado completo** — um par acertos/total por disciplina. Disciplina em branco fica
  de fora, entao simulado parcial nao vira zero em materia que nao caiu.

Tudo isso entra no painel junto com o que veio das metas: taxa por disciplina, total de
acertos e horas estudadas somam as duas fontes. O historico mostra a variacao em pontos
percentuais entre simulados consecutivos.

## Links dos materiais

A aba **Materiais** lista os assuntos do edital ativo e guarda, para cada um, o link da
aula/PDF e o da lista de questoes. O que for salvo ali vira botao em **todas as metas
daquele assunto**, inclusive nas revisoes futuras.

## Publicar na nuvem (Cloud Run + Neon)

O app roda nos dois mundos sem mudar codigo: SQLite em arquivo no uso local,
Postgres gerenciado na nuvem. Quem decide e `TUTORY_DATABASE_URL` — preenchida, vence
o `TUTORY_DB_PATH`.

1. Crie um projeto Postgres no [Neon](https://neon.tech) (plano free, sem cartao) e
   copie a connection string.
2. Crie `.env.deploy` na raiz (fora do git) com `TUTORY_DATABASE_URL` e `TUTORY_SENHA`.
3. Leve seus dados para la:

```bash
.venv/Scripts/python scripts/migrar_para_postgres.py
```

4. Publique:

```bash
powershell -ExecutionPolicy Bypass -File scripts/deploy-cloudrun.ps1 -Projeto residencia-tech-gcp-508118
```

O servico vai para um projeto que **ja tem faturamento**. Criar um projeto novo esbarra
na cota padrao de 5 projetos faturaveis por conta de faturamento — um servico do Cloud
Run e isolado dentro do projeto, entao conviver com o que ja roda la nao e problema.

O script passa `--project` em todo comando de proposito: `gcloud config set project`
mudaria o projeto padrao da maquina e afetaria seus outros trabalhos no GCP.

O servico sobe com `min-instances=0`: dorme sem uso, nao gasta, e a primeira visita
depois de um tempo parado leva ~3-5s para acordar. Na nuvem a URL e publica, entao
`TUTORY_SENHA` deixa de ser opcional — e a unica barreira.

### Entrar com a conta Google (opcional)

A senha continua valendo. Com tres variaveis a mais no `.env.deploy`, a tela `/entrar`
ganha o botao "Entrar com Google", e so os e-mails da lista entram:

```
TUTORY_GOOGLE_CLIENT_ID=....apps.googleusercontent.com
TUTORY_GOOGLE_CLIENT_SECRET=...
TUTORY_GOOGLE_EMAILS=voce@gmail.com
```

Faltando qualquer uma das tres, o app pede so a senha, como antes. Para criar o id e o
segredo: Google Cloud Console > APIs e servicos > Credenciais > Criar credenciais >
ID do cliente OAuth > Aplicativo da Web. Em "URIs de redirecionamento autorizados"
entra o endereco do app seguido de `/entrar/google/volta` (um por endereco em uso).
Se o console pedir a tela de consentimento, basta o tipo Externo com o seu e-mail
como usuario de teste.

Quem entra, pelo Google ou pela senha, leva um cookie de sessao assinado que dura 30
dias; `/sair` encerra. Tirar um e-mail da lista ou trocar a senha derruba as sessoes
abertas. `TUTORY_SESSAO_SEGREDO` e opcional: vazio, a assinatura deriva da senha e do
segredo do Google. O repositorio e publico, entao e-mail, id e segredo ficam so no
`.env.deploy`. `tests/test_entrar_google.py` cobre o fluxo sem falar com o Google.

### O que estava preso ao SQLite

- `func.date()` nao existe no Postgres. Mas `CAST(x AS DATE)` tambem nao serve no
  SQLite, que nao tem tipo DATE: a afinidade cai em NUMERIC e devolve **2026**, o
  numero do ano. Por isso `stats._DiaDe` compila diferente em cada dialeto.
- Postgres recusa coluna nao agregada fora do `GROUP BY` quando ela nao depende da
  chave agrupada — `por_assunto` precisou incluir `Disciplina.nome`.
- PRAGMA e `check_same_thread` so se aplicam ao SQLite; no Postgres entram
  `pool_pre_ping` e `pool_recycle`, porque o Neon corta conexoes ociosas.

`tests/test_postgres_compat.py` compila o SQL para os dois dialetos sem precisar de um
servidor Postgres de pe.

## Trocar o Neon pelo Supabase (preparado, ainda nao feito)

O app nao muda: Supabase e Postgres, e a conexao continua vindo da
`TUTORY_DATABASE_URL`. O que muda e de onde ela vem. O projeto `tutory-flow` ja
existe no Supabase (sa-east-1), vazio.

1. No painel do Supabase, **Connect > Session pooler**, copie a URL e troque a senha.
   Tem de ser a do *Session pooler* (`postgres.<ref>@aws-N-sa-east-1.pooler.supabase.com:5432`):
   a conexao direta (`db.<ref>.supabase.co`) so responde por IPv6 e o Cloud Run sai
   por IPv4; a porta 6543 (modo transacao) nao aceita prepared statements.
2. Guarde no `.env.deploy`, **sem tirar a do Neon**:

   ```
   TUTORY_SUPABASE_URL=postgresql://postgres.<ref>:<senha>@aws-N-sa-east-1.pooler.supabase.com:5432/postgres
   ```

3. Copie e confira (a origem so e lida):

   ```bash
   .venv/Scripts/python scripts/migrar_para_supabase.py
   .venv/Scripts/python scripts/migrar_para_supabase.py --conferir
   ```

   Copia as 18 tabelas, acerta as sequencias de id, compara as contagens e liga
   Row Level Security em todas. O RLS importa: o Supabase publica o schema `public`
   numa API REST que aceita a chave publica do projeto, e tabela sem RLS fica aberta
   por ela. O app entra como dono das tabelas e nao e afetado.
4. Para virar: troque o valor de `TUTORY_DATABASE_URL` pelo do Supabase, publique com
   `scripts/deploy-cloudrun.ps1` e confira o plano na tela. Nao use o app entre a
   copia e a virada, senao o que for registrado fica so no Neon (rode a copia de novo
   com `--substituir`).
5. Para voltar atras: devolva a URL do Neon ao `.env.deploy` e publique de novo. O Neon
   fica intacto ate voce apagar o projeto de la.

`scripts/migrar_para_postgres.py` (SQLite local para Postgres) e mais antigo e so
conhece 9 das 18 tabelas: nao use para esta troca.

## Voltar a rodar local (plano de fuga)

Se o banco da nuvem sair do ar ou a conta acabar (o backup leva todas as tabelas; copias
feitas antes de 25/12/2026 por este script so tem 9 e perdem regras do plano, anotacoes e erros):

1. restaure um backup do Google Drive (`Backups/Tutory-Flow`) para `data/tutory.db`
2. comente `TUTORY_DATABASE_URL` no `.env`
3. rode `scripts/instalar-servicos.ps1` e troque a `$url` do `abrir-tutory.ps1` por
   `http://127.0.0.1:8601/`

## Subir junto com o Windows (opcional, so no modo local)

```bash
powershell -ExecutionPolicy Bypass -File scripts/instalar-servicos.ps1
```

Registra duas tarefas no logon: a instancia autenticada na 8600 (onde o tunel bate) e a
local sem senha na 8601 (a do atalho). O tunel rapido nao entra: como ele gera uma URL
nova a cada execucao, subir sozinho so criaria um endereco que voce nao conhece — para
tunel fixo, use um tunel nomeado com dominio proprio e `cloudflared service install`.

## Atalho na area de trabalho

```bash
powershell -ExecutionPolicy Bypass -File scripts/criar-atalho.ps1
```

Cria **Tutory-Flow.lnk** com o icone do app. Ele chama `scripts/abrir-tutory.ps1`, que
abre o Chrome ou Edge em modo `--app` no endereco da nuvem: janela limpa, sem barra de
endereco, com icone proprio na barra de tarefas. Nenhum servidor sobe no PC.

As duas instancias compartilham o mesmo `data/tutory.db`. Por isso o SQLite roda em modo
**WAL** com `busy_timeout`: sem isso, gravar pelo celular e pelo desktop ao mesmo tempo
daria "database is locked".

O sinalizador que desliga a autenticacao e `TUTORY_SEM_SENHA=1`, variavel propria porque
no Windows definir `TUTORY_SENHA=""` apaga a variavel em vez de deixa-la vazia — e o app
voltava a ler a senha do `.env`. **Nunca ligue esse sinalizador numa instancia exposta.**

## API JSON

`GET /api/desempenho` devolve resumo, disciplinas, serie diaria e tempo por tipo —
pronto para o bot do Telegram (J.A.R.V.I.S.) consumir sem abrir a interface.

`GET /tarefas/estudo` diz ao bot do Telegram o que estudar agora, as metas de hoje, o
que esta atrasado (com assunto e desde quando), o tempo estudado, o dia e a hora de cada
prova e os proximos prazos do cronograma que exigem acao. So leitura,
fora do login, protegida pela chave `TUTORY_BOT_TOKEN` no cabecalho `X-Tutory-Token`;
sem a chave configurada a rota responde 404. O "agora" segue a mesma regra da tela Hoje.

`POST /tarefas/concluir` (`{"id": 123, "minutos": 45}`) e a unica escrita que essa chave
alcanca: conclui uma meta de hoje ou atrasada do plano ativo, com o tempo. Repetir a
chamada nao registra duas vezes; desfazer, so pelo app.

## Proximas etapas (fora do MVP)

- Agenda com drag-and-drop para reordenar a semana
- Cadernos digitais por disciplina com export PDF/Markdown
- Import do historico do `pprn-study-tracker`
- Notificacao da lei seca via Telegram (hoje so registra no log)

## Escopo e referencias

As funcionalidades foram derivadas da descricao publica da plataforma DSO + Tutory
(metas diarias, ciclos de revisao, replanejamento, painel de desempenho) e reimplementadas
do zero. Nenhum codigo, texto, marca ou ativo de terceiros foi copiado.

## Cobranca diaria no Telegram

Toda manha o app manda uma mensagem curta: metas de hoje, quantas estao
atrasadas e quantos dias faltam para a prova.

```
Tutory — segunda, 26/10
Hoje: 4 metas, 1,5h.
Atrasadas: nenhuma.
Faltam 138 dias para a prova.
```

Por que nao basta o agendador interno: o Cloud Run roda com `min-instances=0`
e o container dorme sem uso, entao o `BackgroundScheduler` do app so dispara
se por acaso houver instancia acordada. Quem garante o disparo e um Cloud
Scheduler batendo em `POST /tarefas/cobranca`, que acorda o container. Os dois
caminhos chamam o mesmo servico e a tabela `cobrancas_enviadas` trava em um
envio por dia, entao a mensagem nunca sai dobrada.

Configurar (uma vez):

1. Peca um bot ao `@BotFather` e guarde o token.
2. Mande qualquer mensagem ao bot e pegue seu `chat_id` em
   `https://api.telegram.org/bot<TOKEN>/getUpdates` → `result[0].message.chat.id`
3. Preencha no `.env.deploy`:
   `TUTORY_TELEGRAM_TOKEN`, `TUTORY_TELEGRAM_CHAT_ID`
   (`TUTORY_CRON_TOKEN` e gerado automaticamente; `TUTORY_COBRANCA_HORA` e 07:00)
4. Suba e agende:

```bash
powershell -ExecutionPolicy Bypass -File scripts/deploy-cloudrun.ps1 -Projeto residencia-tech-gcp-508118
powershell -ExecutionPolicy Bypass -File scripts/cobranca-scheduler.ps1 -Projeto residencia-tech-gcp-508118
```

Testar sem esperar o dia seguinte:

```bash
gcloud scheduler jobs run tutory-cobranca-diaria --project residencia-tech-gcp-508118 --location southamerica-east1
```

Seguranca: `/tarefas/cobranca` fica fora do HTTP Basic, porque o Cloud
Scheduler nao sabe fazer Basic. Quem protege e o segredo no cabecalho
`X-Tutory-Cron` — por cabecalho e nao na URL de proposito, que query string
vaza em log de acesso. Sem `TUTORY_CRON_TOKEN` configurado a rota responde
404: melhor nao existir do que existir aberta.
