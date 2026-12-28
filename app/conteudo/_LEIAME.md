# Conteudo de estudo

Um arquivo `.yaml` por assunto: resumo, flashcards e questoes. O app le esta
pasta ao iniciar (`app/services/conteudo.py`); nada daqui vai para o banco.
Fica dentro de `app/` porque o Dockerfile so copia `app` e `seeds`.

## Regras

1. **Fonte oficial.** O conteudo sai do texto da lei ou da resolucao, na
   pagina oficial (Planalto, Senatran, prefeitura). Nao sai de apostila.
2. **Questao original.** Nada copiado de banco de questoes, de curso ou de
   prova anterior. A questao e escrita para este app, a partir da lei.
3. **Toda questao cita a base**: artigo, paragrafo e inciso (`base`) e, quando
   a base e lei, a citacao literal (`trecho`). Em Portugues e Logica, a `base`
   e a regra usada ou o trecho do texto de apoio.
4. **Gabarito nao se inventa.** Se a lei nao responde, a questao nao entra.
5. **Portugues simples**, com acento. Frase curta. Sem juridiques no enunciado.
6. `conferido_em` e a data em que as citacoes foram conferidas contra a fonte.
   So muda depois de rodar a conferencia (abaixo).

## Formato

```yaml
chave: ctb-normas-de-circulacao          # minusculas, numeros e hifen; nao muda depois de publicado
assunto: "Normas gerais de circulacao e conduta (art. 26-67)"   # nome EXATO do assunto no seed
rotulo: "CTB"
fonte:
  nome: "Lei 9.503/1997 (CTB), texto compilado do Planalto"
  url: "https://www.planalto.gov.br/ccivil_03/leis/l9503compilado.htm"   # pode ficar vazio
  conferido_em: "2026-12-24"
aviso: "opcional: o que este conteudo NAO cobre"
textos:                                   # opcional: textos de apoio (interpretacao)
  t1: "..."
resumo:
  - titulo: "..."
    pontos:
      - texto: "..."
        base: "art. 29, I"                # opcional no resumo
flashcards:
  - id: c01
    frente: "pergunta"
    verso: "resposta"
    base: "CTB, art. 29, II"
questoes:
  - id: q01
    texto: t1                             # opcional: chave de `textos`
    enunciado: "..."
    alternativas: ["...", "...", "...", "...", "..."]   # 4 ou 5, todas diferentes
    correta: C                            # letra da alternativa certa, na ordem do arquivo (A-D se forem 4)
    base: "CTB, art. 61, § 1º, I, b"
    trecho: "citacao literal da lei"      # obrigatorio quando a base e lei
    explicacao: "por que a certa e certa"
    comentarios: ["...", "...", "...", "...", "..."]    # o porque de CADA alternativa, na ordem do arquivo
    conferido: false                      # opcional: mostra "A conferir" na correcao
    motivo: "por que falta conferir"      # opcional, junto de `conferido: false`
    pegadinhas: [numero, orgao, null, conceito, null]   # opcional: o que foi trocado em cada errada
    dica: "pista para antes de responder" # opcional
    macete: "frase para decorar"          # opcional
```

**Pegadinha, dica e macete.** Os tres campos sao opcionais; sem eles a tela nao muda.

- `pegadinhas` tem um item por alternativa, na ordem do arquivo. Na certa, `null`, e tambem
  onde nenhum tipo cabe. Os tipos e o nome de cada um na tela: `verbo` (Verbo trocado),
  `numero` (Número ou prazo trocado), `orgao` (Órgão trocado), `conceito` (Conceito
  trocado), `lista` (Lista mexida) e `palavra` (Palavra que fecha). Tipo desconhecido,
  lista de outro tamanho ou tipo na certa faz o app recusar o arquivo. O tipo aparece na
  correcao e entra na soma "O que mais te derruba" (`app/services/pegadinhas.py`), no
  resultado do quiz e em Desempenho. A soma le as respostas ja gravadas: questao que ganha
  o campo depois passa a contar sozinha.
- `dica` abre no botao "Ver dica", antes de responder, e some depois. Nao pode entregar a
  resposta nem citar letra ou posicao de alternativa.
- `macete` aparece no quadro "Para decorar", so depois de responder.

**Comentario por alternativa.** Toda questao explica cada alternativa: na errada, qual
detalhe foi trocado; na certa, o que a confirma. Vai em `comentarios`, na propria questao,
ou em `comentarios/<chave>.json`, quando o arquivo da questao e gerado ou e antigo. O JSON
guarda a impressao digital das alternativas: quem muda uma alternativa e esquece o
comentario recebe erro no boot, e nao um comentario trocado na tela. Comentario nao cita
letra ("a letra B"), porque o quiz embaralha as alternativas.

`tema` (opcional, no topo do arquivo) escolhe o cenario do quiz; sem ele, vale o `rotulo` e
as palavras do nome. Lista em `app/services/temas.py`.

O mini-simulado sorteia 10 questoes e embaralha as alternativas a cada
tentativa; por isso o assunto precisa de pelo menos 10 questoes, e nenhuma
alternativa pode dizer "a alternativa anterior" ou "todas as anteriores".

`id` de cartao e de questao nao muda depois de publicado: o progresso do
usuario aponta para `<chave>/<id>`. Para retirar uma questao, apague-a; o
historico de provas antigas simplesmente deixa de mostra-la.

## Conteudo de pacote (`pacote-*.yaml`)

Gerado por `scripts/importar_pacote.py` a partir do pacote da pagina de estudos; nao se
edita a mao. Campos a mais:

```yaml
origem: pacote                 # dispensa `trecho`, exige `aviso`
nome: "titulo que aparece na tela"
assunto: "assunto principal do seed"
tambem: ["outros assuntos do seed que o arquivo cobre"]
```

As regras 1, 2 e 4 valem igual. A 3 vale pela metade: toda questao cita a `base`, mas sem
`trecho`, porque o pacote nao traz a citacao literal e ela nao se inventa. Quem quiser
promover um assunto de pacote a conteudo conferido escreve o arquivo proprio, com `trecho`
e fonte em `tests/fontes/`.

## Simulados completos (`app/simulados/*.yaml`)

O mesmo importador gera, do campo `simulados` do pacote, um arquivo por prova em
`app/simulados/`. Tambem nao se edita a mao. La as alternativas NAO sao reordenadas (prova
tem ordem fixa), o gabarito e a letra do pacote e cada questao traz `materia` (a da regra de
aprovacao), `assunto` (id do pacote: `pt1` aponta para `pacote-pt1` daqui) e `conferido`.
`pegadinhas` e `macete` valem como no quiz; na prova, a `dica` (que as provas antigas usam
como conselho de correcao) e o `macete` so aparecem na correcao, nunca durante a prova.
Quem le e valida e `app/services/simulado.py`; `tests/test_simulado.py` confere que todo
`assunto` citado tem arquivo `pacote-*.yaml` nesta pasta.

## Conferencia

```
python scripts/conferir_conteudo.py app/conteudo/<arquivo>.yaml <pagina-baixada.htm>
```

Verifica que cada `trecho` esta literalmente na fonte e dentro do artigo
citado (`art. 24-A`), da Base citada (`Base IX`, no Acordo Ortografico) ou do
item citado (`item 11.9.1`, em manual com itens numerados). Fonte em PDF passa
antes por `pdftotext -layout arquivo.pdf arquivo.txt`; a conferencia le o .txt.
`tests/test_conteudo.py` repete a conferencia contra os trechos guardados em
`tests/fontes/` e refaz o gabarito: tabela-verdade em logica, a conta em
problemas e porcentagem, a palavra no texto do Acordo em ortografia, a pena
relida no artigo em infracoes, a frase remontada pela regra em pontuacao.

Para entrar um assunto novo:

1. baixe a pagina oficial e escreva o arquivo a partir dela;
2. rode a conferencia; so entao preencha `conferido_em`;
3. guarde o trecho usado em `tests/fontes/` e ligue a chave a ele em
   `FONTE_DE` (`tests/test_conteudo.py`). Conteudo de rotulo `CTB` sem fonte
   guardada faz o teste falhar;
4. questao de logica, de conta ou de pena de infracao entra com a sua prova
   no teste. Um `trecho` nao pode atravessar uma anotacao da pagina do
   Planalto ("(Redacao dada pela Lei ...)", "(Incluido ...)"): cite so o texto
   da lei, de um lado ou do outro da anotacao.

## O que a conferencia NAO garante

Ela pega citacao inventada, artigo trocado e lei alterada. Nao pega enunciado
ambiguo nem alternativa "errada" que tambem possa ser defendida. Isso e
leitura humana: se uma questao parecer errada, confira o `trecho` e corrija o
arquivo.

## Quiz pelo banco

O mesmo formato, em JSON, tambem pode chegar pela tabela `quiz_pacotes`, sem publicar o
app: uma linha por assunto (`tipo` = `assunto`) ou por prova (`tipo` = `simulado`, no
formato de `app/simulados/*.yaml`). Aparece em ate 10 segundos. As exigencias sao maiores,
porque ninguem revisa a linha num pull request: comentario em toda alternativa, `origem:
pacote`, `aviso`, nada de HTML nem link fora de `fonte.url`. Linha com defeito fica de fora
e a tela Estudo diz qual.

```
python -m scripts.quiz_pacote conferir pacote.json
python -m scripts.quiz_pacote sql pacote.json      # comando para o editor do Supabase
python -m scripts.quiz_pacote gravar pacote.json   # direto no banco do .env
```
