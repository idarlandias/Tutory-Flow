# editais/ — os PDFs originais da banca

Aqui ficam os documentos **como a banca publicou**: edital, cronograma,
retificacoes, convocacoes, anexos. E a fonte de verdade contra a qual o seed
de cada concurso e conferido.

Uma pasta por concurso, **com o mesmo nome do arquivo em `seeds/`**:

```
editais/
  consulpam-2026-jaguaribe-amt/   <-> seeds/consulpam-2026-jaguaribe-amt.yaml
  consulpam-2026-guarda/          <-> seeds/consulpam-2026-guarda.yaml
```

Esse pareamento e proposital: ao abrir um PDF aqui, o YAML que ele governa
esta obvio, sem ninguem precisar lembrar.

## Como nomear

`AAAA-MM-DD_descricao.pdf`, com a data **de publicacao pela banca** — nao a
data em que voce baixou.

```
2026-09-04_edital-003-2026.pdf
2026-09-04_cronograma.pdf
2026-10-02_retificacao-01.pdf
2026-10-02_anexo-fic.pdf
```

A data na frente faz o `ls` sair em ordem cronologica sozinho, e e por ela
que se sabe qual documento vence o outro quando dois se contradizem: **o mais
recente manda**.

## O que fazer depois de largar um PDF aqui

Avise o Claude que chegou documento novo e diga o nome do arquivo. O que
acontece entao:

1. Le o PDF inteiro e compara com o seed atual, campo por campo;
2. Lista **o que mudou** — data, prazo, conteudo programatico, pontuacao —
   antes de tocar em qualquer coisa;
3. So depois do seu aval edita `seeds/<concurso>.yaml`;
4. Reimporta com `python scripts/concurso.py importar <concurso>`;
5. Roda `python scripts/concurso.py conferir` para as somas continuarem
   fechando (questoes, pontos, incidencias por disciplina);
6. Faz o deploy.

A reimportacao **preserva o que voce ja marcou no checklist** — a chave e o
titulo da providencia, nao a posicao dela na lista. O progresso das metas de
estudo tambem sobrevive.

## Por que os PDFs nao vao para o git

O `.gitignore` ignora `editais/**/*.pdf`. Sao arquivos grandes, publicos e
baixaveis de novo no site da banca a qualquer momento — versionar binario
de meio mega a cada retificacao incha o repositorio sem dar nada em troca.
O que precisa de historico e o **seed**, que e texto e conta a mesma
historia com diff legivel.

Esta pasta continua no repositorio por causa deste README.

## Cuidado que ja custou caro uma vez

Nao deduza conteudo de titulo de documento. O edital de Jaguaribe lista 25
resolucoes do CONTRAN **so pelo numero**, sem dizer do que cada uma trata.
Rotular numero de resolucao com tema chutado manda o estudo para o lugar
errado — e o erro fica invisivel, porque o plano parece certo.
