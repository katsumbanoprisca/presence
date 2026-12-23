# Registre de présence

1. Installer Python 3.10 ou plus récent.
2. Dans ce dossier : `pip install -r requirements.txt`
3. Lancer : `python app.py` (Internet requis la première fois pour télécharger les modèles).
4. Ouvrir http://localhost:5000, inscrire chaque personne, puis « Démarrer le pointage ».

## Depuis un téléphone (même Wi-Fi)

- Windows (PowerShell) : `$env:ADMIN_PASSWORD="votre-mot-de-passe"; python app.py --reseau`
- Mac / Linux : `ADMIN_PASSWORD="votre-mot-de-passe" python app.py --reseau`

Ouvrir `https://ADRESSE-IP-DU-PC:5000` et accepter l'avertissement du certificat local.
Le nom d'utilisateur est libre. Ceci est prévu pour des tests, pas pour une mise en ligne.

## À savoir

- L'heure limite se règle avec `HEURE_LIMITE` dans app.py.
- Une photo peut tromper la reconnaissance : gardez une surveillance.
- Demandez l'accord des personnes (des parents pour des élèves). « Supprimer » efface leurs données.
