import psycopg2
import psycopg2.extras

# ============================================================
# CONFIGURATION DE LA CONNEXION POSTGRESQL
# ============================================================
DB_CONFIG = {
    "host":     "localhost",
    "port":     "5432",
    "dbname":   "INFORMATION SUR LA SANTE PUBLIQUE",   # ← nom de votre base de données
    "user":     "postgres",        # ← votre utilisateur PostgreSQL
    "password": "774175Ya",       # ← votre mot de passe
    "options":  "-c search_path=sp_op",
}

def sauvegarder_utilisateur(nom, email):
    try:
        conn = psycopg2.connect(**DB_CONFIG)
        cur = conn.cursor()

        cur.execute("""
            INSERT INTO utilisateurs (nom, email, date_connexion)
            VALUES (%s, %s, NOW())
        """, (nom, email))

        conn.commit()
        cur.close()
        conn.close()

    except Exception as e:
        print("Erreur sauvegarde utilisateur :", e)
def get_connection():
    """Retourne une connexion PostgreSQL sur le schéma sp_op."""
    return psycopg2.connect(**DB_CONFIG)


# ============================================================
# INITIALISATION COMPLÈTE DE LA BASE DE DONNÉES
# ============================================================
def init_database():
    """Crée le schéma et toutes les tables si elles n'existent pas encore."""
    conn = get_connection()
    cur = conn.cursor()

    # ── Schéma ───────────────────────────────────────────────
    cur.execute("CREATE SCHEMA IF NOT EXISTS sp_op;")

    # ── 1. utilisateurs ──────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS sp_op.utilisateurs (
            id          SERIAL PRIMARY KEY,
            nom         VARCHAR(100) NOT NULL,
            telephone   VARCHAR(20) UNIQUE,
            email       VARCHAR(150),
            localite    VARCHAR(100),
            date_inscription TIMESTAMP DEFAULT NOW(),
            actif       BOOLEAN DEFAULT TRUE
        );
    """)

    # ── 2. administrateurs ───────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS sp_op.administrateurs (
            id               SERIAL PRIMARY KEY,
            username         VARCHAR(50) NOT NULL UNIQUE,
            password_hash    VARCHAR(255) NOT NULL,
            email            VARCHAR(150) NOT NULL UNIQUE,
            role             VARCHAR(20) DEFAULT 'admin',
            derniere_connexion TIMESTAMP,
            actif            BOOLEAN DEFAULT TRUE
        );
    """)

    # ── 3. themes_sante ──────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS sp_op.themes_sante (
            id          SERIAL PRIMARY KEY,
            nom         VARCHAR(100) NOT NULL,
            description TEXT,
            categorie   VARCHAR(50) NOT NULL,
            actif       BOOLEAN DEFAULT TRUE
        );
    """)

    # ── 4. reponses_bot ──────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS sp_op.reponses_bot (
            id              SERIAL PRIMARY KEY,
            theme_id        INTEGER REFERENCES sp_op.themes_sante(id),
            intent          VARCHAR(100) NOT NULL,
            mots_cles       TEXT[] NOT NULL,
            texte_reponse   TEXT NOT NULL,
            langue          VARCHAR(10) DEFAULT 'fr',
            sources         TEXT,
            date_creation   TIMESTAMP DEFAULT NOW(),
            nb_utilisations INTEGER DEFAULT 0
        );
    """)

    # ── 5. conversations ─────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS sp_op.conversations (
            id              SERIAL PRIMARY KEY,
            utilisateur_id  INTEGER REFERENCES sp_op.utilisateurs(id),
            date_debut      TIMESTAMP DEFAULT NOW() NOT NULL,
            date_fin        TIMESTAMP,
            statut          VARCHAR(20) DEFAULT 'active',
            canal           VARCHAR(20) DEFAULT 'web',
            nb_messages     INTEGER DEFAULT 0
        );
    """)

    # ── 6. messages ──────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS sp_op.messages (
            id              SERIAL PRIMARY KEY,
            conversation_id INTEGER REFERENCES sp_op.conversations(id),
            contenu         TEXT NOT NULL,
            auteur          VARCHAR(10) NOT NULL CHECK (auteur IN ('user', 'bot')),
            timestamp       TIMESTAMP DEFAULT NOW(),
            intent_detecte  VARCHAR(100),
            score_confiance NUMERIC(5,4),
            reponse_id      INTEGER REFERENCES sp_op.reponses_bot(id)
        );
    """)

    # ── 7. notifications ─────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS sp_op.notifications (
            id               SERIAL PRIMARY KEY,
            utilisateur_id   INTEGER REFERENCES sp_op.utilisateurs(id),
            canal            VARCHAR(10) NOT NULL DEFAULT 'web',
            sujet            VARCHAR(200),
            message          TEXT NOT NULL,
            theme_id         INTEGER REFERENCES sp_op.themes_sante(id),
            date_envoi       TIMESTAMP,
            date_programmee  TIMESTAMP,
            statut           VARCHAR(20) DEFAULT 'en_attente',
            tentatives       INTEGER DEFAULT 0
        );
    """)

    # ── Index utiles ─────────────────────────────────────────
    cur.execute("CREATE INDEX IF NOT EXISTS idx_reponses_mots_cles   ON sp_op.reponses_bot USING gin(mots_cles);")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_reponses_intent       ON sp_op.reponses_bot(intent);")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_messages_conv         ON sp_op.messages(conversation_id);")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_themes_actifs         ON sp_op.themes_sante(id) WHERE actif = TRUE;")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_notifs_statut         ON sp_op.notifications(statut);")

    # ── Données initiales (seulement si reponses_bot est vide) ─
    cur.execute("SELECT COUNT(*) FROM sp_op.reponses_bot;")
    if cur.fetchone()[0] == 0:
        _inserer_donnees_initiales(cur)
        print("📦 Données initiales insérées.")
    else:
        cur.execute("SELECT COUNT(*) FROM sp_op.reponses_bot;")
        nb = cur.fetchone()[0]
        print(f"📋 {nb} réponses déjà présentes dans reponses_bot.")

    conn.commit()
    cur.close()
    conn.close()

    # Vérification finale — liste toutes les tables trouvées
    conn2 = get_connection()
    cur2 = conn2.cursor()
    cur2.execute("""
        SELECT table_name FROM information_schema.tables
        WHERE table_schema = 'sp_op'
        ORDER BY table_name;
    """)
    tables = [r[0] for r in cur2.fetchall()]
    cur2.close()
    conn2.close()
    print(f"✅ Tables dans sp_op ({len(tables)}) : {', '.join(tables)}")


def _inserer_donnees_initiales(cur):
    """Insère les thèmes et réponses de base."""

    # Thèmes santé
    themes = [
        ("Paludisme",          "Prévention et traitement du paludisme",            "maladie"),
        ("Vaccination",        "Calendrier vaccinal et campagnes",                  "prévention"),
        ("Hygiène",            "Hygiène de base et eau potable",                    "prévention"),
        ("Choléra",            "Prévention et réhydratation",                       "maladie"),
        ("VIH/SIDA",           "Prévention, dépistage et traitement",               "maladie"),
        ("Nutrition",          "Alimentation équilibrée et malnutrition",           "nutrition"),
        ("Santé Maternelle",   "Grossesse, accouchement et soins du nourrisson",    "maternite"),
    ]
    cur.executemany(
        "INSERT INTO sp_op.themes_sante (nom, description, categorie) VALUES (%s, %s, %s);",
        themes
    )

    # Récupérer les IDs des thèmes
    cur.execute("SELECT id, nom FROM sp_op.themes_sante ORDER BY id;")
    ids = {row[1]: row[0] for row in cur.fetchall()}

    # Réponses du bot
    reponses = [
        (
            ids["Paludisme"], "paludisme_info",
            ["paludisme", "malaria", "moustique", "fièvre", "frisson", "plasmodium"],
            """🦟 **PALUDISME (Malaria)**

**Symptômes :** Fièvre, frissons, maux de tête, vomissements, fatigue intense.

**Prévention :**
• Dormir sous une moustiquaire imprégnée chaque nuit
• Utiliser des répulsifs anti-moustiques
• Éliminer les eaux stagnantes autour de chez vous

**Traitement :**
• Consultez un agent de santé dès les premiers symptômes
• Ne vous automédifiez pas
• Les CTA (Combinaisons Thérapeutiques à base d'Artémisinine) sont disponibles dans les CSPS

📍 Rendez-vous au CSPS le plus proche pour un test de dépistage rapide (TDR)."""
        ),
        (
            ids["Vaccination"], "vaccination_info",
            ["vaccin", "vaccination", "vacciner", "immunisation", "calendrier", "BCG", "polio", "rougeole"],
            """💉 **VACCINATION AU BURKINA FASO**

**Vaccins gratuits pour les enfants :**
• BCG (tuberculose) – à la naissance
• Polio, DTC-HepB-Hib – à 6, 10 et 14 semaines
• Méningite A – à 15 mois
• Rougeole/Rubéole – à 9 et 15 mois

**Vaccins pour les femmes enceintes :**
• VAT (Vaccin Anti-Tétanique) – obligatoire

**Où se vacciner ?**
Tous les CSPS proposent la vaccination **GRATUITEMENT**.

📞 Renseignements : Direction Générale de la Santé – **25 25 25 25**"""
        ),
        (
            ids["Hygiène"], "hygiene_info",
            ["hygiène", "lavage", "mains", "eau", "propre", "potable", "savon", "assainissement"],
            """🧼 **HYGIÈNE ET EAU POTABLE**

**Lavez-vous les mains avec du savon :**
• Avant de manger et préparer les repas
• Après les toilettes
• Après avoir changé un bébé

**Eau potable :**
• Faites bouillir l'eau 5 minutes avant de la boire
• Utilisez des pastilles de chlore (disponibles en CSPS)
• Couvrez toujours vos récipients d'eau

**Assainissement :**
• Utilisez toujours les latrines
• Évitez la défécation en plein air"""
        ),
        (
            ids["Choléra"], "cholera_info",
            ["choléra", "diarrhée", "vomissement", "déshydratation", "réhydratation", "SRO"],
            """⚠️ **CHOLÉRA ET DIARRHÉES**

**Signes d'alarme :**
Selles aqueuses fréquentes, vomissements, déshydratation rapide.

**Traitement immédiat – Solution de Réhydratation Orale (SRO) :**
→ 1 litre d'eau propre + 6 cuillères de sucre + 1 cuillère de sel
Donnez à boire fréquemment en petites gorgées.

**Prévention :**
• Boire uniquement de l'eau bouillie ou traitée
• Laver les fruits et légumes
• Cuire les aliments à bonne température

🚨 Si diarrhée > 24h ou présence de sang : **CONSULTEZ IMMÉDIATEMENT**"""
        ),
        (
            ids["VIH/SIDA"], "vih_info",
            ["VIH", "SIDA", "HIV", "AIDS", "sexuel", "préservatif", "dépistage", "séropositif", "ARV"],
            """🔴 **VIH/SIDA**

**Modes de transmission :**
• Relations sexuelles non protégées
• Partage de seringues contaminées
• De la mère à l'enfant (grossesse, accouchement, allaitement)

**Prévention :**
• Utiliser un préservatif à chaque rapport
• Se faire dépister régulièrement
• Ne pas partager les objets tranchants

**Dépistage gratuit** dans tous les CSPS du Burkina Faso.

**Traitement :**
Les antirétroviraux (ARV) sont disponibles **GRATUITEMENT**.

📞 Centre Muraz : **20 97 01 02**"""
        ),
        (
            ids["Nutrition"], "nutrition_info",
            ["nutrition", "malnutrition", "alimentation", "maigre", "manger", "nourriture", "plumpy", "allaitement"],
            """🥗 **NUTRITION ET ALIMENTATION**

**Alimentation équilibrée :**
• Céréales : mil, sorgho, maïs, riz
• Légumineuses : haricots, niébé, soja
• Légumes et fruits : tomates, mangues, goyaves
• Protéines : poisson, viande, œufs

**Malnutrition chez l'enfant :**
Signes : amaigrissement, cheveux décolorés, gonflement des pieds.
→ Consultez immédiatement le CSPS
→ Aliments thérapeutiques (Plumpy'Nut) disponibles gratuitement

**Allaitement maternel :**
• Exclusif jusqu'à 6 mois
• Continuer jusqu'à 2 ans avec compléments alimentaires"""
        ),
        (
            ids["Santé Maternelle"], "maternite_info",
            ["grossesse", "maternité", "enceinte", "accouchement", "prénatal", "CPN", "bébé", "naissance", "nourrisson"],
            """👶 **SANTÉ MATERNELLE ET INFANTILE**

**Pendant la grossesse :**
• Faites au moins 4 consultations prénatales (CPN)
• Prenez les comprimés de fer et d'acide folique
• Dormez sous moustiquaire imprégnée
• Vaccinez-vous contre le tétanos (VAT)

**Accouchement :**
• Accouchez TOUJOURS dans un centre de santé
• L'accouchement assisté est **gratuit** pour les femmes

**Après la naissance :**
• Allaitez immédiatement (le colostrum est un vaccin naturel)
• Vaccination du nourrisson dans les 24h (BCG, Polio)
• Pesée mensuelle de l'enfant au CSPS

📍 Consultations prénatales **GRATUITES** dans tous les CSPS."""
        ),
    ]

    cur.executemany("""
        INSERT INTO sp_op.reponses_bot
            (theme_id, intent, mots_cles, texte_reponse, langue)
        VALUES (%s, %s, %s, %s, 'fr');
    """, reponses)

    # Notification de bienvenue
    cur.execute("""
        INSERT INTO sp_op.notifications (canal, sujet, message, statut, date_envoi)
        VALUES ('web', 'Bienvenue sur SantéBot',
                'Posez vos questions sur la santé au Burkina Faso. Je suis là pour vous aider !',
                'envoye', NOW());
    """)

    print("📦 Données initiales insérées (thèmes + réponses + notification).")


# ============================================================
# RECHERCHE DE RÉPONSE dans sp_op.reponses_bot
# ============================================================
def rechercher_reponse(message):
    """
    Cherche la meilleure réponse dans sp_op.reponses_bot.
    Stratégie en 3 niveaux :
      1. Correspondance sur mots_cles[] (tableau PostgreSQL natif)
      2. Recherche fulltext français (plainto_tsquery)
      3. Fallback ILIKE mot par mot
    Incrémente nb_utilisations sur la réponse trouvée.
    """
    msg_lower = message.lower().strip()
    mots = [m for m in msg_lower.split() if len(m) > 2]

    conn = get_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

    reponse_id = None
    texte = None

    # ── Niveau 1 : mots_cles[] && ARRAY[...] ────────────────
    if mots:
        cur.execute("""
            SELECT r.id, r.texte_reponse,
                   cardinality(ARRAY(
                       SELECT unnest(r.mots_cles)
                       INTERSECT
                       SELECT unnest(%s::text[])
                   )) AS score
            FROM sp_op.reponses_bot r
            JOIN sp_op.themes_sante t ON t.id = r.theme_id
            WHERE r.mots_cles && %s::text[]
              AND r.langue = 'fr'
              AND t.actif = TRUE
            ORDER BY score DESC, r.nb_utilisations DESC
            LIMIT 1;
        """, (mots, mots))
        row = cur.fetchone()
        if row:
            reponse_id = row["id"]
            texte = row["texte_reponse"]

    # ── Niveau 2 : fulltext français ─────────────────────────
    if not texte:
        cur.execute("""
            SELECT r.id, r.texte_reponse
            FROM sp_op.reponses_bot r
            JOIN sp_op.themes_sante t ON t.id = r.theme_id
            WHERE to_tsvector('french',
                      r.texte_reponse || ' ' || array_to_string(r.mots_cles, ' '))
                  @@ plainto_tsquery('french', %s)
              AND r.langue = 'fr'
              AND t.actif = TRUE
            ORDER BY r.nb_utilisations DESC
            LIMIT 1;
        """, (msg_lower,))
        row = cur.fetchone()
        if row:
            reponse_id = row["id"]
            texte = row["texte_reponse"]

    # ── Niveau 3 : fallback ILIKE ────────────────────────────
    if not texte and mots:
        conditions = " OR ".join(
            ["array_to_string(r.mots_cles, ' ') ILIKE %s"] * len(mots)
        )
        params = [f"%{m}%" for m in mots]
        cur.execute(f"""
            SELECT r.id, r.texte_reponse
            FROM sp_op.reponses_bot r
            JOIN sp_op.themes_sante t ON t.id = r.theme_id
            WHERE ({conditions})
              AND r.langue = 'fr'
              AND t.actif = TRUE
            ORDER BY r.nb_utilisations DESC
            LIMIT 1;
        """, params)
        row = cur.fetchone()
        if row:
            reponse_id = row["id"]
            texte = row["texte_reponse"]

    # ── Incrémenter le compteur d'utilisation ────────────────
    if reponse_id:
        cur.execute("""
            UPDATE sp_op.reponses_bot
            SET nb_utilisations = nb_utilisations + 1
            WHERE id = %s;
        """, (reponse_id,))
        conn.commit()

    cur.close()
    conn.close()
    return texte  # None si aucune réponse trouvée


# ============================================================
# GESTION DES CONVERSATIONS
# ============================================================
def creer_conversation(utilisateur_id=None):
    """Crée une nouvelle conversation. Retourne son id."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO sp_op.conversations (utilisateur_id, statut, canal)
        VALUES (%s, 'active', 'web')
        RETURNING id;
    """, (utilisateur_id,))
    conv_id = cur.fetchone()[0]
    conn.commit()
    cur.close()
    conn.close()
    return conv_id


# ============================================================
# SAUVEGARDE DES MESSAGES
# ============================================================
def sauvegarder_message(conversation_id, role, contenu, reponse_id=None):
    """
    Sauvegarde un message dans sp_op.messages.
    role : 'user' ou 'bot' → colonne auteur
    """
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO sp_op.messages
            (conversation_id, contenu, auteur, reponse_id)
        VALUES (%s, %s, %s, %s);
    """, (conversation_id, contenu, role, reponse_id))
    cur.execute("""
        UPDATE sp_op.conversations
        SET nb_messages = nb_messages + 1
        WHERE id = %s;
    """, (conversation_id,))
    conn.commit()
    cur.close()
    conn.close()


# ============================================================
# NOTIFICATIONS
# ============================================================
def get_notifications(limite=5):
    """Retourne les notifications actives à afficher dans le chatbot."""
    conn = get_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute("""
        SELECT n.id,
               n.sujet   AS titre,
               n.message,
               n.canal,
               n.statut,
               n.date_envoi,
               t.nom     AS theme
        FROM sp_op.notifications n
        LEFT JOIN sp_op.themes_sante t ON t.id = n.theme_id
        WHERE n.statut IN ('envoye', 'en_attente')
        ORDER BY n.date_envoi DESC NULLS LAST
        LIMIT %s;
    """, (limite,))
    notifs = cur.fetchall()
    cur.close()
    conn.close()
    return notifs