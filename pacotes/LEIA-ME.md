# Quizzes que entram pelo banco

Cada `.json` é um quiz (ou simulado) no formato de `app/conteudo/_LEIAME.md`, seção "Quiz pelo banco". O app não lê esta pasta: o conteúdo só aparece depois de gravado na tabela `quiz_pacotes`.

    python -m scripts.quiz_pacote conferir pacotes/leva-1
    python -m scripts.quiz_pacote gravar pacotes/leva-1

`gravar` usa o banco do `.env`, confere tudo antes e grava de uma vez só. Rodar de novo troca pela versão nova, sem duplicar e sem apagar progresso. Não precisa publicar o app.

Para tirar um quiz do ar sem apagar: `update quiz_pacotes set ativo = false where chave = '...'`.

Campos novos em cada questão, que as telas ainda não mostram: `pegadinhas` (o tipo de troca de cada alternativa errada, na ordem do arquivo: verbo, numero, orgao, conceito, lista ou palavra; `null` na certa e onde nenhum tipo cabe), `dica` (antes de responder) e `macete` (depois).

Todo o texto é original. As leis são citadas em trechos curtos.
