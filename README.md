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

## 6. Déploiement automatique du meilleur modèle

Le stage `deploy` compare `metrics/eval_metrics.json` à `metrics/best_metrics.json` et, si l'accuracy
est meilleure, copie `models/random_forest.pkl` en `models/production_model.pkl`.

Ses deux sorties sont déclarées avec `persist: true` : sans cette option, DVC supprime les sorties
d'un stage avant de l'exécuter, `best_metrics.json` n'existe donc jamais au moment de la comparaison
et chaque nouveau modèle, même moins bon, serait « déployé ».

## Sécurité

Si une clé B2 fuit (commit, log, capture) : supprimez-la dans B2 (Application Keys > Delete Key)
et créez-en une nouvelle. La retirer du dernier commit ne suffit pas : elle reste dans l'historique.
