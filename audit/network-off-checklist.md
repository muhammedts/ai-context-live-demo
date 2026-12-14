# Network-off check (Tarek, on the presentation laptop)

This proves the demo answers with no network at all. Claude does not switch adapters off; you do,
and you switch them back on at the end. About 10 minutes.

## Before

1. Plug in the power cable.
2. Close the tray Ollama only if you want the demo's own, cloud-off Ollama on the main port; otherwise
   `run_demo.bat` leaves it alone and you can use the demo ports below.
3. Double-click `run_demo.bat` (or, to keep the tray Ollama, run in PowerShell from `live-demo\`:
   `.\run_demo.bat -OllamaPort 11435 -AppPort 8766`). Wait for "Done in ... s" and the page.
   Note the line "Cloud features: PROVEN ...".

## Network off

4. Windows Settings > Network & internet: turn **Wi-Fi off**, and unplug the **Ethernet cable** (or
   turn on **Airplane mode**). Check the taskbar shows no connection.
5. In a browser tab, open any web site: it must fail. (This only proves the network is off.)

## The checks

6. On the demo page press **F5**. The status shows "ready" (green).
7. Mode 1 (key 1), type "What was our revenue last quarter?" and press Enter. An answer arrives, with numbers in
   the stats line. Write down the seconds: ______
8. Mode 2 (key 2), type the same question and press Enter. "SAR 9.2M ... July 1 to September 30, 2026 ... invoices minus
   credit notes". Seconds: ______
9. Open **Compare** (C): both runs side by side, total and new tokens.
10. Ask mode 2 again and press **R** while it is answering: the live answer stops and the recorded
    run plays with "Recorded run" on the message and in the header.
11. Open **Data**: every sheet shows.

## After

12. Turn Wi-Fi back on / plug the cable back in / Airplane mode off.
13. Send Claude the two times and anything that looked wrong. The run logs are in `live-demo\runs\`.

If anything fails with the network off but works with it on, stop and tell Claude: that would mean
something still needs the internet.
