"""Stato di preparazione delle nuove lingue. Nessuna conversione implicita in inglese."""
def installa(app):
    from flask import request, jsonify
    import profili

    def motivo(profilo):
        return profilo.get('motivo_non_disponibile') or 'Lingua in preparazione.'

    @app.before_request
    def controlla_lingua_preparazione():
        if request.method != 'POST' or request.path not in ('/api/traduci', '/api/chunk_traduci'):
            return None
        dati = request.get_json(silent=True) or {}
        if not isinstance(dati, dict):
            return None
        codice = (dati.get('a') or 'lis') if request.path == '/api/chunk_traduci' else (dati.get('lingua_segni') or 'lis')
        profilo = profili.LINGUE_SEGNI.get(codice, {})
        if profilo.get('abilitata', True) is False:
            return jsonify({'errore': motivo(profilo), 'codice_motivo': 'preparazione'}), 409
        return None

    @app.after_request
    def completa_stato_lingue(response):
        if request.path != '/api/lingue' or response.status_code != 200 or not response.is_json:
            return response
        dati = response.get_json()
        for voce in dati.get('segni', []):
            profilo = profili.LINGUE_SEGNI.get(voce.get('codice'), {})
            voce['abilitata'] = profilo.get('abilitata', True)
            if not voce['abilitata']:
                voce.update(disponibile=False, codice_motivo='preparazione', motivo=motivo(profilo))
            if profilo.get('traslitterazione'):
                voce['traslitterazione'] = profilo['traslitterazione']
        response.set_data(app.json.dumps(dati))
        return response
