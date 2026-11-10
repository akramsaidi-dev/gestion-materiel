"""
Gestion de Matériel Informatique - Interface graphique (NiceGUI)
conforme au MCD :
    FRS (Fournisseur) --- Commande ---> Opérateur
    Opérateur --- Planification Matériel ---> Matériel
    Agent --- Demande ---> Matériel

Aucune notion de "Client" ni de "Facture classique" : gestion INTERNE de
matériel (stock + commandes fournisseurs + demandes agents).

Workflow du stock :
  - Les ENTRÉES de stock se font uniquement via l'onglet "Bon d'entrée"
    (Fournisseur -> Opérateur).
  - Les SORTIES de stock se font uniquement via l'onglet "Demandes"
    (Agent -> Matériel). Si le stock est suffisant, la demande est
    traitée immédiatement. Sinon elle reste "En cours" jusqu'à ce
    qu'un opérateur l'accepte (même partiellement) ou la refuse.
  - L'onglet "Bon de sortie" affiche le stock (lecture seule) ET permet
    de traiter les demandes "En cours" (accepter / refuser).
"""

from nicegui import ui
from datetime import datetime
import itertools
import json
import os


# =====================================================================
#                         COUCHE MÉTIER (logique)
# =====================================================================
class Fournisseur:
    _compteur = itertools.count(2)  # PAT001 déjà utilisé par la démo

    def __init__(self, nom, adresse, tel, email, num_patente=None):
        self.num_patente = num_patente if num_patente else f"PAT{next(Fournisseur._compteur):03d}"
        self.nom = nom
        self.adresse = adresse
        self.tel = tel
        self.email = email

    def __str__(self):
        return f"{self.nom}"


class Operateur:
    _compteur = itertools.count(3)  # OP001 et OP002 déjà utilisés par la démo

    def __init__(self, nom, fonction, service, mot_de_passe, matricule=None):
        self.matricule = matricule if matricule else f"OP{next(Operateur._compteur):03d}"
        self.nom = nom
        self.fonction = fonction
        self.service = service
        self.mot_de_passe = mot_de_passe

    def __str__(self):
        return f"{self.nom}"


class Agent:
    _compteur = itertools.count(3)  # AG001 et AG002 déjà utilisés par la démo

    def __init__(self, nom, fonction, service, mot_de_passe, matricule=None):
        self.matricule = matricule if matricule else f"AG{next(Agent._compteur):03d}"
        self.nom = nom
        self.fonction = fonction
        self.service = service
        self.mot_de_passe = mot_de_passe

    def __str__(self):
        return f"{self.nom}"


class Materiel:
    SEUIL_MINIMAL = 10
    _compteur = itertools.count(1)

    def __init__(self, nom, designation, prix_unitaire, quantite, num_serie=None):
        self.num_serie = num_serie if num_serie else f"MAT{next(Materiel._compteur):04d}"
        self.nom = nom
        self.designation = designation
        self.prix_unitaire = prix_unitaire
        self.quantite = quantite

    def entree_stock(self, quantite):
        self.quantite += quantite

    def sortie_stock(self, quantite):
        if quantite > self.quantite:
            return False, None
        self.quantite -= quantite
        message = None
        # On avertit seulement quand le stock devient faible, sans jamais
        # réapprovisionner automatiquement : c'est à l'opérateur de passer
        # une nouvelle commande fournisseur s'il le juge nécessaire.
        if self.quantite <= Materiel.SEUIL_MINIMAL:
            message = (f"⚠️ Stock faible pour '{self.nom}' : il ne reste plus que "
                       f"{self.quantite} unité(s) (seuil minimal : {Materiel.SEUIL_MINIMAL}).")
        return True, message


class LigneCommande:
    def __init__(self, materiel, quantite):
        self.materiel = materiel
        self.quantite = quantite


class Commande:
    _compteur = itertools.count(1)

    def __init__(self, fournisseur, operateur):
        self.numero = f"CMD{next(Commande._compteur):04d}"
        self.fournisseur = fournisseur
        self.operateur = operateur
        self.date = datetime.now()
        self.lignes = []
        self.statut = "En attente"

    def ajouter_ligne(self, materiel, quantite):
        self.lignes.append(LigneCommande(materiel, quantite))

    def valider(self):
        for ligne in self.lignes:
            ligne.materiel.entree_stock(ligne.quantite)

    def resume_lignes(self):
        return ", ".join(f"{l.materiel.nom} x{l.quantite}" for l in self.lignes)


class Demande:
    TYPES = ["Attribution", "Remplacement", "Réparation"]
    STATUTS = ["En cours", "Traitée", "Refusée"]
    _compteur = itertools.count(1)

    def __init__(self, agent, materiel, quantite, type_demande="Attribution"):
        if type_demande not in Demande.TYPES:
            raise ValueError(f"Type de demande invalide. Choix : {Demande.TYPES}")
        self.numero = f"DEM{next(Demande._compteur):04d}"
        self.agent = agent
        self.materiel = materiel
        self.quantite = quantite            # Quantité demandée par l'agent
        self.quantite_donnee = None          # Quantité réellement donnée (remplie une fois traitée)
        self.type_demande = type_demande
        self.date = datetime.now()
        self.statut = "En cours"

    def traiter_immediat(self):
        """Si le stock suffit, la demande est satisfaite tout de suite en
        totalité. Sinon elle reste 'En cours' en attente d'un traitement
        manuel par un opérateur (acceptation partielle/totale ou refus)."""
        if self.quantite <= self.materiel.quantite:
            succes, message_alerte = self.materiel.sortie_stock(self.quantite)
            self.quantite_donnee = self.quantite
            self.statut = "Traitée"
            return True, message_alerte
        return False, None

    def accepter(self, quantite_donnee):
        """Traitement manuel d'une demande 'En cours' : l'opérateur peut
        donner une quantité totale ou partielle, dans la limite du stock
        disponible."""
        if quantite_donnee <= 0 or quantite_donnee > self.materiel.quantite:
            return False, None
        succes, message_alerte = self.materiel.sortie_stock(quantite_donnee)
        if succes:
            self.quantite_donnee = quantite_donnee
            self.statut = "Traitée"
        return succes, message_alerte

    def refuser(self):
        self.quantite_donnee = 0
        self.statut = "Refusée"


class GestionMateriel:
    def __init__(self):
        self.fournisseurs = {}
        self.operateurs = {}
        self.agents = {}
        self.materiels = {}
        self.commandes = []
        self.demandes = []

    def ajouter_fournisseur(self, nom, adresse, tel, email, num_patente=None):
        f = Fournisseur(nom, adresse, tel, email, num_patente=num_patente)
        self.fournisseurs[f.num_patente] = f
        return f

    def ajouter_operateur(self, nom, fonction, service, mot_de_passe, matricule=None):
        o = Operateur(nom, fonction, service, mot_de_passe, matricule=matricule)
        self.operateurs[o.matricule] = o
        return o

    def ajouter_agent(self, nom, fonction, service, mot_de_passe, matricule=None):
        a = Agent(nom, fonction, service, mot_de_passe, matricule=matricule)
        self.agents[a.matricule] = a
        return a

    def ajouter_materiel(self, materiel):
        self.materiels[materiel.num_serie] = materiel

    def modifier_materiel(self, num_serie, nom=None, designation=None, prix=None, quantite=None):
        m = self.materiels.get(num_serie)
        if not m:
            return None
        if nom: m.nom = nom
        if designation: m.designation = designation
        if prix is not None: m.prix_unitaire = prix
        if quantite is not None: m.quantite = quantite
        return m

    def supprimer_materiel(self, num_serie):
        return self.materiels.pop(num_serie, None)

    def rechercher_materiel(self, critere):
        resultats = []
        if critere in self.materiels:
            resultats.append(self.materiels[critere])
        for m in self.materiels.values():
            if critere.lower() in m.nom.lower() and m not in resultats:
                resultats.append(m)
        return resultats

    def passer_commande(self, fournisseur, operateur, lignes):
        commande = Commande(fournisseur, operateur)
        lignes_valides = 0
        for num_serie, quantite in lignes:
            materiel = self.materiels.get(num_serie)
            if materiel and quantite > 0:
                commande.ajouter_ligne(materiel, quantite)
                lignes_valides += 1
        if lignes_valides == 0:
            # Aucune ligne valide (matériel introuvable ou quantité invalide) :
            # la commande est refusée, mais on la garde quand même dans
            # l'historique pour qu'elle reste traçable.
            commande.statut = "Refusée (matériel introuvable ou quantité invalide)"
        else:
            commande.valider()
            commande.statut = "Validée"
        self.commandes.append(commande)
        return commande

    def creer_demande(self, agent, num_serie_materiel, quantite, type_demande="Attribution"):
        """Crée la demande et tente un traitement immédiat. La demande est
        TOUJOURS ajoutée à l'historique (contrairement à avant) : si le
        stock est insuffisant elle reste visible avec le statut 'En cours'
        en attendant qu'un opérateur la traite manuellement."""
        materiel = self.materiels.get(num_serie_materiel)
        if not materiel:
            return None, False, None
        demande = Demande(agent, materiel, quantite, type_demande)
        succes_immediat, message_alerte = demande.traiter_immediat()
        self.demandes.append(demande)
        return demande, succes_immediat, message_alerte

    def accepter_demande(self, numero, quantite_donnee):
        for d in self.demandes:
            if d.numero == numero:
                return d.accepter(quantite_donnee)
        return False, None

    def refuser_demande(self, numero):
        for d in self.demandes:
            if d.numero == numero:
                d.refuser()
                return True
        return False

    # -----------------------------------------------------------------
    # AUTHENTIFICATION
    # -----------------------------------------------------------------
    def authentifier(self, nom, mot_de_passe):
        """Cherche un Opérateur (uniquement) dont le nom et le mot de passe
        correspondent. Retourne un tuple ("Opérateur", objet) ou None.
        Les Agents n'ont pas accès à la connexion : ils sont seulement
        gérés depuis l'intérieur de l'application par un Opérateur connecté."""
        nom_clean = (nom or "").strip().lower()
        for op in self.operateurs.values():
            if op.nom.strip().lower() == nom_clean and op.mot_de_passe == mot_de_passe:
                return ("Opérateur", op)
        return None


def donnees_demo(g):
    frs1 = g.ajouter_fournisseur("Office Store", "Casablanca", "0522000000",
                                  "contact@officestore.ma", num_patente="PAT001")
    op1 = g.ajouter_operateur("Akram Saidi", "Gestionnaire Stock", "Informatique", "2007", matricule="OP001")
    op2 = g.ajouter_operateur("Mohammed twizi", "Gestionnaire Stock", "Informatique", "2001", matricule="OP002")
    ag1 = g.ajouter_agent("Malak halo", "Comptable", "Finance", "2008", matricule="AG001")
    ag2 = g.ajouter_agent("Achraf mdkouri", "Technicien", "Support", "2005", matricule="AG002")

    g.ajouter_materiel(Materiel("Clavier", "Clavier AZERTY USB", 120.0, 200))
    g.ajouter_materiel(Materiel("Souris", "Souris optique USB", 60.0, 300))
    g.ajouter_materiel(Materiel("Câble réseau", "Câble RJ45 5m", 25.0, 250))
    g.ajouter_materiel(Materiel("Câble imprimante", "Câble USB imprimante", 35.0, 150))
    g.ajouter_materiel(Materiel("Toner HP", "Toner Laser 12A", 450.0, 200))
    return frs1, op1, op2, ag1, ag2


# =====================================================================
#                    PERSISTANCE DES DONNÉES (fichier JSON)
# =====================================================================
DATA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data_gestion.json")


def _plus_grand_numero(cles, prefixe):
    """Retourne le plus grand suffixe numérique parmi des clés du type
    'PREFIXE001' afin de reprendre le compteur juste après."""
    maximum = 0
    for cle in cles:
        if cle.startswith(prefixe):
            suffixe = cle[len(prefixe):]
            if suffixe.isdigit():
                maximum = max(maximum, int(suffixe))
    return maximum


def gestion_vers_dict(g):
    return {
        "fournisseurs": [
            {"num_patente": f.num_patente, "nom": f.nom, "adresse": f.adresse,
             "tel": f.tel, "email": f.email}
            for f in g.fournisseurs.values()
        ],
        "operateurs": [
            {"matricule": o.matricule, "nom": o.nom, "fonction": o.fonction,
             "service": o.service, "mot_de_passe": o.mot_de_passe}
            for o in g.operateurs.values()
        ],
        "agents": [
            {"matricule": a.matricule, "nom": a.nom, "fonction": a.fonction,
             "service": a.service, "mot_de_passe": a.mot_de_passe}
            for a in g.agents.values()
        ],
        "materiels": [
            {"num_serie": m.num_serie, "nom": m.nom, "designation": m.designation,
             "prix_unitaire": m.prix_unitaire, "quantite": m.quantite}
            for m in g.materiels.values()
        ],
        "commandes": [
            {"numero": c.numero, "fournisseur": c.fournisseur.num_patente,
             "operateur": c.operateur.matricule, "date": c.date.isoformat(),
             "statut": c.statut,
             "lignes": [{"num_serie": l.materiel.num_serie, "quantite": l.quantite} for l in c.lignes]}
            for c in g.commandes
        ],
        "demandes": [
            {"numero": d.numero, "agent": d.agent.matricule, "materiel": d.materiel.num_serie,
             "quantite": d.quantite, "quantite_donnee": d.quantite_donnee,
             "type_demande": d.type_demande,
             "date": d.date.isoformat(), "statut": d.statut}
            for d in g.demandes
        ],
    }


def sauvegarder_donnees(g, chemin=DATA_FILE):
    try:
        with open(chemin, "w", encoding="utf-8") as fichier:
            json.dump(gestion_vers_dict(g), fichier, ensure_ascii=False, indent=2)
    except OSError:
        pass  # en cas de problème d'écriture, on n'interrompt pas l'application


def charger_gestion(chemin=DATA_FILE):
    """Reconstruit un objet GestionMateriel à partir du fichier JSON s'il
    existe. Retourne None si aucun fichier n'a encore été créé (premier
    lancement) : dans ce cas on utilisera les données de démo."""
    if not os.path.exists(chemin):
        return None
    try:
        with open(chemin, "r", encoding="utf-8") as fichier:
            data = json.load(fichier)
    except (OSError, json.JSONDecodeError):
        return None

    g = GestionMateriel()

    for f in data.get("fournisseurs", []):
        g.ajouter_fournisseur(f["nom"], f["adresse"], f["tel"], f["email"], num_patente=f["num_patente"])
    for o in data.get("operateurs", []):
        g.ajouter_operateur(o["nom"], o["fonction"], o["service"], o["mot_de_passe"], matricule=o["matricule"])
    for a in data.get("agents", []):
        g.ajouter_agent(a["nom"], a["fonction"], a["service"], a["mot_de_passe"], matricule=a["matricule"])
    for m in data.get("materiels", []):
        g.ajouter_materiel(Materiel(m["nom"], m["designation"], m["prix_unitaire"],
                                     m["quantite"], num_serie=m["num_serie"]))
    for c in data.get("commandes", []):
        frs = g.fournisseurs.get(c["fournisseur"])
        op = g.operateurs.get(c["operateur"])
        if frs and op:
            commande = Commande(frs, op)
            commande.numero = c["numero"]
            commande.date = datetime.fromisoformat(c["date"])
            commande.statut = c.get("statut", "Validée")
            for ligne in c["lignes"]:
                mat = g.materiels.get(ligne["num_serie"])
                if mat:
                    commande.ajouter_ligne(mat, ligne["quantite"])
            g.commandes.append(commande)
    for d in data.get("demandes", []):
        agent = g.agents.get(d["agent"])
        mat = g.materiels.get(d["materiel"])
        if agent and mat:
            demande = Demande(agent, mat, d["quantite"], d["type_demande"])
            demande.numero = d["numero"]
            demande.date = datetime.fromisoformat(d["date"])
            demande.statut = d["statut"]
            demande.quantite_donnee = d.get("quantite_donnee")
            g.demandes.append(demande)

    # On reprend les compteurs auto-incrémentés juste après le plus grand
    # numéro déjà utilisé, pour ne jamais recréer un identifiant existant.
    Fournisseur._compteur = itertools.count(_plus_grand_numero(g.fournisseurs.keys(), "PAT") + 1)
    Operateur._compteur = itertools.count(_plus_grand_numero(g.operateurs.keys(), "OP") + 1)
    Agent._compteur = itertools.count(_plus_grand_numero(g.agents.keys(), "AG") + 1)
    Materiel._compteur = itertools.count(_plus_grand_numero(g.materiels.keys(), "MAT") + 1)
    Commande._compteur = itertools.count(_plus_grand_numero([c.numero for c in g.commandes], "CMD") + 1)
    Demande._compteur = itertools.count(_plus_grand_numero([d.numero for d in g.demandes], "DEM") + 1)

    return g


def demarrer_gestion():
    """Charge les données sauvegardées si elles existent, sinon crée le
    jeu de données de démo (et le sauvegarde tout de suite)."""
    g = charger_gestion()
    if g is None:
        g = GestionMateriel()
        donnees_demo(g)
        sauvegarder_donnees(g)
    return g


# =====================================================================
#                      INTERFACE GRAPHIQUE (NiceGUI)
# =====================================================================
BG = "#f4f6fb"
SURFACE = "#ffffff"
PRIMARY = "#1e3a8a"
PRIMARY_LIGHT = "#2563eb"
ACCENT = "#16a34a"
DANGER = "#dc2626"
WARN = "#d97706"
TEXT = "#0f172a"
MUTED = "#64748b"
BORDER = "#e2e8f0"

CSS = """
body { font-family: 'Inter', 'Segoe UI', system-ui, -apple-system, sans-serif; color: #0f172a; }
.q-btn { font-weight: 600; border-radius: 10px; text-transform: none; }
.q-tab { font-weight: 600; text-transform: none; }
.q-field--outlined .q-field__control { border-radius: 10px; }
.carte { background: #ffffff; border: 1px solid #e2e8f0; border-radius: 14px;
         box-shadow: 0 1px 3px rgba(15, 23, 42, 0.06); }
.titre-carte { font-size: 1.05rem; font-weight: 700; color: #1e3a8a; }
.tbl { border-radius: 12px; overflow: hidden; box-shadow: none; max-height: 340px; }
.tbl thead tr th { position: sticky; z-index: 1; top: 0; background: #1e3a8a; color: #ffffff;
                   font-weight: 600; font-size: 0.82rem; }
.tbl tbody td { font-size: 0.9rem; }
"""

# Modèles de ligne des tableaux (la classe 'cls' colore la ligne selon son statut)
SLOT_LIGNE = r'''
    <q-tr :props="props" :class="props.row.cls">
        <q-td v-for="col in props.cols" :key="col.name" :props="props">{{ col.value }}</q-td>
    </q-tr>
'''
SLOT_LIGNE_SEL = r'''
    <q-tr :props="props" :class="props.row.cls">
        <q-td auto-width><q-checkbox v-model="props.selected" dense /></q-td>
        <q-td v-for="col in props.cols" :key="col.name" :props="props">{{ col.value }}</q-td>
    </q-tr>
'''

CLS_OK = "bg-green-1 text-green-9"
CLS_REFUSE = "bg-red-1 text-red-9"
CLS_ENCOURS = "bg-amber-1 text-amber-10"


def _col(nom, libelle):
    return {"name": nom, "label": libelle, "field": nom, "align": "center"}


def _bouton(texte, on_click):
    """Bouton principal."""
    return ui.button(texte, on_click=on_click).props("unelevated no-caps")


def _bouton_secondaire(texte, on_click):
    """Bouton d'action secondaire (gris clair)."""
    return ui.button(texte, on_click=on_click).props("unelevated no-caps color=grey-3 text-color=grey-9")


class App:
    """Une instance par onglet de navigateur : chaque session a sa propre connexion,
    et les données (self.gestion) sont partagées et sauvegardées dans le fichier JSON."""

    def __init__(self, gestion):
        self.gestion = gestion

        self._build_style()
        self._build_header()

        self.current_user = None
        self.main_built = False
        self.zone = ui.column().classes("w-full max-w-7xl mx-auto gap-4")
        with self.zone:
            self._build_login_screen()

    # ---------------------------------------------------------------
    def _build_style(self):
        ui.colors(primary=PRIMARY_LIGHT, secondary=MUTED, accent=ACCENT, positive=ACCENT,
                  negative=DANGER, warning=WARN, info=PRIMARY)
        ui.add_head_html(f"<style>{CSS}</style>")
        ui.query("body").style(f"background-color: {BG}")

    # ---------------------------------------------------------------
    # Utilitaires d'affichage (équivalents des messagebox de Tkinter)
    # ---------------------------------------------------------------
    async def _boite(self, titre, message, icone, couleur, oui_non=False):
        with ui.dialog() as dialogue, ui.card().classes("carte w-[460px] gap-2 p-6"):
            with ui.row().classes("items-center gap-2"):
                ui.icon(icone, color=couleur).classes("text-3xl")
                ui.label(titre).classes("text-h6 text-weight-bold")
            ui.label(message).classes("text-body1").style("white-space: pre-line")
            with ui.row().classes("w-full justify-end gap-2 mt-2"):
                if oui_non:
                    ui.button("Non", on_click=lambda: dialogue.submit(False)).props("flat no-caps")
                    ui.button("Oui", on_click=lambda: dialogue.submit(True)).props("unelevated no-caps")
                else:
                    ui.button("OK", on_click=lambda: dialogue.submit(True)).props("unelevated no-caps")
        resultat = await dialogue
        dialogue.delete()
        return bool(resultat)

    async def showinfo(self, titre, message):
        return await self._boite(titre, message, "check_circle", "positive")

    async def showwarning(self, titre, message):
        return await self._boite(titre, message, "warning", "warning")

    async def showerror(self, titre, message):
        return await self._boite(titre, message, "error", "negative")

    async def askyesno(self, titre, message):
        return await self._boite(titre, message, "help", "primary", oui_non=True)

    def _creer_tableau(self, colonnes, row_key, selection=None, on_select=None, slot=SLOT_LIGNE):
        table = ui.table(columns=colonnes, rows=[], row_key=row_key, selection=selection,
                         on_select=on_select)
        table.classes("w-full tbl").props('flat bordered no-data-label="Aucune donnée"')
        table.add_slot("body", slot)
        return table

    def _maj_table(self, table, rows):
        if hasattr(table, "update_rows"):
            table.update_rows(rows)
        else:  # anciennes versions de NiceGUI
            table.rows[:] = rows
            table.update()

    def _carte(self, titre):
        carte = ui.card().classes("carte w-full p-5 gap-3")
        with carte:
            ui.label(titre).classes("titre-carte")
        return carte

    # ================================================================
    # ÉCRAN DE CONNEXION
    # ================================================================
    def _build_login_screen(self):
        self.login_frame = ui.column().classes("w-full items-center justify-center").style("min-height: 75vh")

        with self.login_frame:
            with ui.card().classes("carte p-8 w-[380px] gap-3"):
                ui.label("🔐 Connexion").classes("text-h5 text-weight-bold").style(f"color: {PRIMARY}")

                nom_entry = ui.input("Nom").props("outlined dense autofocus").classes("w-full")
                mdp_entry = ui.input("Mot de passe", password=True, password_toggle_button=True)
                mdp_entry.props("outlined dense").classes("w-full")

                erreur_lbl = ui.label("").classes("text-caption").style(f"color: {DANGER}")

                def tenter_connexion():
                    resultat = self.gestion.authentifier(nom_entry.value, mdp_entry.value)
                    if resultat:
                        self.current_user = resultat
                        self.login_frame.delete()
                        if not self.main_built:
                            self.header.set_visibility(True)
                            with self.zone:
                                self._build_tabs()
                            self.main_built = True
                            self.refresh_all()
                        self._update_user_label()
                    else:
                        erreur_lbl.set_text("Nom ou mot de passe incorrect.")

                mdp_entry.on("keydown.enter", tenter_connexion)
                _bouton("Se connecter", tenter_connexion).classes("w-full mt-2")

    def action_changer_compte(self):
        """Permet de changer de compte depuis l'intérieur de l'application,
        sans redémarrer le programme."""
        def on_valider(v):
            resultat = self.gestion.authentifier(v["Nom"], v["Mot de passe"])
            if not resultat:
                return "Nom ou mot de passe incorrect."
            self.current_user = resultat
            self._update_user_label()
            return None

        self._popup_formulaire("🔄 Changer de compte", ["Nom", "Mot de passe"], on_valider)

    # ================================================================
    # POPUP GÉNÉRIQUE (utilisé pour les nouveaux fournisseurs /
    # opérateurs / agents / changement de compte)
    # ================================================================
    def _popup_formulaire(self, titre, champs, on_valider):
        entries = {}
        with ui.dialog() as top, ui.card().classes("carte w-[440px] gap-3 p-6"):
            ui.label(titre).classes("text-h6 text-weight-bold").style(f"color: {PRIMARY}")
            for champ in champs:
                masque = "passe" in champ.lower()
                e = ui.input(champ, password=masque, password_toggle_button=masque)
                e.props("outlined dense").classes("w-full")
                entries[champ] = e
            erreur_lbl = ui.label("").classes("text-caption").style(f"color: {DANGER}")

            def valider():
                valeurs = {k: (v.value or "").strip() for k, v in entries.items()}
                erreur = on_valider(valeurs)
                if erreur:
                    erreur_lbl.set_text(erreur)
                else:
                    top.close()

            with ui.row().classes("w-full justify-end"):
                _bouton("Valider", valider)
        top.open()
        return top

    def _build_header(self):
        self.header = ui.header(elevated=False).classes("items-center justify-between px-6 py-3")
        self.header.style(f"background: {PRIMARY}; border-bottom: 3px solid {PRIMARY_LIGHT}")
        with self.header:
            ui.label("🖥️  Gestion de Matériel Informatique").classes("text-h5 text-weight-bold text-white")
            with ui.row().classes("items-center gap-4"):
                self.lbl_utilisateur = ui.label("").classes("text-subtitle2").style("color: #c7d7f5")
                ui.button("🔄 Changer de compte", on_click=self.action_changer_compte) \
                    .props("unelevated no-caps").style("background: #2f4fa8; color: white")
        self.header.set_visibility(False)  # visible seulement après la connexion

    def _update_user_label(self):
        if self.current_user and hasattr(self, "lbl_utilisateur"):
            role, obj = self.current_user
            self.lbl_utilisateur.set_text(f"Connecté : {obj.nom} ({role})")
        if self.current_user and hasattr(self, "cmd_op"):
            self.cmd_op.set_value(f"{self.current_user[1].matricule} — {self.current_user[1].nom}")

    def _build_tabs(self):
        with ui.tabs().props("align=left no-caps active-color=primary indicator-color=primary") \
                .classes("w-full") as self.tabs:
            self.tab_materiel = ui.tab("📦 Bon de sortie")
            self.tab_commande = ui.tab("🚚 Bon d'entrée")
            self.tab_demande = ui.tab("🙋 Demandes (Agent)")

        with ui.tab_panels(self.tabs, value=self.tab_materiel).classes("w-full bg-transparent"):
            with ui.tab_panel(self.tab_materiel).classes("p-0"):
                with ui.column().classes("w-full gap-4"):
                    self._build_tab_materiel()
            with ui.tab_panel(self.tab_commande).classes("p-0"):
                with ui.column().classes("w-full gap-4"):
                    self._build_tab_commande()
            with ui.tab_panel(self.tab_demande).classes("p-0"):
                with ui.column().classes("w-full gap-4"):
                    self._build_tab_demande()

    # ================================================================
    # TAB 1 : BON DE SORTIE — stock (lecture seule) + traitement des
    # demandes "En cours" (bon de sortie)
    # ================================================================
    def _build_tab_materiel(self):
        ui.label("📦 Stock actuel — vue en lecture seule. Les entrées de stock se font via "
                 "l'onglet Bon d'entrée, les sorties via l'onglet Demandes.") \
            .classes("text-body2").style(f"color: {MUTED}")

        # --- recherche ---
        with ui.row().classes("w-full items-center gap-3"):
            ui.label("🔎 Rechercher (nom ou n° série) :")
            self.mat_search = ui.input(on_change=lambda e: self.refresh_materiel_table())
            self.mat_search.props("outlined dense").classes("w-72")
            _bouton_secondaire("Réinitialiser", self._reinitialiser_recherche)

        # --- tableau du stock ---
        cols = ("num_serie", "nom", "designation", "prix", "quantite")
        headers = ["N° Série", "Nom", "Désignation", "Prix Unitaire (DH)", "Quantité"]
        self.tbl_materiel = self._creer_tableau([_col(c, h) for c, h in zip(cols, headers)],
                                                row_key="num_serie")

        # --- demandes "En cours" à traiter (bon de sortie) ---
        with self._carte("🙋 Demandes en attente (statut « En cours »)"):
            self.dem_sel_info = ui.label("Sélectionnez une demande « En cours » dans le tableau ci-dessous.") \
                .classes("text-body2")

            with ui.row().classes("w-full items-center gap-4"):
                self.dem_qte_donnee = ui.input("Quantité donnée").props("outlined dense").classes("w-44")
                self.dem_qte_donnee.disable()

                self.btn_dem_accepter = ui.button("✅ Accepter", on_click=self.action_accepter_demande) \
                    .props("unelevated no-caps color=positive")
                self.btn_dem_accepter.disable()
                self.btn_dem_refuser = ui.button("❌ Refuser", on_click=self.action_refuser_demande) \
                    .props("unelevated no-caps color=negative")
                self.btn_dem_refuser.disable()

            # Modification des en-têtes : "Qté voulue" → "Qté demandée"
            cols_ec = ("numero", "agent", "materiel", "qte_voulue", "type", "date")
            headers_ec = ["N° Demande", "Agent", "Matériel (sortie)", "Qté demandée", "Type", "Date"]
            self.tbl_encours = self._creer_tableau([_col(c, h) for c, h in zip(cols_ec, headers_ec)],
                                                   row_key="numero", selection="single",
                                                   on_select=self.on_select_demande_encours,
                                                   slot=SLOT_LIGNE_SEL)

        self.dem_selected_numero = None

    def _reinitialiser_recherche(self):
        self.mat_search.set_value("")
        self.refresh_materiel_table()

    def refresh_materiel_table(self):
        critere = (self.mat_search.value or "").strip() if hasattr(self, "mat_search") else ""
        items = self.gestion.rechercher_materiel(critere) if critere else self.gestion.materiels.values()
        rows = []
        for m in items:
            rows.append({"num_serie": m.num_serie, "nom": m.nom, "designation": m.designation,
                         "prix": f"{m.prix_unitaire:.2f}", "quantite": m.quantite,
                         "cls": CLS_REFUSE if m.quantite <= Materiel.SEUIL_MINIMAL else ""})
        self._maj_table(self.tbl_materiel, rows)

    def refresh_encours_table(self):
        """Ne montre que les demandes dont le statut est 'En cours' : ce
        sont les seules qui nécessitent une action (accepter / refuser)."""
        en_cours = [d for d in self.gestion.demandes if d.statut == "En cours"]
        rows = []
        for d in reversed(en_cours):
            rows.append({"numero": d.numero, "agent": d.agent.nom, "materiel": d.materiel.nom,
                         "qte_voulue": d.quantite, "type": d.type_demande,
                         "date": d.date.strftime("%d/%m/%Y %H:%M"), "cls": ""})
        self.tbl_encours.selected.clear()
        self._maj_table(self.tbl_encours, rows)

        # Si la demande précédemment sélectionnée n'est plus "En cours"
        # (traitée ou refusée), on réinitialise le panneau de traitement.
        if self.dem_selected_numero and not any(d.numero == self.dem_selected_numero for d in en_cours):
            self.dem_selected_numero = None
            self.dem_sel_info.set_text("Sélectionnez une demande « En cours » dans le tableau ci-dessous.")
            self.dem_qte_donnee.set_value("")
            self.dem_qte_donnee.disable()
            self.btn_dem_accepter.disable()
            self.btn_dem_refuser.disable()

    # ================================================================
    # TAB 2 : BON D'ENTRÉE (Fournisseur -> Opérateur) — entrée de stock
    # ================================================================
    def _build_tab_commande(self):
        with self._carte("Passer une commande (réapprovisionnement)"):
            with ui.row().classes("w-full items-end gap-4"):
                self.cmd_frs = ui.select([], label="Fournisseur").props("outlined dense").classes("w-60")
                self.cmd_op = ui.input("Opérateur (connecté)").props("outlined dense readonly").classes("w-60")
                self.cmd_mat = ui.select([], label="Matériel d'entrée").props("outlined dense").classes("w-60")
                self.cmd_qte = ui.input("Quantité").props("outlined dense").classes("w-32")
                _bouton("🚚 Valider la commande (entrée stock)", self.action_passer_commande)

            # --- ajout rapide de fournisseur / opérateur depuis cette même page ---
            with ui.row().classes("gap-2"):
                _bouton_secondaire("➕ Nouveau Fournisseur", self.action_nouveau_fournisseur)
                _bouton_secondaire("➕ Nouvel Opérateur", self.action_nouvel_operateur)

        cols = ("numero", "fournisseur", "operateur", "date", "lignes", "statut")
        headers = ["N° Commande", "Fournisseur", "Opérateur", "Date", "Détail", "Statut"]
        self.tbl_commande = self._creer_tableau([_col(c, h) for c, h in zip(cols, headers)],
                                                row_key="numero")

    async def action_passer_commande(self):
        frs_key = self.cmd_frs.value
        mat_key = self.cmd_mat.value
        if not self.current_user:
            await self.showerror("Erreur", "Aucun opérateur connecté.")
            return
        if not (frs_key and mat_key):
            await self.showwarning("Attention", "Choisissez fournisseur et matériel.")
            return
        try:
            quantite = int(self.cmd_qte.value)
            if quantite <= 0:
                raise ValueError
        except (ValueError, TypeError):
            await self.showerror("Erreur", "Quantité invalide.")
            return

        frs = self.gestion.fournisseurs[frs_key.split(" — ")[0]]
        op = self.current_user[1]  # l'opérateur connecté, jamais un autre
        num_serie = mat_key.split(" — ")[0]

        commande = self.gestion.passer_commande(frs, op, [(num_serie, quantite)])
        if "Refusée" in commande.statut:
            await self.showwarning("Refusée", f"Commande {commande.numero} refusée : {commande.statut}.\n"
                                              f"Elle reste visible dans l'historique.")
        else:
            await self.showinfo("Succès", f"Commande {commande.numero} validée et stock mis à jour.")
        self.cmd_qte.set_value("")
        self.refresh_all()

    def action_nouveau_fournisseur(self):
        def on_valider(v):
            if not v["Nom"]:
                return "Le nom du fournisseur est obligatoire."
            self.gestion.ajouter_fournisseur(v["Nom"], v["Adresse"], v["Téléphone"], v["Email"],
                                              num_patente=v["N° Patente (vide=auto)"] or None)
            self.refresh_all()
            return None

        self._popup_formulaire("➕ Nouveau Fournisseur",
                                ["N° Patente (vide=auto)", "Nom", "Adresse", "Téléphone", "Email"],
                                on_valider)

    def action_nouvel_operateur(self):
        def on_valider(v):
            if not v["Nom"] or not v["Mot de passe"]:
                return "Le nom et le mot de passe sont obligatoires."
            self.gestion.ajouter_operateur(v["Nom"], v["Fonction"], v["Service"], v["Mot de passe"],
                                            matricule=v["Matricule (vide=auto)"] or None)
            self.refresh_all()
            return None

        self._popup_formulaire("➕ Nouvel Opérateur",
                                ["Matricule (vide=auto)", "Nom", "Fonction", "Service", "Mot de passe"],
                                on_valider)

    def refresh_commande_table(self):
        rows = []
        for c in self.gestion.commandes:
            rows.append({"numero": c.numero, "fournisseur": c.fournisseur.nom, "operateur": c.operateur.nom,
                         "date": c.date.strftime("%d/%m/%Y %H:%M"), "lignes": c.resume_lignes(),
                         "statut": c.statut,
                         "cls": CLS_REFUSE if "Refusée" in c.statut else CLS_OK})
        self._maj_table(self.tbl_commande, rows)

    # ================================================================
    # TAB 3 : DEMANDE (Agent -> Matériel) — sortie de stock
    # Historique complet (toutes statuts) + création + consultation
    # de la facture pour les demandes "Traitée". Le traitement
    # (Accepter/Refuser) des demandes "En cours" se fait désormais
    # dans l'onglet Bon de sortie.
    # ================================================================
    def _build_tab_demande(self):
        # --- Pagination : état interne ---
        self.dem_page = 0
        self.dem_page_size = 10
        self.dem_hist_selected_numero = None

        # --- Formulaire de création de demande ---
        with self._carte("Créer une demande (sortie de stock)"):
            with ui.row().classes("w-full items-end gap-4"):
                self.dem_agent = ui.select([], label="Agent").props("outlined dense").classes("w-60")
                self.dem_mat = ui.select([], label="Matériel de sortie").props("outlined dense").classes("w-60")
                # Modification du libellé "Quantité voulue" → "Quantité demandée"
                self.dem_qte = ui.input("Quantité demandée").props("outlined dense").classes("w-40")
                self.dem_type = ui.select(Demande.TYPES, label="Type", value=Demande.TYPES[0]) \
                    .props("outlined dense").classes("w-44")
                _bouton("🙋 Envoyer la demande", self.action_creer_demande)

            # --- ajout rapide d'un agent depuis cette même page ---
            with ui.row().classes("gap-2"):
                _bouton_secondaire("➕ Nouvel Agent", self.action_nouvel_agent)

        # --- consultation de la facture pour une demande "Traitée" ---
        with self._carte("Historique — sélectionnez une ligne « Traitée » pour voir le bon de sortie"):
            with ui.row().classes("w-full items-center justify-between no-wrap"):
                self.dem_hist_info = ui.label("Sélectionnez une demande dans le tableau ci-dessous.") \
                    .classes("text-body2")
                self.btn_dem_facture = _bouton("🧾 Bon de sortie", self.action_voir_facture)
                self.btn_dem_facture.disable()

            # --- tableau de l'historique complet des demandes ---
            # Modification de l'en-tête "Qté voulue" → "Qté demandée"
            cols = ("numero", "agent", "materiel", "qte_voulue", "qte_donnee", "type", "date", "statut")
            headers = ["N° Demande", "Agent", "Matériel (sortie)", "Qté demandée", "Qté donnée",
                       "Type", "Date", "Statut"]
            self.tbl_demande = self._creer_tableau([_col(c, h) for c, h in zip(cols, headers)],
                                                   row_key="numero", selection="single",
                                                   on_select=self.on_select_demande_historique,
                                                   slot=SLOT_LIGNE_SEL)

            # --- pagination ---
            with ui.row().classes("items-center gap-3"):
                _bouton_secondaire("◀ Précédent", self.dem_page_prev)
                self.dem_page_lbl = ui.label("Page 1/1").classes("text-weight-bold").style(f"color: {MUTED}")
                _bouton_secondaire("Suivant ▶", self.dem_page_next)

    # -----------------------------------------------------------------
    # Création d'une demande
    # -----------------------------------------------------------------
    async def action_creer_demande(self):
        agent_key = self.dem_agent.value
        mat_key = self.dem_mat.value
        if not (agent_key and mat_key):
            await self.showwarning("Attention", "Choisissez un agent et un matériel.")
            return
        try:
            quantite = int(self.dem_qte.value)
            if quantite <= 0:
                raise ValueError
        except (ValueError, TypeError):
            await self.showerror("Erreur", "Quantité invalide.")
            return

        agent = self.gestion.agents[agent_key.split(" — ")[0]]
        num_serie = mat_key.split(" — ")[0]
        type_d = self.dem_type.value or "Attribution"

        demande, succes_immediat, message_alerte = self.gestion.creer_demande(agent, num_serie, quantite, type_d)
        if demande is None:
            await self.showerror("Erreur", "Matériel introuvable.")
            return

        if succes_immediat:
            msg = f"Demande {demande.numero} traitée avec succès ({quantite} unité(s) données)."
            if message_alerte:
                msg += "\n\n" + message_alerte
            await self.showinfo("Succès", msg)
        else:
            await self.showwarning(
                "En attente",
                f"Stock insuffisant pour '{demande.materiel.nom}' (disponible : {demande.materiel.quantite}, "
                f"demandé : {quantite}).\n\nLa demande {demande.numero} a été enregistrée avec le statut "
                f"'En cours' : elle est à traiter manuellement depuis l'onglet Bon de sortie."
            )
        self.dem_qte.set_value("")
        self.refresh_all()

    def action_nouvel_agent(self):
        def on_valider(v):
            if not v["Nom"] or not v["Mot de passe"]:
                return "Le nom et le mot de passe sont obligatoires."
            self.gestion.ajouter_agent(v["Nom"], v["Fonction"], v["Service"], v["Mot de passe"],
                                        matricule=v["Matricule (vide=auto)"] or None)
            self.refresh_all()
            return None

        self._popup_formulaire("➕ Nouvel Agent",
                                ["Matricule (vide=auto)", "Nom", "Fonction", "Service", "Mot de passe"],
                                on_valider)

    # -----------------------------------------------------------------
    # Sélection d'une demande "En cours" dans l'onglet Bon de sortie
    # (traitement : accepter / refuser)
    # -----------------------------------------------------------------
    def _trouver_demande(self, numero):
        return next((d for d in self.gestion.demandes if d.numero == numero), None)

    def on_select_demande_encours(self, event=None):
        sel = self.tbl_encours.selected
        if not sel:
            return
        numero = sel[0]["numero"]
        demande = self._trouver_demande(str(numero))
        if not demande or demande.statut != "En cours":
            return
        self.dem_selected_numero = demande.numero
        self.dem_qte_donnee.enable()

        stock_dispo = demande.materiel.quantite
        suggestion = min(demande.quantite, stock_dispo)
        self.dem_qte_donnee.set_value(str(suggestion))
        self.btn_dem_accepter.enable()
        self.btn_dem_refuser.enable()
        self.dem_sel_info.set_text(
            f"📌 {demande.numero} — {demande.agent.nom} demande {demande.quantite} x "
            f"{demande.materiel.nom} (stock disponible : {stock_dispo}). En attente de traitement."
        )

    async def action_accepter_demande(self):
        if not self.dem_selected_numero:
            return
        demande = self._trouver_demande(self.dem_selected_numero)
        if not demande or demande.statut != "En cours":
            return
        try:
            quantite_donnee = int(self.dem_qte_donnee.value)
            if quantite_donnee <= 0:
                raise ValueError
        except (ValueError, TypeError):
            await self.showerror("Erreur", "Quantité donnée invalide.")
            return

        succes, message_alerte = self.gestion.accepter_demande(demande.numero, quantite_donnee)
        if not succes:
            await self.showerror("Erreur", f"Quantité donnée invalide : stock disponible = "
                                           f"{demande.materiel.quantite}.")
            return
        msg = f"Demande {demande.numero} acceptée : {quantite_donnee} unité(s) données à {demande.agent.nom}."
        if message_alerte:
            msg += "\n\n" + message_alerte
        await self.showinfo("Succès", msg)
        self.refresh_all()

    async def action_refuser_demande(self):
        if not self.dem_selected_numero:
            return
        demande = self._trouver_demande(self.dem_selected_numero)
        if not demande or demande.statut != "En cours":
            return
        if await self.askyesno("Confirmer", f"Refuser la demande {demande.numero} de {demande.agent.nom} ?"):
            self.gestion.refuser_demande(demande.numero)
            await self.showinfo("Refusée", f"Demande {demande.numero} refusée.")
            self.refresh_all()

    # -----------------------------------------------------------------
    # Sélection d'une demande dans l'historique (onglet Demandes) :
    # simple consultation, avec accès à la facture si "Traitée".
    # -----------------------------------------------------------------
    def on_select_demande_historique(self, event=None):
        sel = self.tbl_demande.selected
        if not sel:
            return
        numero = sel[0]["numero"]
        demande = self._trouver_demande(str(numero))
        if not demande:
            return
        self.dem_hist_selected_numero = demande.numero

        if demande.statut == "Traitée":
            self.btn_dem_facture.enable()
            self.dem_hist_info.set_text(
                f"✅ {demande.numero} — Traitée : {demande.quantite_donnee} x {demande.materiel.nom} "
                f"donné(s) à {demande.agent.nom}."
            )
        elif demande.statut == "En cours":
            self.btn_dem_facture.disable()
            self.dem_hist_info.set_text(
                f"⏳ {demande.numero} — En cours : à traiter depuis l'onglet Bon de sortie."
            )
        else:  # Refusée
            self.btn_dem_facture.disable()
            self.dem_hist_info.set_text(f"❌ {demande.numero} — Refusée.")

    async def action_voir_facture(self):
        if not self.dem_hist_selected_numero:
            return
        demande = self._trouver_demande(self.dem_hist_selected_numero)
        if not demande or demande.statut != "Traitée":
            await self.showinfo("Bon de sortie", "Aucun bon de sortie disponible pour cette demande.")
            return

        infos = [
            ("N° Demande", demande.numero),
            ("Date", demande.date.strftime("%d/%m/%Y %H:%M")),
            ("Agent", demande.agent.nom),
            ("Type", demande.type_demande),
            ("Matériel", demande.materiel.nom),
            ("Désignation", demande.materiel.designation),
            ("Quantité donnée", str(demande.quantite_donnee)),
        ]
        with ui.dialog() as top, ui.card().classes("carte p-0 gap-0 w-[480px]"):
            with ui.column().classes("w-full gap-0 px-6 py-4") \
                    .style(f"background: {PRIMARY}; border-radius: 14px 14px 0 0"):
                ui.label("📋 Bon de sortie").classes("text-h5 text-weight-bold text-white")
                ui.label(f"Bon de sortie — {demande.numero}").classes("text-caption").style("color: #c7d7f5")
            with ui.column().classes("w-full gap-2 px-6 py-5"):
                for label, valeur in infos:
                    with ui.row().classes("w-full justify-between no-wrap"):
                        ui.label(label + " :").style(f"color: {MUTED}")
                        ui.label(valeur).classes("text-weight-bold")
            with ui.row().classes("w-full justify-end px-6 pb-5"):
                _bouton_secondaire("Fermer", top.close)
        top.open()

    # -----------------------------------------------------------------
    # Pagination du tableau de l'historique des demandes
    # -----------------------------------------------------------------
    def dem_page_prev(self):
        if self.dem_page > 0:
            self.dem_page -= 1
            self.refresh_demande_table()

    def dem_page_next(self):
        self.dem_page += 1
        self.refresh_demande_table()

    def refresh_demande_table(self):
        demandes_triees = list(reversed(self.gestion.demandes))  # plus récentes en premier
        total = len(demandes_triees)
        total_pages = max(1, (total + self.dem_page_size - 1) // self.dem_page_size)
        self.dem_page = max(0, min(self.dem_page, total_pages - 1))
        debut = self.dem_page * self.dem_page_size
        fin = debut + self.dem_page_size

        rows = []
        for d in demandes_triees[debut:fin]:
            if d.statut == "Traitée":
                cls = CLS_OK
            elif d.statut == "Refusée":
                cls = CLS_REFUSE
            else:
                cls = CLS_ENCOURS
            qte_donnee_affiche = d.quantite_donnee if d.quantite_donnee is not None else "-"
            rows.append({"numero": d.numero, "agent": d.agent.nom, "materiel": d.materiel.nom,
                         "qte_voulue": d.quantite, "qte_donnee": qte_donnee_affiche,
                         "type": d.type_demande, "date": d.date.strftime("%d/%m/%Y %H:%M"),
                         "statut": d.statut, "cls": cls})
        self.tbl_demande.selected.clear()
        self._maj_table(self.tbl_demande, rows)

        self.dem_page_lbl.set_text(f"Page {self.dem_page + 1}/{total_pages}")

    # ================================================================
    # RAFRAICHISSEMENT GLOBAL
    # ================================================================
    def refresh_all(self):
        self.refresh_materiel_table()
        self.refresh_encours_table()
        self.refresh_commande_table()
        self.refresh_demande_table()
        sauvegarder_donnees(self.gestion)

        # combobox commande
        options_frs = [f"{f.num_patente} — {f.nom}" for f in self.gestion.fournisseurs.values()]
        options_mat = [f"{m.num_serie} — {m.nom}" for m in self.gestion.materiels.values()]
        self.cmd_frs.set_options(options_frs)
        self.cmd_mat.set_options(options_mat)
        if self.gestion.fournisseurs and not self.cmd_frs.value:
            self.cmd_frs.set_value(options_frs[0])
        if self.current_user:
            self.cmd_op.set_value(f"{self.current_user[1].matricule} — {self.current_user[1].nom}")

        # combobox demande
        options_agent = [f"{a.matricule} — {a.nom}" for a in self.gestion.agents.values()]
        self.dem_agent.set_options(options_agent)
        self.dem_mat.set_options(options_mat)
        if self.gestion.agents and not self.dem_agent.value:
            self.dem_agent.set_value(options_agent[0])


# Les données sont chargées une seule fois et partagées entre les sessions
gestion = demarrer_gestion()


@ui.page("/")
def accueil():
    App(gestion)


if __name__ in {"__main__", "__mp_main__"}:
    # Pour une vraie fenêtre de bureau (au lieu du navigateur) : pip install pywebview
    # puis ui.run(..., native=True)
    ui.run(
    title="Gestion de Matériel Informatique",
    favicon="🖥️",
    reload=False,
    native=True
)