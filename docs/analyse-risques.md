# Analyse de risques — automate VR-01 en Modbus TCP

Ce document analyse les risques cyber démontrés sur l'automate simulé à l'aide
du script [`cli/modbus_audit.py`](../cli/modbus_audit.py), puis propose des
contre-mesures. Toutes les manipulations ont été faites **sur l'automate simulé
du poste (`127.0.0.1`) uniquement**, dans le cadre pédagogique du module.

## 1. Contexte

Modbus TCP est un protocole client/serveur sans authentification, sans
chiffrement et sans contrôle de l'origine des requêtes. L'automate répond donc
à **n'importe quel poste** capable de lui envoyer une trame bien formée : rien
ne lui permet de distinguer l'IHM légitime d'un intrus.

## 2. Scénarios démontrés

| # | Scénario | Attaquant supposé | Action (commande) | Conséquence physique | Gravité |
|---|----------|-------------------|-------------------|----------------------|---------|
| 1 | Reconnaissance | Poste branché sur le réseau industriel | `identify` | Aucune (lecture) — mais toute la cartographie est révélée | Moyenne |
| 2 | Espionnage du procédé | Même poste | `read --watch` | Aucune — fuite d'informations (position, cycles, état) | Moyenne |
| 3 | Arrêt forcé | Même poste | `write coil 5 1` (arrêt d'urgence) | Arrêt immédiat de la machine en pleine production | Élevée |
| 4 | Sabotage d'une consigne | Même poste | `write register 1 0` (timeout sortie) | Tentative de mise en défaut ; **bloquée** par le bornage à 1 s | Élevée (atténuée) |

Le scénario 4 illustre à la fois le risque **et** la contre-mesure embarquée :
l'écriture est acceptée par le protocole, mais l'automate ramène la valeur à un
minimum sûr, ce qui empêche la mise en défaut permanente.

## 3. Observation des trames en clair

Deux moyens de montrer que le trafic Modbus circule sans chiffrement.

### Option A — Wireshark

Lancer Wireshark sur l'interface de bouclage (« Adapter for loopback traffic
capture »), filtre `modbus` ou `tcp.port == 502`, puis exécuter une écriture.
Nécessite des droits administrateur pour installer Wireshark et Npcap.

### Option B — relais Python (sans installation)

Quand le poste n'autorise aucune installation, le script
[`cli/modbus_espion.py`](../cli/modbus_espion.py) joue le rôle d'un équipement
placé sur le chemin réseau. Il écoute sur un port, relaie vers l'automate et
**affiche chaque trame en clair** :

```
# Terminal 1 : l'automate
uv run python plc/server.py

# Terminal 2 : le relais (écoute 5020, relaie vers l'automate 502)
uv run python cli/modbus_espion.py

# Terminal 3 : une écriture qui passe PAR le relais
uv run python cli/modbus_audit.py --port 5020 write coil 5 1 --yes
```

Le relais affiche alors :

```
CLIENT -> AUTOMATE
  hex  : 00 01 00 00 00 06 01 05 00 05 ff 00
  FC 5 = Write Single Coil
  adresse=5  valeur=0xff00 -> ON (1)
```

L'adresse (5 = arrêt d'urgence) et la valeur (ON) apparaissent **en clair**,
sans chiffrement ni identifiant d'émetteur : n'importe quel équipement sur le
chemin peut lire — et donc rejouer — la commande. Les trames sont aussi
enregistrées dans `docs/captures/trames.txt`.

### Capture obtenue sur le poste

L'option B a été réalisée sur un poste **sans droits administrateur** (Wireshark
ne pouvait pas être installé). La capture ci-dessous montre le relais en action
pendant l'écriture `write coil 5 1` :

![Trame Write Single Coil interceptée par le relais](captures/espion-trame-write-coil.png)

On lit directement, dans la trame `00 01 00 00 00 06 01 05 00 05 ff 00` :

- `05` : code fonction **5 (Write Single Coil)** ;
- `00 05` : l'**adresse 5**, c'est-à-dire le coil d'arrêt d'urgence ;
- `ff 00` : la **valeur ON (1)**.

Aucun mot de passe, aucun chiffrement : la preuve que le protocole est
vulnérable à l'écoute et à la falsification.

## 4. Contre-mesures

| Contre-mesure | Principe | Niveau |
|---------------|----------|--------|
| Segmentation réseau (IEC 62443) | Isoler l'automate dans une zone, filtrer les flux par des conduits | Réseau |
| Pare-feu applicatif | Bloquer les codes fonction d'écriture (FC5, FC6, FC15, FC16) venant de postes non autorisés | Réseau |
| Liste blanche des clients | N'autoriser que les IP de l'IHM et de la supervision | Réseau |
| Modbus/TCP Security (TLS) | Chiffrer et authentifier les échanges (port 802) là où c'est supporté | Protocole |
| Détection d'intrusion (IDS) | Alerter sur des écritures ou des scans inhabituels | Supervision |
| **Bornage des consignes** | **L'automate refuse ou ramène les valeurs hors plage** | **Procédé** |

## 5. Contre-mesure implémentée dans le projet

La dernière ligne du tableau est **déjà en place** dans cet automate. Dans
[`server.py`](../plc/server.py), la fonction `lire_parametres` force les deux
temporisations de timeout à au moins 1 seconde :

```python
p.timeout_sortie_s = max(1.0, mm.register_to_secondes(hr[mm.HR_TIMEOUT_SORTIE]))
p.timeout_rentree_s = max(1.0, mm.register_to_secondes(hr[mm.HR_TIMEOUT_RENTREE]))
```

Même si un client malveillant écrit `0` dans ces registres (scénario 4),
l'automate n'en tient pas compte et la machine reste exploitable. C'est une
application du principe de **défense en profondeur** : on ne compte pas
uniquement sur la sécurité du réseau, l'automate se protège aussi lui-même.

## 6. Cadre légal

Accéder ou se maintenir sans autorisation dans un système de traitement
automatisé de données, ou en fausser le fonctionnement, est un délit en France
(articles 323-1 à 323-3 du Code pénal), y compris sur le réseau de
l'université. Les manipulations de ce document ne visent que l'automate simulé
du poste, dans un cadre pédagogique encadré.
