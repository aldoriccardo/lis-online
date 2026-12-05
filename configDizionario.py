# -*- coding: utf-8 -*-
"""
configDizionario.py  -  CHI sono gli attori e DOVE sono i loro video.

Ogni attore e' UNA persona. Dentro la sua cartella: un video per parola, con il nome della parola
    grazie.mp4   buongiorno.mp4   valle d'aosta.mp4   grazie_2.mp4 (seconda versione)

Il Dizionario, la unLIS e la Gestione tecnica leggono SOLO questo elenco.
Dopo una modifica: riavvia l'app.
"""

# Cartella che contiene le cartelle degli attori.
# Se sposti tutto su un altro disco cambia SOLO questa riga
# (es. r"D:\NuovaLIS\vocabolarioLingue\Vocabolari_it").
CARTELLA_ATTORI = r"H:\NuovaLIS\Vocabolari_it"

# La libreria da cui sono nati i JSON della LIS (un video per parola, non e' un attore).
LIBRERIA_BASE = "vocabolario_originario"

# Gli attori hanno un nome neutro (attore1, attore2 ...): e' quello che si vede nelle pagine.
# "nota" serve solo a te per ricordare chi e': resta in questo file (e nella Gestione tecnica,
# che si apre solo da questo PC), non compare nel Dizionario ne' nella unLIS.
#   "cartella"   la sua cartella dentro CARTELLA_ATTORI (oppure un percorso completo)
#   "mano"       mano dominante: "DX", "SX" o "misto"
#   "id_vecchio" come si chiamava nel vecchio dizionario_lis (serve una volta sola, per spostare le riprese)
# NON cambiare il nome attoreN dopo aver lanciato «Aggiungi i nuovi attori» (si rifarebbe MediaPipe);
# la cartella invece si puo' rinominare quando vuoi (aggiorna la riga e riavvia l'app).
ATTORI = {
    "attore1": {"cartella": "vocabolario_SpreadTheSign", "mano": "SX", "nota": "Spread The Sign (spreadthesign.com)"},
    "attore2": {"cartella": "vocabolario_Svizzero",      "mano": "DX", "nota": "LIS svizzera (SGB-FSS)"},
    "attore3": {"cartella": "Erika",                     "mano": "DX", "nota": "Erika, SegniamoBimbi (YouTube)", "id_vecchio": "erika"},
    "attore4": {"cartella": "Alex Wonder",               "mano": "DX", "nota": "Alex Wonder, corso LIS (YouTube)", "id_vecchio": "alex_wonder"},
    "attore5": {"cartella": "Babbel uomo",                             "nota": "Babbel, uomo con barba", "id_vecchio": "babbel_uomo"},
    "attore6": {"cartella": "Babbel segnante",                         "nota": "Babbel, segnante", "id_vecchio": "babbel_segnante"},
    "attore7": {"cartella": "Babbel presentatrice",                    "nota": "Babbel, presentatrice", "id_vecchio": "babbel_presentatrice"},
    # <- qui sopra il Dizionario aggiunge da solo gli attori nuovi registrati con la webcam
}
