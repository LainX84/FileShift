# FileShift translations / Traduzioni

🇬🇧 [English](#english) · 🇮🇹 [Italiano](#italiano)

## English

FileShift ships in **Italian** and **English**. Any other language can be added with a
single JSON file, without touching the code or rebuilding the program.

### Create a translation

1. Get a template with the English texts, in one of three ways:
   - in the app: *Options → Language → New translation…* (it also opens the folder);
   - from the command line: `FileShift-cli languages --new fr`
     (`python FileShift.pyw languages --new fr` from the sources);
   - or copy `FileShift-i18n-en.json` to `FileShift-i18n-<code>.json`.
2. Edit the header: `language` (e.g. `fr`, `de`, `pt_BR`), `name` (the language name in
   the language itself, e.g. `Français`), `english_name`, `authors`, and
   `thousands_separator` (`,` `.` or a space).
3. Translate the **values** of `strings`. The keys are the original Italian texts: never
   change them. Keep `{placeholders}`, `<Tags>`, `%Y-%m-%d` codes and `\n` exactly as
   they are (a text with different placeholders is ignored).
4. Restart FileShift and choose the language in *Options → Language*. Texts that are
   missing or still identical to English are shown in English; the menu shows how
   much of the program is translated.
5. Check the file: `FileShift-cli languages --check FileShift-i18n-fr.json` lists missing
   texts, texts no longer used by the current version and texts still in English.

Save the file as **UTF-8**.

### Where to put the file

FileShift reads every `FileShift-i18n-*.json` in these folders (later ones win, and files
for the same language are merged):

| Version | Folder |
|---|---|
| Portable | `lang\` next to the executable (this folder) |
| Installed – Windows | `%APPDATA%\FileShift\lang` |
| Installed – macOS | `~/Library/Application Support/FileShift/lang` |
| Installed – Linux | `~/.local/share/fileshift/lang` |
| Any | the folder in the `FILESHIFT_LANG_DIR` environment variable |

`FileShift-cli languages` prints the folders and the languages it found.

### Share it

Open a pull request that adds the file to `src/fileshift/lang/` in the repository: it will
then be included in the next release for everyone.

## Italiano

FileShift è in **italiano** e **inglese**. Le altre lingue si aggiungono con un solo file
JSON, senza toccare il codice né ricompilare il programma.

### Creare una traduzione

1. Prendi un modello con i testi inglesi, in uno di questi modi:
   - nel programma: *Opzioni → Lingua → Nuova traduzione…* (apre anche la cartella);
   - da riga di comando: `FileShift-cli languages --new fr`
     (`python FileShift.pyw languages --new fr` dai sorgenti);
   - oppure copia `FileShift-i18n-en.json` come `FileShift-i18n-<codice>.json`.
2. Modifica l'intestazione: `language` (es. `fr`, `de`, `pt_BR`), `name` (nome della
   lingua nella lingua stessa, es. `Français`), `english_name`, `authors` e
   `thousands_separator` (`,` `.` o uno spazio).
3. Traduci i **valori** di `strings`. Le chiavi sono i testi originali in italiano: non
   vanno cambiate. Lascia identici `{segnaposto}`, `<Tag>`, i codici `%Y-%m-%d` e `\n`
   (un testo con segnaposto diversi viene ignorato).
4. Riavvia FileShift e scegli la lingua in *Opzioni → Lingua*. I testi mancanti o ancora
   uguali all'inglese compaiono in inglese; il menu mostra la percentuale tradotta.
5. Controlla il file: `FileShift-cli languages --check FileShift-i18n-fr.json` elenca i
   testi mancanti, quelli non più usati e quelli ancora in inglese.

Salva il file in **UTF-8**.

### Dove mettere il file

FileShift legge tutti i `FileShift-i18n-*.json` in queste cartelle (le successive hanno la
precedenza e i file della stessa lingua vengono uniti):

| Versione | Cartella |
|---|---|
| Portable | `lang\` accanto all'eseguibile (questa cartella) |
| Installata – Windows | `%APPDATA%\FileShift\lang` |
| Installata – macOS | `~/Library/Application Support/FileShift/lang` |
| Installata – Linux | `~/.local/share/fileshift/lang` |
| Tutte | la cartella nella variabile d'ambiente `FILESHIFT_LANG_DIR` |

`FileShift-cli languages` mostra le cartelle e le lingue trovate.

### Condividerla

Apri una pull request che aggiunge il file in `src/fileshift/lang/` nel repository: sarà
inclusa per tutti nella versione successiva.
