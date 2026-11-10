# 🖥️ Gestion de Matériel Informatique

Application de bureau pour gérer le **stock de matériel informatique** d'une organisation : bons d'entrée (commandes fournisseurs), demandes des agents et traitement des sorties de stock.

Développée en **Python** avec **NiceGUI** (interface) ; les données sont sauvegardées dans un fichier **JSON**.

> Gestion **interne** de matériel : il n'y a ni notion de « Client » ni de facture classique.

## ✨ Fonctionnalités

- 🔐 Connexion par opérateur (nom + mot de passe)
- 📦 **Bon de sortie** : consultation du stock (lecture seule, recherche par nom ou n° de série) et traitement des demandes « En cours » (accepter, même partiellement, ou refuser)
- 🚚 **Bon d'entrée** : commandes auprès des fournisseurs, seul moyen d'augmenter le stock
- 🙋 **Demandes (Agent)** : un agent demande du matériel ; historique et suivi des statuts
- 💾 Sauvegarde automatique dans `data_gestion.json`

## 🔄 Workflow du stock

| Mouvement | Où ? | Détail |
|-----------|------|--------|
| **Entrée** | Onglet *Bon d'entrée* | Fournisseur → Opérateur |
| **Sortie** | Onglet *Demandes* | Agent → Matériel |

- Si le stock est suffisant, la demande est **traitée immédiatement** (statut `Traitée`).
- Sinon, elle reste `En cours` jusqu'à ce qu'un opérateur l'**accepte** (même partiellement) ou la **refuse** (`Refusée`).

## 🗺️ Modèle conceptuel (MCD)

```
Fournisseur ──Commande──▶ Opérateur
Opérateur ──Planification Matériel──▶ Matériel
Agent ──Demande──▶ Matériel
```

<!-- Ajouter l'image du MCD : ![MCD](docs/mcd.png) -->

## 🚀 Installation et lancement

Prérequis : **Python 3.9+**

```bash
git clone https://github.com/akramsaidi-dev/gestion-materiel.git
cd gestion-materiel

pip install -r requirements.txt
python gestion_materiel_app.py
```

L'application s'ouvre dans une fenêtre de bureau (`native=True`, nécessite `pywebview`).
Pour l'ouvrir dans le navigateur à la place, remplacer `native=True` par `native=False` à la fin du fichier.

Au premier lancement, `data_gestion.json` est créé automatiquement avec des **données de démonstration**.

## 🔑 Comptes de démonstration

> ⚠️ Données de démo uniquement. N'utilisez jamais de vrais mots de passe dans ce projet.

| Rôle | Nom | Mot de passe |
|------|-----|--------------|
| Opérateur | Akram Saidi | `2007` |
| Opérateur | Mohammed twizi | `2001` |

## 🧰 Stack technique

- Python
- [NiceGUI](https://nicegui.io/) + pywebview
- JSON (persistance)

## 🔧 Améliorations possibles

- Hachage des mots de passe (`bcrypt` / `hashlib`) au lieu du stockage en clair
- Base de données (SQLite) à la place du fichier JSON
- Export PDF des bons d'entrée / de sortie
- Tests unitaires de la couche métier

## 📁 Structure du projet

```
├── gestion_materiel_app.py   # couche métier + persistance + interface
├── requirements.txt
├── .gitignore
└── README.md
```

## 👤 Auteur

Projet réalisé par **<Akram saidi>**.
