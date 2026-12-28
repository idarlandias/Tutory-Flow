# Lições que entram pelo banco

Cada `.json` é uma lição no formato de `app/licoes/_LEIAME.md`: caso, desenho, trecho da lei, troca da banca, macete, perguntas e mapa. O app não lê esta pasta. A lição só aparece depois de gravada na tabela `quiz_pacotes`, sem publicar versão nova.

    for f in pacotes/licoes-1/*.json; do python -m scripts.quiz_pacote conferir "$f" || break; done
    for f in pacotes/licoes-1/*.json; do python -m scripts.quiz_pacote gravar "$f" || break; done

`gravar` usa o banco do `.env` e confere o arquivo antes de gravar. Rodar de novo troca pela versão nova, sem duplicar e sem apagar progresso.

Para tirar uma lição do ar sem apagar: `update quiz_pacotes set ativo = false where chave = '...'`.

| Lição | Assunto na trilha |
| --- | --- |
| `res-798-velocidade` | Res. CONTRAN 798/2020 - Fiscalizacao de velocidade |
| `res-940-capacete` | Res. CONTRAN 940/2022 - Capacete de seguranca |
| `res-819-crianca` | Res. CONTRAN 819/2021 - Transporte de criancas menores de 10 anos |
| `res-965-vagas` | Res. CONTRAN 965/2022 - Areas de estacionamento |
| `res-969-placas` | Res. CONTRAN 969/2022 - Placas de identificacao de veiculos |
| `art-5-direitos` | Direitos e garantias fundamentais (art. 5) |
| `maria-da-penha` | Lei 11.340/2006 - Lei Maria da Penha |
| `abuso-de-autoridade` | Lei 13.869/2019 - Lei de Abuso de Autoridade |
| `seguranca-publica-art-144` | Seguranca Publica: art. 144 e EC 104/2019 |
| `eca-na-rua` | Lei 8.069/1990 - Estatuto da Crianca e do Adolescente |
| `crimes-contra-a-administracao` | Crimes contra a Administracao Publica (art. 312 ao 337-A) |
| `codigo-penal-13-a-25` | Tipicidade, ilicitude, culpabilidade e punibilidade |
| `crimes-contra-o-patrimonio` | Crimes contra o patrimonio (art. 155 ao 183) |
| `crimes-contra-a-pessoa` | Crimes contra a pessoa (art. 121 ao 154) |
| `inquerito-policial` | Inquerito policial (CPP art. 4 ao 23) |
| `prisao-em-flagrante` | Prisao, medidas cautelares e flagrante (CPP art. 282 ao 310) |
| `arma-de-fogo` | Lei 10.826/2003 - Estatuto do Desarmamento |
| `lei-de-drogas` | Lei 11.343/2006 - Lei de Drogas |
| `crimes-ambientais` | Lei 9.605/1998 - Crimes contra o meio ambiente |
