# Analise de incidencia — provas reais da Consulpam

Mede quais assuntos a banca realmente cobra, contando questoes de **provas
anteriores de verdade** (PDFs em `F:\PDFs` e `F:\concurso-ai-analyst`). Nao e
estimativa nem "estilo da banca": e contagem.

## Como rodar

```
.venv/Scripts/python.exe analise/ranking.py <pasta-com-os-pdfs> analise/ranking.json
```

## Metodo

1. Extrai o texto de cada prova e corta em questoes pelo marcador `Questao NN`.
2. Separa os blocos pelo marcador `CONHECIMENTOS ESPECIFICOS` da propria prova
   (ignorando a ocorrencia da capa, que vem antes da primeira questao).
3. Classifica cada questao por palavra-chave **dentro do universo do bloco** —
   disputar 11 topicos acerta muito mais que disputar 60.
4. Empate reparte o credito (0,5 + 0,5). Descartar empate jogava fora metade
   das questoes; eleger um vencedor arbitrario inventava dado.

`taxonomia.py` foi escrita a partir do edital (a priori). `reforco.py` foi
escrita depois de ler as questoes que a taxonomia nao pegou (a posteriori).
Ficam separadas para deixar visivel quanto do resultado depende de ajuste.

## Cobertura alcancada

| bloco | questoes | classificadas |
|---|---|---|
| Conhecimentos Especificos (4 provas de AMT) | 84 | 89% |
| Conhecimentos Gerais (13 provas de nivel medio) | 328 | 66% |

Os 34% nao classificados dos Gerais sao, em boa parte, materia que **nao cai em
Jaguaribe** (LBI, meio ambiente, atendimento ao publico) — vem de provas de
outros cargos, incluidas so porque compartilham o bloco de Portugues.

## Limite honesto

E classificacao por palavra-chave, nao leitura. As casas decimais **nao** sao
precisao real; servem para ordenar, nao para prever nota. Use `auditar.py` para
ver questao por questao o que o classificador rotulou:

```
.venv/Scripts/python.exe analise/auditar.py <pasta-com-os-pdfs> rotulado
```

Foi exatamente essa auditoria que revelou o maior vies da primeira versao:
citar "Resolucao CONTRAN n. X" fazia a questao virar "Sistema Nacional de
Transito", inflando esse topico. As resolucoes viraram topico proprio.
