# extension-compiler

Repo compilatore del generatore one-click di estensioni App Inventor.
Non va usato a mano: lo chiama il Worker Cloudflare tramite
`workflow_dispatch` (`.github/workflows/build.yml`), passandogli la spec
guidata JSON. Il workflow installa JDK 17 + Rush, genera il Java dai
modelli chiusi di `guided.py` (niente Java libero dell'utente), compila
con `generator.py`, applica i fix `.aix` noti e pubblica l'`.aix` come
release asset `job-<job_id>`, che il Worker serve in download.

File:
- `guided.py` — modelli guidati (calcolo/contatore/testo/logica) e
  validazione; unico posto dove nasce il corpo Java dei metodi.
- `generator.py` — generazione progetto Rush, compilazione, fix `.aix`.
  Legge `JAVA_HOME` e `RUSH_BIN` dall'ambiente.
- `scripts/build_from_spec.py` — entry point: spec JSON -> `.aix`.
- Rush è installato dall'action ufficiale `shreyashsaitwal/rush-cli@v2`
  (JDK 17 incluso, runtime App Inventor in cache); il workflow passa
  `RUSH_BIN=~/.rush/bin/rush` al generatore. Verificato 2026-12-22.
- `template/icon.png` — icona di default delle estensioni generate.

Pulizia: ogni job crea una release `job-<id>`. Ogni tanto vanno cancellate
le vecchie (Releases > elimina), oppure si aggiunge uno scheduled workflow
di pulizia. Gli artifact di backup scadono da soli dopo 7 giorni.
