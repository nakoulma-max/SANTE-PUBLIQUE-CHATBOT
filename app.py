# -*- coding: utf-8 -*-
from flask import Flask, render_template, request, jsonify, session, redirect, url_for
import json, os
from datetime import datetime

app = Flask(__name__)
app.secret_key = "chatbot_sante_burkina_2026"

# ── Fichiers de sauvegarde ──
F_MESSAGES     = "messages_sauvegardes.json"
F_UTILISATEURS = "utilisateurs.json"

# ============================================================
# UTILITAIRES JSON (remplace psycopg2 si DB non dispo)
# ============================================================
def lire(f):
    if os.path.exists(f):
        try:
            with open(f,"r",encoding="utf-8") as fp: return json.load(fp)
        except: return []
    return []

def ecrire(f, data):
    with open(f,"w",encoding="utf-8") as fp:
        json.dump(data, fp, ensure_ascii=False, indent=2)

def save_msg(email, auteur, contenu):
    msgs = lire(F_MESSAGES)
    msgs.append({"email":email,"auteur":auteur,"contenu":contenu,
                  "date":datetime.now().strftime("%Y-%m-%d %H:%M")})
    ecrire(F_MESSAGES, msgs)

def get_historique_email(email):
    return [m for m in lire(F_MESSAGES) if m.get("email")==email]

def save_user(nom, email):
    users = lire(F_UTILISATEURS)
    emails = [u["email"] for u in users]
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    if email not in emails:
        users.append({"nom":nom,"email":email,"date_inscription":now,
                       "derniere_connexion":now,"nb_messages":0})
        ecrire(F_UTILISATEURS, users)
        return True   # nouveau
    else:
        for u in users:
            if u["email"]==email: u["derniere_connexion"]=now
        ecrire(F_UTILISATEURS, users)
        return False  # retour

def inc_msg(email):
    users = lire(F_UTILISATEURS)
    for u in users:
        if u["email"]==email: u["nb_messages"]=u.get("nb_messages",0)+1
    ecrire(F_UTILISATEURS, users)

# ── Essai import DB optionnel ──
try:
    from database import init_database, rechercher_reponse, get_notifications
    DB_OK = True
    init_database()
    print("Base de donnees connectee.")
except Exception as e:
    DB_OK = False
    print(f"DB non disponible ({e}). Mode JSON actif.")

def get_notifs():
    if DB_OK:
        try: return get_notifications()
        except: pass
    return []

def chercher_reponse_db(msg):
    if DB_OK:
        try:
            r = rechercher_reponse(msg)
            if r: return r
        except: pass
    return None

# ============================================================
# REPONSES CHATBOT
# ============================================================
REPONSES = {
    "paludisme":
        "**Paludisme au Burkina Faso**\n\n"
        "Le paludisme est transmis par la piqure de moustiques anopheles.\n\n"
        "**Symptomes :** Fievre, frissons, maux de tete, vomissements.\n\n"
        "**Prevention :**\n"
        "• Dormir sous moustiquaire impregnee\n"
        "• Repulsifs anti-moustiques\n"
        "• Eliminer les eaux stagnantes\n"
        "• Porter des vetements longs le soir\n\n"
        "**Traitement :** Consultez un agent de sante en cas de fievre. Ne vous automediquez pas !",

    "vaccination":
        "**Programmes de Vaccination au Burkina Faso**\n\n"
        "Vaccins GRATUITS dans les centres de sante :\n\n"
        "• **BCG** – Tuberculose (naissance)\n"
        "• **Polio** – Poliomyelite\n"
        "• **Pentavalent** – Diphterie, Tetanos, Coqueluche, Hepatite B\n"
        "• **Meningite A** – MenAfriVac\n"
        "• **Rougeole** – 9 mois\n"
        "• **Fievre jaune** – 9 mois\n\n"
        "Rendez-vous au CSPS le plus proche et conservez le carnet de vaccination !",

    "hygiene":
        "**Mesures d'Hygiene Essentielles**\n\n"
        "**Lavage des mains (savon, 20 secondes) :**\n"
        "• Avant de manger\n• Apres les toilettes\n• Avant de preparer les repas\n\n"
        "**Eau potable :**\n"
        "• Boire de l'eau traitee ou bouillie\n• Couvrir les recipients\n\n"
        "**Environnement :**\n"
        "• Utiliser des latrines\n• Evacuer les ordures correctement\n\n"
        "Le lavage des mains previent 80 % des maladies infectieuses !",

    "cholera":
        "**Cholera – Prevention et Traitement**\n\n"
        "Le cholera se transmet par l'eau et aliments contamines.\n\n"
        "**Symptomes :** Diarrhee aqueuse abondante, vomissements, deshydratation rapide.\n\n"
        "**Prevention :**\n"
        "• Boire uniquement eau potable\n• Laver les aliments\n• Se laver les mains au savon\n\n"
        "**En cas de cholera :** C'est une URGENCE !\n"
        "1. Donnez des SRO immediatement\n"
        "2. Allez au centre de sante\n"
        "3. Isolez le malade",

    "vih":
        "**VIH/SIDA – Sensibilisation**\n\n"
        "**Le VIH se transmet par :**\n"
        "• Rapports sexuels non proteges\n• Sang contamine\n• Mere a l'enfant\n\n"
        "**Ne se transmet PAS par :** poignee de main, repas partage, moustiques.\n\n"
        "**Prevention :**\n"
        "• Utiliser des preservatifs\n• Faire le test de depistage (GRATUIT au CSPS)\n• Ne pas partager les objets tranchants\n\n"
        "Les femmes enceintes seropositives peuvent etre traitees pour proteger leur bebe.",

    "nutrition":
        "**Nutrition et Alimentation Saine**\n\n"
        "**Pour les enfants :**\n"
        "• Allaitement maternel exclusif jusqu'a 6 mois\n"
        "• Diversification alimentaire a partir de 6 mois\n\n"
        "**Groupes d'aliments :**\n"
        "• Glucides : mil, sorgho, mais, riz\n"
        "• Proteines : legumineuses, viande, poisson, oeufs\n"
        "• Vitamines : legumes verts, fruits\n\n"
        "**Signes de malnutrition :** amaigrissement, oedemes, cheveux roux → consultez un agent de sante !",

    "grossesse":
        "**Sante Maternelle et Infantile**\n\n"
        "**Pendant la grossesse :**\n"
        "• 4 consultations prenatales minimum\n"
        "• Fer et acide folique\n"
        "• Moustiquaire impregnee\n"
        "• Vaccin tetanos\n\n"
        "**Accouchement :** Accouchez dans un centre de sante.\n\n"
        "**Apres l'accouchement :**\n"
        "• Allaiter immediatement\n• Vaccinations du bebe dans les 72h\n"
        "• Planification familiale gratuite au CSPS",
}

REPONSE_URGENCE = (
    "**EN CAS D'URGENCE MEDICALE**\n\n"
    "Rendez-vous IMMEDIATEMENT au centre de sante le plus proche !\n\n"
    "**Numeros utiles au Burkina Faso :**\n"
    "• SAMU : **15**\n"
    "• Croix-Rouge Burkina : **+226 25 36 13 40**\n"
    "• Numero vert sante : **80 00 12 88** (gratuit)\n\n"
    "Ne tardez pas, votre vie est precieuse !"
)

REPONSE_AIDE = (
    "**Sujets disponibles :**\n\n"
    "1. **Paludisme** – symptomes, prevention, traitement\n"
    "2. **Vaccination** – calendrier, vaccins gratuits\n"
    "3. **Hygiene** – lavage des mains, eau potable\n"
    "4. **Cholera** – prevention, rehydratation\n"
    "5. **VIH/SIDA** – prevention, depistage\n"
    "6. **Nutrition** – alimentation, malnutrition\n"
    "7. **Maternite** – grossesse, accouchement\n\n"
    "Tapez le nom du sujet qui vous interesse !"
)

def generer_reponse(message):
    msg = message.lower().strip()

    # DB en priorite
    r = chercher_reponse_db(message)
    if r: return r

    if any(m in msg for m in ["urgence","mourir","mort","grave","inconscient","saignement","accident"]):
        return REPONSE_URGENCE
    if any(m in msg for m in ["bonjour","bonsoir","salut","hello","bonne journee","hi"]):
        return "Bonjour ! Comment puis-je vous aider aujourd'hui ?\nChoisissez un sujet ou posez votre question sur la sante !"
    if any(m in msg for m in ["aide","help","menu"]):
        return REPONSE_AIDE
    if any(m in msg for m in ["palud","malaria","fievre","moustique"]):
        return REPONSES["paludisme"]
    if any(m in msg for m in ["vaccin","immunis","bcg","polio","rougeole"]):
        return REPONSES["vaccination"]
    if any(m in msg for m in ["hygien","lavage","main","savon","propre"]):
        return REPONSES["hygiene"]
    if any(m in msg for m in ["cholera","diarrhee","deshydrat","sro"]):
        return REPONSES["cholera"]
    if any(m in msg for m in ["vih","sida","hiv","preservatif","seropositif"]):
        return REPONSES["vih"]
    if any(m in msg for m in ["nutrition","malnouris","aliment","manger","nourriture"]):
        return REPONSES["nutrition"]
    if any(m in msg for m in ["grossesse","maternite","enceinte","accouchement","prenatal","bebe"]):
        return REPONSES["grossesse"]
    if any(m in msg for m in ["merci","super","bravo","parfait"]):
        return "Je suis heureux d'avoir pu vous aider ! N'hesitez pas si vous avez d'autres questions."

    return ("Je n'ai pas bien compris votre question.\n\n"
            "Essayez de mentionner : paludisme, vaccination, hygiene, cholera, VIH, nutrition, grossesse.\n\n"
            "Ou tapez **aide** pour voir tous les sujets disponibles.")


# ============================================================
# ROUTES
# ============================================================

@app.route("/login", methods=["GET","POST"])
def login():
    if request.method == "POST":
        nom   = request.form.get("nom","").strip()
        email = request.form.get("email","").strip()
        if nom and email:
            session["nom"]   = nom
            session["email"] = email
            save_user(nom, email)
        return redirect(url_for("index"))
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

@app.route("/")
def index():
    if "nom" not in session:
        return redirect(url_for("login"))

    nom   = session.get("nom")
    email = session.get("email","")

    # Historique de l'utilisateur
    historique = []
    try:
        hist = get_historique_email(email)
        historique = [[m["auteur"], m["contenu"], m["date"]] for m in hist]
    except: pass

    # Notifications
    notifications = get_notifs()

    return render_template("index.html",
                           nom=nom,
                           notifications=notifications,
                           messages=historique)

@app.route("/chat", methods=["POST"])
def chat():
    if "nom" not in session:
        return jsonify({"reponse": "Session expiree. Veuillez vous reconnecter."})

    data    = request.get_json()
    message = data.get("message","").strip()
    email   = session.get("email","inconnu")

    if not message:
        return jsonify({"reponse": "Veuillez ecrire un message."})

    reponse = generer_reponse(message)

    save_msg(email, "user", message)
    save_msg(email, "bot",  reponse)
    inc_msg(email)

    return jsonify({"reponse": reponse})

@app.route("/historique")
def historique():
    email = session.get("email","")
    return jsonify(get_historique_email(email))

# ── DASHBOARD ADMIN ──
@app.route("/admin")
def admin():
    utilisateurs = lire(F_UTILISATEURS)
    messages     = lire(F_MESSAGES)
    stats = {
        "nb_utilisateurs": len(utilisateurs),
        "nb_messages":     len(messages),
        "nb_questions":    len([m for m in messages if m.get("auteur")=="user"]),
    }
    return render_template("admin.html",
                           utilisateurs=utilisateurs,
                           messages=messages,
                           stats=stats)

@app.route("/admin/messages/<email>")
def admin_messages(email):
    return jsonify(get_historique_email(email))

# ============================================================
if __name__ == "__main__":
    print("Demarrage SanteBot – Burkina Faso")
    print("Chatbot : http://127.0.0.1:5000")
    print("Admin   : http://127.0.0.1:5000/admin")
    app.run(debug=True, host="0.0.0.0", port=5000)