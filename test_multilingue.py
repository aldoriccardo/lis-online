"""Prova il chunker su frasi in francese, spagnolo, inglese e russo:  python test_multilingue.py"""
import sys; sys.path.insert(0, ".")
import chunker
F = {
 "fr": ["Demain je dois aller chez le médecin parce que je ne vais pas bien.",
        "J'ai fait réparer la voiture et je suis rentré à la maison.",
        "Je vais manger une pomme.", "Marco est fatigué mais il veut sortir avec ses amis.",
        "Où allez-vous demain ?"],
 "es": ["Mañana tengo que ir al médico porque no me siento bien.",
        "Voy a comer una manzana.", "Estoy comiendo una manzana.",
        "Si llueve, no salimos y nos quedamos en casa.", "¿Dónde vas mañana?"],
 "en": ["Tomorrow I have to go to the doctor because I do not feel well.",
        "I am going to eat an apple.", "I will call you when I arrive in Rome.",
        "Marco is tired but he wants to go out with his friends.", "The book that you gave me was read by everyone.",
        "Where are you going tomorrow?"],
 "ru": ["Завтра я должен пойти к врачу, потому что мне плохо.",
        "Я не могу прийти, потому что я должен работать.", "Вчера мы ели пиццу и пошли в кино.",
        "Куда ты идёшь завтра?"],
}
for l, fr in F.items():
    for f in fr:
        chunker.stampa(chunker.dividi(f, l))
