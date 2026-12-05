# Changelog

🇮🇹 Italiano · [🇬🇧 English](CHANGELOG.en.md)

Formato basato su [Keep a Changelog](https://keepachangelog.com/it/1.1.0/);
il progetto segue il [Semantic Versioning](https://semver.org/lang/it/).

## [1.0.0] - 2026-12-05

Prima versione pubblica.

### Interfaccia
- GUI PySide6 con anteprima virtuale pensata per **50.000+ file**: filtro, ordinamento
  naturale (1, 2, … 10), stati per riga (OK, conflitto, nome non valido, …) e lavoro in
  background con barra di avanzamento e annullamento.
- Temi **Chiaro / Scuro / Automatico** (segue il tema del sistema operativo).
- Interfaccia in **Italiano e Inglese** (GUI, CLI, metodi, tag e messaggi), scelta da
  *Opzioni → Lingua* oppure con `--lang` / `FILESHIFT_LANG`.
- **Altre lingue con un file JSON** (`lang/FileShift-i18n-<codice>.json`), senza
  ricompilare: il catalogo inglese fa da modello, i testi mancanti ricadono sull'inglese, il
  menu mostra la percentuale tradotta. *Nuova traduzione…* nel menu e
  `fileshift languages --new/--check` per i traduttori.
- Ripresa dell'**ultima catena di metodi** alla riapertura e menu *Catene usate di recente*.
- **Contatore** dei file rinominati nella sessione corrente nella barra di stato.
- Colonne di anteprima **Info** (tag a scelta), **Nuova data** e **Destinazione**.

### Metodi di rinomina
- **14 metodi**: Nuovo nome con tag, Maiuscole/minuscole, Rimuovi parte, Rimuovi pattern,
  Sostituisci, Inserisci, Sposta parte, Nomi da elenco, Sostituisci da elenco, Data/ora,
  Pulisci/accorcia, Numerazione, Scambia, Script.
- Ricerca **testo / wildcard (`*` `?`) / Regex** nei metodi basati su pattern.
- **Script** Python (con timeout per file) e JavaScript (Node.js o `quickjs`).
- Catene di metodi salvabili e caricabili in JSON; preset di esempio in `examples/presets/`.

### Tag e metadati
- Tag di file, cartelle, contatori, date, **EXIF**, **XMP** (anche sidecar), **GPS**,
  **ID3/audio** e **video** (pymediainfo o ffprobe), letti solo su richiesta e con cache LRU.

### Esecuzione e sicurezza
- Gestione delle **collisioni** e degli scambi di nome (A↔B) con nomi temporanei solo quando
  servono; file e/o **cartelle** (rinomina dal basso verso l'alto).
- Modalità batch **Rinomina**, **Copia**, **Sposta** (anche mantenendo la struttura) e
  **Solo data/ora** (modifica, accesso e creazione).
- **Undo** e **Cronologia** basati su log JSON delle operazioni, con recupero dopo
  un'interruzione improvvisa.
- Supporto **Unicode** completo (NFC su macOS, percorsi lunghi su Windows, log UTF-8).

### Riga di comando e build
- **CLI** (`run`, `preview`, `undo`, `history`, `methods`, `tags`) con output `--json`;
  `pip install .` crea i comandi `fileshift` e `fileshift-gui`.
- Unico avvio dalla radice del progetto: `FileShift.pyw`.
- Due distribuzioni distinte per sistema: **installata** (setup Windows con Inno Setup, per
  utente o per tutti, menu contestuale delle cartelle e PATH facoltativi; `.dmg` per macOS;
  `.deb` per Linux) e **portable** (archivio con `portable.txt`, dati e traduzioni accanto
  all'eseguibile).
- Build con PyInstaller o Nuitka (GUI + `FileShift-cli`) e workflow GitHub Actions su
  **Node 24** per Windows, Linux e macOS.

[1.0.0]: https://github.com/LainX84/FileShift/releases/tag/v1.0.0
