' Sobe uma instancia do Tutory-Flow sem abrir janela de console.
'
' Necessario porque:
'  - python.exe pela tarefa agendada abre um console preto na tela;
'  - pythonw.exe nao serve: sem console ele deixa sys.stdout como None e o
'    logging do uvicorn quebra na inicializacao (exit 1);
'  - o principal S4U do agendador, que resolveria, exige elevacao.
'
' O WScript.Shell.Run com janela 0 inicia oculto e nao precisa de admin.
'
' Uso:  wscript subir-oculto.vbs <porta> [argumentos extras do uvicorn]

Option Explicit
Dim sh, fso, raiz, python, porta, extras, i, comando

Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")

raiz = fso.GetParentFolderName(fso.GetParentFolderName(WScript.ScriptFullName))
python = raiz & "\.venv\Scripts\python.exe"

If WScript.Arguments.Count < 1 Then
    WScript.Echo "Informe a porta."
    WScript.Quit 1
End If

porta = WScript.Arguments(0)
extras = ""
For i = 1 To WScript.Arguments.Count - 1
    extras = extras & " " & WScript.Arguments(i)
Next

sh.CurrentDirectory = raiz
comando = """" & python & """ -m uvicorn app.main:app --host 127.0.0.1 --port " & porta & extras

' 0 = janela oculta, False = nao espera terminar
sh.Run comando, 0, False
