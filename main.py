import os, time, logging, json
from comdirect_api.comdirect_client import ComdirectClient
from comdirect_api.auth.auth_service import AuthenticationException

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

CLIENT_ID     = os.getenv("COMDIRECT_CLIENT_ID")
CLIENT_SECRET = os.getenv("COMDIRECT_CLIENT_SECRET")
USER          = os.getenv("COMDIRECT_USER")
PIN           = os.getenv("COMDIRECT_PIN")

def extract_error_keys(exc: Exception):
    """Versucht, Fehlerkeys aus der Exception-Nachricht zu ziehen."""
    try:
        data = json.loads(str(exc))
        return [m.get("key") for m in data.get("messages", []) if "key" in m]
    except Exception:
        return []

def sca_login(client: ComdirectClient, user: str, pin: str, attempts=3, wait_between=5):
    """Startet SCA, wartet auf Freigabe, fängt typische Fehler ab und versucht es erneut."""
    for attempt in range(1, attempts + 1):
        logging.info("SCA-Versuch %d/%d starten …", attempt, attempts)
        client.fetch_tan(user, pin)
        try:
            # kleine Wartezeit, damit du in der App bestätigen kannst
            time.sleep(wait_between)
            client.activate_session()
            logging.info("Sitzung aktiviert ✔")
            return
        except AuthenticationException as e:
            keys = extract_error_keys(e)
            logging.warning("SCA fehlgeschlagen (%s).", ", ".join(keys) or "unbekannt")
            # typische Fälle gezielt behandeln
            if "PUSHTAN_ABGELEHNT" in keys:
                logging.warning("Freigabe wurde abgelehnt. Starte SCA erneut …")
                time.sleep(3)
                continue
            if "PUSHTAN_ABGELAUFEN" in keys:
                logging.warning("Freigabe ist abgelaufen. Starte SCA erneut …")
                time.sleep(3)
                continue
            if "PUSHTAN_NOCH_NICHT_FREIGEGEBEN" in keys:
                logging.info("Noch nicht freigegeben. Warte kurz und versuche erneut zu aktivieren …")
                # nochmal ein kurzer Poll-Versuch, ohne den Prozess neu zu starten
                for _ in range(6):
                    time.sleep(5)
                    try:
                        client.activate_session()
                        logging.info("Sitzung aktiviert ✔")
                        return
                    except AuthenticationException as e2:
                        if "PUSHTAN_NOCH_NICHT_FREIGEGEBEN" in extract_error_keys(e2):
                            continue
                        else:
                            break
                logging.warning("Keine Freigabe erhalten. Starte SCA erneut …")
                continue

            # unbekannter Fall → nicht endlos probieren
            logging.error("Unerwarteter Auth-Fehler: %s", e)
            raise
    raise RuntimeError("SCA/Login nach mehreren Versuchen gescheitert.")

def main():
    client = ComdirectClient(CLIENT_ID, CLIENT_SECRET)
    sca_login(client, USER, PIN, attempts=3, wait_between=7)

    # Beispiel: Depots & Positionen
    depots = client.get("brokerage/depots")
    if not depots.get("depots"):
        raise SystemExit("Keine Depots gefunden.")
    depot_id = depots["depots"][0]["depotId"]
    positions = client.get(f"brokerage/v3/depots/{depot_id}/positions")
    # … weiterverarbeiten …

if __name__ == "__main__":
    main()
