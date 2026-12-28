"""Official Valorant assets manager with local disk cache (valorant-api.com)."""
from __future__ import annotations

import json
import os
import re
import ssl
import urllib.request
from typing import Any, Dict, Optional


ROLE_RU = {
    "Duelist": "Дуэлянт",
    "Sentinel": "Страж",
    "Controller": "Специалист",
    "Initiator": "Зачинщик",
}

DEFAULT_AGENT_ROLES = {
    "jett": "Дуэлянт", "iso": "Дуэлянт", "reyna": "Дуэлянт", "raze": "Дуэлянт",
    "phoenix": "Дуэлянт", "neon": "Дуэлянт", "yoru": "Дуэлянт", "waylay": "Дуэлянт",
    "sage": "Страж", "cypher": "Страж", "killjoy": "Страж", "chamber": "Страж",
    "deadlock": "Страж", "vyse": "Страж", "veto": "Страж",
    "omen": "Специалист", "brimstone": "Специалист", "viper": "Специалист",
    "astra": "Специалист", "harbor": "Специалист", "clove": "Специалист",
    "sova": "Зачинщик", "breach": "Зачинщик", "skye": "Зачинщик",
    "kayo": "Зачинщик", "fade": "Зачинщик", "gekko": "Зачинщик", "tejo": "Зачинщик",
}


def slugify(name: str) -> str:
    s = (name or "").strip().lower()
    s = s.replace("/", "").replace(" ", "_")
    s = re.sub(r"[^a-z0-9_]+", "", s)
    return s or "unknown"


def _ssl_ctx() -> ssl.SSLContext:
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


class ValorantAssetManager:
    def __init__(self, static_dir: str):
        self.static_dir = os.path.abspath(static_dir)
        self.assets_dir = os.path.join(self.static_dir, "assets")
        self.manifest_path = os.path.join(self.assets_dir, "manifest.json")
        self.manifest: Dict[str, Any] = self._load_manifest()

    def _load_manifest(self) -> Dict[str, Any]:
        if os.path.isfile(self.manifest_path):
            try:
                with open(self.manifest_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if isinstance(data, dict):
                        return data
            except Exception:
                pass
        return {"agents": {}, "maps": {}, "weapons": {}, "ranks": {}}

    def get_agent_assets(self, name: str) -> Dict[str, str]:
        sl = slugify(name)
        meta = (self.manifest.get("agents") or {}).get(sl) or {}
        icon_rel = f"assets/agents/{sl}_icon.png"
        port_rel = f"assets/agents/{sl}_portrait.png"
        icon_url = f"/{icon_rel}" if os.path.isfile(os.path.join(self.static_dir, icon_rel)) else ""
        port_url = f"/{port_rel}" if os.path.isfile(os.path.join(self.static_dir, port_rel)) else icon_url
        role = meta.get("role_ru") or DEFAULT_AGENT_ROLES.get(sl, "Агент")
        return {
            "icon": icon_url,
            "portrait": port_url,
            "role": role,
        }

    def get_map_assets(self, name: str) -> Dict[str, str]:
        sl = slugify(name)
        splash_rel = f"assets/maps/{sl}_splash.png"
        splash_url = f"/{splash_rel}" if os.path.isfile(os.path.join(self.static_dir, splash_rel)) else ""
        return {"splash": splash_url}

    def get_weapon_assets(self, name: str) -> Dict[str, str]:
        sl = slugify(name)
        icon_rel = f"assets/weapons/{sl}.png"
        icon_url = f"/{icon_rel}" if os.path.isfile(os.path.join(self.static_dir, icon_rel)) else ""
        return {"icon": icon_url}

    def get_rank_icon(self, tier: Any) -> str:
        try:
            t = int(tier or 0)
        except (TypeError, ValueError):
            t = 0
        rel = f"assets/ranks/tier_{t}.png"
        return f"/{rel}" if os.path.isfile(os.path.join(self.static_dir, rel)) else ""

    def get_all_urls(self) -> Dict[str, Any]:
        return {
            "agents": {k: self.get_agent_assets(k) for k in (self.manifest.get("agents") or {})},
            "maps": {k: self.get_map_assets(k) for k in (self.manifest.get("maps") or {})},
            "weapons": {k: self.get_weapon_assets(k) for k in (self.manifest.get("weapons") or {})},
        }


def download_all_assets(static_dir: str) -> Dict[str, int]:
    """Pre-download and optimize official Valorant assets from valorant-api.com."""
    from PIL import Image
    import io

    ctx = _ssl_ctx()
    assets_dir = os.path.join(os.path.abspath(static_dir), "assets")
    for sub in ("agents", "maps", "weapons", "ranks"):
        os.makedirs(os.path.join(assets_dir, sub), exist_ok=True)

    def fetch_json(url: str) -> Any:
        req = urllib.request.Request(url, headers={"User-Agent": "ValorantTrackerPro/1.0"})
        with urllib.request.urlopen(req, timeout=20, context=ctx) as r:
            return json.loads(r.read().decode("utf-8"))

    def fetch_img_save(url: str, out_path: str, max_size: tuple[int, int]) -> bool:
        if not url:
            return False
        if os.path.isfile(out_path) and os.path.getsize(out_path) > 500:
            return True
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "ValorantTrackerPro/1.0"})
            with urllib.request.urlopen(req, timeout=20, context=ctx) as r:
                raw = r.read()
            im = Image.open(io.BytesIO(raw)).convert("RGBA")
            im.thumbnail(max_size, Image.Resampling.LANCZOS)
            im.save(out_path, format="PNG", optimize=True)
            return True
        except Exception:
            return False

    manifest: Dict[str, Any] = {"agents": {}, "maps": {}, "weapons": {}, "ranks": {}}
    counts = {"agents": 0, "maps": 0, "weapons": 0, "ranks": 0}

    # 1. Agents
    agents_data = fetch_json("https://valorant-api.com/v1/agents?isPlayableCharacter=true").get("data") or []
    for a in agents_data:
        name = str(a.get("displayName") or "").strip()
        if not name:
            continue
        sl = slugify(name)
        role_en = ((a.get("role") or {}).get("displayName")) or ""
        role_ru = ROLE_RU.get(role_en, DEFAULT_AGENT_ROLES.get(sl, "Агент"))
        ok1 = fetch_img_save(a.get("displayIcon") or "", os.path.join(assets_dir, "agents", f"{sl}_icon.png"), (96, 96))
        port_url = a.get("fullPortrait") or a.get("bustPortrait") or a.get("displayIcon") or ""
        fetch_img_save(port_url, os.path.join(assets_dir, "agents", f"{sl}_portrait.png"), (380, 380))
        manifest["agents"][sl] = {"name": name, "role_ru": role_ru}
        if ok1:
            counts["agents"] += 1

    # 2. Maps
    maps_data = fetch_json("https://valorant-api.com/v1/maps").get("data") or []
    for m in maps_data:
        name = str(m.get("displayName") or "").strip()
        if not name:
            continue
        sl = slugify(name)
        if sl in manifest["maps"]:
            continue
        splash = m.get("splash") or m.get("listViewIcon") or ""
        ok = fetch_img_save(splash, os.path.join(assets_dir, "maps", f"{sl}_splash.png"), (640, 360))
        manifest["maps"][sl] = {"name": name}
        if ok:
            counts["maps"] += 1

    # 3. Weapons
    weap_data = fetch_json("https://valorant-api.com/v1/weapons").get("data") or []
    for w in weap_data:
        name = str(w.get("displayName") or "").strip()
        if not name:
            continue
        sl = slugify(name)
        ok = fetch_img_save(w.get("displayIcon") or "", os.path.join(assets_dir, "weapons", f"{sl}.png"), (280, 120))
        manifest["weapons"][sl] = {"name": name}
        if ok:
            counts["weapons"] += 1

    # 4. Competitive Tiers (latest episode table)
    tiers_list = fetch_json("https://valorant-api.com/v1/competitivetiers").get("data") or []
    if tiers_list:
        latest_tiers = tiers_list[-1].get("tiers") or []
        for t in latest_tiers:
            tid = int(t.get("tier") or 0)
            icon_url = t.get("largeIcon") or t.get("smallIcon") or ""
            if icon_url:
                ok = fetch_img_save(icon_url, os.path.join(assets_dir, "ranks", f"tier_{tid}.png"), (96, 96))
                manifest["ranks"][str(tid)] = {"name": t.get("tierName") or ""}
                if ok:
                    counts["ranks"] += 1

    with open(os.path.join(assets_dir, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    return counts


if __name__ == "__main__":
    base = os.path.dirname(os.path.abspath(__file__))
    c = download_all_assets(os.path.join(base, "static"))
    print("Downloaded assets:", c)
