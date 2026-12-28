# Lições de Português que entram pelo banco

Formato em `app/licoes/_LEIAME.md`, seção "Lições de Português". O app não lê esta pasta: a lição só aparece depois de gravada na tabela `quiz_pacotes`.

**Publique esta versão do app antes de gravar.** A versão anterior não conhece `materia: portugues` nem os desenhos `texto`, `frase`, `soma` e `decisao`, e deixaria as lições de fora.

    for f in pacotes/licoes-portugues/*.json; do python -m scripts.quiz_pacote conferir "$f" || break; done
    for f in pacotes/licoes-portugues/*.json; do python -m scripts.quiz_pacote gravar "$f" || break; done

`gravar` usa o banco do `.env` e confere o arquivo antes. Rodar de novo troca pela versão nova, sem duplicar e sem apagar progresso.

Para tirar uma lição do ar sem apagar: `update quiz_pacotes set ativo = false where chave = '...'`.

A ordem segue o que o IDIB e a Consulpam mais cobraram nas 23 provas lidas em 28/12/2026.

| Chave | Lição | Assunto na trilha | Ideias | Perguntas |
| --- | --- | --- | --- | --- |
| `pt-interpretacao-1` | Interpretação: o que o texto prova | Compreensao e interpretacao de textos | 5 | 19 |
| `pt-interpretacao-2` | Interpretação: ideia central e intenção | Compreensao e interpretacao de textos | 5 | 20 |
| `pt-classes` | Classes de palavras: o teste de cada uma | Classes de palavras e flexao verbal e nominal | 6 | 28 |
| `pt-semantica` | Sentido das palavras | Semantica: sentido dos vocabulos e campos semanticos | 5 | 21 |
| `pt-coesao` | Coesão: as palavras que ligam | Estrutura textual: coesao, coerencia e progressao tematica | 5 | 24 |
| `pt-acentuacao-e-ortografia` | Acento e grafia: a regra de cada um | Ortografia, acentuacao e emprego da crase | 6 | 24 |
| `pt-concordancia` | Concordância: ache quem manda | Concordancia nominal e verbal | 6 | 25 |
| `pt-pontuacao` | Pontuação: por que a vírgula está ali | Pontuacao | 6 | 25 |
| `pt-regencia` | Regência: o que o verbo pede | Regencia de nomes e verbos e transitividade | 6 | 24 |
| `pt-crase` | Crase: a conta de dois as | Ortografia, acentuacao e emprego da crase | 5 | 20 |
| `pt-termos-da-oracao` | Termos da oração: quem é quem | Termos da oracao, coordenacao e subordinacao | 6 | 27 |
| `pt-periodo` | Período: que oração é esta | Termos da oracao, coordenacao e subordinacao | 6 | 26 |
| `pt-colocacao-pronominal` | Onde vai o pronome | Colocacao pronominal | 6 | 25 |
| `pt-vozes` | Vozes do verbo: quem faz, quem sofre | Vozes verbais: ativa e passiva | 6 | 26 |
| `pt-tempos-e-modos` | Tempos e modos: quando e com que certeza | Emprego de tempos e modos dos verbos | 6 | 26 |
| `pt-figuras-e-reescrita` | Figuras e reescrita sem mudar o sentido | Figuras de linguagem e reescrita de frases | 6 | 24 |
| `pt-tipos-e-generos` | Que texto é este? | Tipos e generos textuais | 6 | 24 |
