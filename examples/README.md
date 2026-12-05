# Esempi di FileShift

🇮🇹 Italiano · [🇬🇧 English](README.en.md)

Le catene di metodi sono file JSON. In FileShift si importano dal pulsante 📂 del pannello
*Metodi di rinomina*, mentre da riga di comando si passano con `--preset`.

Le versioni inglesi degli stessi preset sono in [`presets/en/`](presets/en): `methods/` e
`recipes/`. Cambiano solo i nomi delle catene e i testi interni (elenchi, commenti, script di
esempio).

## `presets/it/methods/`: un esempio per ognuno dei 14 metodi

| # | File | Metodo (`type`) | Cosa fa |
|---|---|---|---|
| 1 | `01-newname-cartella-contatore.json` | `newname` | `<Dir> - <DirCounter:001>` |
| 2 | `02-case-title-ext-minuscola.json` | `case` | Title Case, estensione minuscola |
| 3 | `03-remove-primi-4-caratteri.json` | `remove` | rimuove `IMG_` per posizione |
| 4 | `04-remove-pattern-copia.json` | `remove_pattern` | ` - Copia`, `[*]` (wildcard), ` (n)` (regex) |
| 5 | `05-replace-data-iso-regex.json` | `replace` | `12-07-2024` → `2024-07-12` con gruppi `$3-$2-$1` |
| 6 | `06-insert-prefisso-cartella.json` | `insert` | `<Dir> - ` all'inizio |
| 7 | `07-move-data-in-fondo.json` | `move` | sposta una data alla fine del nome |
| 8 | `08-list-names-elenco.json` | `list_names` | nomi presi in ordine da un elenco |
| 9 | `09-replace-list-accenti-simboli.json` | `replace_list` | tabella `vecchio -> nuovo` |
| 10 | `10-timestamp-da-exif.json` | `timestamp` | date del file = data di scatto |
| 11 | `11-trim-pulizia-lunghezza.json` | `trim` | spazi, simboli, percorso ≤ 250 caratteri |
| 12 | `12-renumber-progressivo-per-cartella.json` | `renumber` | `001 - …` che riparte per cartella |
| 13 | `13-swap-artista-titolo.json` | `swap` | `Artista - Titolo` → `Titolo - Artista` |
| 14 | `14-script-python.json`, `14-script-javascript.json` | `script` | nomi generati da codice |

## `presets/it/recipes/`: combinazioni pronte

| File | Uso |
|---|---|
| `pagine-manga-001.json` | `01.webp` → `001.webp`, numerazione per cartella |
| `foto-data-scatto.json` | `2024-07-12_093512_001.jpg` + date del file allineate all'EXIF |
| `foto-gps-luogo.json` | data + coordinate GPS nel nome |
| `musica-id3.json` | `01 - Artista - Titolo.mp3` dai tag ID3 |
| `video-risoluzione-durata.json` | `Clip [1920x1080 00-03-25].mp4` |
| `pulizia-nomi.json` | underscore/punti in spazi, Title Case |
| `cartelle-anno-mese.json` | da usare con *Elementi: Cartelle*: `2024-07 Vacanze` |

## Riga di comando

Dai sorgenti usa `python FileShift.pyw <comando>`. Se hai installato il pacchetto con
`pip install .` puoi scrivere direttamente `fileshift <comando>`; con le build compilate
usa l'eseguibile `FileShift-cli`.

```bash
# anteprima (non modifica nulla)
fileshift preview ./Foto --preset examples/presets/it/recipes/foto-data-scatto.json

# esecuzione senza domande, con un modello rapido
fileshift run ./Manga --template "<DirCounter:001>" --ext webp --yes

# più metodi in linea: tipo:campo=valore;campo=valore  (\; per un ';' letterale)
fileshift run ./Musica --rule "replace:find=_;replace= " --rule "case:mode=title" -y

# wildcard e regex
fileshift run ./Docs --rule "remove_pattern:pattern=[*];match_mode=wildcard" -y
fileshift run ./Docs --rule "replace:find=(\d+)x(\d+);replace=S$1E$2;match_mode=regex" -y

# copia in un'altra cartella mantenendo le sottocartelle
fileshift run ./Scansioni --mode copy --dest ./Archivio --keep-structure \
    --preset examples/presets/it/methods/12-renumber-progressivo-per-cartella.json -y

# sposta
fileshift run ./Download --ext pdf --mode move --dest ./PDF --template "<Date:%Y-%m-%d> <Name>" -y

# solo date: data di modifica = data di scatto EXIF
fileshift run ./Foto --mode timestamps --rule "timestamp:source=exif;set_created=true" -y

# rinomina anche le cartelle (dal basso verso l'alto)
fileshift run ./Progetti --items both --rule "trim:strip_chars=-_" -y

# script
fileshift run ./File --rule '{"type":"script","language":"python","code":"return name.lower()"}' -y

# risultato in JSON (per altri script)
fileshift preview ./Foto -t "<EXIF:Model>_<Name>" --json > anteprima.json

# cronologia e annullamento
fileshift history
fileshift undo --last --yes
fileshift undo 20261205_101502_123456 --yes

# documentazione integrata
fileshift methods            # i 14 metodi
fileshift methods replace    # campi di un metodo
fileshift tags               # tutti i tag
```

Codici di uscita: `0` ok, `1` errori o problemi nell'anteprima, `2` uso errato, `3` annullato.

## Cartella di prova con 50.000 file

```bash
python examples/generate_test_files.py --count 50000 --dirs 200 --out test-files
fileshift preview test-files --template "<Dir>_<DirCounter:0001>" --limit 5
python examples/generate_test_files.py --out test-files --clean
```

Con `--lang en` le cartelle e i file generati hanno nomi inglesi e i messaggi sono in
inglese; senza, la lingua segue `FILESHIFT_LANG` o quella del sistema.
