# Prysma

Prysma est une plateforme web qui fait à la place du data analyst ou du data scientist le travail répétitif : l'utilisateur importe ses données et fixe quelques règles, la plateforme nettoie, visualise et modélise.

Prysma is a web platform that does the repetitive work for data analysts and data scientists: you import your data and set a few rules, and the platform cleans, visualizes and models it.

## Structure du dépôt

| Dossier | Contenu |
| --- | --- |
| `backend/` | API Django REST (authentification, projets, jeux de données, tâches) |
| `frontend/` | Application React + TypeScript (interface Liquid Glass, FR / EN) |
| `docs/` | Notes d'architecture et maquettes |
| `.github/workflows/` | Vérifications automatiques (tests, build) |

## Installation en local

### Prérequis

- **Git**
- **Python 3.12 ou plus récent** (`python --version`, ou `python3 --version` sur Mac et Linux)
- **Node.js 20 ou plus récent** (`node --version`), npm est inclus

Aucune base de données à installer : en local, le back-end utilise un fichier SQLite créé automatiquement.

### 1. Récupérer le code

```bash
git clone https://github.com/sime65123/prysma.git
cd prysma
```

### 2. Lancer le back-end (terminal n° 1)

Mac et Linux :

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python manage.py migrate
python manage.py runserver
```

Windows (PowerShell) :

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
python manage.py migrate
python manage.py runserver
```

Si PowerShell refuse d'activer l'environnement, exécutez une fois `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, puis recommencez.

> **Mise à jour depuis une version précédente** : le modèle d'utilisateur a changé. Si vous aviez déjà lancé le projet, supprimez l'ancienne base locale (`del backend\db.sqlite3` sous Windows, `rm backend/db.sqlite3` sous Mac/Linux), puis relancez `python manage.py migrate`. Elle ne contient que des données de test.

**Inscription et e-mails en local** : à l'inscription, Prysma envoie un code à 6 chiffres. En développement, aucun e-mail réel n'est envoyé : le code s'affiche dans le terminal du back-end (cherchez « Votre code Prysma »). Un vrai service d'envoi sera branché lors de la mise en ligne.

**Fichiers importés** : ils sont enregistrés dans `backend/private_data/` (dossier privé, ignoré par git). Limites par défaut : 20 Mo par fichier, 200 000 lignes, 300 colonnes, 200 Mo par utilisateur. Elles se règlent dans `backend/.env` (voir `.env.example`). Après la mise à jour, lancez `pip install -r requirements.txt` puis `python manage.py migrate`.

**Connexion Google** (facultative) : le bouton n'apparaît que si vous renseignez un identifiant Google, voir [docs/google-signin.md](docs/google-signin.md).

Vérification : ouvrez <http://localhost:8000/api/health/>. Vous devez voir `{"status":"ok","service":"prysma-api"}`.

### 3. Lancer le front-end (terminal n° 2)

```bash
cd frontend
npm install
npm run dev
```

Ouvrez <http://localhost:5173>. La page d'accueil affiche une pastille verte « L'API répond. » quand le front et le back se parlent.

En développement, le front relaie les appels `/api` vers Django (port 8000) : il n'y a rien à configurer pour les cookies ni pour CORS.

### 4. Voir le rendu sur téléphone (facultatif)

Lancez `npm run dev -- --host`, puis ouvrez sur le téléphone l'adresse « Network » affichée par Vite (téléphone et ordinateur sur le même Wi-Fi). Le back-end reste joignable : c'est Vite, sur l'ordinateur, qui relaie les appels. Si le pare-feu de l'ordinateur bloque la connexion, autorisez Node.js pour les réseaux privés. Les formulaires de connexion (à venir) demanderont d'ajouter l'adresse du PC à `CSRF_TRUSTED_ORIGINS` dans `.env`.

### Compte administrateur (facultatif)

```bash
cd backend
python manage.py createsuperuser
```

L'administration Django est ensuite sur <http://localhost:8000/admin/>.

## Mettre à jour son dépôt après un `git pull`

À chaque récupération de nouveautés, refaites les trois commandes d'installation, elles sont rapides si rien n'a changé :

```bash
cd backend && pip install -r requirements.txt && python manage.py migrate
cd ../frontend && npm install
```

Sans `npm install`, une nouvelle bibliothèque donne l'erreur « Failed to resolve import … » dans la console du front.

## Réglages

Le back-end lit ses réglages dans `backend/.env` (copié depuis `.env.example`, jamais commité). Pour utiliser PostgreSQL (Supabase) au lieu de SQLite, renseignez `DATABASE_URL`. Le front peut cibler un autre back-end avec la variable `VITE_API_PROXY` au lancement de `npm run dev`.

## Tests et vérifications

```bash
cd backend && python manage.py test
cd frontend && npm run build
```

Les mêmes vérifications tournent automatiquement sur GitHub à chaque modification.

## Problèmes fréquents

| Symptôme | Cause probable | Solution |
| --- | --- | --- |
| Pastille rouge « L'API ne répond pas » | Le back-end n'est pas lancé | Lancer `python manage.py runserver` dans `backend/` |
| `ImproperlyConfigured` au démarrage | Le fichier `.env` manque ou est mal copié | Refaire la copie de `.env.example` en `.env` |
| Le port 8000 ou 5173 est déjà utilisé | Un autre programme l'occupe | Fermer l'ancien terminal, ou lancer `python manage.py runserver 8001` et `VITE_API_PROXY=http://localhost:8001 npm run dev` |
| Pas d'e-mail avec le code | Normal en local : le code est affiché dans le terminal du back-end | Le copier depuis ce terminal |
| `python` introuvable sur Windows | Python absent du PATH | Réinstaller Python en cochant « Add python.exe to PATH » |

## Feuille de route

La V1 se déroule en 7 phases sur environ 15 semaines : cadrage, fondations, import et profilage, nettoyage et jointures, graphiques, AutoML, finitions. Cette première structure couvre le début de la phase 1 (fondations) : le back-end Django, le front React, le style de base et la vérification automatique.
