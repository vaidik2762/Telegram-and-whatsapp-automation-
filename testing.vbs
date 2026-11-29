Dim shell
Set shell = CreateObject("WScript.Shell")

Dim toolFolder
toolFolder = "C:\Users\Admin\AppData\Local\AutoMessage_vaidik\tools"

Dim targetTimes
targetTimes = Array("09:30", "12:00")

Dim lastRun
lastRun = ""

Do
    Dim h, m
    h = Hour(Now)
    m = Minute(Now)

    Dim currentHour, currentMinute, currentTotal
    currentHour = h
    currentMinute = m
    currentTotal = (currentHour * 60) + currentMinute

    Dim i
    For i = 0 To UBound(targetTimes)
        Dim targetTime
        targetTime = targetTimes(i)

        Dim parts
        parts = Split(targetTime, ":")
        Dim targetHour, targetMinute, targetTotal
        targetHour = CInt(parts(0))
        targetMinute = CInt(parts(1))
        targetTotal = (targetHour * 60) + targetMinute

        If Abs(currentTotal - targetTotal) <= 2 And lastRun <> Date() & "|" & targetTime Then
            shell.CurrentDirectory = toolFolder
            shell.Run """C:\Users\Admin\AppData\Local\AutoMessage_vaidik\tools\telegram_main_runner.exe""", 0, False
            WScript.Sleep 1000
            shell.Run """C:\Users\Admin\AppData\Local\AutoMessage_vaidik\tools\whatsapp_main_runner.exe""", 0, False
            lastRun = Date() & "|" & targetTime
        End If
    Next

    WScript.Sleep 30000
Loop