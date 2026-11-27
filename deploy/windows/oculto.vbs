' Roda um .bat sem abrir janela preta. Usado pelas tarefas do Agendador:
'   wscript.exe //B //Nologo "...\deploy\windows\oculto.vbs" "...\deploy\windows\algum.bat"
' Espera o .bat terminar (o Agendador ve a duracao real) e devolve o codigo de saida.
If WScript.Arguments.Count = 0 Then WScript.Quit 1
WScript.Quit CreateObject("WScript.Shell").Run("""" & WScript.Arguments(0) & """", 0, True)
