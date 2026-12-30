"""Optional per-title editor detection (MIT). Unmapped titles stay generic."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

# GTA VI Xbox title id / SCID (Connected Storage).
GTA_VI_TITLE_ID = "2035456122"
GTA_VI_TITLE_ID_HEX = "7952987A"
GTA_VI_SCID = "00000000-0000-0000-0000-00007952987a"

# Borderlands 4 (console cloud).
BL4_TITLE_ID = "1928228122"
BL4_TITLE_ID_HEX = "72EE6D1A"
BL4_SCID = "00000000-0000-0000-0000-000072ee6d1a"

# Tony Hawk's Pro Skater 3 + 4.
THPS_34_TITLE_ID = "1877908426"
THPS_34_TITLE_ID_HEX = "6FEE9BCA"
THPS_34_SCID = "00000000-0000-0000-0000-00006fee9bca"

# Cyberpunk 2077 (Xbox / PC Xbox app). TitleId 0D42AD14.
CYBERPUNK_TITLE_ID = "222473492"
CYBERPUNK_TITLE_ID_HEX = "0D42AD14"
CYBERPUNK_SCID = "55350100-bbf9-410b-aa3a-f74c0d42ad14"

# Borderlands GOTY / Enhanced (Xbox). TitleId 366337421.
BL1_TITLE_ID = "366337421"
BL1_SCID = "a1ef0100-27e6-4992-89f2-b09415d5dd8d"

# Borderlands 2 (Xbox). TitleId 1204533074.
BL2_TITLE_ID = "1204533074"
BL2_SCID = "61140100-beed-4771-9804-3d6747cbb752"

# Dying Light 2: Stay Human (Xbox). TitleId 834001943.
DL2_TITLE_ID = "834001943"
DL2_SCID = "4e680100-3e7a-4046-af43-29f931b5dc17"

_SARC_RE = re.compile(r"^SARC\d{4}$", re.IGNORECASE)


def detect_editor(
    *,
    title_id: str | None = None,
    scid: str | None = None,
    title_name: str | None = None,
    display_name: str | None = None,
    container: str | None = None,
) -> str | None:
    """Return editor id when a download/slot is a known structured title, else None."""
    if _is_gta_vi(title_id=title_id, scid=scid, title_name=title_name):
        slot = (display_name or container or "").strip()
        if _SARC_RE.fullmatch(slot) or not slot:
            return "gta_vi"
        upper = slot.upper()
        if upper in {"PLAYER", "SETTINGSPROFILESETTINGS"}:
            return "gta_vi"
        return "gta_vi"
    if _is_bl4(title_id=title_id, scid=scid, title_name=title_name):
        return "bl4"
    if _is_thps_34(title_id=title_id, scid=scid, title_name=title_name):
        return "thps_34"
    if _is_cyberpunk(title_id=title_id, scid=scid, title_name=title_name):
        return "cyberpunk"
    if _is_dl2(title_id=title_id, scid=scid, title_name=title_name):
        return "dl2"
    if _is_bl1(title_id=title_id, scid=scid, title_name=title_name):
        return "bl1"
    if _is_bl2(title_id=title_id, scid=scid, title_name=title_name):
        return "bl2"
    if _is_tps(title_id=title_id, scid=scid, title_name=title_name):
        return "tps"
    if _is_aodk(title_id=title_id, scid=scid, title_name=title_name):
        return "aodk"
    if _is_bl3(title_id=title_id, scid=scid, title_name=title_name):
        return "bl3"
    if _is_ttwl(title_id=title_id, scid=scid, title_name=title_name):
        return "ttwl"
    return None


def annotate_saves_catalog(payload: dict[str, Any]) -> dict[str, Any]:
    """Attach editor id to a list_download_saves payload."""
    editor = detect_editor(
        title_id=str(payload.get("title_id") or "") or None,
        scid=str(payload.get("scid") or "") or None,
        title_name=str(payload.get("title_name") or "") or None,
    )
    out = dict(payload)
    out["editor"] = editor
    saves = []
    for save in payload.get("saves") or []:
        row = dict(save)
        row["editor"] = editor
        if editor == "gta_vi":
            display = str(save.get("display_name") or save.get("container") or "")
            row["gta_vi_story"] = bool(_SARC_RE.fullmatch(display.strip()))
        else:
            row["gta_vi_story"] = False
        if editor == "cyberpunk":
            from xsave_bridge.games.cyberpunk.workspace import slot_label

            display = str(save.get("display_name") or save.get("container") or save.get("file_name") or "")
            label = slot_label(display, str(save.get("file_name") or ""))
            row["cyberpunk_slot"] = bool(label and label not in {"Settings", "User file"})
            data = save.get("data") or {}
            path = data.get("path")
            if row["cyberpunk_slot"] and path:
                try:
                    from xsave_bridge.games.cyberpunk.workspace import peek_vasc

                    row["cyberpunk_slot"] = bool(peek_vasc(Path(path).read_bytes())["supported"])
                except Exception:
                    row["cyberpunk_slot"] = False
            if label:
                row["slot_label"] = label
                row["title"] = label
        else:
            row["cyberpunk_slot"] = False
        if editor == "bl1":
            data = save.get("data") or {}
            path = data.get("path")
            display = str(save.get("display_name") or save.get("container") or save.get("file_name") or "")
            if path and "profile" not in display.lower():
                try:
                    from xsave_bridge.games.bl1.wsg import character_summary

                    summary = character_summary(Path(path).read_bytes())
                    row["slot_label"] = summary["label"]
                    row["title"] = summary["label"]
                    row["subtitle"] = display or row.get("subtitle")
                    row["bl1_slot"] = True
                except Exception:
                    row["bl1_slot"] = False
            else:
                row["bl1_slot"] = "profile" in display.lower()
                if row["bl1_slot"]:
                    row["title"] = "Profile"
                    row["slot_label"] = "Profile"
        else:
            row["bl1_slot"] = False
        if editor == "bl2":
            data = save.get("data") or {}
            path = data.get("path")
            display = str(save.get("display_name") or save.get("container") or save.get("file_name") or "")
            lower = display.lower()
            if "bak" in lower:
                row["bl2_slot"] = False
            elif "profile" in lower:
                row["bl2_slot"] = True
                row["title"] = "Profile"
                row["slot_label"] = "Profile"
            else:
                short = display.replace("\\", "/").split("/")[-1]
                row["bl2_slot"] = short.lower().startswith("save")
                if row["bl2_slot"]:
                    row["slot_label"] = short
                    row["subtitle"] = display or row.get("subtitle")
        else:
            row["bl2_slot"] = False
        saves.append(row)
    out["saves"] = saves
    return out


def _norm_tid(title_id: str | None) -> str:
    tid = (title_id or "").strip().lstrip("0") or "0"
    return tid.upper()


def _scid_eq(scid: str | None, expected: str) -> bool:
    sc = (scid or "").strip().lower().replace("-", "")
    return bool(sc) and sc == expected.replace("-", "").lower()


def _is_gta_vi(
    *,
    title_id: str | None,
    scid: str | None,
    title_name: str | None,
) -> bool:
    tid = _norm_tid(title_id)
    if tid in {GTA_VI_TITLE_ID, GTA_VI_TITLE_ID_HEX, str(int(GTA_VI_TITLE_ID_HEX, 16))}:
        return True
    if _scid_eq(scid, GTA_VI_SCID):
        return True
    name = (title_name or "").lower()
    if "grand theft auto vi" in name or "grand theft auto 6" in name or name.strip() in {
        "gta vi",
        "gta 6",
        "gta6",
    }:
        return True
    return False


def _is_bl4(
    *,
    title_id: str | None,
    scid: str | None,
    title_name: str | None,
) -> bool:
    tid = _norm_tid(title_id)
    if tid in {BL4_TITLE_ID, BL4_TITLE_ID_HEX, str(int(BL4_TITLE_ID_HEX, 16))}:
        return True
    if _scid_eq(scid, BL4_SCID):
        return True
    name = (title_name or "").lower()
    return "borderlands 4" in name or name.strip() in {"bl4", "borderlands4"}


def _is_thps_34(
    *,
    title_id: str | None,
    scid: str | None,
    title_name: str | None,
) -> bool:
    tid = _norm_tid(title_id)
    if tid in {THPS_34_TITLE_ID, THPS_34_TITLE_ID_HEX, str(int(THPS_34_TITLE_ID_HEX, 16))}:
        return True
    if _scid_eq(scid, THPS_34_SCID):
        return True
    name = (title_name or "").lower()
    if "tony hawk" in name and ("3" in name and "4" in name):
        return True
    return False


def _is_cyberpunk(
    *,
    title_id: str | None,
    scid: str | None,
    title_name: str | None,
) -> bool:
    tid = _norm_tid(title_id)
    if tid in {
        CYBERPUNK_TITLE_ID,
        CYBERPUNK_TITLE_ID_HEX,
        CYBERPUNK_TITLE_ID_HEX.lstrip("0"),
        str(int(CYBERPUNK_TITLE_ID_HEX, 16)),
    }:
        return True
    if _scid_eq(scid, CYBERPUNK_SCID):
        return True
    name = (title_name or "").lower()
    return "cyberpunk 2077" in name or name.strip() in {"cyberpunk", "cyberpunk2077"}


def _is_bl1(
    *,
    title_id: str | None,
    scid: str | None,
    title_name: str | None,
) -> bool:
    tid = _norm_tid(title_id)
    if tid in {BL1_TITLE_ID, str(int(BL1_TITLE_ID))}:
        return True
    if _scid_eq(scid, BL1_SCID):
        return True
    name = (title_name or "").lower()
    if "borderlands 2" in name or "borderlands 3" in name or "borderlands 4" in name:
        return False
    if "pre-sequel" in name or "wonderlands" in name:
        return False
    return (
        "borderlands: game of the year" in name
        or "borderlands game of the year" in name
        or "borderlands goty" in name
        or name.strip() in {"borderlands", "bl1", "borderlands 1"}
    )


def _is_bl2(
    *,
    title_id: str | None,
    scid: str | None,
    title_name: str | None,
) -> bool:
    tid = _norm_tid(title_id)
    if tid in {BL2_TITLE_ID, str(int(BL2_TITLE_ID))}:
        return True
    if _scid_eq(scid, BL2_SCID):
        return True
    name = (title_name or "").lower()
    return name.strip() in {"borderlands 2", "bl2"} or name.startswith("borderlands 2")


def _is_dl2(*, title_id: str | None, scid: str | None, title_name: str | None) -> bool:
    tid = _norm_tid(title_id)
    if tid == DL2_TITLE_ID:
        return True
    if _scid_eq(scid, DL2_SCID):
        return True
    return "dying light 2" in (title_name or "").lower()


def _is_tps(*, title_id: str | None, scid: str | None, title_name: str | None) -> bool:
    tid = _norm_tid(title_id)
    if tid in {"1246613109"}:
        return True
    name = (title_name or "").lower()
    return "pre-sequel" in name or name.strip() in {"tps", "borderlands tps"}


def _is_aodk(*, title_id: str | None, scid: str | None, title_name: str | None) -> bool:
    tid = _norm_tid(title_id)
    if tid in {"1807962365"}:
        return True
    name = (title_name or "").lower()
    return "dragon keep" in name or "aodk" in name


def _is_bl3(*, title_id: str | None, scid: str | None, title_name: str | None) -> bool:
    tid = _norm_tid(title_id)
    if tid in {"756981192"}:
        return True
    name = (title_name or "").lower()
    return "borderlands 3" in name or name.strip() in {"bl3"}


def _is_ttwl(*, title_id: str | None, scid: str | None, title_name: str | None) -> bool:
    tid = _norm_tid(title_id)
    if tid in {"1750701033"}:
        return True
    name = (title_name or "").lower()
    return "wonderlands" in name and "dragon keep" not in name
