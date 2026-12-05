"""
Configurazione dell'app LIS. Modifica solo questo file per adattarla al tuo PC.
"""
import os

BASE = os.path.dirname(os.path.abspath(__file__))

# ------------------------------------------------------------------------------------------
# VERSIONE ONLINE (Render)
#   Su Render la variabile RENDER esiste sempre: l'app capisce da sola di essere online.
#   Online: niente MySQL (il dizionario e' letto da dati_online/*.json.gz),
#           le animazioni .vrma sono su Hugging Face (VRMA_URL), gestione tecnica spenta.
#   Sul PC tutto funziona come prima.
# ------------------------------------------------------------------------------------------
ONLINE = bool(os.environ.get("LIS_ONLINE") or os.environ.get("RENDER"))
# indirizzo del dataset Hugging Face con le animazioni, per esempio
#   https://huggingface.co/datasets/TUO_NOME/lis-vrma/resolve/main
VRMA_URL = os.environ.get("VRMA_URL", "")
# modelli spaCy piccoli (_sm) online: Render gratuito ha solo 512 MB di memoria
SPACY_PICCOLI = ONLINE or bool(os.environ.get("SPACY_PICCOLI"))
# quanti dizionari / modelli spaCy tenere in memoria insieme (online pochi, per la memoria)
MAX_IN_MEMORIA = int(os.environ.get("MAX_IN_MEMORIA", "1" if ONLINE else "100"))
# online: oltre questa memoria, cambiare lingua dei segni fa ripartire il processo (vedi app.py)
# online: l'app Android da scaricare e' quella in static/app/
if ONLINE:
    APP_ANDROID = os.path.join(BASE, "static", "app", "LIS_Mobile.apk")
MEMORIA_CAMBIO_MB = int(os.environ.get("MEMORIA_CAMBIO_MB", "230"))

# Lingua dei testi della pagina: "auto" (quella del browser) oppure "it","fr","es","en","de","pt","ru","ar","ur"
LINGUA_INTERFACCIA = "auto"
# Avatar e animazioni (servite dal browser)
AVATAR_FILE = "avatar/suzie.vrm"  # online maiuscole e minuscole contano: deve essere uguale al nome del file                      # avatar predefinito (dentro static/)
# cartelle dove la pagina cerca gli avatar .vrm da scegliere nel menu "Avatar"
AVATAR_DIRS = [os.path.join(BASE, "static", "avatar"),
               os.path.join(BASE, "..", "avatar_vrm")]
VRMA_DIR = os.path.join(BASE, "static", "vrma")      # una .vrma per segno
# ONLINE: gli avatar .vrm possono stare anche su Hugging Face, nella cartella "avatar" di questo dataset
# (caricati con:  hf upload aldopieraccini/lis-vrma-1 <cartella con i .vrm> avatar --repo-type dataset)
AVATAR_HF_REPO = os.environ.get("AVATAR_HF_REPO", "aldopieraccini/lis-vrma-1")
AVATAR_HF_CARTELLA = os.environ.get("AVATAR_HF_CARTELLA", "avatar")

# cartella degli mp4

DIZIONARIO_PASSWORD = os.environ.get("DIZIONARIO_PASSWORD", "aldo")
# ------------------------------------------------------------------------------------------
# DIZIONARIO
#   "cartella": il dizionario viene ricavato dai nomi dei file .vrma
#               (es. "maggiore_aggettivo.vrma" -> parola "maggiore", senso "aggettivo";
#                    "a-due-livelli.vrma"      -> espressione "a due livelli")
#   "mysql"   : il dizionario viene letto dalla tua tabella dei segni (XAMPP / MariaDB)
# ------------------------------------------------------------------------------------------
DIZIONARIO_SORGENTE = "cartella"   # usato solo dal motore "semplice"

# MOTORE di traduzione:
#   "lis"      : chunker -> tokenizer -> strutturatore, dizionario dal database MySQL (consigliato)
#   "semplice" : la prima versione a regole (lis_translate.py), dizionario dai nomi dei file
MOTORE = "lis"

MYSQL = {
    "host": "localhost",
    "port": 3306,
    "user": "root",
    "password": "",
    "database": "lis",
}
# La query deve restituire almeno due colonne con questi alias:
#   parola -> la parola o espressione italiana (es. "maggiore", "a due livelli")
#   file   -> il nome del file del segno SENZA estensione (es. "maggiore_aggettivo")
# e facoltativamente:
#   senso  -> categoria grammaticale/significato (es. "aggettivo", "verbo", "sostantivo")
# Adatta i nomi di tabella e colonne ai tuoi:
MYSQL_QUERY = "SELECT parola AS parola, file AS file, categoria AS senso FROM segni"

# ------------------------------------------------------------------------------------------
# TRADUZIONE
# ------------------------------------------------------------------------------------------
ORDINE_LIS = True          # riordina: tempo all'inizio, verbo in fondo, negazione e domande alla fine
DATTILOLOGIA = True        # parole non trovate (es. nomi propri) -> lettera per lettera, se le lettere esistono
VELOCITA_LETTERE = 1.6     # le lettere della dattilologia vengono eseguite piu' velocemente

# ------------------------------------------------------------------------------------------
# TRADUZIONE TESTUALE (pagina /traduttore): lingua di partenza -> lingua scritta di arrivo
#   "gemini" | "claude" | "argos" (offline) | "nessuno"
# Le chiavi si possono mettere qui oppure come variabili d'ambiente (piu' sicuro).
# ------------------------------------------------------------------------------------------

#TRADUTTORE = "argos"
TRADUTTORE = "deep"
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")  # MAI scrivere la chiave qui: il codice va su GitHub
GEMINI_MODELLO = "gemini-1.5-flash"       # controlla i nomi dei modelli disponibili su ai.google.dev
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
CLAUDE_MODELLO = "claude-haiku-4-5-20251001"
