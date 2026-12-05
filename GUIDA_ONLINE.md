# Mettere online l'app LIS (gratis): Hugging Face + GitHub + Render

## Come è organizzato

| Pezzo | Dove va | Perché |
|---|---|---|
| Il programma (Python, pagine, immagini, avatar) | **GitHub** (circa 30 MB) | Render prende il codice da lì |
| I dizionari delle 15 lingue | dentro il programma, cartella `dati_online` (4 MB) | online **non serve MySQL**: niente database da pagare, niente dati che si cancellano |
| Le animazioni `.vrma` (17 GB) | **Hugging Face**, gratis | GitHub accetta al massimo 1 GB in tutto |
| Il sito vero e proprio | **Render**, piano Free | esegue il programma |

Sul tuo PC **non cambia niente**: l'app funziona come prima, con XAMPP e MySQL.
L'app capisce da sola quando è su Render e lì usa i file al posto di MySQL.

**Ordine consigliato:** prima mettere online solo la **LIS** (passi 1-4, così vedi subito se funziona), poi caricare le altre lingue con calma (passo 5).

---

## Passo 0. Preparare la cartella sul PC

1. Scarica `lis_render.zip` (allegato al messaggio).
2. Tasto destro → **Estrai tutto…** → per esempio in `H:\NuovaLIS\lis_render`.
3. **Non** metterla sopra la tua `flask_app`: è una copia separata solo per il sito.
4. Nel Prompt dei comandi, installa la libreria di Hugging Face nel tuo venv (una volta sola):
   ```
   H:\NuovaLIS\venv\Scripts\python.exe -m pip install -U huggingface_hub
   ```
   (se il tuo venv è in un'altra cartella, cambia il percorso)

---

## Passo 1. Creare l'account Hugging Face e il "token"

1. Vai su **https://huggingface.co/join** e crea un account gratuito (basta l'email). Il nome utente che scegli (es. `aldolis`) servirà dopo.
2. Conferma l'email.
3. Vai su **https://huggingface.co/settings/tokens** → **Create new token**.
4. Tipo di token: **Write**. Nome: `carica-vrma`. → **Create token**.
5. Copia il token (inizia con `hf_...`). **Non darlo a nessuno**, è come una password.
6. Nel Prompt dei comandi:
   ```
   H:\NuovaLIS\venv\Scripts\hf.exe auth login
   ```
   Incolla il token (non si vede mentre lo incolli, è normale) e premi Invio. Alla domanda "Add token as git credential?" rispondi `n`.

---

## Passo 2. Caricare le animazioni LIS su Hugging Face

Su Hugging Face ogni cartella può avere al massimo 10.000 file (la LIS ne ha 20.000). Lo script li divide da solo in 256 sottocartelle, senza occupare altro spazio sul disco.

1. Nel Prompt dei comandi entra nella cartella del sito:
   ```
   cd /d H:\NuovaLIS\lis_render
   ```
2. Lancia (sostituisci `TUO_NOME` con il tuo nome utente Hugging Face, e il percorso con quello dove hai davvero i `.vrma`):
   ```
   H:\NuovaLIS\venv\Scripts\python.exe strumenti_pc\carica_vrma_huggingface.py --vrma "H:\NuovaLIS\flask_app\static\vrma" --dataset TUO_NOME/lis-vrma-1 --lingue lis
   ```
3. Vedrai `lis: NNNNN animazioni pronte` e poi il caricamento. **Può durare ore** (dipende dalla tua connessione). Se si interrompe, rilancia **lo stesso comando**: riparte da dove era arrivato.
4. Alla fine controlla su `https://huggingface.co/datasets/TUO_NOME/lis-vrma-1` → scheda **Files**: devi vedere la cartella `lis` con le sottocartelle `00`, `01`, … `ff`.
5. Lo script ha anche scritto, nella cartella `lis_render\elenco_vrma`, i file `lis.txt` e `indirizzi.json`. **Servono al sito**: andranno su GitHub (passo 3).

> Il dataset deve restare **pubblico** (lo script lo crea così): il browser dei visitatori deve poter scaricare le animazioni.

---

## Passo 3. Caricare il programma su GitHub (dal browser)

1. Vai su **https://github.com** e accedi (o crea un account gratuito).
2. In alto a destra **+** → **New repository**.
   - Repository name: `lis-online`
   - Scegli **Private** (solo tu lo vedi; Render ci può accedere lo stesso).
   - **Non** spuntare "Add a README".
   - → **Create repository**.
3. Nella pagina che si apre, clicca il link **uploading an existing file**.
4. GitHub accetta **al massimo 100 file per volta**, quindi carichiamo in tre volte. Apri `H:\NuovaLIS\lis_render` in Esplora file, accanto al browser:
   - **Prima volta:** seleziona **solo la cartella `static`** e trascinala nella pagina di GitHub. Aspetta che finisca di caricare (l'elenco dei file compare sotto), poi in fondo premi **Commit changes**.
   - **Seconda volta:** nella pagina del repository **Add file** → **Upload files**. Seleziona **tutte le altre cartelle** (da `app_android` a `templates`, tranne `static`) e trascinale. Aspetta, poi **Commit changes**.
   - **Terza volta:** di nuovo **Add file** → **Upload files**. Seleziona **tutti i file sciolti** (quelli che non sono cartelle: `app.py`, `config.py`, `requirements.txt`, …) e trascinali. Aspetta, poi **Commit changes**.
5. Controlla che nella pagina del repository si vedano, tra gli altri: `app.py`, `requirements.txt`, `gunicorn.conf.py`, `prepara_online.py`, e le cartelle `static`, `dati_online`, `elenco_vrma` (con dentro `lis.txt` e `indirizzi.json`).
   - Se manca `.python-version` (i file che iniziano col punto a volte non si trascinano) non è un problema: al passo 4 mettiamo la versione di Python a mano.

---

## Passo 4. Creare il sito su Render

1. Vai su **https://render.com** → **Get Started** → accedi **con GitHub** (è il modo più semplice: così Render vede i tuoi repository).
2. Nel pannello: **+ New** → **Web Service**.
3. Se `lis-online` non compare: **Configure account** / **Connect GitHub** → dai accesso al repository `lis-online` → torna indietro.
4. Scegli `lis-online` → **Connect**.
5. Compila così:

| Campo | Valore |
|---|---|
| Name | `lis-online` (diventa l'indirizzo: `https://lis-online.onrender.com`, se libero) |
| Language | **Python 3** |
| Branch | `main` |
| Region | **Frankfurt (EU Central)** |
| Root Directory | (lascia vuoto) |
| Build Command | `pip install -r requirements.txt && python prepara_online.py` |
| Start Command | `gunicorn app:app` |
| Instance Type | **Free** |

6. Più in basso, **Environment Variables** → **Add Environment Variable**:
   - `PYTHON_VERSION` = `3.11.11`
7. **Deploy Web Service**.
8. Si apre la pagina dei messaggi (Logs). La prima volta ci vogliono **5-10 minuti** (installa spaCy e i modelli delle lingue). Alla fine devi leggere **"Your service is live"**.
9. Apri l'indirizzo in alto (es. `https://lis-online.onrender.com`). Prova `/lis`, scrivi una frase, premi Traduci: l'avatar deve segnare.

**Il microfono** funziona perché Render dà l'indirizzo `https://`.

---

## Passo 5. Le altre lingue (quando vuoi)

Su Hugging Face conviene non superare circa 100.000 file per dataset, quindi le lingue vanno divise in due dataset. Dalla cartella `H:\NuovaLIS\lis_render`:

```
H:\NuovaLIS\venv\Scripts\python.exe strumenti_pc\carica_vrma_huggingface.py --vrma "H:\NuovaLIS\flask_app\static\vrma" --dataset TUO_NOME/lis-vrma-1 --lingue bsl rsl lsf dgs

H:\NuovaLIS\venv\Scripts\python.exe strumenti_pc\carica_vrma_huggingface.py --vrma "H:\NuovaLIS\flask_app\static\vrma" --dataset TUO_NOME/lis-vrma-2 --lingue asl lse lgp libras arsl psl jsl hksl tsl ksl
```

Poi su GitHub, nel repository `lis-online`: entra nella cartella `elenco_vrma` → **Add file** → **Upload files** → trascina **tutti** i file della tua cartella `lis_render\elenco_vrma` (i nuovi `.txt` e `indirizzi.json`, che sostituiscono quelli vecchi) → **Commit changes**.
Render se ne accorge e **si aggiorna da solo** in qualche minuto.

---

## Aggiornare il sito in futuro

- **Hai aggiunto o corretto parole nel database (sul PC):** con XAMPP acceso, nella cartella `lis_render`:
  ```
  H:\NuovaLIS\venv\Scripts\python.exe strumenti_pc\esporta_dizionari_json.py
  ```
  poi carica su GitHub, dentro `dati_online`, i file `.json.gz` aggiornati. (Lo script legge MySQL con le impostazioni di `config.py`, sezione `MYSQL`.)
- **Hai creato nuove animazioni:** rilancia `carica_vrma_huggingface.py` per quella lingua (carica solo le nuove) e ricarica su GitHub i file di `elenco_vrma`.
- **Hai cambiato il programma (un `.py`, una pagina):** carica su GitHub il file cambiato nella cartella giusta. **Attenzione:** non copiare sopra `config.py`, `app.py`, `dizionario.py`, `chunker.py`, `multiparola.py`, `strutturatore.py`, `crea_database.py` le versioni del PC senza le modifiche per l'online (le parti nuove sono segnate con la parola "online").

---

## Cosa sapere del piano gratuito di Render

- **Si addormenta** dopo 15 minuti senza visite. Il primo che apre il sito aspetta **circa 1 minuto**, poi va veloce.
- **Memoria: 512 MB.** Basta per **una lingua dei segni alla volta**. Quando qualcuno passa a un'altra lingua, il server si riavvia da solo per liberare memoria: quella traduzione impiega **10-30 secondi** in più, poi torna normale. La RSL (russa) è la più pesante ed è vicina al limite.
- **Online sono spenti:** Gestione tecnica, Metti online, il Dizionario degli attori, il salvataggio delle "parole mancanti". Funzionano solo sul PC (lì richiedono MySQL e i `.bat`).
- La traduzione da un'altra lingua scritta usa il servizio gratuito MyMemory, che ha un limite di caratteri al giorno.
- **750 ore gratis al mese**: bastano per un sito acceso tutto il mese.

## Se qualcosa non va

| Cosa vedi | Cosa fare |
|---|---|
| Render: "Build failed" | Apri **Logs**, copia le ultime 30 righe e mandamele |
| Il sito si apre ma l'avatar non segna | In `elenco_vrma` su GitHub mancano `lis.txt` o `indirizzi.json`, oppure il dataset Hugging Face non è pubblico |
| Una lingua risulta "animazioni non ancora create" | Manca il suo file `<lingua>.txt` in `elenco_vrma` (passo 5) |
| Il sito è lentissimo la prima volta | È normale dopo la "pausa": aspetta 1 minuto |
