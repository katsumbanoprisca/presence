"""Gestion de présence par reconnaissance faciale (Flask + OpenCV + SQLite)."""
import base64, csv, io, os, sqlite3, sys, urllib.request
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
from flask import Flask, Response, jsonify, render_template, request

BASE = Path(__file__).parent
DB = BASE / "presence.db"
HEURE_LIMITE = "08:30"   # après cette heure : en retard
SEUIL = 0.40             # plus haut = plus strict
MOT_DE_PASSE = os.environ.get("ADMIN_PASSWORD", "")

ZOO = "https://github.com/opencv/opencv_zoo/raw/main/models/"
MODELES = {
    "yunet.onnx": ZOO + "face_detection_yunet/face_detection_yunet_2023mar.onnx",
    "sface.onnx": ZOO + "face_recognition_sface/face_recognition_sface_2021dec.onnx",
}
for nom, url in MODELES.items():
    if not (BASE / nom).exists():
        print("Téléchargement de", nom, "...")
        urllib.request.urlretrieve(url, BASE / (nom + ".tmp"))
        (BASE / (nom + ".tmp")).rename(BASE / nom)

detecteur = cv2.FaceDetectorYN.create(str(BASE / "yunet.onnx"), "", (320, 320), 0.8)
reconnaisseur = cv2.FaceRecognizerSF.create(str(BASE / "sface.onnx"), "")
app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024


def base():
    db = sqlite3.connect(DB)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


with base() as db:
    db.executescript("""
    CREATE TABLE IF NOT EXISTS personnes(
        id INTEGER PRIMARY KEY, nom TEXT UNIQUE NOT NULL, empreinte BLOB NOT NULL);
    CREATE TABLE IF NOT EXISTS presences(
        personne_id INTEGER REFERENCES personnes(id) ON DELETE CASCADE,
        jour TEXT, heure TEXT, statut TEXT, UNIQUE(personne_id, jour));
    """)


def visages(data_url):
    """Renvoie [(boîte, empreinte)] pour chaque visage de l'image."""
    brut = base64.b64decode(data_url.split(",")[1])
    image = cv2.imdecode(np.frombuffer(brut, np.uint8), cv2.IMREAD_COLOR)
    h, w = image.shape[:2]
    detecteur.setInputSize((w, h))
    _, trouves = detecteur.detect(image)
    resultat = []
    for v in (trouves if trouves is not None else []):
        emp = reconnaisseur.feature(reconnaisseur.alignCrop(image, v)).copy()
        boite = [float(v[0] / w), float(v[1] / h), float(v[2] / w), float(v[3] / h)]
        resultat.append((boite, emp))
    return resultat


@app.before_request
def proteger():
    if MOT_DE_PASSE:
        auth = request.authorization
        if not auth or auth.password != MOT_DE_PASSE:
            return Response("Connexion requise", 401,
                            {"WWW-Authenticate": 'Basic realm="Presence"'})


@app.get("/")
def accueil():
    return render_template("index.html")


@app.post("/inscrire")
def inscrire():
    d = request.get_json()
    nom = d.get("nom", "").strip()
    trouves = visages(d["image"])
    if not nom or len(trouves) != 1:
        return jsonify(message="Saisissez un nom et placez un seul visage devant la caméra."), 400
    try:
        with base() as db:
            db.execute("INSERT INTO personnes(nom, empreinte) VALUES(?, ?)",
                       (nom, trouves[0][1].astype(np.float32).tobytes()))
    except sqlite3.IntegrityError:
        return jsonify(message="Ce nom est déjà inscrit."), 400
    return jsonify(message=f"{nom} est inscrit.")


@app.post("/reconnaitre")
def reconnaitre():
    trouves = visages(request.get_json()["image"])
    maintenant = datetime.now()
    sortie = []
    with base() as db:
        connus = db.execute("SELECT * FROM personnes").fetchall()
        for boite, emp in trouves:
            meilleur, score = None, SEUIL
            for p in connus:
                ref = np.frombuffer(p["empreinte"], np.float32).reshape(1, -1)
                s = reconnaisseur.match(emp, ref, cv2.FaceRecognizerSF_FR_COSINE)
                if s > score:
                    meilleur, score = p, s
            if meilleur:
                heure = maintenant.strftime("%H:%M:%S")
                statut = "En retard" if heure[:5] > HEURE_LIMITE else "Présent"
                db.execute("INSERT OR IGNORE INTO presences VALUES(?, ?, ?, ?)",
                           (meilleur["id"], maintenant.date().isoformat(), heure, statut))
            sortie.append({"boite": boite, "nom": meilleur["nom"] if meilleur else "Inconnu"})
    return jsonify(sortie)


def liste_du_jour():
    with base() as db:
        return [dict(r) for r in db.execute(
            """SELECT p.id, p.nom, COALESCE(x.statut, 'Absent') statut,
                      COALESCE(x.heure, '-') heure
               FROM personnes p LEFT JOIN presences x
                 ON x.personne_id = p.id AND x.jour = ?
               ORDER BY p.nom""", (datetime.now().date().isoformat(),))]


@app.get("/presences")
def presences():
    return jsonify(liste_du_jour())


@app.post("/supprimer")
def supprimer():
    with base() as db:
        db.execute("DELETE FROM personnes WHERE id = ?", (request.get_json()["id"],))
    return jsonify(message="Personne supprimée.")


@app.get("/export.csv")
def export():
    f = io.StringIO()
    w = csv.writer(f, delimiter=";")
    w.writerow(["Nom", "Statut", "Heure"])
    for r in liste_du_jour():
        nom = r["nom"]
        if nom.startswith(("=", "+", "-", "@")):
            nom = "'" + nom
        w.writerow([nom, r["statut"], r["heure"]])
    return Response("\ufeff" + f.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=presences.csv"})


if __name__ == "__main__":
    reseau = "--reseau" in sys.argv   # accès depuis un téléphone
    if reseau and not MOT_DE_PASSE:
        sys.exit("Définissez d'abord ADMIN_PASSWORD.")
    app.run(host="0.0.0.0" if reseau else "127.0.0.1", port=5000,
            ssl_context="adhoc" if reseau else None)
