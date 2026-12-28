# Lições de lei

Uma lição ensina um bloco de lei em 3 a 7 ideias, nesta ordem: um caso para tentar antes de ler, a regra em português claro com um desenho, a letra da lei com a palavra que a prova cobra em destaque, a troca que a banca faz e, quando há um bom, um macete. No fim vem um mapa. A regra de quando cada coisa volta está em `app/services/voltas.py` e o porquê, em `app/dados/metodo_fontes.yaml`.

Arquivo desta pasta com defeito impede o app de subir. O mesmo formato em JSON entra pelo banco (tabela `quiz_pacotes`, tipo `licao`), sem publicar versão nova: `python -m scripts.quiz_pacote conferir licao.json`.

## Regras que não se negociam

- **Lei em vigor, da fonte oficial.** Artigo do CTB 26 a 67, 161 a 255 e 269 a 279 não se digita: use `artigo` e `onde`, e o app busca o texto. Outra lei vai em `texto`, palavra por palavra, com `base`. Corte se marca com `[...]`.
- **Palavras suas.** PDF de curso serve para saber o que ensinar. Nada dele é copiado, nem frase, nem mapa, nem desenho, e o PDF não entra no repositório.
- **Macete só quando ajuda.** Tem de bater com a lei em vigor, item por item. Sem um bom, deixe o campo fora.
- **Desenho que explica.** Ele vem de dados, e não de imagem. `descricao` é o que o botão Ouvir lê.
- **Segunda conferência.** Alguém (ou outra sessão) responde todas as perguntas sem ver o gabarito, com a lei aberta. Só depois a lição entra.

## Campos

| Campo | O que é |
|---|---|
| `chave`, `nome`, `promessa`, `minutos`, `ordem` | identificação; `minutos` de 4 a 20 |
| `assunto` | nome exato do assunto no edital: é por ele que a sessão acha a lição |
| `rotulo`, `tema` | cor e ícone (`app/services/temas.py`) |
| `fonte` | `nome`, `url` oficial e `conferido_em` (AAAA-MM-DD) |
| `ideias[].tente` | `caso`, `enunciado`, `alternativas`, `correta`, `comentarios` (um por alternativa), `desenho` |
| `ideias[].entenda` | `claro` (até 3 parágrafos de 330 letras), `desenho`, `lei`, `troca`, `macete` |
| `ideias[].perguntas` | 2 a 6; a primeira fecha a lição, as outras voltam nos dias seguintes |
| `mapa` | `centro` e 2 a 6 `ramos`; em cada folha, `**palavra**` é o que some quando o mapa volta |

O título da ideia não aparece na tela do caso: ele entrega a resposta.

## Desenhos

| `tipo` | Para quê |
|---|---|
| `cruzamento` | quem passa: `forma` cruz, rotatoria, rodovia ou lote; `veiculos` com `em` (sul, norte, leste, oeste, dentro), `nome` e `estado` (passa, espera) |
| `pista` | ultrapassar, faixa, lateral: `linha`, `sentidos`, `lateral`; `veiculos` com `faixa`, `pos`, `vira`, `rumo` |
| `placas` | limites de velocidade |
| `regua` | número que muda a consequência (até 20%, até 50%) |
| `compara` | duas ou três coisas que se confundem |
| `ordem` | passos ou lista em que a ordem importa |
| `numero` | um número só |
