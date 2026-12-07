# Buildozer – Scripts Python

Les scripts Python utilisés par Buildozer, et un petit outil pour les installer
ou les mettre à jour en un double-clic.

## Installation (une seule fois)

1. Télécharge **[Update_Buildozer_Python.bat](https://github.com/MathieuREBOLLEDO/Buildozer-CameraScript/raw/main/Update_Buildozer_Python.bat)**
   (ou ouvre le fichier sur GitHub, puis clique sur l'icône de téléchargement en haut à droite).
2. Range-le où tu veux : sur le Bureau, par exemple.

Rien d'autre à installer : ni Git ni Python, ni droits administrateur.

## Mettre à jour les scripts

**Double-clique sur `Update_Buildozer_Python.bat`.**

L'outil :

- télécharge la dernière version des scripts ;
- les copie dans `Documents\Buildozer\__Python__` et crée les dossiers s'ils
  n'existent pas ;
- remplace les scripts qui ont changé et ajoute les nouveaux ;
- **ne supprime jamais rien** : tes propres scripts dans ce dossier restent en place.

À la fin, il affiche un résumé, par exemple :

```
  ~ mis a jour camera_script.py
  + nouveau  export\render_batch.py

Termine : 1 nouveau(x), 1 mis a jour, 4 inchange(s), 0 echec(s).
```

Appuie sur une touche pour fermer la fenêtre.

> ⚠️ Si tu as modifié un des scripts du dépôt, ta version sera **remplacée**
> à la prochaine mise à jour. Pour garder une version perso, enregistre-la
> sous un autre nom.

## Scripts fournis

| Script | Rôle |
|---|---|
| `main.py` | Point d'entrée de Buildozer : ajoute le menu **Scripts** et ouvre Camera Finder / Camera Scripts dans de vrais panneaux Buildozer (onglets, épingle, flottant), rouverts à leur place au démarrage. ⚠️ Remplace le `main.py` existant. |
| `CameraFinder.py` | Recherche de game objects par nom : favoris modifiables (avec dossier), filtre des dossiers Global et Camera, couleur par component, ouverture du script au clic. Remplace l'ancien `FindByName.py` (supprime-le à la main). |
| `buildozer_updater.py` | Bouton et fenêtre de mise à jour, utilisables depuis les outils Python. |

## En cas de problème

| Message ou situation | Solution |
|---|---|
| « Windows a protégé votre ordinateur » au premier lancement | Clique sur **Informations complémentaires**, puis **Exécuter quand même**. Ou clic droit sur le fichier › **Propriétés** › coche **Débloquer** › OK. |
| `echec` sur un ou plusieurs fichiers | Le fichier est sûrement ouvert : ferme Buildozer et relance la mise à jour. |
| `Echec du telechargement` | Vérifie ta connexion (VPN, réseau de l'entreprise) et réessaie. Si ça persiste, préviens Mathieu. |
| Buildozer ne voit pas les scripts | Vérifie que Buildozer utilise bien `Documents\Buildozer\__Python__`. |

## Demander un nouveau script ou signaler un bug

Contacte Mathieu (Teams), ou ouvre une
[Issue sur GitHub](https://github.com/MathieuREBOLLEDO/Buildozer-CameraScript/issues).
Dès que c'est en ligne, une mise à jour suffit pour le récupérer.

---

## Pour les contributeurs

- Les scripts vont dans le dossier **`__Python__/`** du dépôt, avec la même
  organisation que sur le poste (`__Python__/sous_dossier/script.py` arrive
  dans `Documents\Buildozer\__Python__\sous_dossier\script.py`).
- Tout ce qui est en dehors de `__Python__/` (ce README, le `.bat`…) n'est
  pas copié chez les utilisateurs.
- Ce qui est poussé sur la branche `main` est distribué à la prochaine mise à
  jour de chacun : teste avant de pousser.
- Pour retirer un script, supprime-le du dépôt **et** préviens les utilisateurs :
  l'outil ne supprime rien sur leur poste.
