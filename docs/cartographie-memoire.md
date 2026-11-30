# Cartographie mémoire — automate VR-01 (vérin pneumatique)

Référence d'adressage Modbus TCP de l'automate simulé.
Source de vérité : [`src/tp_simu_auto/modbus_map.py`](../src/tp_simu_auto/modbus_map.py).

- **Hôte / port** : `127.0.0.1:502` (502 par défaut, 5020 en développement sous Linux/macOS)
- **Unit id (identifiant d'esclave)** : `1`
- **Adressage** : base 0 (le coil 0 est la première bobine)

## Coils — CO (lecture/écriture, FC1 / FC5)

Commandes envoyées par l'IHM. Les impulsions sont remises à 0 par l'automate
dès qu'elles sont prises en compte ; les commandes maintenues gardent leur état.

| Adr. | Symbole | Type | Accès | Rôle |
|-----:|---------|------|-------|------|
| 0 | DEPART_CYCLE | bit | L/É | Impulsion : départ du cycle automatique |
| 1 | ARRET_CYCLE | bit | L/É | Impulsion : arrêt en fin de cycle |
| 2 | MODE_MANUEL | bit | L/É | Maintenu : 0 = automatique, 1 = manuel |
| 3 | JOG_SORTIE | bit | L/É | Maintenu : sortie de tige tant que 1 (manuel) |
| 4 | JOG_RENTREE | bit | L/É | Maintenu : rentrée de tige tant que 1 (manuel) |
| 5 | ARRET_URGENCE | bit | L/É | Maintenu : 1 = arrêt d'urgence enclenché |
| 6 | REARMEMENT | bit | L/É | Impulsion : réarmement des défauts |
| 7 | SIMU_BLOCAGE | bit | L/É | Maintenu : simulation d'un blocage mécanique |
| 8 | SIMU_PRESSION_BASSE | bit | L/É | Maintenu : simulation d'une pression d'air basse |

## Discrete inputs — DI (lecture seule, FC2)

État de l'automate publié vers l'IHM.

| Adr. | Symbole | Type | Accès | Rôle |
|-----:|---------|------|-------|------|
| 0 | Y1_SORTIE | bit | L | Bobine Y1 du distributeur 5/3 (sortie) |
| 1 | Y2_RENTREE | bit | L | Bobine Y2 du distributeur 5/3 (rentrée) |
| 2 | B1_TIGE_RENTREE | bit | L | Capteur de fin de course basse |
| 3 | B2_TIGE_SORTIE | bit | L | Capteur de fin de course haute |
| 4 | CYCLE_EN_COURS | bit | L | Un cycle automatique est en cours |
| 5 | DEFAUT | bit | L | Au moins un défaut est actif |
| 6 | ARRET_FIN_CYCLE | bit | L | Arrêt demandé, exécuté en fin de cycle |

## Input registers — IR (lecture seule, FC4)

Mesures 16 bits (entier 0–65535).

| Adr. | Symbole | Type | Unité / échelle | Accès | Rôle |
|-----:|---------|------|-----------------|-------|------|
| 0 | POSITION_TIGE | uint16 | mm × 10 (0,1 mm) | L | Position de la tige |
| 1 | ETAPE | uint16 | code 0–5 | L | Étape du Grafcet (voir ci-dessous) |
| 2 | DEFAUTS | uint16 | champ de bits | L | Mot de défauts (voir ci-dessous) |
| 3 | CYCLES | uint16 | — (modulo 65536) | L | Nombre de cycles complets |
| 4 | DUREE_SORTIE | uint16 | 0,1 s | L | Durée de la dernière sortie |
| 5 | DUREE_RENTREE | uint16 | 0,1 s | L | Durée de la dernière rentrée |

**Codes d'étape (IR 1)** : 0 = Repos, 1 = Sortie, 2 = Tempo haut, 3 = Rentrée,
4 = Manuel, 5 = Défaut.

**Bits du mot de défauts (IR 2)** : bit 0 = arrêt d'urgence, bit 1 = timeout
sortie (B2 non atteint), bit 2 = timeout rentrée (B1 non atteint), bit 3 =
blocage mécanique.

## Holding registers — HR (lecture/écriture, FC3 / FC6 / FC16)

Paramètres réglables depuis l'IHM. Toutes les durées sont en 0,1 s.

| Adr. | Symbole | Type | Unité / échelle | Accès | Rôle |
|-----:|---------|------|-----------------|-------|------|
| 0 | TEMPO_HAUT | uint16 | 0,1 s | L/É | Temporisation en position haute |
| 1 | TIMEOUT_SORTIE | uint16 | 0,1 s | L/É | Temps maxi pour atteindre B2 |
| 2 | TIMEOUT_RENTREE | uint16 | 0,1 s | L/É | Temps maxi pour atteindre B1 |

Valeurs par défaut : TEMPO_HAUT = 1,0 s, TIMEOUT_SORTIE = 8,0 s,
TIMEOUT_RENTREE = 10,0 s.

**Sécurité (contre-mesure implémentée)** : le bornage des consignes se fait à
deux niveaux.

- **Dans l'automate** ([`server.py`](../plc/server.py), `lire_parametres`) : les deux
  timeouts sont forcés à **au moins 1 s** (`max(1.0, …)`). Un réglage trop court
  — ou une écriture malveillante à 0 — ne peut donc pas mettre la machine en
  défaut permanent. C'est la contre-mesure embarquée côté procédé.
- **Dans l'IHM** (Node-RED) : les valeurs saisies sont refusées si elles sortent
  de la plage **0–600 s** avant d'être écrites dans les registres.
