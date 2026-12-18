import json, random, subprocess
from pathlib import Path
from flask import Flask, jsonify, request, send_from_directory

app = Flask(__name__, static_folder="www")
DATA_DIR = Path(__file__).parent / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
CARDS_FILE = DATA_DIR / "cards.json"
ROUTERS_FILE = DATA_DIR / "routers.json"

for f in (CARDS_FILE, ROUTERS_FILE):
    if not f.exists():
        f.write_text("[]", encoding="utf-8")

SAFE_COMMANDS = {
    "sys_resource": "/system resource print",
    "sys_health": "/system health print",
    "sys_clock": "/system clock print",
    "sys_identity": "/system identity print",
    "interfaces": "/interface print terse",
    "ip_addr": "/ip address print",
    "routes": "/ip route print terse",
    "ppp_active": "/ppp active print",
    "ppp_secrets": "/ppp secret print count-only",
    "hotspot_active": "/ip hotspot active print",
    "hotspot_users_count": "/ip hotspot user print count-only",
    "hotspot_profiles": "/ip hotspot profile print",
    "hotspot_cookies": "/ip hotspot cookie print count-only",
    "dhcp_leases": "/ip dhcp-server lease print terse",
    "fw_filter": "/ip firewall filter print count-only",
    "fw_nat": "/ip firewall nat print terse",
    "fw_raw": "/ip firewall raw print terse",
    "addr_lists": "/ip firewall address-list print count-only",
    "queues_simple": "/queue simple print terse",
    "scheduler": "/system scheduler print",
    "scripts": "/system script print brief",
    "netwatch": "/tool netwatch print",
    "clean_expired_hotspot": (
        ":foreach u in=[/ip hotspot user find where limit-uptime>0] do={"
        ":local used [/ip hotspot user get $u uptime];"
        ":local lim [/ip hotspot user get $u limit-uptime];"
        ":if ($used >= $lim) do={"
        ":local uname [/ip hotspot user get $u name];"
        "/ip hotspot active remove [find user=$uname];"
        "/ip hotspot user remove $u}}"
    ),
    "clean_stale_dhcp": "/ip dhcp-server lease remove [find status=waiting]; /ip dhcp-server lease remove [find status=offered]",
    "backup_now": "/system backup save name=netmaster-auto",
    "export_rsc": "/export file=netmaster-export"
}

def load_json(p):
    return json.loads(p.read_text(encoding="utf-8"))

def save_json(p, obj):
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")

def run_ssh(host, user, port, cmd_str, password=""):
    base = [
        "-o", "StrictHostKeyChecking=no",
        "-o", "UserKnownHostsFile=/dev/null",
        "-o", "ConnectTimeout=5",
        "-p", str(int(port)),
        f"{user}@{host}",
        cmd_str
    ]
    if password:
        cmd = ["sshpass", "-p", password, "ssh"] + base
    else:
        cmd = ["ssh", "-o", "BatchMode=yes"] + base
    return subprocess.check_output(cmd, stderr=subprocess.STDOUT, timeout=15, text=True)

@app.get("/")
def index():
    return send_from_directory("www", "index.html")

@app.get("/api/commands")
def list_commands():
    return jsonify(sorted(SAFE_COMMANDS.keys()))

@app.get("/api/routers")
def get_routers():
    return jsonify(load_json(ROUTERS_FILE))

@app.post("/api/routers")
def add_router():
    b = request.get_json(force=True) or {}
    routers = load_json(ROUTERS_FILE)
    item = {
        "id": len(routers) + 1,
        "name": b.get("name", "Router"),
        "host": b.get("host", "192.168.88.1"),
        "user": b.get("user", "admin"),
        "port": int(b.get("port", 22))
    }
    routers.append(item)
    save_json(ROUTERS_FILE, routers)
    return jsonify({"ok": True, "router": item})

@app.post("/api/router/exec")
def router_exec():
    b = request.get_json(force=True) or {}
    key = b.get("command_key")
    if key not in SAFE_COMMANDS:
        return jsonify({"ok": False, "error": "أمر غير مسموح"}), 400
    try:
        out = run_ssh(
            b.get("host", "192.168.88.1"),
            b.get("user", "admin"),
            b.get("port", 22),
            SAFE_COMMANDS[key],
            b.get("password", "")
        )
        return jsonify({"ok": True, "command_key": key, "output": out})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500

@app.get("/api/cards")
def get_cards():
    return jsonify(load_json(CARDS_FILE))

@app.post("/api/cards/generate")
def generate_cards():
    b = request.get_json(force=True) or {}
    price = int(b.get("price", 100))
    profile = b.get("profile", f"tier_{price}")
    count = min(max(int(b.get("count", 10)), 1), 200)
    length = min(max(int(b.get("length", 8)), 5), 14)

    cards = load_json(CARDS_FILE)
    existing = {c["code"] for c in cards}
    created = []
    while len(created) < count:
        code = "".join(random.choice("0123456789") for _ in range(length))
        if code in existing:
            continue
        existing.add(code)
        rec = {"code": code, "price": price, "profile": profile, "status": "unused"}
        cards.append(rec)
        created.append(rec)
    save_json(CARDS_FILE, cards)
    return jsonify({"ok": True, "created": created, "total": len(cards)})

@app.post("/api/cards/delete-used")
def delete_used_cards():
    cards = load_json(CARDS_FILE)
    kept = [c for c in cards if c.get("status") != "used"]
    removed = len(cards) - len(kept)
    save_json(CARDS_FILE, kept)
    return jsonify({"ok": True, "removed": removed, "remaining": len(kept)})

@app.post("/api/cards/toggle")
def toggle_card():
    b = request.get_json(force=True) or {}
    code = b.get("code")
    cards = load_json(CARDS_FILE)
    for c in cards:
        if c["code"] == code:
            c["status"] = "used" if c["status"] == "unused" else "unused"
            save_json(CARDS_FILE, cards)
            return jsonify({"ok": True, "card": c})
    return jsonify({"ok": False, "error": "الكرت غير موجود"}), 404

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5060)
