"""Relais Modbus TCP qui affiche les trames en clair — usage pedagogique.

Alternative a une capture Wireshark quand on ne peut pas installer de
logiciel (poste sans droits administrateur). Le relais se place entre un
client et l'automate simule du poste :

    client  --->  127.0.0.1:5020 (ce relais)  --->  127.0.0.1:502 (automate)

Chaque trame est transmise telle quelle et affichee en hexadecimal, puis
decodee (en-tete MBAP, code fonction, adresse, valeur). La demonstration
montre que Modbus TCP circule **sans chiffrement ni authentification** :
tout equipement place sur le chemin lit et pourrait modifier les commandes.

Le relais n'ecoute que sur 127.0.0.1 et ne relaie que vers l'automate
simule du poste : il ne peut pas servir a intercepter le trafic d'autres
machines.

Usage :
    uv run python cli/modbus_espion.py            # ecoute 5020 -> automate 502
    uv run python cli/modbus_audit.py --port 5020 write coil 5 1 --yes
"""

import argparse
import asyncio
import struct
from datetime import datetime
from pathlib import Path

HOTE = "127.0.0.1"  # ecoute et cible limitees au poste local

NOMS_FC = {
    1: "Read Coils",
    2: "Read Discrete Inputs",
    3: "Read Holding Registers",
    4: "Read Input Registers",
    5: "Write Single Coil",
    6: "Write Single Register",
    15: "Write Multiple Coils",
    16: "Write Multiple Registers",
}


def heure() -> str:
    return datetime.now().strftime("%H:%M:%S.%f")[:-3]


def decoder(trame: bytes, sens: str) -> str:
    """Decode une trame Modbus TCP (en-tete MBAP + PDU) en texte lisible."""
    if len(trame) < 8:
        return "trame trop courte"
    transaction, protocole, longueur, unite = struct.unpack(">HHHB", trame[:7])
    fc = trame[7]
    pdu = trame[8:]
    texte = [
        f"MBAP : transaction={transaction} protocole={protocole} "
        f"longueur={longueur} unit id={unite}"
    ]
    if fc & 0x80:
        code = pdu[0] if pdu else "?"
        texte.append(f"FC {fc & 0x7F} : REPONSE D'ERREUR (exception {code})")
        return "\n      ".join(texte)

    nom = NOMS_FC.get(fc, "code inconnu")
    texte.append(f"FC {fc} = {nom}")
    if sens == "requete" and len(pdu) >= 4:
        adresse, val = struct.unpack(">HH", pdu[:4])
        if fc == 5:
            etat = {0xFF00: "ON (1)", 0x0000: "OFF (0)"}.get(val, hex(val))
            texte.append(f"adresse={adresse}  valeur={val:#06x} -> {etat}")
        elif fc == 6:
            texte.append(f"adresse={adresse}  valeur={val}")
        elif fc in (1, 2, 3, 4, 15, 16):
            texte.append(f"adresse de depart={adresse}  quantite={val}")
    return "\n      ".join(texte)


async def relayer(source, destination, sens: str, journal: Path) -> None:
    """Copie les trames d'un cote a l'autre en les affichant."""
    try:
        while True:
            entete = await source.readexactly(7)
            longueur = struct.unpack(">H", entete[4:6])[0]
            reste = await source.readexactly(longueur - 1)
            trame = entete + reste
            fleche = "CLIENT -> AUTOMATE" if sens == "requete" else "AUTOMATE -> CLIENT"
            bloc = (
                f"[{heure()}] {fleche}\n"
                f"      hex  : {trame.hex(' ')}\n"
                f"      {decoder(trame, sens)}\n"
            )
            print(bloc, flush=True)
            with journal.open("a", encoding="utf-8") as f:
                f.write(bloc + "\n")
            destination.write(trame)
            await destination.drain()
    except (asyncio.IncompleteReadError, ConnectionError):
        pass
    finally:
        destination.close()


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--ecoute", type=int, default=5020, help="port d'ecoute du relais (defaut 5020)")
    parser.add_argument("--automate", type=int, default=502, help="port de l'automate simule (defaut 502)")
    parser.add_argument("--journal", default="docs/captures/trames.txt",
                        help="fichier ou enregistrer les trames")
    args = parser.parse_args()

    journal = Path(args.journal)
    journal.parent.mkdir(parents=True, exist_ok=True)

    async def connexion(lecteur_client, ecrivain_client):
        lecteur_auto, ecrivain_auto = await asyncio.open_connection(HOTE, args.automate)
        await asyncio.gather(
            relayer(lecteur_client, ecrivain_auto, "requete", journal),
            relayer(lecteur_auto, ecrivain_client, "reponse", journal),
        )

    serveur = await asyncio.start_server(connexion, HOTE, args.ecoute)
    print(f"Relais en ecoute sur {HOTE}:{args.ecoute} -> automate {HOTE}:{args.automate}")
    print(f"Trames enregistrees dans {journal}  (Ctrl+C pour arreter)\n")
    async with serveur:
        await serveur.serve_forever()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nRelais arrete.")
