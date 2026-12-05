"""Mettere accanto a chunker.py ed eseguire: python diagnostica_proposizioni.py"""
import json
import chunker

FRASI = [
    'io domani vado al mare benché sia brutto tempo',
    'io domani vado al mare benchè sia brutto tempo',
    'io domani vado al mare ma sarà brutto tempo',
    'Marco è stanco.',
    'Marco ha mangiato la mela.',
    'Marco deve andare al mare.',
]

for frase in FRASI:
    print('\n' + '=' * 75)
    print('FRASE:', frase)
    try:
        risultato = chunker.dividi(frase, 'it')
        print('NUMERO PROPOSIZIONI:', len(risultato['proposizioni']))
        for p in risultato['proposizioni']:
            print('\nPROPOSIZIONE', p['id'], '|', p['ruolo'], '| dipende da', p['dipende_da'])
            print('TESTO:', p['testo'])
            print('NUCLEO:', json.dumps(p['nucleo'], ensure_ascii=False))
            print('TEMPO:', p['tempo'], '| CONNETTIVO:', p['connettivo'])
            print(' i | parola | lemma | POS | dipendenza | head | morfologia')
            for t in p['parole']:
                print(t['i'], t['testo'], t['lemma'], t['pos'], t['dep'], t['head'], t['morph'], sep=' | ')
    except Exception:
        import traceback
        traceback.print_exc()
