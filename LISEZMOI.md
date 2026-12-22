# Flux produits UndARTground

Chaque nuit, GitHub lit les fiches de undartground.com et publie :

- `google.xml` pour Google Merchant Center
- `meta.csv` pour le catalogue Meta (Facebook et Instagram)
- `rapport.html` : les articles exclus, illisibles ou à compléter

Prix, stock, tailles, photos et descriptions viennent du site. Corrigez-les là, jamais sur Google ou Meta.

## Installation (une seule fois)

1. Sur github.com, créez un dépôt **public** nommé `flux-undartground`. Le mode public est nécessaire pour l'hébergement gratuit. Ces fichiers ne contiennent ni prix d'achat ni fournisseur : **n'y déposez jamais l'export brut de Shop Application**.
2. **Add file > Upload files** : glissez `flux.py`, `LISEZMOI.md` et le dossier `reglages`, puis **Commit changes**.
3. **Add file > Create new file** : nommez-le exactement `.github/workflows/flux.yml`, collez le contenu du fichier `flux.yml`, puis validez.
4. **Settings > Pages > Source** : choisissez **GitHub Actions**.

## Premier essai

1. **Actions > Flux produits > Run workflow**, limite `20`. Rien n'est publié.
2. Ouvrez l'exécution terminée, téléchargez `resultat` et ouvrez `rapport.html`. Comparez quelques prix et stocks avec le site.
3. Si tout est juste, relancez avec la limite `0`. Comptez de 30 à 60 minutes.

Votre flux est alors à l'adresse `https://VOTRE-COMPTE.github.io/flux-undartground/google.xml` (et `/meta.csv`, `/rapport.html`).

## Brancher Google et Meta

- **Google Merchant Center** : Sources de données > Ajouter une source de produits > Ajouter des produits à partir d'un fichier > saisir le lien `google.xml`. Récupération quotidienne à 7 h, France, français. Les frais de livraison se règlent dans Merchant Center.
- **Meta Commerce Manager** : Catalogue > Sources de données > Flux de données > utiliser une URL > lien `meta.csv`. Tous les jours à 7 h, devise EUR.

Si des fiches existent déjà dans ces comptes, ne supprimez pas l'ancienne source avant d'avoir vérifié la nouvelle. Des doublons sont possibles entre-temps.

## Réglages (dossier `reglages`, modifiables sur GitHub)

- `exclusions.csv` : articles à ne pas envoyer. Effacez une ligne pour autoriser l'article.
- `textiles.csv` : couleur, genre (`male`, `female`, `unisex`) et âge (`adult`, `kids`) des vêtements.
- `catalogue.csv` : EAN, marques et titres tirés de votre export. Un nouvel article du site entre dans le flux sans y figurer, mais sans EAN.

## En cas de problème

- **Croix rouge dans Actions** : le script a préféré s'arrêter, et le flux précédent reste en ligne. Ouvrez l'étape en erreur pour lire le message.
- **Plus de mise à jour** : GitHub suspend les tâches programmées d'un dépôt public après 60 jours sans modification. Cliquez sur **Enable workflow** dans Actions, ou modifiez un réglage de temps en temps.
- **Stock** : lu pour chaque taille, couleur et format, avec jusqu'à une journée de retard sur le site.
- **Affiches 50 × 70 cm** : les formats avec supplément ne sont pas envoyés, car la page affiche d'abord le prix du 30 × 40 cm et Google refuse les prix différents.
