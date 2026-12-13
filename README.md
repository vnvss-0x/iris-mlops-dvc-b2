# Exercice 4 – Intégration MLOps complète (DVC + Backblaze B2)

Ce projet correspond à la correction de l'Exercice 4 du chapitre 4 (DVC) :
- stockage distant DVC sur **Backblaze B2** (stockage objet compatible S3),
- GitHub Actions + DVC + CML (rapport dans la Pull Request),
- containerisation avec Docker (identifiants passés à l'exécution),
- déploiement automatique du meilleur modèle (stage `deploy`).

Le document guidé complet est `Backblaze/Exercice_4_Integration_MLOps_B2.pdf`.

## 1. Installation locale (Windows PowerShell)

```powershell
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Linux / macOS : `python3.11 -m venv .venv` puis `source .venv/bin/activate`.

`requirements.txt` installe `dvc[s3]==3.63.0` et `pathspec<1` : pathspec 1.x a supprimé une
fonction interne utilisée par DVC 3.63.0 (dépendance transitive), d'où la borne.

**Création du venv et installation des dépendances (`requirements.txt`) :**

![Installation de l'environnement virtuel et des dépendances](docs/screenshots/installation_venv.png)

## 2. Initialiser Git, DVC et les données

```powershell
git init -b main
git add .
git commit -m "init: projet ml-dvc-iris (exercice 4)"

python scripts/download_iris.py
dvc add data/iris.csv
git add data/iris.csv.dvc data/.gitignore
git commit -m "data: track iris.csv with DVC"
```

Le dépôt contient déjà `.dvc/config` (remote `b2remote`), `.dvc/.gitignore` et `.dvcignore`.
Le fichier `.gitattributes` (`* text=auto eol=lf`, `*.pkl binary`) impose des fins de ligne LF :
sans lui, Git pour Windows (`core.autocrlf=true`) extrait les scripts en CRLF, leurs md5 diffèrent de ceux
du runner Linux et la CI comme `dvc repro` en local réexécutent tout à chaque aller-retour.
Si vous partez d'un dossier sans `.dvc/`, lancez `dvc init` puis les commandes de la section 3.

## 3. Remote DVC Backblaze B2

Dans la console B2 : bucket **privé** `mlops-dvc-votrenom-2026` (cycle de vie « Conserver uniquement
la dernière version du fichier ») et clé d'application restreinte `dvc-ci-key`
(ce bucket uniquement, Read and Write, préfixe `dvc-storage/`). Jamais la Master Application Key.

```powershell
dvc remote add -d b2remote s3://mlops-dvc-votrenom-2026/dvc-storage/iris
dvc remote modify b2remote endpointurl https://s3.eu-central-003.backblazeb2.com
dvc remote modify b2remote region eu-central-003
git add .dvc/config
git commit -m "chore: configure B2 remote for DVC"
```

Remplacez le nom du bucket, l'endpoint et la région par ceux affichés sur la fiche de VOTRE bucket.
Si le remote existe déjà (fichier `.dvc/config` fourni), utilisez `dvc remote modify b2remote url ...`.

Identifiants **en local uniquement, jamais dans Git** :

```powershell
# Option A : variables d'environnement (terminal courant)
$env:AWS_ACCESS_KEY_ID = "<keyID>"
$env:AWS_SECRET_ACCESS_KEY = "<applicationKey>"
$env:AWS_DEFAULT_REGION = "eu-central-003"
$env:AWS_REQUEST_CHECKSUM_CALCULATION = "when_required"
$env:AWS_RESPONSE_CHECKSUM_VALIDATION = "when_required"

# Option B : fichier .dvc/config.local (exclu de Git par .dvc/.gitignore)
dvc remote modify --local b2remote access_key_id "<keyID>"
dvc remote modify --local b2remote secret_access_key "<applicationKey>"
```

Pipeline, puis envoi vers B2 :

```powershell
dvc repro
git add dvc.lock data/.gitignore models/.gitignore metrics/
git commit -m "pipeline: first run"
dvc push
```

**Bucket privé Backblaze B2 (`iris-mlops-dvc-b2-2026`) :**

![Bucket privé Backblaze B2](docs/screenshots/bucket_b2.png)

**Clé d'application restreinte `dvc-ci-key` (préfixe `dvc-storage/`, `keyID` masqué) :**

![Clé d'application restreinte sur Backblaze B2](docs/screenshots/cle_restreinte_b2.png)

**Configuration du remote DVC `b2remote` et commit de `.dvc/config` :**

![Configuration du remote DVC vers Backblaze B2](docs/screenshots/remote_configuration.png)

**Exécution initiale du pipeline (`dvc repro`) et envoi vers B2 (`dvc push`) :**

![Exécution de dvc repro et dvc push](docs/screenshots/dvc_repro_push.png)

**Vérification des artefacts DVC stockés dans Backblaze B2 (`dvc-storage/iris/files/md5/`) :**

![Exploration des fichiers DVC sur Backblaze B2](docs/screenshots/b2_browse_files.png)

## 4. GitHub Actions + CML

Secrets du dépôt (Settings > Secrets and variables > Actions) :
`AWS_ACCESS_KEY_ID` (keyID), `AWS_SECRET_ACCESS_KEY` (applicationKey), `AWS_DEFAULT_REGION` (eu-central-003).

Le workflow `.github/workflows/mlops-pipeline.yml` :
- sur Pull Request : `dvc pull`, `dvc repro`, rapport `reports/cml_report.md` posté par CML dans la PR ;
- sur push vers `main` : idem, puis commit de `dvc.lock` et `metrics/` par le bot (`[skip ci]`),
  `dvc push` **avant** `git push` ;
- job optionnel `build-and-push-image` : récupère `models/production_model.pkl` (`dvc pull`)
  et publie `ghcr.io/<owner>/<repo>/iris-production:latest` avec le `GITHUB_TOKEN` (`packages: write`).

Le rapport CML ne contient pas d'image : le serveur d'images par défaut de CML (asset.cml.dev)
refuse les téléversements (« Invalid URL »).

**Secrets configurés dans GitHub Actions :**

![Secrets GitHub Actions pour Backblaze B2](docs/screenshots/github_secrets.png)

**Exécution du pipeline sur Pull Request (`run-pipeline`) :**

![Exécution GitHub Actions sur Pull Request](docs/screenshots/actions_pr_run.png)

**Rapport CML publié automatiquement dans la Pull Request #1 :**

![Commentaire CML dans la Pull Request](docs/screenshots/cml_pr_comment.png)

**Exécution complète sur `main` après merge (`run-pipeline` puis `build-and-push-image`) :**

![Exécution complète du workflow sur main](docs/screenshots/actions_main_deploy.png)

**Image de production publiée sur GitHub Container Registry (`ghcr.io`) :**

![Package Docker iris-production latest sur GHCR](docs/screenshots/iris-production-latest.png)

## 5. Docker

```powershell
docker build -t ml-dvc-iris:latest .
# les variables $env:AWS_* du terminal sont transmises au conteneur (jamais dans l'image)
docker run --rm -e AWS_ACCESS_KEY_ID -e AWS_SECRET_ACCESS_KEY -e AWS_DEFAULT_REGION ml-dvc-iris:latest
# ou : docker run --rm --env-file b2.env ml-dvc-iris:latest   (b2.env est ignoré par Git et Docker)
```

Avec l'option B (`.dvc/config.local`), définissez quand même `$env:AWS_ACCESS_KEY_ID` et
`$env:AWS_SECRET_ACCESS_KEY` (ou utilisez `--env-file b2.env`) : `config.local` n'entre pas dans l'image.

L'image `ghcr.io/...` publiée par la CI est privée par défaut : `docker login ghcr.io -u <votre-user>`
(jeton `read:packages`) avant `docker pull`/`docker run`, ou rendez le paquet public.

Le conteneur exécute `dvc pull && dvc repro`. `.dockerignore` exclut `.git`, `.dvc/config.local`,
`.dvc/cache`, `.venv`, les données et les modèles (sauf `models/production_model.pkl`).
Comme `.git` n'est pas copié, le Dockerfile active `core.no_scm` pour DVC.

**Construction locale de l'image Docker (`docker build`) :**

![Construction de l'image Docker en local](docs/screenshots/docker_build.png)

**Détails du build dans Docker Desktop :**

![Détails du build dans Docker Desktop](docs/screenshots/build_docker.png)

**Exécution du conteneur avec `--env-file b2.env` (`dvc pull` et `dvc repro`) :**

![Exécution du conteneur Docker connecté à Backblaze B2](docs/screenshots/docker_run_b2.png)

## 6. Déploiement automatique du meilleur modèle

Le stage `deploy` compare `metrics/eval_metrics.json` à `metrics/best_metrics.json` et, si l'accuracy
est meilleure, copie `models/random_forest.pkl` en `models/production_model.pkl`.

Ses deux sorties sont déclarées avec `persist: true` : sans cette option, DVC supprime les sorties
d'un stage avant de l'exécuter, `best_metrics.json` n'existe donc jamais au moment de la comparaison
et chaque nouveau modèle, même moins bon, serait « déployé ».

**Test de non-régression (accuracy actuelle `0.9600` < meilleure accuracy `0.9933`) :**

![Stage deploy conservant le meilleur modèle précédent](docs/screenshots/deploy_best_model.png)

## Sécurité

Si une clé B2 fuit (commit, log, capture) : supprimez-la dans B2 (Application Keys > Delete Key)
et créez-en une nouvelle. La retirer du dernier commit ne suffit pas : elle reste dans l'historique.

## Questions de compréhension (Q1 à Q4)

- **Q1 — Comparaison entre la clé restreinte `dvc-ci-key` et la Master Application Key :**
  - **Avec `dvc-ci-key` :** l'attaquant est limité uniquement au bucket `mlops-dvc-...` et au préfixe `dvc-storage/` (lecture/écriture de fichiers uniquement). Il ne peut ni voir les autres buckets, ni modifier les règles du bucket, ni supprimer ou créer des clés.
  - **Avec la Master Application Key :** l'attaquant obtient un contrôle total sur tout le compte Backblaze B2 (création/suppression de buckets, suppression de toutes les données, gestion/révocation des clés API, modification du chiffrement et des règles de rétention).

- **Q2 — Pourquoi `dvc push` annonce 3 fichiers au lieu de 4, et pourquoi ont-ils des noms hexadécimaux ?**
  - **Déduplication par empreinte MD5 :** comme le modèle entraîné est le meilleur, `models/production_model.pkl` est une copie exacte de `models/random_forest.pkl`. Les deux fichiers ont donc exactement le même hash MD5 : DVC ne stocke le fichier binaire qu'une seule fois dans le cache et sur B2 (3 objets uniques envoyés : `iris.csv`, `iris_preprocessed.csv` et le `.pkl`).
  - **Noms hexadécimaux :** DVC utilise un stockage adressable par le contenu (*content-addressable storage*) basé sur le hash MD5 du fichier (les 2 premiers caractères servent de sous-dossier et les 30 suivants de nom d'objet), garantissant l'intégrité et évitant les doublons.

- **Q3 — Pourquoi exécuter `dvc push` avant `git push` ?**
  Le fichier `dvc.lock` contient les empreintes MD5 pointant vers les données et modèles stockés sur Backblaze B2. Si `git push` s'exécutait en premier et que `dvc push` échouait ensuite, `main` référencerait des artefacts absents de B2 : un collègue faisant `git pull` puis `dvc pull` recevrait une erreur de téléchargement (objets introuvables sur le remote).

- **Q4 — Sans `persist: true`, quelle valeur affiche « Meilleure accuracy précédente » et pourquoi le bug passe-t-il inaperçu au début ?**
  Avant d'exécuter un stage, DVC supprime ses sorties déclarées. Sans `persist: true`, `metrics/best_metrics.json` est effacé juste avant l'exécution de `scripts/deploy.py`, qui affiche alors toujours `-1.0000`.
  Ce bug passe inaperçu tant que chaque nouveau modèle est meilleur que le précédent (car `current_acc > -1.0` est toujours vrai et le modèle est déployé dans tous les cas), mais il provoque le déploiement erroné d'un modèle moins performant dès qu'une régression survient.
