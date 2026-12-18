#!/usr/bin/env python3
"""Keeps asking Oracle Cloud for an Always Free server until one is available.

Oracle's free ARM servers are often all taken, and the console answers
"Out of capacity". This script asks again every two minutes, for exactly one
server of the free size, and stops as soon as it gets it.

Commands (run with: python3 get_server.py <command>):
    setup    one time: store the Oracle API key and your choices
             (or: setup PATH-TO-KEY.pem, to name the key file yourself)
    check    read-only test of the key and of what would be requested
    start    start retrying in the background (Linux, macOS)
    status   is it running, and the last lines of the log
    stop     stop retrying
    run      the retry loop in this window (use this on Windows)

Needs Python 3.9 or newer and the "cryptography" package
(pip install cryptography). Read README.md (next to this file) first.
"""

import base64
import configparser
import email.utils
import hashlib
import http.client
import json
import os
import random
import re
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

try:
    import fcntl
except ImportError:          # Windows
    fcntl = None

# ---- the free size (December 2026). Check Oracle's "Always Free" page. -------
SHAPE = "VM.Standard.A1.Flex"
FREE_CORES = 2
FREE_MEMORY_GB = 12
FREE_DISK_GB = 200

# ---- the system that gets installed -------------------------------------------
IMAGE_SYSTEM = "Canonical Ubuntu"
IMAGE_NAME_STARTS_WITH = "Canonical-Ubuntu-24.04-aarch64-"

# ---- pacing ---------------------------------------------------------------------
WAIT_SECONDS = 120          # between tries
WAIT_MAX_SECONDS = 900      # when Oracle says "too many requests"

# ---- files ----------------------------------------------------------------------
HERE = Path(__file__).resolve().parent
SETTINGS_FILE = HERE / "settings.ini"
LOG_FILE = HERE / "get_server.log"
IP_FILE = HERE / "server-ip.txt"
LOCK_FILE = HERE / ".get_server.lock"
PID_FILE = HERE / ".get_server.pid"
OCI_DIR = Path.home() / ".oci"
OCI_CONFIG = OCI_DIR / "config"
API_KEY_FILE = OCI_DIR / "oracle_api_key.pem"

API_VERSION = "/20160918"
LIVE_STATES = {"PROVISIONING", "STARTING", "RUNNING", "STOPPING", "STOPPED",
               "MOVING", "CREATING_IMAGE"}

SETTINGS_TEMPLATE = """\
# Your choices for the free server. Edit and save; then run "check".

[server]
# The name shown in the Oracle console.
name = {name}
# The free size is {free_cores} cores and {free_memory} GB in total. Smaller is allowed.
cores = {cores}
memory_gb = {memory}
disk_gb = 50
# The network made with Oracle's "VCN Wizard" (the guide, step 3).
network = {network}
# Your SSH PUBLIC key (the file that ends in .pub).
ssh_public_key = {ssh_key}
# Leave empty unless you use compartments: empty means the main (root) one.
compartment_id =

[notify]
# Optional: a Telegram message when the server is ready.
# The token of your own bot, and your own chat number.
telegram_bot_token =
telegram_chat_id =
"""


class Offline(Exception):
    """This computer could not reach Oracle (no internet, asleep, a timeout)."""


class Stop(Exception):
    """Something a retry will not fix. A person has to look."""


# ---- small helpers --------------------------------------------------------------
def log(text):
    line = time.strftime("%d %b %H:%M:%S") + "  " + text
    print(line, flush=True)
    try:
        with LOG_FILE.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def desktop_note(title, text):
    try:
        if shutil.which("notify-send"):
            subprocess.run(["notify-send", "-u", "critical", title, text],
                           timeout=10, check=False)
        elif shutil.which("osascript"):
            script = f"display notification {json.dumps(text)} with title {json.dumps(title)}"
            subprocess.run(["osascript", "-e", script], timeout=10, check=False)
    except (OSError, subprocess.SubprocessError):
        pass


def telegram(settings, text):
    """One message through the owner's own bot. Returns True when sent."""
    token, chat = settings.get("telegram_bot_token"), settings.get("telegram_chat_id")
    if not token or not chat:
        return False
    data = urllib.parse.urlencode({"chat_id": chat, "text": text}).encode()
    request = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendMessage", data=data)
    try:
        with urllib.request.urlopen(request, timeout=20):
            return True
    except Exception as error:          # the address holds the token: never print it
        log(f"The Telegram message could not be sent ({type(error).__name__}).")
        return False


# ---- your choices (settings.ini) ------------------------------------------------
def load_settings(path=None):
    path = path or SETTINGS_FILE
    if not path.exists():
        raise Stop(f"{path.name} is missing. Run:  python3 get_server.py setup")
    parser = configparser.ConfigParser(interpolation=None)
    parser.read(path, encoding="utf-8")
    server = dict(parser["server"]) if parser.has_section("server") else {}
    notify = dict(parser["notify"]) if parser.has_section("notify") else {}
    name = server.get("name", "").strip()
    if not name:
        raise Stop(f"In {path.name}: 'name' is empty.")
    try:
        cores = float(server.get("cores", ""))
        memory = float(server.get("memory_gb", ""))
        disk = int(server.get("disk_gb", "50"))
    except ValueError:
        raise Stop(f"In {path.name}: cores, memory_gb and disk_gb must be numbers.")
    if cores <= 0 or memory <= 0 or disk < 47:
        raise Stop(f"In {path.name}: cores and memory_gb must be above 0, "
                   "and disk_gb at least 47.")
    if cores > FREE_CORES or memory > FREE_MEMORY_GB or disk > FREE_DISK_GB:
        raise Stop(f"In {path.name}: that is above the free size "
                   f"({FREE_CORES} cores, {FREE_MEMORY_GB} GB memory, "
                   f"{FREE_DISK_GB} GB disk). This script only asks for free servers.")
    ssh_key = server.get("ssh_public_key", "").strip()
    if not ssh_key:
        raise Stop(f"In {path.name}: 'ssh_public_key' is empty.")
    return {
        "name": name, "cores": cores, "memory_gb": memory, "disk_gb": disk,
        "network": server.get("network", "").strip(),
        "ssh_public_key": Path(ssh_key).expanduser(),
        "compartment_id": server.get("compartment_id", "").strip(),
        "telegram_bot_token": notify.get("telegram_bot_token", "").strip(),
        "telegram_chat_id": notify.get("telegram_chat_id", "").strip(),
    }


def read_ssh_key(settings):
    path = settings["ssh_public_key"]
    try:
        key = path.read_text(encoding="utf-8").strip()
    except OSError:
        raise Stop(f"The SSH public key is missing: {path}")
    if not key.startswith(("ssh-", "ecdsa-")):
        raise Stop(f"{path} does not look like an SSH PUBLIC key "
                   "(it should be the file that ends in .pub).")
    return key


# ---- the Oracle key and its settings (~/.oci) -----------------------------------
def fingerprint_of(private_key):
    from cryptography.hazmat.primitives import serialization
    der = private_key.public_key().public_bytes(
        serialization.Encoding.DER,
        serialization.PublicFormat.SubjectPublicKeyInfo)
    digest = hashlib.md5(der).hexdigest()
    return ":".join(digest[i:i + 2] for i in range(0, len(digest), 2))


def load_private_key(path):
    try:
        from cryptography.hazmat.primitives import serialization
    except ImportError:
        raise Stop("The 'cryptography' package is missing. "
                   "Install it with:  pip install cryptography")
    try:
        return serialization.load_pem_private_key(path.read_bytes(), password=None)
    except FileNotFoundError:
        raise Stop(f"The Oracle API key file is missing: {path}\n"
                   "Run:  python3 get_server.py setup")
    except (ValueError, TypeError):
        raise Stop(f"{path} is not a private key Oracle can use (or it has a "
                   "password). Download the PRIVATE key again and run setup.")


def parse_oracle_settings(text):
    """The 'Configuration file preview' text from Oracle, as a dict."""
    out = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith(("#", "[")) or "=" not in line:
            continue
        key, value = line.split("=", 1)
        out[key.strip().lower()] = value.split("#", 1)[0].strip()
    return out


def oracle_settings_problem(s):
    """A plain sentence about what is wrong, or None."""
    if not s.get("user", "").startswith("ocid1.user."):
        return "the 'user=' line is missing or is not a user ID"
    if not s.get("tenancy", "").startswith("ocid1.tenancy."):
        return "the 'tenancy=' line is missing or is not a tenancy ID"
    if not re.fullmatch(r"([0-9a-f]{2}:){15}[0-9a-f]{2}", s.get("fingerprint", "")):
        return "the 'fingerprint=' line is missing or damaged"
    if not re.fullmatch(r"[a-z]+-[a-z0-9]+-\d+", s.get("region", "")):
        return "the 'region=' line is missing"
    return None


def load_oracle_config():
    if not OCI_CONFIG.exists():
        raise Stop("The Oracle settings are not saved yet.\n"
                   "Run:  python3 get_server.py setup")
    parser = configparser.ConfigParser(interpolation=None)
    parser.read(OCI_CONFIG, encoding="utf-8")
    s = {k: v.split("#", 1)[0].strip() for k, v in parser.defaults().items()}
    problem = oracle_settings_problem(s)
    if problem:
        raise Stop(f"In {OCI_CONFIG}: {problem}. Run setup again.")
    key_path = Path(s.get("key_file", "")).expanduser()
    if not s.get("key_file") or not key_path.is_file():
        key_path = API_KEY_FILE
    key = load_private_key(key_path)
    if fingerprint_of(key) != s["fingerprint"]:
        raise Stop("The key file and the Oracle settings do not belong together "
                   "(the fingerprints differ). Make a new API key in Oracle "
                   "and run setup again.")
    return {"user": s["user"], "tenancy": s["tenancy"],
            "fingerprint": s["fingerprint"], "region": s["region"], "key": key}


def load_everything():
    settings = load_settings()
    cfg = load_oracle_config()
    cfg["compartment"] = settings["compartment_id"] or cfg["tenancy"]
    return settings, cfg


# ---- talking to Oracle ----------------------------------------------------------
def sign(key, key_id, method, host, target, date, body):
    """The headers Oracle needs to accept a request as yours.

    Returns (headers, the exact text that was signed).
    """
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding
    headers = {"date": date, "host": host}
    names = ["(request-target)", "host", "date"]
    if body is not None:
        headers["content-type"] = "application/json"
        headers["content-length"] = str(len(body))
        headers["x-content-sha256"] = base64.b64encode(
            hashlib.sha256(body).digest()).decode()
        names += ["content-length", "content-type", "x-content-sha256"]
    lines = []
    for name in names:
        if name == "(request-target)":
            lines.append(f"(request-target): {method.lower()} {target}")
        else:
            lines.append(f"{name}: {headers[name]}")
    signed_text = "\n".join(lines)
    signature = base64.b64encode(key.sign(
        signed_text.encode(), padding.PKCS1v15(), hashes.SHA256())).decode()
    headers["authorization"] = (
        f'Signature version="1",keyId="{key_id}",algorithm="rsa-sha256",'
        f'headers="{" ".join(names)}",signature="{signature}"')
    return headers, signed_text


def call(cfg, method, service, path, params=None, body=None, timeout=90):
    """One request to Oracle. Returns (status number, answer)."""
    host = f"{service}.{cfg['region']}.oraclecloud.com"
    target = API_VERSION + path
    if params:
        target += "?" + urllib.parse.urlencode(params, quote_via=urllib.parse.quote)
    data = json.dumps(body).encode() if body is not None else None
    key_id = f"{cfg['tenancy']}/{cfg['user']}/{cfg['fingerprint']}"
    headers, _ = sign(cfg["key"], key_id, method, host, target,
                      email.utils.formatdate(usegmt=True), data)
    headers["user-agent"] = "free-server-retry/1.0"
    request = urllib.request.Request("https://" + host + target, data=data,
                                     method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
            return response.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as error:
        raw = error.read()
        try:
            return error.code, json.loads(raw)
        except ValueError:
            return error.code, {"code": "Unknown",
                                "message": raw[:200].decode("utf-8", "replace")}
    except (urllib.error.URLError, http.client.HTTPException, OSError) as error:
        raise Offline(type(error).__name__)


def classify(status, answer):
    """What a failed create means: 'capacity', 'slow-down', 'retry' or 'stop'."""
    answer = answer if isinstance(answer, dict) else {}
    code = str(answer.get("code", ""))
    message = str(answer.get("message", "")).lower()
    if status == 429 or code == "TooManyRequests":
        return "slow-down"
    if "capacity" in message:
        return "capacity"
    if status in (401, 403, 404) or code in ("LimitExceeded", "QuotaExceeded",
                                             "NotAuthenticated",
                                             "NotAuthorizedOrNotFound"):
        return "stop"
    if status >= 500 or status == 409:
        return "retry"
    return "stop"


def explain(status, answer):
    answer = answer if isinstance(answer, dict) else {}
    return f"{status} {answer.get('code', '')}: {answer.get('message', '')}".strip()


def need(status, answer, what):
    if status == 401:
        raise Stop(f"Oracle refused the key while {what}. Either the API key was "
                   "removed in Oracle, or this computer's clock is more than 5 "
                   "minutes off. " + explain(status, answer))
    if status != 200:
        raise Stop(f"Oracle answered with an error while {what}: "
                   + explain(status, answer))
    return answer


def find_zones(cfg):
    answer = need(*call(cfg, "GET", "identity", "/availabilityDomains",
                        {"compartmentId": cfg["tenancy"]}), "listing the zones")
    return [zone["name"] for zone in answer]


def find_image(cfg):
    answer = need(*call(cfg, "GET", "iaas", "/images", {
        "compartmentId": cfg["compartment"], "operatingSystem": IMAGE_SYSTEM,
        "shape": SHAPE, "sortBy": "TIMECREATED", "sortOrder": "DESC",
        "limit": 100}), "looking for the system image")
    for image in answer:
        if image.get("displayName", "").startswith(IMAGE_NAME_STARTS_WITH):
            return image
    raise Stop(f"No image whose name starts with '{IMAGE_NAME_STARTS_WITH}' "
               "was found for this server type.")


def find_subnet(cfg, network_name):
    params = {"compartmentId": cfg["compartment"]}
    if network_name:
        params["displayName"] = network_name
    networks = need(*call(cfg, "GET", "iaas", "/vcns", params),
                    "looking for the network")
    if not networks:
        raise Stop("The network " + (f"'{network_name}' " if network_name else "")
                   + "was not found. Make it with the VCN Wizard (the guide, step 3).")
    if len(networks) > 1:
        names = ", ".join(sorted(n.get("displayName", "?") for n in networks))
        raise Stop(f"There are several networks ({names}). "
                   f"Put the right name in {SETTINGS_FILE.name} as 'network'.")
    subnets = need(*call(cfg, "GET", "iaas", "/subnets", {
        "compartmentId": cfg["compartment"], "vcnId": networks[0]["id"]}),
        "looking for the subnet")
    for subnet in subnets:
        if not subnet.get("prohibitPublicIpOnVnic", True):
            return networks[0], subnet
    raise Stop(f"The network '{networks[0].get('displayName')}' has no public "
               "subnet. Make one with the VCN Wizard (the guide, step 3).")


def find_servers(cfg):
    """All servers that are alive in the compartment."""
    answer = need(*call(cfg, "GET", "iaas", "/instances", {
        "compartmentId": cfg["compartment"], "limit": 100}),
        "checking the existing servers")
    return [s for s in answer if s.get("lifecycleState") in LIVE_STATES]


def same_name(servers, name):
    for server in servers:
        if server.get("displayName") == name:
            return server
    return None


def free_room_problem(servers, settings):
    """A sentence when this server would not fit in the free size, else None."""
    cores = memory = 0.0
    for server in servers:
        if server.get("shape") == SHAPE:
            shape = server.get("shapeConfig") or {}
            cores += float(shape.get("ocpus") or 0)
            memory += float(shape.get("memoryInGBs") or 0)
    if (cores + settings["cores"] > FREE_CORES
            or memory + settings["memory_gb"] > FREE_MEMORY_GB):
        return (f"Your other servers of this type already use {cores:g} cores and "
                f"{memory:g} GB. With this one you would go above the free size "
                f"({FREE_CORES} cores, {FREE_MEMORY_GB} GB), and Oracle could charge "
                "for it.")
    return None


def find_public_ip(cfg, server_id):
    status, attachments = call(cfg, "GET", "iaas", "/vnicAttachments", {
        "compartmentId": cfg["compartment"], "instanceId": server_id})
    if status != 200:
        return None
    for attachment in attachments:
        if not attachment.get("vnicId"):
            continue
        status, vnic = call(cfg, "GET", "iaas", "/vnics/" + attachment["vnicId"])
        if status == 200 and vnic.get("publicIp"):
            return vnic["publicIp"]
    return None


def create_request(cfg, settings, zone, image_id, subnet_id, ssh_key):
    return {
        "availabilityDomain": zone,
        "compartmentId": cfg["compartment"],
        "displayName": settings["name"],
        "shape": SHAPE,
        "shapeConfig": {"ocpus": settings["cores"],
                        "memoryInGBs": settings["memory_gb"]},
        "sourceDetails": {"sourceType": "image", "imageId": image_id,
                          "bootVolumeSizeInGBs": settings["disk_gb"]},
        "createVnicDetails": {"subnetId": subnet_id, "assignPublicIp": True},
        "metadata": {"ssh_authorized_keys": ssh_key},
    }


# ---- the commands ---------------------------------------------------------------
def finish(cfg, settings, server):
    """The server exists. Wait for its address, save it, and tell the owner."""
    log(f"The server exists: '{server.get('displayName')}' "
        f"({server.get('lifecycleState')}). Waiting for its public address.")
    ip = None
    for _ in range(30):
        try:
            ip = find_public_ip(cfg, server["id"])
        except Offline:
            ip = None
        if ip:
            break
        time.sleep(10)
    if ip:
        IP_FILE.write_text(ip + "\n", encoding="utf-8")
        private_key = str(settings["ssh_public_key"]).removesuffix(".pub")
        log(f"Public address: {ip} (also saved in {IP_FILE.name}).")
        log(f"Log in with:  ssh -i {private_key} ubuntu@{ip}")
    else:
        log("The server was created, but its address is not showing yet. "
            "Look at the instance page in Oracle for the Public IP address.")
    desktop_note("Oracle server ready", "The free server was created.")
    telegram(settings, "Server ready ✅ Oracle gave the free server.")


def take_lock():
    """Only one copy may run. Returns the open lock file, or None if taken."""
    if fcntl is None:
        return LOCK_FILE.open("w")
    lock = LOCK_FILE.open("a")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        lock.close()
        return None
    return lock


def stop_signal(*_):
    """The "stop" command arrived: leave the loop the same way Ctrl+C does."""
    raise KeyboardInterrupt


def run():
    lock = take_lock()
    if lock is None:
        print("The retry is already running. See:  python3 get_server.py status")
        return 1
    settings = {}
    try:
        signal.signal(signal.SIGTERM, stop_signal)
        PID_FILE.write_text(str(os.getpid()), encoding="utf-8")
        settings, cfg = load_everything()
        ssh_key = read_ssh_key(settings)
        prepared = None
        wait = WAIT_SECONDS
        tries = 0
        log(f"Started. Asking for '{settings['name']}': {settings['cores']:g} cores, "
            f"{settings['memory_gb']:g} GB, {settings['disk_gb']} GB disk, "
            f"about every {WAIT_SECONDS // 60} minutes.")
        while True:
            try:
                if prepared is None:
                    prepared = (find_zones(cfg), find_image(cfg)["id"],
                                find_subnet(cfg, settings["network"])[1]["id"])
                zones, image_id, subnet_id = prepared
                servers = find_servers(cfg)
                existing = same_name(servers, settings["name"])
                if existing:
                    finish(cfg, settings, existing)
                    return 0
                problem = free_room_problem(servers, settings)
                if problem:
                    raise Stop(problem)
                tries += 1
                result = "capacity"
                for zone in zones:
                    status, answer = call(
                        cfg, "POST", "iaas", "/instances",
                        body=create_request(cfg, settings, zone, image_id,
                                            subnet_id, ssh_key))
                    if status == 200:
                        log(f"Try {tries}: Oracle accepted the request.")
                        finish(cfg, settings, answer)
                        return 0
                    result = classify(status, answer)
                    if result == "stop":
                        raise Stop("Oracle refused the request: "
                                   + explain(status, answer))
                    if result != "capacity":
                        break
                if result == "slow-down":
                    wait = min(wait * 2, WAIT_MAX_SECONDS)
                    log(f"Try {tries}: Oracle says too many requests. "
                        f"Slowing down to {wait // 60} minutes.")
                else:
                    wait = max(WAIT_SECONDS, wait // 2)
                    log(f"Try {tries}: " + ("no free server yet."
                        if result == "capacity"
                        else "Oracle had a hiccup: " + explain(status, answer)))
            except Offline as error:
                log(f"Could not reach Oracle ({error}). Will try again.")
            time.sleep(wait + random.uniform(-15, 15))
    except Stop as error:
        log("STOPPED. " + str(error))
        desktop_note("Server retry stopped", f"It needs you. See {LOG_FILE.name}.")
        telegram(settings, "The server retry stopped with an error. "
                           "Check the computer.")
        return 2
    except KeyboardInterrupt:
        log("Stopped by hand.")
        return 0
    finally:
        lock.close()
        try:
            PID_FILE.unlink()
        except OSError:
            pass


def check():
    try:
        settings, cfg = load_everything()
        print("Oracle key and settings: fine, and they belong together.")
        ssh_key = read_ssh_key(settings)
        print(f"SSH public key: found ({ssh_key.split()[0]}).")
        zones = find_zones(cfg)
        print(f"Oracle accepted the key. Region {cfg['region']}, "
              f"zones: {len(zones)}.")
        print("Image:  ", find_image(cfg)["displayName"])
        network, subnet = find_subnet(cfg, settings["network"])
        print("Network:", network.get("displayName"), "/",
              subnet.get("displayName"), "(public)")
        servers = find_servers(cfg)
        existing = same_name(servers, settings["name"])
        ready = True
        if existing:
            print(f"A server named '{settings['name']}' exists already "
                  f"({existing.get('lifecycleState')}). No retry is needed.")
            ready = False
        else:
            print(f"Other servers: {len(servers)}.")
            problem = free_room_problem(servers, settings)
            if problem:
                print("Problem:", problem)
                ready = False
        print(f"\nThe retry would ask for: '{settings['name']}', {SHAPE}, "
              f"{settings['cores']:g} cores, {settings['memory_gb']:g} GB memory, "
              f"{settings['disk_gb']} GB disk, with a public address.")
        if settings["telegram_bot_token"]:
            sent = telegram(settings, "Test from the free server script. If you "
                                      "see this, the success message will reach you.")
            print("Telegram test message:", "sent, check your phone." if sent
                  else "NOT sent. Check the token and the chat number.")
        print("\nNothing was created."
              + ("  To begin:  python3 get_server.py start" if ready else ""))
        return 0 if ready or existing else 2
    except Offline as error:
        print(f"Could not reach Oracle ({error}). Is the internet on?")
        return 1
    except Stop as error:
        print("Problem:", error)
        return 2


def newest_downloaded_key():
    downloads = Path.home() / "Downloads"
    found = []
    for path in downloads.glob("*.pem"):
        try:
            if b"PRIVATE KEY" in path.read_bytes()[:200]:
                found.append(path)
        except OSError:
            continue
    return max(found, key=lambda p: p.stat().st_mtime) if found else None


def ask(question, default):
    try:
        answer = input(f"{question} [{default}]: ").strip()
    except EOFError:
        answer = ""
    return answer or default


def setup_oracle_key(key_path=None):
    """Store the API key and Oracle's settings in ~/.oci. Returns 0 when fine."""
    if OCI_CONFIG.exists() and not key_path:
        try:
            load_oracle_config()
            print(f"Oracle settings already exist in {OCI_CONFIG} and are fine. "
                  "Keeping them.")
            return 0
        except Stop as error:
            print(f"The Oracle settings in {OCI_CONFIG} have a problem:\n  {error}\n"
                  "Setting them up again.")
    if key_path:
        downloaded = Path(key_path).expanduser()
        if not downloaded.is_file():
            print(f"No file at {downloaded}. Check the path and run setup again.")
            return 1
    OCI_DIR.mkdir(mode=0o700, exist_ok=True)
    if not key_path:
        downloaded = newest_downloaded_key()
        if downloaded and ask(f"Found the key file {downloaded.name} in Downloads. "
                              "Use it? (y/n)", "y").lower() not in ("y", "yes"):
            print("Then name the file yourself:  python3 get_server.py setup "
                  "PATH-TO-YOUR-KEY.pem")
            return 1
    if downloaded:
        shutil.move(str(downloaded), API_KEY_FILE)
        print(f"Moved the private key to {API_KEY_FILE}")
    elif API_KEY_FILE.exists():
        print(f"Using the private key already in {API_KEY_FILE}")
    else:
        print("No private key was found in your Downloads folder.\n"
              "In Oracle: Add API key > Generate API key pair > "
              "Download private key. Then run setup again.")
        return 1
    API_KEY_FILE.chmod(0o600)
    try:
        key = load_private_key(API_KEY_FILE)
    except Stop as error:
        print("Problem:", error)
        return 2

    print("\nNow copy the whole 'Configuration file preview' box from Oracle,\n"
          "paste it here, and press Enter:\n")
    pasted = []
    while True:
        try:
            line = input()
        except EOFError:
            break
        pasted.append(line)
        if line.strip().lower().startswith("key_file"):
            break
    s = parse_oracle_settings("\n".join(pasted))
    problem = oracle_settings_problem(s)
    if problem:
        print(f"\nThat paste is not complete: {problem}. "
              "Copy the whole box and run setup again.")
        return 2
    if fingerprint_of(key) != s["fingerprint"]:
        print("\nThe key file and the pasted settings do not belong together.\n"
              "In Oracle, delete that API key, add a new one, download its "
              "private key, and run setup again.")
        return 2
    OCI_CONFIG.write_text(
        "[DEFAULT]\n"
        f"user={s['user']}\nfingerprint={s['fingerprint']}\n"
        f"tenancy={s['tenancy']}\nregion={s['region']}\n"
        f"key_file={API_KEY_FILE}\n", encoding="utf-8")
    OCI_CONFIG.chmod(0o600)
    print(f"\nSaved in {OCI_CONFIG}. The key and the settings match.")
    return 0


def default_ssh_key():
    ssh = Path.home() / ".ssh"
    for name in ("oracle_server.pub", "id_ed25519.pub", "id_rsa.pub"):
        if (ssh / name).exists():
            return f"~/.ssh/{name}"
    return "~/.ssh/oracle_server.pub"


def setup(key_path=None):
    code = setup_oracle_key(key_path)
    if code != 0:
        return code
    if SETTINGS_FILE.exists():
        print(f"\n{SETTINGS_FILE.name} exists already. Keeping it "
              "(open it in an editor to change your choices).")
    else:
        print("\nThree questions. Press Enter to accept the answer in [brackets].")
        name = ask("A name for the server", "my-server")
        network = ask("The name of the network you made with the VCN Wizard", "my-net")
        ssh_key = ask("Your SSH public key file", default_ssh_key())
        SETTINGS_FILE.write_text(SETTINGS_TEMPLATE.format(
            name=name, network=network, ssh_key=ssh_key, cores=FREE_CORES,
            memory=FREE_MEMORY_GB, free_cores=FREE_CORES,
            free_memory=FREE_MEMORY_GB), encoding="utf-8")
        SETTINGS_FILE.chmod(0o600)
        print(f"Saved your choices in {SETTINGS_FILE.name}.")
    print("\nNext:  python3 get_server.py check")
    return 0


def is_running():
    if fcntl is None:
        return False
    lock = take_lock()
    if lock is None:
        return True
    lock.close()
    return False


def start():
    if fcntl is None:
        print("Background mode is for Linux and macOS. On Windows, keep a window "
              "open and use:  python get_server.py run")
        return 1
    if is_running():
        print("It is already running. See:  python3 get_server.py status")
        return 0
    try:
        settings, _ = load_everything()
        read_ssh_key(settings)
    except Stop as error:
        print("Problem:", error)
        return 2
    subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "run"],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True,
                     cwd=str(HERE))
    time.sleep(1.5)
    if not is_running():
        print(f"It stopped right away. See the end of {LOG_FILE.name}, or run "
              "it in this window to watch:  python3 get_server.py run")
        return 1
    print("Started in the background. You can close this window.\n"
          "  See how it is going:  python3 get_server.py status\n"
          "  Stop it:              python3 get_server.py stop\n"
          "It pauses while the computer sleeps. After a restart of the computer, "
          "start it again.")
    return 0


def status():
    print("Running: " + ("yes" if is_running() else "no"))
    try:
        lines = LOG_FILE.read_text(encoding="utf-8").splitlines()
    except OSError:
        lines = []
    tries = sum(1 for line in lines if "  Try " in line)
    print(f"Tries so far: {tries}")
    if lines:
        print("Last lines of the log:")
        for line in lines[-8:]:
            print("  " + line)
    return 0


def stop():
    if not is_running():
        print("It is not running.")
        return 0
    try:
        pid = int(PID_FILE.read_text(encoding="utf-8").strip())
        os.kill(pid, signal.SIGTERM)
    except (OSError, ValueError):
        print("Could not find the running copy. Close it from your system's "
              "process list (look for get_server.py).")
        return 1
    for _ in range(20):
        if not is_running():
            print("Stopped.")
            return 0
        time.sleep(0.25)
    print("Asked it to stop. Check again with:  python3 get_server.py status")
    return 0


COMMANDS = {"setup": setup, "check": check, "start": start, "status": status,
            "stop": stop, "run": run}


def main(argv):
    if len(argv) == 3 and argv[1] == "setup":
        return setup(argv[2])
    if len(argv) != 2 or argv[1] not in COMMANDS:
        print(__doc__)
        return 1
    return COMMANDS[argv[1]]()


if __name__ == "__main__":
    sys.exit(main(sys.argv))
