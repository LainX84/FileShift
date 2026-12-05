<p align="center">
  <img src="assets/icon.png" width="112" alt="Icona di FileShift">
</p>

<h1 align="center">FileShift</h1>

<p align="center">
  <b>Rinomina massiva di file e cartelle (50.000+), veloce, sicura e annullabile.</b><br>
  14 metodi · tag EXIF/XMP/GPS/ID3/Video · script Python/JS · Copia/Sposta · CLI<br>
  Open source, multipiattaforma, gratuito.
</p>

<p align="center">
  <a href="https://github.com/LainX84/FileShift/releases/latest"><img src="https://img.shields.io/github/v/release/LainX84/FileShift?label=versione" alt="Ultima versione"></a>
  <a href="https://github.com/LainX84/FileShift/releases"><img src="https://img.shields.io/github/downloads/LainX84/FileShift/total?label=download" alt="Download"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/licenza-MIT-green.svg" alt="Licenza MIT"></a>
  <img src="https://img.shields.io/badge/python-3.10%2B-blue.svg" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/GUI-PySide6%20(Qt%206)-41cd52.svg" alt="PySide6">
  <img src="https://img.shields.io/badge/piattaforme-Windows%20%7C%20Linux%20%7C%20macOS-lightgrey.svg" alt="Windows | Linux | macOS">
  <a href="https://github.com/LainX84/FileShift/actions/workflows/build.yml"><img src="https://github.com/LainX84/FileShift/actions/workflows/build.yml/badge.svg" alt="Build"></a>
</p>

<p align="center">
  <a href="https://github.com/LainX84/FileShift/releases/latest"><b>⬇ Scarica FileShift</b></a> ·
  <a href="https://github.com/LainX84/FileShift/issues">Segnala un problema</a>
</p>

<p align="center"><b>🇮🇹 Italiano</b> · <a href="README.en.md">🇬🇧 English</a></p>

<p align="center">
  <img src="assets/screenshots/main-window.png" alt="Finestra principale di FileShift (tema chiaro)" width="100%">
</p>

---

## Indice

- [Funzionalità](#funzionalità)
- [Come funziona](#come-funziona)
- [I 14 metodi di rinomina](#i-14-metodi-di-rinomina)
- [Tag dinamici e metadati](#tag-dinamici-e-metadati)
- [Modalità batch, cartelle e date](#modalità-batch-cartelle-e-date)
- [Script Python e JavaScript](#script-python-e-javascript)
- [Riga di comando (CLI)](#riga-di-comando-cli)
- [Esecuzione sicura, log e Undo](#esecuzione-sicura-log-e-undo)
- [Download: installata o portable](#download-installata-o-portable)
- [Avvio rapido](#avvio-rapido)
- [Lingue e traduzioni](#lingue-e-traduzioni)
- [Compilazione per Windows, Linux e macOS](#compilazione-per-windows-linux-e-macos)
- [Icone e screenshot](#icone-e-screenshot)
- [Test](#test)
- [Struttura del progetto](#struttura-del-progetto)
- [Perché PySide6](#perché-pyside6)

## Funzionalità

- **Anteprima in tempo reale**: nome originale → nuovo nome, stato, destinazione e nuove
  date. Si aggiorna a ogni modifica di metodi, filtri o opzioni, calcolata in background.
- **14 metodi di rinomina** in una **catena** ordinabile, con abilita/disabilita, duplica e
  import/export JSON.
- **Testo, wildcard (`*` `?`) e Regex** (gruppi `\1`, `$1`, `${nome}`) in tutti i metodi
  basati su pattern.
- **Tag dinamici**: `<Name>`, `<Ext>`, `<Dir>`, `<Date>`, `<Counter>`, `<EXIF:…>`,
  `<XMP:…>`, `<GPS:…>`, `<ID3:…>`, `<Video:…>`…
- **Metadati letti solo quando servono e con cache**: una catena solo testuale non apre mai
  i file, anche su 50.000+ elementi.
- **Script** Python (nativo) e JavaScript (Node.js o `quickjs`), con timeout per file e
  gestione degli errori.
- **File, cartelle o entrambi**: le cartelle annidate vengono rinominate dal basso verso
  l'alto.
- **Modalità batch**: *Rinomina sul posto*, *Copia con nuovo nome*, *Sposta in cartella*
  (anche mantenendo le sottocartelle) e *Solo data/ora*.
- **Timestamp**: data di modifica, accesso e creazione da data fissa, ora attuale, EXIF o tag.
- **Collisioni**: duplicati, file già presenti nella destinazione, catene `a→b→c`, scambi
  `a↔b`, cambi di sole maiuscole. Si può scegliere tra *Segnala e salta* e *Suffisso (2)*.
- **Cronologia con Undo/Rollback** di qualsiasi batch (rinomine, spostamenti, copie, date) e
  recupero dopo crash.
- **CLI** per automatizzare preset e modalità senza GUI, con eseguibile `FileShift-cli`.
- **Unicode/UTF-8 completo**: emoji, accenti, CJK, normalizzazione NFC su macOS, percorsi
  lunghi su Windows, log UTF-8.
- **Interfaccia in Italiano e Inglese**: GUI, CLI e messaggi. La lingua si sceglie dal menu
  *Opzioni → Lingua* oppure segue quella del sistema.
- **Ripresa dell'ultima catena**: alla riapertura ritrovi i metodi che stavi usando, anche dopo
  una chiusura imprevista, e il menu *Catene usate di recente* ripropone quelle già eseguite.
- **Tema Chiaro / Scuro / Automatico**.
- **Versione installabile o portable**, a scelta: setup per Windows, `.dmg` per macOS,
  `.deb` per Linux, oppure un archivio da usare anche da chiavetta USB.
- **Italiano e inglese inclusi**; altre lingue si aggiungono con un file JSON, senza
  ricompilare.
- **Prestazioni** su 50.000 file: anteprima con 5 metodi ≈ 0,5 s, 11 metodi testuali
  ≈ 0,7 s, analisi delle collisioni ≈ 0,1 s (`tests/test_performance.py`).

<p align="center">
  <img src="assets/screenshots/rules-preview.png" alt="Regex con gruppi di cattura e collisioni (tema scuro)" width="100%">
  <br><i>Tema scuro: regex con gruppi di cattura, Title Case e collisioni evidenziate.</i>
</p>

## Come funziona

```mermaid
flowchart LR
    A[Cartelle / file] -->|os.scandir<br>worker thread| B[FileItem<br>dataclass slots]
    B --> C[Catena di metodi<br>core/methods]
    M[(Metadati lazy<br>+ cache LRU)] -.solo se richiesti.-> C
    C --> D[Analisi<br>collisioni + validità]
    D --> E[Anteprima virtuale<br>QAbstractTableModel]
    D -->|Avvia| F[Piano: livelli dal basso,<br>dirette + via temporaneo]
    F --> G[Rename / Copy / Move / Date<br>worker + Annulla]
    G --> H[(Journal .jsonl<br>→ log .json)]
    H -->|Undo / crash| I[Ripristino]
```

1. **Scansione** (`core/scanner.py`): visita iterativa con `os.scandir()` in un thread separato.
   Salva anche l'elenco completo delle voci di ogni cartella, comprese quelle filtrate, per
   trovare le collisioni.
2. **Metodi** (`core/rules.py` + `core/methods/`): ogni metodo è una sottoclasse di
   `RenameMethod` che dichiara i propri campi (`FIELDS`). Da questi campi vengono costruiti
   automaticamente il pannello della GUI, l'help della CLI e il formato JSON.
3. **Analisi** (`core/renamer.py`): per ogni cartella di destinazione calcola quali nomi
   saranno occupati alla fine (quelli già su disco, meno quelli in uscita, più quelli in
   arrivo) e ripete il calcolo fino a quando il risultato non cambia più.
4. **Esecuzione**: prima le copie; poi rinomine e spostamenti per livelli, dalla cartella più
   profonda alla più esterna, passando per un nome temporaneo `~fs…tmp` solo quando serve;
   infine le date. Un file esistente non viene mai sovrascritto.
5. **Rollback** (`core/rollback.py`): ogni operazione fisica viene scritta subito nel
   journal. L'Undo ripercorre la sequenza al contrario.

## I 14 metodi di rinomina

| # | Metodo | `type` JSON/CLI | Opzioni principali |
|---|---|---|---|
| 1 | **Nuovo nome con tag** | `newname` | modello con tag; applica a nome/estensione/entrambi |
| 2 | **Maiuscole/minuscole** | `case` | minuscolo, MAIUSCOLO, Title Case, Sentence case, prima lettera, iNVERTI; estensione: invariata/minuscola/MAIUSCOLA |
| 3 | **Rimuovi parte** | `remove` | posizione + lunghezza oppure intervallo da…a, anche dalla fine |
| 4 | **Rimuovi pattern** | `remove_pattern` | testo/wildcard/regex, tutte/prima/ultima occorrenza, comprimi spazi |
| 5 | **Sostituisci** | `replace` | testo/wildcard/regex con gruppi; tag nella sostituzione |
| 6 | **Inserisci testo** | `insert` | all'inizio, alla fine, a un indice, prima/dopo un testo; accetta tag |
| 7 | **Sposta parte** | `move` | parte per pattern o posizione → inizio/fine/indice, separatore, pulizia |
| 8 | **Nomi da elenco** | `list_names` | testo o file UTF-8, ordine globale o per cartella, avvisi se l'elenco è più corto o più lungo della lista |
| 9 | **Sostituisci da elenco** | `replace_list` | tabella `vecchio -> nuovo` (anche `=>` o TAB), testo/wildcard/regex |
| 10 | **Data/ora del file** | `timestamp` | modifica/accesso/creazione da EXIF, data fissa, ora attuale, tag, offset |
| 11 | **Pulisci / accorcia** | `trim` | spazi ai bordi, caratteri da rimuovere, spazi doppi, lunghezza massima del nome o del percorso |
| 12 | **Numerazione** | `renumber` | inizio, passo, zeri, prefisso/suffisso/indice, reset globale o per cartella, rinumerazione dei numeri esistenti |
| 13 | **Scambia** | `swap` | scambia le due parti attorno a un separatore, oppure i nomi tra file a coppie (1↔2) |
| 14 | **Script** | `script` | Python o JavaScript, timeout per file, interruzione dopo N errori |

Ogni metodo ha un esempio in [`examples/presets/it/methods/`](examples/presets/it/methods) e test
dedicati in `tests/test_methods.py`. Con `fileshift methods <tipo>` vedi tutti i campi di un
metodo.

**Wildcard**: `*` = qualsiasi sequenza di caratteri, `?` = un solo carattere. Un `*` in mezzo
al pattern si ferma alla prima occorrenza possibile (`(*)` prende solo la prima parentesi);
un `*` finale arriva fino in fondo.

## Tag dinamici e metadati

I tag si possono usare in *Nuovo nome*, *Inserisci*, *Sostituisci con*, nella sorgente del
metodo *Data/ora* e nella **colonna Info** dell'anteprima. Per inserirli: doppio clic nella
scheda *Tag* oppure il pulsante `</>`. Gli spazi nel nome del tag vengono ignorati, quindi
`<Inc NrDir:001>` equivale a `<IncNrDir:001>`.

| Tag | Significato |
|---|---|
| `<Name>` `<Ext>` `<FullName>` `<Current>` `<Word:n>` `<Type>` | nome, estensione, nome completo, risultato dei metodi precedenti, n-esima parola, file o cartella |
| `<Dir>` `<Dir:2>` `<RelPath>` | cartella padre, due livelli sopra, percorso relativo alla cartella di scansione |
| `<Counter:001>` `<Counter:10,5>` `<DirCounter:001>` `<IncAlpha>` | contatori (inizio, padding, passo); per cartella; lettere |
| `<NumFiles>` `<NumItems>` `<Size:KB>` | conteggi e dimensione |
| `<Date:%Y-%m-%d>` `<Created:…>` `<Accessed:…>` `<Now:…>` | date (formato `strftime`) |
| `<EXIF:DateTimeOriginal:%Y%m%d_%H%M%S>` `<EXIF:Model>` `<EXIF:Width>` | EXIF (**Pillow**) |
| `<XMP:Rating>` `<XMP:Title>` `<XMP:Subject>` `<XMP:CreateDate:%Y>` | XMP incorporato o file sidecar `.xmp` (nessuna dipendenza) |
| `<GPS:Lat>` `<GPS:Lon>` `<GPS:LatLon:4>` `<GPS:Alt>` | coordinate decimali da EXIF o XMP |
| `<ID3:Artist>` `<ID3:Album>` `<ID3:Title>` `<ID3:Year>` `<ID3:Track:2>` `<ID3:Genre>` `<ID3:Duration>` | audio MP3/FLAC/OGG/M4A (**mutagen**) |
| `<Video:Duration>` `<Video:Resolution>` `<Video:Codec>` `<Video:FPS>` `<Video:Created:%Y-%m-%d>` | video (**pymediainfo** o `ffprobe` nel PATH; durata MP4 anche con mutagen) |

`fileshift tags` stampa l'elenco completo.

**Metadati su grandi volumi.** Un file viene aperto solo se un metodo attivo usa un tag di
metadati, oppure se la colonna Info ne mostra uno; in quel caso vengono letti solo i file
delle righe visibili. Ogni gruppo di metadati (EXIF, XMP, GPS, audio, video) si legge una
sola volta per file e resta in una cache LRU indicizzata per percorso, dimensione e data,
quindi i ricalcoli dell'anteprima non rileggono nulla. Se una libreria facoltativa manca, un
file è corrotto o non ha metadati, il tag restituisce una stringa vuota e il programma non
si blocca. La località GPS è disponibile solo come coordinate, perché il reverse
geocoding richiederebbe un servizio online.

## Modalità batch, cartelle e date

| Modalità | Cosa fa | Undo |
|---|---|---|
| **Rinomina sul posto** | rinomina nella stessa cartella | ripristina i nomi |
| **Copia con nuovo nome** | copia, con data e metadati del file, nella destinazione (o nella stessa cartella) | elimina le copie create |
| **Sposta in cartella** | sposta e rinomina, anche su un altro disco | riporta i file al loro posto |
| **Solo data/ora** | applica solo il metodo *Data/ora del file* | ripristina le date |

- **Destinazione** + **Mantieni sottocartelle**: ricrea nella destinazione la struttura
  relativa alla cartella aggiunta. Le cartelle mancanti vengono create e, con l'Undo,
  rimosse se sono vuote.
- **Elementi: File / Cartelle / File e cartelle**: le cartelle non hanno estensione. Le
  operazioni procedono dalla cartella più profonda verso l'esterno, quindi i file vengono
  rinominati prima delle cartelle che li contengono; dopo l'esecuzione la lista si aggiorna
  con i nuovi percorsi.
- **Date**: la data di creazione si può impostare su Windows e, se è installato `SetFile`
  (Xcode Command Line Tools), su macOS. Su Linux il sistema operativo non lo consente e
  FileShift lo segnala con un avviso.

## Script Python e JavaScript

Il metodo **Script** esegue il tuo codice per ogni elemento. Variabili disponibili:
`name` (nome senza estensione), `ext`, `info` e `state` (un dizionario o oggetto condiviso
per tutto il batch). `info` contiene `original`, `stem`, `folder`, `dir`, `path`, `relpath`,
`index`, `folder_index`, `total`, `folder_count`, `size`, `modified`, `created` e `is_dir`.

```python
# Python: restituisci una stringa, (nome, ext) oppure modifica name/ext
name = re.sub(r"[_.]+", " ", name).strip()
anno = tag("<EXIF:DateTimeOriginal:%Y>") or info["modified"][:4]
return f"{anno} - {name}"
```

```javascript
// JavaScript: restituisci una stringa oppure {name, ext}
return name.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
```

- **Python**: nativo. Sono disponibili `re`, `datetime`, `math`, `unicodedata`, `json`, `os`
  e `tag("<…>")` per usare qualsiasi tag. Un watchdog interrompe il codice che supera il
  tempo massimo per file, cicli infiniti compresi.
- **JavaScript**: usa il pacchetto `quickjs` (`pip install quickjs`) oppure **Node.js**
  presente nel PATH. Node viene avviato **una sola volta per batch** e riceve i file uno
  alla volta in JSON, con timeout e riavvio automatico.
- Un errore riguarda solo quel file, che viene marcato *Non valido* con il messaggio. Dopo
  N errori (impostabile) il batch si ferma. Gli script hanno i permessi del tuo utente:
  esegui solo codice di cui ti fidi.

## Riga di comando (CLI)

```bash
python FileShift.pyw preview ./Foto --preset examples/presets/it/recipes/foto-data-scatto.json
python FileShift.pyw run ./Manga --template "<DirCounter:001>" --ext webp --yes
python FileShift.pyw run ./Musica --rule "replace:find=_;replace= " --rule "case:mode=title" -y
python FileShift.pyw run ./Scan --mode copy --dest ./Archivio --keep-structure -t "<Name>" -y
python FileShift.pyw run ./Foto --mode timestamps --rule "timestamp:source=exif" -y
python FileShift.pyw history
python FileShift.pyw undo --last --yes
```

| Comando | Descrizione |
|---|---|
| `run PERCORSI…` | esegue il batch; chiede conferma se non c'è `--yes`, `--dry-run` = anteprima |
| `preview PERCORSI…` | solo anteprima |
| `undo [ID] [--last]` | annulla un batch (per impostazione predefinita l'ultimo) |
| `history` | cronologia dei batch (`--json` per l'output JSON) |
| `methods [tipo]` | i 14 metodi e i loro campi |
| `tags` | tutti i tag |
| `languages` | lingue disponibili; `--new CODICE` e `--check FILE` per i traduttori |

Opzioni di `run`/`preview`:
- **Metodi**: `--preset FILE` (ripetibile), `--template`, `--rule "tipo:campo=valore;…"`
  (oppure JSON).
- **Modalità**: `--mode rename|copy|move|timestamps`, `--dest`, `--keep-structure`,
  `--collisions skip|suffix`.
- **Selezione**: `--items files|folders|both`, `--ext`, `--include`, `--exclude`,
  `--no-recursive`, `--hidden`.
- **Output**: `--json`, `--limit`, `--all`, `--quiet`, `--no-color`, `--lang it|en|…`.

Codici di uscita: `0` ok, `1` errori, `2` uso errato, `3` annullato.

Modi per avviare la CLI:
- dai sorgenti: `python FileShift.pyw <comando>` (oppure `python -m fileshift` con `src`
  nel `PYTHONPATH`);
- dopo `pip install .`: i comandi `fileshift` e `fileshift-gui`;
- con le build compilate: l'eseguibile console **`FileShift-cli`**, senza Qt e quindi più
  leggero.

Altri esempi in [`examples/README.md`](examples/README.md) (in inglese:
[`examples/README.en.md`](examples/README.en.md), preset in `examples/presets/en/`).

<p align="center">
  <img src="assets/screenshots/script-copy.png" alt="Metodo Script in modalità Copia" width="100%">
  <br><i>Metodo Script (Python) in modalità Copia con destinazione e sottocartelle mantenute.</i>
</p>

## Esecuzione sicura, log e Undo

- **Stati**: `OK`, `Invariato`, `Collisione`, `Non valido` (caratteri vietati, nomi riservati
  di Windows, oltre 255 caratteri, errore di uno script o elenco troppo corto),
  `Errore permessi`. Dopo l'esecuzione compaiono anche `Completato` e `Fallito`.
- Vengono elaborati **solo** gli elementi con stato OK. *Avvia* resta disattivato se un metodo
  è configurato male (per esempio una regex non valida o una destinazione mancante).
- **Annulla** durante l'esecuzione: le operazioni già fatte restano nel log e si possono
  annullare. Se si annulla durante la fase temporanea, i file tornano ai nomi originali.
- **Undo** (Ctrl+Z) e **Cronologia**: annullano qualsiasi batch non ancora annullato.
  L'Undo di una copia elimina le copie create, dopo una conferma.

| Sistema | Cartella dei log |
|---|---|
| Windows | `%APPDATA%\FileShift\logs` |
| macOS | `~/Library/Application Support/FileShift/logs` |
| Linux | `~/.local/share/fileshift/logs` (o `$XDG_DATA_HOME`) |
| Portable | `data/logs` accanto all'eseguibile |

Esempio di log (UTF-8):

```json
{
  "format": "fileshift-log", "version": 1, "id": "20261205_101502_123456_ab12",
  "kind": "rename", "mode": "move", "status": "completed", "undone": false, "count": 2,
  "ops": [
    {"t": "mkdir", "path": "D:\\Archivio\\2024"},
    {"t": "mv", "src": "D:\\Foto\\IMG_1.jpg", "dst": "D:\\Archivio\\2024\\Città 001.jpg", "dir": false},
    {"t": "ts", "path": "D:\\Archivio\\2024\\Città 001.jpg", "old": [1720777000.0, 1720777000.0, 1720777000.0], "new": [1720700000.0, null, null]}
  ]
}
```

## Download: installata o portable

Scarica dalla pagina delle [**Release**](https://github.com/LainX84/FileShift/releases/latest).
Ogni release contiene due versioni **distinte** per ciascun sistema: scegli quella che
preferisci (anche entrambe: non interferiscono tra loro).

| | Installata | Portable |
|---|---|---|
| Windows | `FileShift-1.0.0-windows-x64-setup.exe` | `FileShift-1.0.0-windows-x64-portable.zip` |
| macOS | `FileShift-1.0.0-macos-arm64.dmg` | `FileShift-1.0.0-macos-arm64-portable.zip` |
| Linux | `fileshift_1.0.0_amd64.deb` | `FileShift-1.0.0-linux-x64-portable.tar.gz` |
| Impostazioni, log, lingue | cartella dati dell'utente (vedi sotto) | `data/` e `lang/` accanto all'eseguibile |
| Menu Start / Applicazioni | sì | no (su Linux: `build/linux/install-desktop-entry.sh`) |
| Riga di comando | `FileShift-cli` (Windows: opzione "aggiungi al PATH"), `fileshift` su Linux | `FileShift-cli` nella cartella |
| Aggiornamento | si installa sopra la versione precedente | si sostituisce la cartella tenendo `data/` |

- **Windows**: il setup chiede se installare *solo per l'utente corrente* (senza diritti di
  amministratore) o *per tutti gli utenti*. Opzioni facoltative: icona sul desktop, voce
  *Rinomina con FileShift* nel menu contestuale delle cartelle, `FileShift-cli` nel PATH.
  Si disinstalla da *Impostazioni → App*; impostazioni e log restano in
  `%APPDATA%\FileShift`.
- **macOS**: apri il `.dmg` e trascina FileShift in *Applicazioni*. L'app non è firmata: al
  primo avvio clic destro → *Apri* (oppure `xattr -dr com.apple.quarantine
  /Applications/FileShift.app`).
- **Linux**: `sudo apt install ./fileshift_1.0.0_amd64.deb` installa in `/opt/fileshift`, aggiunge
  la voce di menu e i comandi `fileshift-gui` (grafica) e `fileshift` (riga di comando).
- **Portable**: estrai l'archivio dove vuoi. Il file `portable.txt` accanto all'eseguibile
  fa sì che tutto resti in quella cartella: eliminandolo, FileShift usa le cartelle standard
  dell'utente come la versione installata.

## Avvio rapido

Per usare FileShift dai sorgenti (sviluppo o sistemi senza build pronta).

Requisiti: **Python 3.10+**.

```bash
git clone https://github.com/LainX84/FileShift.git
cd FileShift
python -m venv .venv
# Windows:  .venv\Scripts\activate      Linux/macOS:  source .venv/bin/activate
pip install -r requirements.txt
python FileShift.pyw
```

Su Windows puoi anche fare doppio clic su `FileShift.pyw`, che si apre senza console.
Puoi trascinare file e cartelle nella finestra. Su Linux potrebbero servire alcune librerie
di sistema: `sudo apt install libxcb-cursor0 libxkbcommon-x11-0 libegl1`.

Dipendenze facoltative: `pymediainfo` oppure `ffprobe` per i video, `quickjs` oppure Node.js
per gli script JavaScript.

| Tasti | Azione |
|---|---|
| Ctrl+O / Ctrl+Shift+O | aggiungi cartella / file |
| Canc | rimuovi dalla lista |
| Ctrl+F | cerca nell'anteprima |
| F5 | ricalcola l'anteprima |
| Ctrl+Invio | avvia il batch |
| Ctrl+Z | annulla l'ultimo batch |

**Tema**: menu *Tema* → *Automatico (sistema)*, *Chiaro* o *Scuro*. In modalità automatica
segue il tema di Windows, macOS o GNOME/KDE in tempo reale.

**Lingua**: menu *Opzioni* → *Lingua*; vedi [Lingue e traduzioni](#lingue-e-traduzioni).

**Ultima catena di metodi**: la catena viene salvata automaticamente a ogni modifica, insieme
al metodo selezionato, e ripristinata alla riapertura anche dopo una chiusura imprevista.
L'opzione *Opzioni → Riapri con l'ultima catena di metodi* permette di disattivarlo. Ogni catena
eseguita finisce in *Opzioni → Catene usate di recente* (fino a 10), da cui si ricarica con un
clic.

## Lingue e traduzioni

Menu *Opzioni* → *Lingua*: *Automatica (sistema)*, *Italiano*, *English* e le lingue
aggiunte. In automatico FileShift usa la lingua del sistema se è disponibile, altrimenti
l'inglese. Dopo il cambio si riavvia per applicarla. Nella CLI: `--lang <codice>` oppure la
variabile d'ambiente `FILESHIFT_LANG`.

**Aggiungere una lingua** non richiede di toccare il codice né di ricompilare: basta un file
`FileShift-i18n-<codice>.json` (es. `FileShift-i18n-fr.json`) nella cartella `lang/`.

1. Crea il modello con i testi inglesi: *Opzioni → Lingua → Nuova traduzione…* oppure
   `FileShift-cli languages --new fr`. In alternativa copia
   [`FileShift-i18n-en.json`](src/fileshift/lang/FileShift-i18n-en.json), che fa da esempio.
2. Traduci i valori di `strings` (le chiavi sono i testi originali, da non cambiare) e
   compila `name`, `authors` e `thousands_separator`.
3. Riavvia FileShift e scegli la lingua. I testi mancanti compaiono in inglese e il menu
   mostra la percentuale tradotta; `FileShift-cli languages --check FILE` elenca cosa manca.

| Versione | Cartella delle traduzioni |
|---|---|
| Portable | `lang/` accanto all'eseguibile |
| Installata – Windows | `%APPDATA%\FileShift\lang` |
| Installata – macOS | `~/Library/Application Support/FileShift/lang` |
| Installata – Linux | `~/.local/share/fileshift/lang` |

Istruzioni complete (in inglese e italiano) in [`lang/README.md`](lang/README.md). Una
traduzione aggiunta a `src/fileshift/lang/` con una pull request viene inclusa nel programma.

## Compilazione per Windows, Linux e macOS

La build va fatta sul sistema di destinazione; in alternativa usa GitHub Actions. Ogni build
produce l'app grafica **FileShift** e il runner console **FileShift-cli**, e può creare le due
distribuzioni descritte in [Download](#download-installata-o-portable).

| Sistema | Comando | Risultato in `dist/` |
|---|---|---|
| Windows | `build\build_windows.bat --installer --portable --onefile` | `…-setup.exe`, `…-portable.zip` |
| Linux | `./build/build_linux.sh --installer --portable --onefile` | `fileshift_…_amd64.deb`, `…-portable.tar.gz` |
| macOS | `./build/build_macos.sh --installer --portable` | `….dmg`, `…-portable.zip` |

```bash
python build/build.py                               # solo la cartella dist/FileShift
python build/build.py --portable --onefile          # portable con un singolo eseguibile
python build/build.py --installer                   # solo l'installer
python build/build.py --tool nuitka --portable      # Nuitka (compilato in C)
python build/build.py --no-cli                      # senza FileShift-cli
```

- L'**installer** usa sempre la build a cartella, che si avvia più in fretta; `--onefile`
  vale solo per il portable.
- **Windows**: l'installer richiede [Inno Setup](https://jrsoftware.org/isinfo.php) 6.3 o
  successivo (`winget install JRSoftware.InnoSetup`); lo script è
  `build/windows/FileShift.iss`.
- **Linux**: il `.deb` si crea con `dpkg-deb` (presente su Debian, Ubuntu e derivate).
- **Portable**: `portable.txt`, il catalogo inglese di esempio e le istruzioni per le
  traduzioni vengono aggiunti automaticamente all'archivio.

**GitHub Actions** (`.github/workflows/build.yml`): esegue test su Windows, Linux e macOS,
compila i tre sistemi e pubblica una Release a ogni tag `v*`. Tutte le action girano su
**Node 24**: checkout v6, setup-python v6, upload-artifact v7, download-artifact v8,
action-gh-release v3; inoltre è impostato `FORCE_JAVASCRIPT_ACTIONS_TO_NODE24`.

## Icone e screenshot

```bash
pip install Pillow
python assets/generate_icons.py          # icon.png 1024px, icon.ico, icon.icns, icon.svg
python assets/generate_screenshots.py    # screenshot IT (assets/screenshots/) ed EN (…/en/)
```

Gli screenshot vengono generati dalla vera finestra, aperta in modalità *offscreen* se non
c'è un display. I file di esempio sono JPEG reali con EXIF, creati in una cartella
temporanea; le tue impostazioni e i tuoi log non vengono toccati.

## Test

```bash
pip install -r requirements-dev.txt
pytest                    # tutto: metodi, tag/metadati, collisioni, CLI, GUI, performance
pytest -m "not perf"      # esclude i test con 50.000 elementi
pytest -m perf -s         # solo performance, con i tempi stampati
ruff check .
```

## Struttura del progetto

```
fileshift/
├── FileShift.pyw                # UNICO entrypoint: GUI, oppure CLI se riceve un comando
├── src/fileshift/
│   ├── core/                     # nessuna dipendenza da Qt
│   │   ├── models.py             # FileItem, Operation, Status (dataclass slots)
│   │   ├── scanner.py            # os.scandir, filtri, file/cartelle
│   │   ├── rules.py              # RenameMethod (base), FieldSpec, RuleChain
│   │   ├── methods/              # i 14 metodi, un modulo ciascuno
│   │   ├── matching.py           # testo / wildcard / regex
│   │   ├── tags.py               # motore dei tag
│   │   ├── metadata.py           # EXIF/XMP/GPS/ID3/Video lazy + cache LRU
│   │   ├── scripting.py          # Python (watchdog) e JavaScript (quickjs/Node)
│   │   ├── renamer.py            # validazione, collisioni, piano, esecuzione
│   │   ├── fsutil.py             # percorsi lunghi, copia/sposta, timestamp
│   │   ├── rollback.py           # journal, log, undo, recupero crash
│   │   ├── paths.py              # cartelle dati: installata o portable
│   │   └── i18n.py               # _(), lingue, file di traduzione JSON
│   ├── lang/                     # FileShift-i18n-en.json (inglese, modello per le altre lingue)
│   ├── cli.py  __main__.py       # riga di comando
│   └── main_window.py  widgets.py  preview_model.py  theme.py  workers.py  app.py
├── lang/README.md                # come tradurre FileShift
├── build/                        # build.py, script per sistema, windows/FileShift.iss, linux/
├── assets/  examples/  tests/  tools/i18n_extract.py  .github/workflows/build.yml
├── pyproject.toml  requirements.txt  requirements-dev.txt
└── CHANGELOG.md  CHANGELOG.en.md  README.md  README.en.md  LICENSE  .gitignore
```

## Perché PySide6

- **Model/View virtuale**: `QTableView` e `QAbstractTableModel` chiedono i dati solo per le
  righe visibili, così anche la colonna Info legge i metadati solo per quelle. Disegnare 50
  o 500.000 righe costa lo stesso. L'altezza fissa delle righe evita di misurarle una per
  una, e filtro e ordinamento lavorano su un semplice array di indici.
- **Thread veri**: `QThread` e segnali *queued* tengono scansione, anteprima ed esecuzione
  fuori dal thread della GUI, con annullamento in qualsiasi momento.
- **Multipiattaforma e nativo**: HiDPI, drag & drop, dialoghi di sistema e rilevamento del
  tema del sistema (`QStyleHints.colorScheme`).
- **Licenza LGPL**, compatibile con un'app MIT. PySide6 si impacchetta bene con PyInstaller
  e Nuitka.
- Alternative valutate: Tkinter (il `Treeview` non è virtuale), wxPython (tema scuro e HiDPI
  meno uniformi), Electron o pywebview (molto più pesanti).

## Contribuire

Le pull request sono benvenute. Prima di inviarne una, esegui `ruff check .` e `pytest`.

**Testi dell'interfaccia**: i testi sorgente sono in italiano e passano per `_()` (o `N_()`
per le etichette valutate all'import). `python tools/i18n_extract.py` elenca i testi che
mancano nel catalogo inglese `src/fileshift/lang/FileShift-i18n-en.json` (`--prune` toglie
quelli non più usati), e `tests/test_i18n.py` verifica che sia completo e che i segnaposto
`{...}` coincidano. Per tradurre in un'altra lingua vedi [`lang/README.md`](lang/README.md).

Per aggiungere un metodo: crea un modulo in `core/methods/` con una sottoclasse di
`RenameMethod` decorata con `@register`, dichiara i `FIELDS` e implementa `apply()`. GUI,
CLI e JSON lo supportano senza altre modifiche.

## Licenza

Distribuito con licenza [MIT](LICENSE). © 2026 [LainX84](https://github.com/LainX84).
