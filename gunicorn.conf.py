"""
Impostazioni del server online (gunicorn). Render lo legge da solo all'avvio.

Render gratuito ha 512 MB di memoria. Ogni lingua dei segni carica un modello spaCy e il suo
dizionario (100-250 MB); Python non restituisce bene la memoria quando si cambia lingua.
Per non far "esplodere" il server, quando la memoria supera LIMITE_MEMORIA_MB il processo
finisce la richiesta e si riavvia da solo (10-30 secondi), ripartendo pulito.
"""
import os

bind = "0.0.0.0:" + os.environ.get("PORT", "10000")
workers = 1                 # un solo processo: con 512 MB non ce ne stanno due
worker_class = "sync"       # una richiesta alla volta: il riavvio per liberare memoria non perde richieste
timeout = 180               # la prima traduzione dopo l'avvio puo' essere lenta
graceful_timeout = 30
LIMITE_MB = int(os.environ.get("LIMITE_MEMORIA_MB", "450"))


def _memoria_mb():
    try:
        with open("/proc/self/statm") as f:
            return int(f.read().split()[1]) * os.sysconf("SC_PAGE_SIZE") // (1024 * 1024)
    except (OSError, ValueError):
        return 0


def post_request(worker, req, environ, resp):
    mb = _memoria_mb()
    if mb > LIMITE_MB and worker.alive:
        worker.log.info("Memoria %s MB (limite %s): riavvio del processo per liberarla", mb, LIMITE_MB)
        worker.alive = False
