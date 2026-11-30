# Déroulé de la démonstration (10 minutes)

Fiche de révision pour la soutenance orale du projet VR-01.
Objectif imposé par le guide : montrer le **fonctionnement nominal**, une
**attaque** par le script CLI, son **effet sur le procédé et l'IHM**, puis une
**contre-mesure**.

---

## 0. Préparation (à faire avant de passer)

Ouvrir **trois terminaux** dans le dossier du projet
(`cd C:\Users\...\tp-simu-auto-master`), puis :

| Terminal | Commande | Rôle |
|----------|----------|------|
| 1 | `uv run python plc/server.py` | l'automate (laisser tourner) |
| 2 | `node-red` | l'IHM (laisser tourner) |
| 3 | *(libre)* | pour les commandes d'attaque |

Ouvrir le navigateur sur **http://localhost:1880/dashboard/verin**.

> Si le dashboard est vide : aller sur http://localhost:1880, menu ☰ →
> **Import** → `nodered/flows.json` → **Import** → **Deploy**. Supprimer
> d'abord l'ancien onglet pour éviter un doublon.

---

## 1. Architecture (≈ 2 min)

Montrer le schéma du [README](../README.md) et dire :

> « Un automate simulé en Python pilote un vérin pneumatique et l'expose en
> Modbus TCP. Une IHM Node-RED le supervise dans le navigateur. Comme en
> industrie, **tout passe par la table Modbus** : l'IHM n'a aucun accès direct
> au code. »

Points clés : automate = `plc/server.py`, IHM = `nodered/flows.json`,
protocole = Modbus TCP port 502, unit id 1.

---

## 2. Fonctionnement nominal (≈ 2 min)

Sur le dashboard :

1. Choisir **AUTO**, cliquer **Départ cycle**.
2. Commenter : la tige **sort** (Y1), temporise en haut, **rentre** (Y2) ;
   le **Grafcet** s'anime, le **compteur de cycles** avance.
3. Passer en **MANUEL**, utiliser les boutons **Sortie / Rentrée** (action
   maintenue), montrer que la tige s'arrête en butée.

> « L'opérateur légitime pilote toute la machine depuis cette page. »

---

## 3. L'attaque avec le script CLI (≈ 3 min)

Dans le **Terminal 3**, enchaîner les trois sous-commandes.

### a) Reconnaissance
```powershell
uv run python cli/modbus_audit.py identify
```
> « Un poste branché sur le réseau découvre toute la cartographie mémoire,
> **sans aucune documentation**. »

### b) Espionnage
```powershell
uv run python cli/modbus_audit.py read --watch
```
> « Il lit en continu tout l'état du procédé : position, étape, cycles.
> C'est une atteinte à la confidentialité. » *(Ctrl+C pour arrêter.)*

### c) Sabotage : arrêt forcé
```powershell
uv run python cli/modbus_audit.py write coil 5 1 --yes
```
> « Et surtout il peut **écrire**. Là, je force l'arrêt d'urgence à distance,
> sans mot de passe. »

**→ Montrer l'IHM** : le bandeau passe en **ARRÊT D'URGENCE**, la machine
s'arrête. Un intrus vient de stopper la production.

### Remise en état
```powershell
uv run python cli/modbus_audit.py write coil 5 0 --yes
```
Puis, sur l'IHM, **Acquitter / Réarmer** pour repartir.

---

## 4. Les trames en clair (≈ 1 min)

Montrer la capture [`captures/espion-trame-write-coil.png`](captures/espion-trame-write-coil.png),
ou relancer le relais en direct :

```powershell
# Terminal 2 bis (ou à la place de Node-RED le temps de la démo)
uv run python cli/modbus_espion.py
# puis une écriture qui passe par le relais (port 5020)
uv run python cli/modbus_audit.py --port 5020 write coil 5 1 --yes
```

> « La trame circule **en clair** : code fonction 5, adresse 5, valeur ON.
> N'importe quel équipement sur le chemin peut la lire et la rejouer. »

---

## 5. La contre-mesure embarquée (≈ 1 min)

```powershell
uv run python cli/modbus_audit.py write register 1 0 --yes
```
> « Si j'écris un timeout à 0 pour saboter la machine, le protocole accepte
> l'écriture, **mais l'automate la refuse** et la ramène à 1 seconde minimum.
> C'est de la **défense en profondeur** : on ne compte pas que sur le réseau,
> l'automate se protège lui-même. »

Code à citer : [`plc/server.py`](../plc/server.py), fonction `lire_parametres`
(`max(1.0, ...)`).

Conclure avec 2-3 contre-mesures de [l'analyse de risques](analyse-risques.md) :
segmentation réseau (IEC 62443), liste blanche des clients, Modbus/TLS.

---

## Antisèche — commandes à copier-coller

```powershell
# Terminaux de base
uv run python plc/server.py          # terminal 1
node-red                             # terminal 2

# Attaque (terminal 3)
uv run python cli/modbus_audit.py identify
uv run python cli/modbus_audit.py read --watch
uv run python cli/modbus_audit.py write coil 5 1 --yes      # arrêt d'urgence ON
uv run python cli/modbus_audit.py write coil 5 0 --yes      # arrêt d'urgence OFF
uv run python cli/modbus_audit.py write register 1 0 --yes  # sabotage bloqué
uv run python cli/modbus_audit.py report                    # rapport Markdown

# Trames en clair sans Wireshark
uv run python cli/modbus_espion.py
```

---

## Questions probables du jury (et réponses)

| Question | Réponse courte |
|----------|----------------|
| Montre un commit et son message | `git log --oneline` ; messages au format `feat:`, `docs:`, `refactor:` |
| Où est la sécurité dans l'automate ? | `plc/server.py`, `lire_parametres`, le `max(1.0, ...)` qui borne les timeouts |
| Pourquoi pas Wireshark ? | Pas de droits admin sur le poste ; relais Python `modbus_espion.py` qui montre la même chose |
| C'est quoi l'unit id ? | L'identifiant de l'esclave Modbus (ici 1) |
| Les 4 blocs Modbus ? | CO (sorties, L/É), DI (entrées, L), HR (paramètres, L/É), IR (mesures, L) — voir README §5 |
| Pourquoi passer par Modbus et pas appeler Python ? | Pour reproduire une vraie architecture automate/IHM, sans accès direct au code |
| Le cycle de scan ? | Lecture entrées → logique (Grafcet) → écriture sorties, toutes les 200 ms, en asyncio |

---

## Rappel du cadre éthique

Le script ne cible **que l'automate simulé du poste** (`127.0.0.1`). Une liste
blanche refuse toute autre adresse. Accès non autorisé à un système =
délit (articles 323-1 à 323-3 du Code pénal). Voir [README §13](../README.md).
