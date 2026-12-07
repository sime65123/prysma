# Activer la connexion avec Google

Sans cette configuration, le bouton Google n'apparaît pas et l'inscription par e-mail fonctionne normalement. Le service est gratuit.

## 1. Créer l'identifiant (environ 10 minutes)

1. Ouvrez <https://console.cloud.google.com/> et créez un projet nommé « Prysma ».
2. Menu **API et services > Écran de consentement OAuth** : type « Externe », nom de l'application « Prysma », votre e-mail comme contact. Laissez l'application en mode « Test » pendant le développement et ajoutez votre adresse Gmail dans les utilisateurs de test.
3. Menu **API et services > Identifiants > Créer des identifiants > ID client OAuth**, type « Application Web ».
4. Dans **Origines JavaScript autorisées**, ajoutez `http://localhost:5173`. Plus tard, ajoutez aussi l'adresse du site en ligne. Laissez « URI de redirection » vide.
5. Copiez l'**ID client** (il se termine par `.apps.googleusercontent.com`). Ce n'est pas un secret.

## 2. Le renseigner

Dans `backend/.env` :

```
GOOGLE_CLIENT_ID=votre-id.apps.googleusercontent.com
```

Dans `frontend/.env` (copie de `frontend/.env.example`) :

```
VITE_GOOGLE_CLIENT_ID=votre-id.apps.googleusercontent.com
```

Redémarrez les deux serveurs. Le bouton « Continuer avec Google » apparaît sur les pages de connexion et d'inscription.

## Comportement

- Google confirme lui-même l'adresse e-mail : aucun code n'est demandé. Une adresse non vérifiée par Google est refusée.
- Si un compte e-mail/mot de passe existe déjà avec la même adresse, il est relié au compte Google. Le mot de passe reste utilisable.
- Le serveur vérifie la signature du jeton Google et son destinataire (votre ID client) avant de connecter l'utilisateur.
