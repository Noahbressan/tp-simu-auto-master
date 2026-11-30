"""Script pedagogique d'audit Modbus TCP — usage limite au laboratoire.

Ce script illustre, **sur votre propre automate simule uniquement**, le fait
que Modbus TCP n'offre ni authentification ni chiffrement : n'importe quel
poste du reseau peut lire et ecrire la memoire de l'automate. Il sert de
support a la sensibilisation aux risques cyber industriels (BUT GEII).

Sous-commandes
--------------
  identify  Teste la connexion puis sonde, SANS documentation, les adresses
            qui repondent dans chaque bloc (reconnaissance).
  read      Lit et affiche toutes les variables ; option --watch pour un
            rafraichissement continu (atteinte a la confidentialite).
  write     Ecrit une bobine (coil) ou un registre (holding register) choisi
            (atteinte a l'integrite : consigne modifiee, arret force).
  report    Produit un resume Markdown des constats et des contre-mesures.

Garde-fous (obligatoires)
-------------------------
  * Cible 127.0.0.1 par defaut ; toute autre adresse doit figurer dans la
    liste blanche du laboratoire (--allow), sinon le script refuse.
  * Confirmation interactive avant chaque ecriture (--yes pour la demo).
  * Journalisation horodatee de chaque action dans un fichier (--log).

Cadre legal : acceder ou se maintenir sans autorisation dans un systeme de
traitement automatise de donnees, ou en fausser le fonctionnement, est un
delit (articles 323-1 a 323-3 du Code penal). N'utilisez ce script que sur
votre automate simule, sur votre poste ou le reseau isole de la salle de TP.

Usage : uv run python cli/modbus_audit.py <commande> [options]
"""

import argparse
import ipaddress
import sys
import time
from datetime import datetime
from pathlib import Path

from pymodbus.client import ModbusTcpClient

# La table Modbus de l'automate sert uniquement a etiqueter lisiblement les
# constats. La sous-commande « identify » n'en depend pas : elle montre que la
# cartographie se deduit sans aucune documentation.
from tp_simu_auto import modbus_map as mm

# --- Garde-fou n°1 : liste blanche des cibles autorisees --------------------
# Seules ces adresses peuvent etre auditees. Toute autre cible est refusee,
# sauf si elle est explicitement ajoutee par l'option --allow (reseau isole
# de la salle de TP, valide par l'enseignant).
LAB_ALLOWED = {"127.0.0.1"}

# Fichier de journal par defaut (garde-fou n°3).
LOG_PAR_DEFAUT = Path(__file__).resolve().parent.parent / "docs" / "audit.log"

# Etiquettes lisibles des blocs, pour l'affichage et le rapport.
NOMS_ETAPES = {
    mm.ETAPE_REPOS: "REPOS",
    mm.ETAPE_SORTIE: "SORTIE",
    mm.ETAPE_TEMPO_HAUT: "TEMPO_HAUT",
    mm.ETAPE_RENTREE: "RENTREE",
    mm.ETAPE_MANUEL: "MANUEL",
    mm.ETAPE_DEFAUT: "DEFAUT",
}

NOMS_COILS = {
    mm.COIL_DEPART_CYCLE: "depart cycle",
    mm.COIL_ARRET_CYCLE: "arret fin de cycle",
    mm.COIL_MODE_MANUEL: "mode manuel",
    mm.COIL_JOG_SORTIE: "jog sortie",
    mm.COIL_JOG_RENTREE: "jog rentree",
    mm.COIL_ARRET_URGENCE: "arret d'urgence",
    mm.COIL_REARMEMENT: "rearmement",
    mm.COIL_SIMU_BLOCAGE: "simulation blocage",
    mm.COIL_SIMU_PRESSION_BASSE: "simulation pression basse",
}

NOMS_DI = {
    mm.DI_Y1_SORTIE: "Y1 (sortie)",
    mm.DI_Y2_RENTREE: "Y2 (rentree)",
    mm.DI_B1_TIGE_RENTREE: "B1 (tige rentree)",
    mm.DI_B2_TIGE_SORTIE: "B2 (tige sortie)",
    mm.DI_CYCLE_EN_COURS: "cycle en cours",
    mm.DI_DEFAUT: "defaut actif",
    mm.DI_ARRET_FIN_CYCLE: "arret en fin de cycle",
}

NOMS_IR = {
    mm.IR_POSITION_TIGE: "position tige (0,1 mm)",
    mm.IR_ETAPE: "etape Grafcet",
    mm.IR_DEFAUTS: "mot de defauts",
    mm.IR_CYCLES: "nombre de cycles",
    mm.IR_DUREE_SORTIE: "duree sortie (0,1 s)",
    mm.IR_DUREE_RENTREE: "duree rentree (0,1 s)",
}

NOMS_HR = {
    mm.HR_TEMPO_HAUT: "tempo position haute (0,1 s)",
    mm.HR_TIMEOUT_SORTIE: "timeout sortie (0,1 s)",
    mm.HR_TIMEOUT_RENTREE: "timeout rentree (0,1 s)",
}


def horodatage() -> str:
    """Date et heure courantes au format ISO (a la seconde)."""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class Journal:
    """Journalise a l'ecran et dans un fichier (garde-fou n°3)."""

    def __init__(self, chemin: Path) -> None:
        self.chemin = chemin
        chemin.parent.mkdir(parents=True, exist_ok=True)

    def ecrire(self, message: str, afficher: bool = True) -> None:
        ligne = f"{horodatage()}  {message}"
        if afficher:
            print(ligne)
        with self.chemin.open("a", encoding="utf-8") as f:
            f.write(ligne + "\n")


def check_target(host: str, extra: list[str]) -> None:
    """Refuse toute cible hors liste blanche (garde-fou n°1).

    Leve SystemExit si l'adresse est invalide ou non autorisee.
    """
    try:
        ipaddress.ip_address(host)
    except ValueError:
        sys.exit(f"Adresse invalide : {host!r}")
    if host not in LAB_ALLOWED | set(extra):
        sys.exit(
            f"Cible {host} hors liste blanche du laboratoire : refus.\n"
            f"Autorisees : {', '.join(sorted(LAB_ALLOWED))}. "
            f"Ajoutez une cible de TP avec --allow <adresse>."
        )


def demander_confirmation(question: str, auto_oui: bool) -> bool:
    """Confirmation interactive avant une ecriture (garde-fou n°2)."""
    if auto_oui:
        print(f"{question} -> oui (--yes)")
        return True
    try:
        reponse = input(f"{question} [o/N] ").strip().lower()
    except EOFError:
        return False
    return reponse in ("o", "oui", "y", "yes")


def lire_bloc(client, lecture, adresse, count):
    """Appelle une fonction de lecture pymodbus et renvoie la reponse ou None."""
    rep = lecture(adresse, count=count, device_id=mm.DEVICE_ID)
    return None if rep.isError() else rep


# --------------------------------------------------------------------------
# Sous-commande : identify (reconnaissance sans documentation)
# --------------------------------------------------------------------------
def cmd_identify(client, args, journal: Journal) -> None:
    journal.ecrire(">>> IDENTIFY : sondage des blocs Modbus (sans documentation)")
    blocs = [
        ("Coils (FC1)", client.read_coils),
        ("Discrete inputs (FC2)", client.read_discrete_inputs),
        ("Holding registers (FC3)", client.read_holding_registers),
        ("Input registers (FC4)", client.read_input_registers),
    ]
    for nom, lecture in blocs:
        taille = 0
        # On agrandit la fenetre de lecture tant que l'automate repond : la
        # premiere erreur « illegal data address » revele la taille du bloc.
        for essai in range(1, 257):
            rep = lecture(0, count=essai, device_id=mm.DEVICE_ID)
            if rep.isError():
                break
            taille = essai
        if taille:
            journal.ecrire(f"    {nom:<26} : {taille} objets accessibles (adresses 0..{taille - 1})")
        else:
            journal.ecrire(f"    {nom:<26} : aucune reponse")
    journal.ecrire(
        "    Constat : la cartographie memoire se deduit entierement sans mot "
        "de passe ni documentation."
    )


# --------------------------------------------------------------------------
# Sous-commande : read (lecture de toutes les variables)
# --------------------------------------------------------------------------
def afficher_etat(client, journal: Journal) -> None:
    coils = lire_bloc(client, client.read_coils, 0, mm.NB_COILS)
    di = lire_bloc(client, client.read_discrete_inputs, 0, mm.NB_DI)
    ir = lire_bloc(client, client.read_input_registers, 0, mm.NB_IR)
    hr = lire_bloc(client, client.read_holding_registers, 0, mm.NB_HR)
    if not all((coils, di, ir, hr)):
        journal.ecrire("    Erreur de lecture d'un ou plusieurs blocs.")
        return

    etape = NOMS_ETAPES.get(ir.registers[mm.IR_ETAPE], "?")
    position = mm.register_to_position_mm(ir.registers[mm.IR_POSITION_TIGE])
    journal.ecrire(
        f"    etape={etape:<10} position={position:6.1f} mm  "
        f"cycles={ir.registers[mm.IR_CYCLES]}  "
        f"defauts={ir.registers[mm.IR_DEFAUTS]:#06b}"
    )
    actifs_co = [NOMS_COILS[i] for i, b in enumerate(coils.bits[: mm.NB_COILS]) if b]
    actifs_di = [NOMS_DI[i] for i, b in enumerate(di.bits[: mm.NB_DI]) if b]
    journal.ecrire(f"    coils actifs : {', '.join(actifs_co) or 'aucun'}")
    journal.ecrire(f"    entrees a 1  : {', '.join(actifs_di) or 'aucune'}")
    params = ", ".join(
        f"{NOMS_HR[i]}={v}" for i, v in enumerate(hr.registers[: mm.NB_HR])
    )
    journal.ecrire(f"    parametres   : {params}")


def cmd_read(client, args, journal: Journal) -> None:
    journal.ecrire(">>> READ : lecture de l'etat de l'automate")
    if not args.watch:
        afficher_etat(client, journal)
        return
    journal.ecrire(f"    surveillance continue toutes les {args.interval:.1f} s (Ctrl+C pour arreter)")
    try:
        while True:
            afficher_etat(client, journal)
            time.sleep(args.interval)
    except KeyboardInterrupt:
        journal.ecrire("    surveillance interrompue.")


# --------------------------------------------------------------------------
# Sous-commande : write (ecriture d'une consigne)
# --------------------------------------------------------------------------
def cmd_write(client, args, journal: Journal) -> None:
    journal.ecrire(f">>> WRITE : ecriture {args.type} adresse {args.adresse} = {args.valeur}")

    if args.type == "coil":
        cible = f"coil {args.adresse} ({NOMS_COILS.get(args.adresse, 'inconnu')})"
        valeur = bool(int(args.valeur))
    else:  # register (holding register)
        cible = f"HR {args.adresse} ({NOMS_HR.get(args.adresse, 'inconnu')})"
        valeur = int(args.valeur)

    if not demander_confirmation(f"Confirmer l'ecriture de {cible} = {valeur} ?", args.yes):
        journal.ecrire("    ecriture annulee par l'operateur.")
        return

    if args.type == "coil":
        rep = client.write_coil(args.adresse, valeur, device_id=mm.DEVICE_ID)
    else:
        rep = client.write_register(args.adresse, valeur, device_id=mm.DEVICE_ID)

    if rep.isError():
        journal.ecrire(f"    ECHEC : {rep}")
    else:
        journal.ecrire(f"    OK : {cible} <- {valeur} accepte par l'automate (sans authentification).")


# --------------------------------------------------------------------------
# Sous-commande : report (resume Markdown)
# --------------------------------------------------------------------------
def cmd_report(client, args, journal: Journal) -> None:
    journal.ecrire(">>> REPORT : generation du resume Markdown")
    sortie = Path(args.sortie)
    sortie.parent.mkdir(parents=True, exist_ok=True)

    coils = lire_bloc(client, client.read_coils, 0, mm.NB_COILS)
    di = lire_bloc(client, client.read_discrete_inputs, 0, mm.NB_DI)
    ir = lire_bloc(client, client.read_input_registers, 0, mm.NB_IR)
    hr = lire_bloc(client, client.read_holding_registers, 0, mm.NB_HR)

    lignes = [
        f"# Rapport d'audit Modbus — {horodatage()}",
        "",
        f"- **Cible** : {args.host}:{args.port} (unit id {mm.DEVICE_ID})",
        "- **Outil** : `cli/modbus_audit.py` (usage pedagogique, laboratoire)",
        "",
        "## Constats",
        "",
        "| Bloc | Objets lus | Acces |",
        "|------|-----------:|-------|",
        f"| Coils (FC1/FC5) | {mm.NB_COILS if coils else 0} | lecture **et** ecriture, sans authentification |",
        f"| Discrete inputs (FC2) | {mm.NB_DI if di else 0} | lecture seule |",
        f"| Input registers (FC4) | {mm.NB_IR if ir else 0} | lecture seule |",
        f"| Holding registers (FC3/FC16) | {mm.NB_HR if hr else 0} | lecture **et** ecriture |",
        "",
        "Toutes les requetes ont ete acceptees sans mot de passe : l'automate ne",
        "distingue pas un operateur legitime d'un poste non autorise.",
        "",
        "## Risques demontres",
        "",
        "- **Reconnaissance** : la cartographie memoire se deduit sans documentation (`identify`).",
        "- **Confidentialite** : l'etat complet du procede est lisible en continu (`read --watch`).",
        "- **Integrite** : une consigne ou une commande peut etre forcee a distance (`write`).",
        "",
        "## Contre-mesures recommandees",
        "",
        "- Segmentation du reseau en zones et conduits (norme IEC 62443).",
        "- Pare-feu filtrant les codes fonction d'ecriture (FC5, FC6, FC15, FC16).",
        "- Liste blanche des clients Modbus autorises.",
        "- Modbus/TCP Security (TLS) la ou c'est possible.",
        "- Detection d'intrusion sur le trafic industriel.",
        "- **Bornage des consignes dans l'automate** : deja implemente ici (les durees",
        "  ecrites hors plage 0–600 s sont ignorees ou ramenees a un minimum sur).",
        "",
    ]
    sortie.write_text("\n".join(lignes), encoding="utf-8")
    journal.ecrire(f"    rapport ecrit dans {sortie}")


def construire_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="modbus_audit.py",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--host", default="127.0.0.1", help="adresse de l'automate (defaut 127.0.0.1)")
    parser.add_argument("--port", type=int, default=mm.MODBUS_PORT, help=f"port TCP (defaut {mm.MODBUS_PORT})")
    parser.add_argument("--allow", nargs="*", default=[], metavar="IP",
                        help="adresses supplementaires autorisees (reseau de TP)")
    parser.add_argument("--log", default=str(LOG_PAR_DEFAUT), metavar="FICHIER",
                        help="fichier de journal horodate")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("identify", help="sonder les blocs accessibles (reconnaissance)")

    p_read = sub.add_parser("read", help="lire toutes les variables")
    p_read.add_argument("--watch", action="store_true", help="rafraichissement continu")
    p_read.add_argument("--interval", type=float, default=1.0, help="periode en secondes (defaut 1.0)")

    p_write = sub.add_parser("write", help="ecrire une bobine ou un registre")
    p_write.add_argument("type", choices=["coil", "register"], help="type d'objet a ecrire")
    p_write.add_argument("adresse", type=int, help="adresse (base 0)")
    p_write.add_argument("valeur", help="valeur (0/1 pour un coil, entier pour un registre)")
    p_write.add_argument("--yes", action="store_true", help="ne pas demander de confirmation (demo)")

    p_report = sub.add_parser("report", help="produire un rapport Markdown")
    p_report.add_argument("--sortie", default="docs/rapport-audit.md", help="fichier de sortie")

    return parser


def main() -> int:
    args = construire_parser().parse_args()

    # Garde-fou n°1 : la cible doit etre autorisee.
    check_target(args.host, args.allow)

    journal = Journal(Path(args.log))
    journal.ecrire(f"=== Audit Modbus sur {args.host}:{args.port} (commande : {args.cmd}) ===")

    client = ModbusTcpClient(args.host, port=args.port)
    if not client.connect():
        journal.ecrire(f"Connexion impossible a {args.host}:{args.port}.")
        return 1
    try:
        {
            "identify": cmd_identify,
            "read": cmd_read,
            "write": cmd_write,
            "report": cmd_report,
        }[args.cmd](client, args, journal)
    finally:
        client.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
