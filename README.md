# tp-simu-auto — Simulation d'un automate pilotant un vérin pneumatique

> **Auteur** : Noah Bressan
> **Formation** : BUT GEII 3 — *Python et cybersécurité pour l'industrie*
> **Enseignant** : Philippe Mondou · **Année** : 2026

Ce projet simule un **automate programmable (API / PLC)** qui commande un
**vérin pneumatique double effet Festo**. L'automate est exposé sur le réseau
en **Modbus TCP**, et une **IHM de supervision Node-RED** permet de le piloter
et de le surveiller depuis un navigateur.

Comme avec un vrai automate industriel, **toutes les données échangées passent
par la table Modbus**. L'IHM n'a aucun accès direct au code Python : elle ne
fait que lire et écrire des coils et des registres.

---

## Sommaire

1. [Vue d'ensemble](#1-vue-densemble)
2. [Organisation du dépôt](#2-organisation-du-dépôt)
3. [Le système simulé](#3-le-système-simulé)
4. [Logique de commande](#4-logique-de-commande)
5. [Table d'échange Modbus](#5-table-déchange-modbus)
6. [Le serveur Modbus (`server.py`)](#6-le-serveur-modbus-serverpy)
7. [L'IHM de supervision Node-RED](#7-lihm-de-supervision-node-red)
8. [Installation et lancement](#8-installation-et-lancement)
9. [Tests](#9-tests)
10. [Scénarios de démonstration](#10-scénarios-de-démonstration)
11. [Choix techniques](#11-choix-techniques)
12. [Sécurité cyber et script d'audit](#12-sécurité-cyber-et-script-daudit)
13. [Cadre éthique et légal](#13-cadre-éthique-et-légal)
14. [Utilisation de l'IA](#14-utilisation-de-lia)
15. [Licence](#15-licence)

---

## 1. Vue d'ensemble

```mermaid
flowchart LR
    subgraph Navigateur
        UI["Écran de supervision<br/>localhost:1880/dashboard/verin"]
    end
    subgraph NodeRED["Node-RED (IHM)"]
        R["modbus-read<br/>lectures cycliques"]
        M["Modèle supervision<br/>(function)"]
        W["modbus-flex-write<br/>écritures"]
    end
    subgraph Python["server.py (automate simulé)"]
        T[("Table Modbus<br/>coils / DI / IR / HR")]
        A["Automate<br/>Grafcet + sécurités"]
        V["Vérin<br/>modèle physique"]
    end

    UI <-->|WebSocket| M
    R --> M
    M --> W
    R <-->|"Modbus TCP<br/>port 502"| T
    W -->|"Modbus TCP<br/>port 502"| T
    T <--> A
    A <--> V
```

| Composant                 | Technologie                     | Rôle                                                                 |
|---------------------------|---------------------------------|----------------------------------------------------------------------|
| Automate simulé           | Python 3.13 + pymodbus 3.15     | Grafcet, sécurités et physique du vérin, exécutés toutes les 0,2 s   |
| Communication             | Modbus TCP (port 502, esclave 1)| Seul moyen d'échange entre l'IHM et l'automate                       |
| IHM de supervision        | Node-RED 5 + Dashboard 2.0      | Synoptique, commandes, alarmes, journal, tendance, réglages          |
| Client de test            | Python (`client.py`)            | Test en ligne de commande : un cycle automatique puis arrêt          |
| Script d'audit cyber      | Python (`cli/modbus_audit.py`)  | Démontre qu'un poste non autorisé peut lire et écrire l'automate      |
| Tests unitaires           | `pytest` (tests `unittest`)     | Vérification de la logique de l'automate, sans réseau                |

---

## 2. Organisation du dépôt

```
tp-simu-auto/
├── README.md                  ← ce document
├── pyproject.toml             ← projet Python (dépendance : pymodbus)
├── uv.lock                    ← versions exactes des dépendances
├── plc/
│   ├── server.py              ← serveur Modbus TCP = l'automate simulé
│   └── client.py              ← client Modbus de test (sans IHM)
├── src/tp_simu_auto/
│   ├── modbus_map.py          ← table d'échange Modbus (adresses, échelles)
│   └── automate.py            ← modèle du vérin + logique de commande
├── cli/
│   ├── modbus_audit.py        ← script d'audit / sensibilisation cyber
│   └── modbus_espion.py       ← relais qui affiche les trames Modbus en clair
├── docs/
│   ├── cartographie-memoire.md ← référence d'adressage Modbus
│   ├── analyse-risques.md      ← scénarios d'attaque et contre-mesures
│   ├── demo.md                 ← déroulé de la démonstration orale
│   └── captures/               ← captures d'écran (preuve des trames en clair)
├── tests/
│   └── test_automate.py       ← tests unitaires de la logique
└── nodered/
    ├── flows.json             ← flow Node-RED de l'IHM (à importer)
    └── README.md              ← installation et contenu du flow
```

Le code est découpé en **couches indépendantes** :

```mermaid
flowchart TB
    MM["modbus_map.py<br/><i>adresses Modbus — source unique de vérité</i>"]
    AU["automate.py<br/><i>Verin (physique) + Automate (commande)</i>"]
    SV["server.py<br/><i>transport Modbus TCP + boucle de cycle</i>"]
    CL["client.py<br/><i>client de test</i>"]
    TS["tests/test_automate.py<br/><i>tests sans réseau</i>"]
    NR["nodered/flows.json<br/><i>IHM (reprend les mêmes adresses)</i>"]

    MM --> AU
    MM --> SV
    MM --> CL
    AU --> SV
    AU --> TS
    MM -. "adresses recopiées" .-> NR
```

- `modbus_map.py` est le **seul endroit** où les adresses Modbus sont définies.
  Le serveur et le client l'importent, et aucune adresse n'est écrite en dur
  ailleurs dans le code Python.
- `automate.py` ne connaît pas Modbus. On peut donc tester toute la logique
  sans lancer de serveur.

---

## 3. Le système simulé

### 3.1 Partie opérative

```mermaid
flowchart LR
    AIR(["Alimentation<br/>air comprimé"]) --> D
    subgraph D["Distributeur 5/3 à centre fermé"]
        Y1["Bobine Y1<br/>→ sortie"]
        Y2["Bobine Y2<br/>→ rentrée"]
    end
    D -->|"chambre arrière"| V
    D -->|"chambre avant"| V
    V["Vérin double effet<br/>course 100 mm"]
    B1["B1<br/>tige rentrée<br/>(0 mm)"] -.-> V
    B2["B2<br/>tige sortie<br/>(100 mm)"] -.-> V
```

| Élément                 | Caractéristique                                                    |
|-------------------------|--------------------------------------------------------------------|
| Vérin                   | Double effet, course **100 mm**                                    |
| Vitesse de sortie       | **25 mm/s** (bobine Y1) → sortie complète en 4 s                   |
| Vitesse de rentrée      | **20 mm/s** (bobine Y2) → rentrée complète en 5 s                  |
| Distributeur            | **5/3 à centre fermé** : aucune bobine → tige immobile             |
| Capteur B1              | Fin de course basse : vrai quand position ≤ 0 mm                   |
| Capteur B2              | Fin de course haute : vrai quand position ≥ 100 mm                 |
| Pression d'air basse    | Défaut simulé : vitesses réduites à **30 %**                       |
| Blocage mécanique       | Défaut simulé : la tige ne bouge plus                              |

### 3.2 Modèle physique (classe `Verin`)

À chaque cycle de durée `dt`, la position est intégrée :

| Bobines         | Effet                                                          |
|-----------------|----------------------------------------------------------------|
| Y1 = 1, Y2 = 0  | `position += 25 × facteur × dt`, bornée à 100 mm               |
| Y1 = 0, Y2 = 1  | `position −= 20 × facteur × dt`, bornée à 0 mm                 |
| Y1 = Y2         | Tige immobile (centre fermé, ou commandes contradictoires)     |
| Blocage simulé  | Tige immobile quelles que soient les bobines                   |

`facteur` vaut 1, ou 0,3 si la simulation « pression basse » est active.

---

## 4. Logique de commande

La classe `Automate` choisit à chaque cycle **un mode de fonctionnement**,
par ordre de priorité :

```mermaid
flowchart TD
    S([Cycle automate]) --> Q1{"Défaut mémorisé ?<br/>(AU, timeout, blocage)"}
    Q1 -- oui --> DEF["Étape DÉFAUT<br/>Y1 = Y2 = 0"]
    Q1 -- non --> Q2{"Coil mode manuel = 1 ?"}
    Q2 -- oui --> MAN["Étape MANUEL<br/>commandes maintenues"]
    Q2 -- non --> AUTO["Grafcet automatique"]
```

### 4.1 Mode automatique (Grafcet)

```mermaid
stateDiagram-v2
    direction LR
    [*] --> E0
    E0: 0 · Repos
    E1: 1 · Sortie de tige (Y1)
    E2: 2 · Tempo haut
    E3: 3 · Rentrée de tige (Y2)

    E0 --> E1: Départ · B1
    E0 --> E3: Départ · /B1 (prise d'origine)
    E1 --> E2: B2
    E2 --> E3: t ≥ tempo haut
    E3 --> E1: B1 · /arrêt demandé
    E3 --> E0: B1 · arrêt demandé
```

| Étape | Nom          | Action  | Transition de sortie                                         |
|-------|--------------|---------|--------------------------------------------------------------|
| 0     | Repos        | —       | Départ cycle (vers 1 si B1, sinon vers 3 : prise d'origine)   |
| 1     | Sortie       | Y1      | B2 atteint → 2 ; au-delà du temps max de sortie → défaut     |
| 2     | Tempo haut   | —       | Temporisation écoulée (1 s par défaut) → 3                   |
| 3     | Rentrée      | Y2      | B1 atteint → 1, ou → 0 si un arrêt a été demandé ; au-delà du temps max de rentrée → défaut |

- **Cycle continu** : la tige fait des allers-retours tant qu'aucun arrêt n'est
  demandé.
- **Arrêt en fin de cycle** : une demande d'arrêt est mémorisée et n'est
  exécutée qu'une fois la **tige rentrée** (B1). Le vérin s'arrête donc
  toujours dans sa position de sécurité.
- **Prise d'origine** : si la tige n'est pas rentrée au départ, le cycle
  commence par une rentrée.
- **Mesures** : l'automate mesure la durée de chaque sortie et de chaque
  rentrée, et compte les cycles complets.

Durée d'un cycle avec les paramètres par défaut :

| Phase        | Durée                       |
|--------------|-----------------------------|
| Sortie       | 100 mm / 25 mm/s = **4 s**  |
| Tempo haut   | **1 s**                     |
| Rentrée      | 100 mm / 20 mm/s = **5 s**  |
| **Total**    | **≈ 10 s**                  |

### 4.2 Mode manuel

Les commandes sont **à action maintenue** : la tige se déplace tant que
l'opérateur garde le bouton appuyé.

| Commande                       | Résultat                                    |
|--------------------------------|---------------------------------------------|
| Sortie maintenue, tige < 100 mm| Y1 = 1                                      |
| Rentrée maintenue, tige > 0 mm | Y2 = 1                                      |
| Bouton relâché                 | Y1 = Y2 = 0, tige immobile                  |
| Fin de course atteinte         | Bobine coupée automatiquement               |
| Sortie **et** rentrée ensemble | Verrouillage : aucune bobine                |

Le passage en manuel **interrompt** le cycle automatique en cours.

### 4.3 Sécurités et défauts

| Bit | Défaut                  | Condition de détection                                         |
|-----|-------------------------|----------------------------------------------------------------|
| 0   | Arrêt d'urgence         | Coil AU = 1                                                    |
| 1   | Timeout sortie          | B2 non atteint après le temps max de sortie (8 s par défaut)   |
| 2   | Timeout rentrée         | B1 non atteint après le temps max de rentrée (10 s par défaut) |
| 3   | Vérin bloqué            | Bobine commandée mais tige immobile pendant **1 s**            |

Règles de sécurité :

1. Tout défaut **coupe Y1 et Y2** et **interrompt le cycle**.
2. Les défauts restent **mémorisés** jusqu'au réarmement, même si leur cause
   a disparu.
3. L'arrêt d'urgence doit être **déverrouillé avant** de pouvoir réarmer.
   Sinon, le défaut AU reste actif.
4. Après réarmement, l'automate revient au **Repos**, ou en **Manuel** si ce
   mode est sélectionné. Le cycle ne redémarre **jamais tout seul** : il faut
   un nouveau départ.

```mermaid
sequenceDiagram
    actor Op as Opérateur
    participant A as Automate
    participant V as Vérin
    Note over A: Cycle en cours, étape Sortie (Y1)
    Op->>A: Arrêt d'urgence (coil 5 = 1)
    A->>V: Y1 = Y2 = 0
    Note over A: Étape DÉFAUT, bit AU
    Op->>A: Réarmement (coil 6)
    Note over A: Refusé : AU toujours enclenché
    Op->>A: Déverrouillage AU (coil 5 = 0)
    Op->>A: Réarmement (coil 6)
    Note over A: Défauts effacés → Repos
    Op->>A: Départ cycle (coil 0)
    Note over A: Prise d'origine puis cycle normal
```

---

## 5. Table d'échange Modbus

Elle est définie dans `src/tp_simu_auto/modbus_map.py`. Serveur :
`127.0.0.1:502`, identifiant d'esclave **1**.

### Coils : commandes de l'IHM (lecture/écriture, FC1 / FC5)

| Adr. | Nom                        | Type        | Rôle                                   |
|------|----------------------------|-------------|----------------------------------------|
| 0    | `COIL_DEPART_CYCLE`        | Impulsion   | Départ du cycle automatique            |
| 1    | `COIL_ARRET_CYCLE`         | Impulsion   | Arrêt en fin de cycle                  |
| 2    | `COIL_MODE_MANUEL`         | Maintenu    | 0 = automatique, 1 = manuel            |
| 3    | `COIL_JOG_SORTIE`          | Maintenu    | Manuel : sortie de tige                |
| 4    | `COIL_JOG_RENTREE`         | Maintenu    | Manuel : rentrée de tige               |
| 5    | `COIL_ARRET_URGENCE`       | Maintenu    | Arrêt d'urgence enclenché              |
| 6    | `COIL_REARMEMENT`          | Impulsion   | Réarmement des défauts                 |
| 7    | `COIL_SIMU_BLOCAGE`        | Maintenu    | Simulation : blocage mécanique         |
| 8    | `COIL_SIMU_PRESSION_BASSE` | Maintenu    | Simulation : pression d'air basse      |

> Les **impulsions** sont remises à 0 par l'automate dès qu'il les a prises en
> compte. L'IHM n'a donc qu'à écrire 1.

### Discrete inputs : état de l'automate (lecture seule, FC2)

| Adr. | Nom                    | Rôle                                    |
|------|------------------------|-----------------------------------------|
| 0    | `DI_Y1_SORTIE`         | Bobine Y1 alimentée                     |
| 1    | `DI_Y2_RENTREE`        | Bobine Y2 alimentée                     |
| 2    | `DI_B1_TIGE_RENTREE`   | Capteur B1                              |
| 3    | `DI_B2_TIGE_SORTIE`    | Capteur B2                              |
| 4    | `DI_CYCLE_EN_COURS`    | Cycle automatique en cours              |
| 5    | `DI_DEFAUT`            | Au moins un défaut actif                |
| 6    | `DI_ARRET_FIN_CYCLE`   | Arrêt demandé, en attente de fin de cycle |

### Input registers : mesures (lecture seule, FC4)

| Adr. | Nom                  | Unité        | Rôle                                               |
|------|----------------------|--------------|----------------------------------------------------|
| 0    | `IR_POSITION_TIGE`   | mm × 10      | Position de la tige (1000 = 100,0 mm)              |
| 1    | `IR_ETAPE`           | —            | 0 Repos, 1 Sortie, 2 Tempo haut, 3 Rentrée, 4 Manuel, 5 Défaut |
| 2    | `IR_DEFAUTS`         | bits         | Mot de défauts (voir tableau 4.3)                  |
| 3    | `IR_CYCLES`          | —            | Nombre de cycles complets (modulo 65 536)          |
| 4    | `IR_DUREE_SORTIE`    | 0,1 s        | Durée de la dernière sortie                        |
| 5    | `IR_DUREE_RENTREE`   | 0,1 s        | Durée de la dernière rentrée                       |

### Holding registers : paramètres (lecture/écriture, FC3 / FC6 / FC16)

| Adr. | Nom                    | Unité  | Défaut       | Rôle                                  |
|------|------------------------|--------|--------------|---------------------------------------|
| 0    | `HR_TEMPO_HAUT`        | 0,1 s  | 10 (1 s)     | Temporisation en position haute       |
| 1    | `HR_TIMEOUT_SORTIE`    | 0,1 s  | 80 (8 s)     | Temps maximal pour atteindre B2       |
| 2    | `HR_TIMEOUT_RENTREE`   | 0,1 s  | 100 (10 s)   | Temps maximal pour atteindre B1       |

Les registres étant des entiers 16 bits, les valeurs décimales sont transmises
avec un **facteur d'échelle** : ×10 pour la position (résolution 0,1 mm) et
pour les durées (résolution 0,1 s). L'automate impose un minimum de 1 s aux
temps maximaux, pour qu'un mauvais réglage ne puisse pas bloquer la machine.

---

## 6. Le serveur Modbus (`server.py`)

Le serveur reproduit le **cycle d'un automate réel** : lecture des entrées,
exécution du programme, écriture des sorties, toutes les **200 ms**.

```mermaid
flowchart LR
    A["1 · Lecture<br/>coils + holding registers"] --> B["2 · Exécution<br/>Automate.step()<br/>Grafcet + physique"]
    B --> C["3 · Acquittement<br/>remise à 0 des impulsions"]
    C --> D["4 · Publication<br/>discrete inputs + input registers"]
    D --> E["5 · Traces console"]
    E -->|"200 ms"| A
```

- Le serveur Modbus (`ModbusTcpServer`) et la boucle de simulation tournent
  dans la même boucle `asyncio`. Ils accèdent à la mémoire Modbus par
  `async_getValues` et `async_setValues`.
- La mémoire est construite avec l'API `SimData` / `SimDevice` de
  pymodbus 3.15, qui remplace les anciens `ModbusSequentialDataBlock`
  (dépréciés).
- La console affiche chaque changement d'étape, chaque changement de défauts
  et un état résumé toutes les secondes :

```
[AUTOMATE] Modbus TCP en ecoute sur le port 502 (Ctrl+C pour arreter)
[AUTOMATE] Etape REPOS -> SORTIE
[AUTOMATE] etape=SORTIE     Y1=1 Y2=0 position=  25.0 mm cycles=0
[AUTOMATE] Etape SORTIE -> TEMPO_HAUT
```

---

## 7. L'IHM de supervision Node-RED

### 7.1 Structure du flow (`nodered/flows.json`)

```mermaid
flowchart LR
    subgraph Acquisition
        RC["Coils 0-8<br/>200 ms"] --> TC["topic = coils"]
        RD["Discrete inputs 0-6<br/>200 ms"] --> TD["topic = di"]
        RI["Input registers 0-5<br/>200 ms"] --> TI["topic = ir"]
        RH["Holding registers 0-2<br/>1 s"] --> TH["topic = hr"]
        TK["inject<br/>toutes les secondes"]
    end
    TC & TD & TI & TH & TK --> FM["Modèle supervision<br/>(function)"]
    FM -->|"sortie 1 : état complet"| UI["Écran de supervision<br/>(ui-template)"]
    UI -->|"actions opérateur<br/>topic = ihm"| FM
    FM -->|"sortie 2 : écritures"| WR["Écritures Modbus<br/>FC5 / FC16"]
```

| Nœud                      | Type                | Rôle                                                                 |
|---------------------------|---------------------|----------------------------------------------------------------------|
| Automate (plc/server.py)  | `modbus-client`     | Connexion TCP à 127.0.0.1:502                                        |
| Coils / DI / IR / HR      | `modbus-read`       | Lectures cycliques de toute la table                                 |
| topic = …                 | `change`            | Étiquette chaque lecture pour le modèle                              |
| Toutes les secondes       | `inject`            | Horloge de surveillance de la communication                          |
| Modèle supervision        | `function`          | État machine, alarmes, journal, conversion des actions en écritures  |
| Écran de supervision      | `ui-template`       | Interface opérateur (HTML / Vue.js)                                  |
| Écritures Modbus          | `modbus-flex-write` | FC5 (écriture d'un coil) et FC16 (écriture des 3 paramètres)         |

### 7.2 Le nœud « Modèle supervision »

C'est la logique de l'IHM. Il ne contient **aucune logique de commande du
vérin**, qui reste dans l'automate. Il :

- regroupe les quatre lectures Modbus en un **état complet** envoyé à l'écran ;
- détecte la **perte de communication** : pas de lecture depuis plus d'1 s ;
- gère les **alarmes** : une alarme apparaît quand un bit de défaut passe à 1
  et reste affichée tant qu'elle est active **ou** non acquittée ;
- tient un **journal horodaté** des 100 derniers événements (actions
  opérateur, alarmes, changements d'état) ;
- traduit les **actions de l'opérateur** en écritures Modbus :

| Action IHM               | Écriture Modbus                                         |
|--------------------------|---------------------------------------------------------|
| Départ cycle             | Coil 0 ← 1 (FC5)                                        |
| Arrêt fin de cycle       | Coil 1 ← 1 (FC5)                                        |
| Choix AUTO / MANUEL      | Coils 3 et 4 ← 0, puis coil 2 ← mode (FC5)              |
| Bouton sortie / rentrée  | Coil 3 ou 4 ← 1 à l'appui, 0 au relâchement (FC5)       |
| Arrêt d'urgence          | Coil 5 ← 1 / 0 (FC5)                                    |
| Acquitter / réarmer      | Coil 6 ← 1 (FC5) + acquittement des alarmes affichées   |
| Simulation de défaut     | Coil 7 ou 8 ← 1 / 0 (FC5)                               |
| Valider les paramètres   | HR 0-2 ← valeurs × 10 (FC16), refusées si hors 0–600 s  |

États machine affichés dans le bandeau, par ordre de priorité :

| Priorité | État             | Condition                         |
|----------|------------------|-----------------------------------|
| 1        | HORS LIGNE       | Communication perdue              |
| 2        | ARRÊT D'URGENCE  | Coil AU = 1                       |
| 3        | EN DÉFAUT        | Mot de défauts ≠ 0                |
| 4        | MANUEL           | Coil mode manuel = 1              |
| 5        | EN CYCLE         | Cycle en cours                    |
| 6        | À L'ARRÊT        | Sinon                             |

### 7.3 L'écran de supervision

Adresse : **http://localhost:1880/dashboard/verin**

| Zone              | Contenu                                                                                 |
|-------------------|-----------------------------------------------------------------------------------------|
| Bandeau           | État de la communication, mode, état machine, horloge, alarme en cours, lien « ⚙ Éditeur Node-RED » (ouvre l'éditeur dans un nouvel onglet) |
| Synoptique animé  | Vérin, capteurs B1/B2, distributeur 5/3, conduites sous pression ; barre de position verte en sortie, rouge en rentrée ; « HAUTEUR MAX / MIN » clignotant en butée |
| Commande          | Choix AUTO / MANUEL, départ et arrêt de cycle, Grafcet animé, boutons de déplacement manuel à action maintenue, arrêt d'urgence, acquittement / réarmement |
| Alarmes           | Liste des alarmes, clignotantes tant qu'elles ne sont pas acquittées                    |
| Journal           | Événements horodatés (opérateur, alarmes, informations, simulations)                    |
| Tendance          | Courbe de la position sur les 60 dernières secondes                                     |
| Mesures           | Y1, Y2, B1, B2, nombre de cycles, durées de sortie et de rentrée                        |
| Réglages          | Paramètres de l'automate et simulation de défauts                                       |

---

## 8. Installation et lancement

### 8.1 Prérequis

| Logiciel  | Version testée | Rôle                                   |
|-----------|----------------|----------------------------------------|
| Python    | 3.13           | Automate simulé                        |
| uv        | —              | Gestion de l'environnement Python      |
| Node.js   | 26             | Exécution de Node-RED                  |
| Node-RED  | 5.0.10         | IHM                                    |
| `node-red-contrib-modbus`      | 5.62.1 | Nœuds Modbus TCP          |
| `@flowfuse/node-red-dashboard` | 1.37.0 | Dashboard 2.0             |
| pymodbus  | 3.15.0         | Serveur Modbus (installé par `uv sync`) |

### 8.2 Installation (une seule fois)

```powershell
# Dépendances Python
uv sync

# Node-RED et ses modules
npm.cmd install -g --unsafe-perm node-red
cd $env:USERPROFILE\.node-red
npm.cmd install node-red-contrib-modbus @flowfuse/node-red-dashboard
```

Il faut ensuite importer l'IHM : lancer Node-RED, ouvrir http://localhost:1880,
puis menu ☰ → **Import** → `nodered/flows.json` → **Import** → **Deploy**.
Plus de détails dans [nodered/README.md](nodered/README.md).

### 8.3 Lancement

```powershell
uv run python plc/server.py     # terminal 1 : l'automate
node-red.cmd                # terminal 2 : l'IHM
```

Puis ouvrir **http://localhost:1880/dashboard/verin**.

### 8.4 Test sans IHM

```powershell
uv run python plc/server.py     # terminal 1
uv run python plc/client.py     # terminal 2 : un cycle automatique puis arrêt
```

> Ne pas lancer `client.py` en même temps que l'IHM, car les deux écriraient
> dans les mêmes coils. `server.py` et `client.py` acceptent un numéro de port
> en argument (ex. `uv run python plc/server.py 5020`).

---

## 9. Tests

```powershell
uv run pytest
```

Les tests appellent directement `Automate.step()` avec un pas de 0,1 s, sans
réseau. Ils sont donc rapides (11 tests en quelques millisecondes) et ne
dépendent ni de Modbus ni de Node-RED.

| Test                                               | Ce qui est vérifié                                                  |
|----------------------------------------------------|---------------------------------------------------------------------|
| `test_cycle_complet_puis_arret_en_fin_de_cycle`    | Enchaînement des étapes, arrêt exécuté tige rentrée, mesures        |
| `test_cycle_continu_sans_arret`                    | Le cycle se répète tant qu'aucun arrêt n'est demandé                |
| `test_prise_d_origine_si_tige_sortie`              | Départ tige sortie : le cycle commence par une rentrée              |
| `test_jog_deplace_et_arrete_la_tige`               | Manuel : déplacement pendant l'appui, arrêt au relâchement          |
| `test_jog_s_arrete_en_fin_de_course`               | Manuel : bobine coupée en butée                                     |
| `test_commandes_contradictoires_sans_effet`        | Sortie + rentrée simultanées : aucune bobine                        |
| `test_passage_en_manuel_interrompt_le_cycle`       | Le mode manuel interrompt le cycle automatique                      |
| `test_arret_urgence_coupe_et_exige_deverrouillage` | AU : bobines coupées, réarmement refusé tant que l'AU est enclenché |
| `test_blocage_mecanique`                           | Détection du vérin bloqué                                           |
| `test_pression_basse_declenche_timeout_sortie`     | Pression basse : B2 non atteint à temps → défaut                    |
| `test_rearmement_puis_redemarrage`                 | Après réarmement, retour au repos puis redémarrage possible         |

### Qualité du code (Ruff)

Le code Python est formaté et vérifié avec [Ruff](https://docs.astral.sh/ruff/)
(installé en dépendance de développement par `uv sync`). Avant chaque commit :

```powershell
uv run ruff format .     # mise en forme automatique
uv run ruff check .      # détection d'erreurs et d'imports inutiles
```

La configuration (longueur de ligne, règles activées) est dans `pyproject.toml`.

---

## 10. Scénarios de démonstration

À dérouler depuis l'écran de supervision, avec `server.py` lancé.

| # | Scénario              | Manipulation                                                   | Résultat attendu                                                                 |
|---|-----------------------|----------------------------------------------------------------|----------------------------------------------------------------------------------|
| 1 | Cycle automatique     | Mode AUTO → **Départ**                                         | Allers-retours de la tige (≈ 10 s par cycle), Grafcet animé, compteur de cycles  |
| 2 | Arrêt en fin de cycle | Pendant une sortie → **Arrêt**                                 | Le vérin termine son cycle et s'arrête tige rentrée                              |
| 3 | Mode manuel           | Mode MANUEL → maintenir **Sortie**, puis relâcher              | La tige sort pendant l'appui et s'arrête au relâchement ou en butée              |
| 4 | Arrêt d'urgence       | Pendant un cycle → **AU**, puis réarmer sans déverrouiller     | Bobines coupées, alarme ; le réarmement est refusé tant que l'AU est enclenché   |
| 5 | Pression basse        | Activer « pression basse » → **Départ**                        | Tige à 7,5 mm/s : B2 non atteint en 8 s → alarme « Défaut sortie »               |
| 6 | Blocage mécanique     | Pendant un mouvement → activer « blocage »                     | Tige figée ; après 1 s → alarme « Vérin bloqué »                                 |
| 7 | Perte de communication| Arrêter `server.py` (Ctrl+C)                                   | Bandeau HORS LIGNE + alarme ; relancer le serveur → « Communication rétablie »  |
| 8 | Réglage des paramètres| Tempo haut = 3 s → Valider                                     | La tige reste 3 s en position haute à chaque cycle                               |

Pour sortir d'un défaut : désactiver la simulation, déverrouiller l'AU si
besoin, puis **Acquitter / Réarmer** et relancer un **Départ**.

---

## 11. Choix techniques

| Choix                                              | Justification                                                                                       |
|----------------------------------------------------|-----------------------------------------------------------------------------------------------------|
| Tout l'échange IHM ↔ automate passe par Modbus     | Même architecture qu'en industrie : l'IHM pourrait être branchée sur un vrai automate sans changer  |
| Table Modbus centralisée dans `modbus_map.py`      | Une seule source de vérité, aucune adresse « magique » dispersée dans le code                       |
| Physique (`Verin`) séparée de la commande (`Automate`) | Chaque partie est testable seule ; le modèle du vérin peut évoluer sans toucher au Grafcet       |
| Logique de commande indépendante de Modbus         | Tests unitaires rapides et fiables, sans serveur ni réseau                                          |
| Impulsions remises à 0 par l'automate              | L'IHM n'a pas à gérer le front descendant ; une commande ne peut pas être prise en compte deux fois |
| Arrêt exécuté en fin de cycle                      | Le vérin s'arrête toujours dans une position connue et sûre (tige rentrée)                          |
| Défauts mémorisés + réarmement explicite           | Un défaut ne disparaît pas sans intervention de l'opérateur ; pas de redémarrage intempestif       |
| AU à déverrouiller avant réarmement                | Comportement conforme à un arrêt d'urgence réel                                                     |
| Détection de blocage en plus des timeouts          | Le blocage est signalé en 1 s au lieu d'attendre la fin du temps maximal                            |
| Minimum de 1 s imposé aux temps maximaux           | Un mauvais réglage depuis l'IHM ne peut pas mettre la machine en défaut permanent                   |
| Cycle automate fixe de 200 ms                      | Comportement déterministe, proche du temps de cycle d'un automate                                   |

---

## 12. Sécurité cyber et script d'audit

Modbus TCP n'offre **ni authentification, ni chiffrement, ni contrôle de
l'origine** des requêtes : l'automate répond à n'importe quel poste du réseau.
Le script [`cli/modbus_audit.py`](cli/modbus_audit.py) le démontre **sur
l'automate simulé du poste uniquement**.

### 12.1 Les quatre sous-commandes

| Commande  | Effet | Risque illustré |
|-----------|-------|-----------------|
| `identify`| Sonde les adresses qui répondent dans chaque bloc, sans documentation | Reconnaissance |
| `read`    | Lit toutes les variables ; `--watch` pour un suivi continu | Confidentialité (espionnage) |
| `write`   | Écrit une bobine ou un registre | Intégrité (consigne modifiée, arrêt forcé) |
| `report`  | Produit un résumé Markdown des constats et des contre-mesures | Restitution |

### 12.2 Garde-fous intégrés

- **Liste blanche** : cible `127.0.0.1` par défaut ; toute autre adresse est
  refusée sauf si elle est ajoutée par `--allow` (réseau de TP).
- **Confirmation** avant chaque écriture (`--yes` pour automatiser une démo).
- **Journalisation horodatée** de chaque action dans `docs/audit.log`.

### 12.3 Exemples

```powershell
# L'automate doit tourner (uv run python plc/server.py)
uv run python cli/modbus_audit.py identify                 # reconnaissance
uv run python cli/modbus_audit.py read --watch             # espionnage continu
uv run python cli/modbus_audit.py write coil 5 1 --yes     # arrêt d'urgence forcé
uv run python cli/modbus_audit.py report                   # rapport Markdown
```

### 12.4 Observer les trames sans Wireshark (alternative au poste de TP)

Le cahier des charges demande de capturer une trame d'écriture pour montrer
qu'elle circule en clair. La méthode classique, **Wireshark**, exige des droits
administrateur pour installer le logiciel et son pilote de capture (Npcap) —
impossible sur un poste de l'école verrouillé.

L'alternative retenue est un **relais Modbus écrit en Python**,
[`cli/modbus_espion.py`](cli/modbus_espion.py), qui ne nécessite **aucune
installation**. Il se place entre le script et l'automate, comme un équipement
branché sur le réseau, laisse passer les trames et les affiche décodées :

```
   client  --->  modbus_espion.py (affiche tout)  --->  automate
```

**Marche à suivre** (trois terminaux, dans le dossier du projet) :

```powershell
# Terminal 1 : l'automate
uv run python plc/server.py

# Terminal 2 : le relais espion (écoute 5020, relaie vers l'automate 502)
uv run python cli/modbus_espion.py

# Terminal 3 : une écriture qui passe PAR le relais
uv run python cli/modbus_audit.py --port 5020 write coil 5 1 --yes
```

Le terminal 2 affiche alors la trame interceptée :

![Trame Write Single Coil interceptée par le relais](docs/captures/espion-trame-write-coil.png)

On y lit en clair le code fonction (5 = Write Single Coil), l'adresse (5 =
arrêt d'urgence) et la valeur (ON) : ni chiffrement, ni mot de passe. Les
trames sont aussi enregistrées dans `docs/captures/trames.txt`.

L'analyse complète des scénarios, l'observation des trames et les
contre-mesures sont détaillées dans [docs/analyse-risques.md](docs/analyse-risques.md).
La contre-mesure du **bornage des consignes** est déjà implémentée dans
l'automate (voir [`server.py`](plc/server.py), fonction `lire_parametres`).

---

## 13. Cadre éthique et légal

Accéder ou se maintenir sans autorisation dans un système de traitement
automatisé de données, ou en fausser le fonctionnement, est un **délit en
France** (articles 323-1 à 323-3 du Code pénal), y compris sur le réseau de
l'université.

Le script d'audit ne doit cibler **que l'automate simulé de ce projet**, sur
votre propre poste ou sur le réseau isolé de la salle de TP. Il intègre pour
cela une liste blanche d'adresses et refuse toute autre cible. N'utilisez ces
outils que dans ce cadre pédagogique encadré.

---

## 14. Utilisation de l'IA

### 14.1 Déclaration

| Élément                | Valeur                                                                 |
|------------------------|------------------------------------------------------------------------|
| Outil                  | **Claude** (Anthropic), utilisé via **Claude Code** dans VS Code       |
| Modèle                 | Claude Opus 5.5                                                        |
| Contrat / abonnement   | **Claude Pro**                                                         |
| Période d'utilisation  | du 15/09/2026 au 30/11/2026                                            |
| Traçabilité            | Commits marqués `Co-Authored-By: Claude`                               |

### 14.2 Utilisation étape par étape

Claude a été utilisé comme **assistant** sur certaines étapes. Le projet
(automate simulé, IHM Node-RED, installation, dépôt GitHub) est mon travail.

| Étape du projet                       | Mon travail                                                              | Aide de Claude                                                        |
|---------------------------------------|--------------------------------------------------------------------------|-----------------------------------------------------------------------|
| Démarrage du projet                   | Analyse du sujet, choix de la démarche                                   | Aiguillage sur le sujet au départ, à partir du squelette du projet    |
| Automate simulé et flow Node-RED      | Développement du projet                                                  | Aide pour améliorer certains points et simplifier le code             |
| Installation et lancement             | Installation de Git, uv, Node.js et Node-RED ; mise en route du projet   | Rappel des commandes à taper et de leur ordre                         |
| Documentation (README)                | Contenu du projet, demande d'un README détaillé, relecture               | Aide à la rédaction et à la mise en forme (diagrammes, tableaux)      |
| IHM : lien vers l'éditeur Node-RED    | Idée de la fonctionnalité, vérification sur le dashboard                 | Aide à l'ajout du bouton dans le bandeau                              |
| Compréhension du projet               | Questions sur le fonctionnement de Node-RED et du flow                   | Explications                                                          |
| Script d'audit cyber (CLI)            | Choix de la démonstration, tests sur mon automate                        | Aide à l'écriture du script `cli/modbus_audit.py` et de ses garde-fous |
| Capture des trames sans Wireshark     | Contrainte du poste de l'école (pas de droits admin), réalisation de la capture | Proposition de l'**alternative** (relais Python `modbus_espion.py`) face à l'impossibilité d'installer Wireshark |
| Mise en conformité avec le guide      | Lecture du guide du professeur, choix des points à corriger, vérification | Comparaison projet / cahier des charges ; aide à la réorganisation (`plc/`, `nodered/`), cartographie mémoire, analyse de risques, ajout de Ruff et pytest |
| Consignes d'évaluation                | Transmission des consignes du professeur                                 | Aide à la rédaction de cette section                                  |

Tout ce qui a été produit avec l'aide de l'IA a été relu, lancé et testé sur
le poste (automate + IHM + tests unitaires) avant d'être intégré au dépôt.

---

## 15. Licence

Ce projet est distribué sous licence **MIT** : il peut être réutilisé, modifié
et redistribué librement, à condition de conserver la mention de l'auteur et
le texte de la licence. Voir le fichier [LICENSE](LICENSE).
