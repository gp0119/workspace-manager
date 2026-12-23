from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass
from typing import Mapping, Optional

from workspace_manager.cache import atomic_write_json, get_data_dir

_CF_LIB = None
_CF_INIT_FAILED = False
_K_CF_STRING_ENCODING_UTF8 = 0x08000100


def _get_cf():
    global _CF_LIB, _CF_INIT_FAILED
    if _CF_LIB is not None:
        return _CF_LIB
    if _CF_INIT_FAILED:
        return None
    try:
        import ctypes

        cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
        cf.CFStringCreateWithCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32]
        cf.CFStringCreateWithCString.restype = ctypes.c_void_p
        cf.CFStringCreateMutableCopy.argtypes = [ctypes.c_void_p, ctypes.c_long, ctypes.c_void_p]
        cf.CFStringCreateMutableCopy.restype = ctypes.c_void_p
        cf.CFStringTransform.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_bool]
        cf.CFStringTransform.restype = ctypes.c_bool
        cf.CFStringGetCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32]
        cf.CFStringGetCString.restype = ctypes.c_bool
        cf.CFRelease.argtypes = [ctypes.c_void_p]
        _CF_LIB = cf
        return cf
    except Exception:
        _CF_INIT_FAILED = True
        return None


def text_to_pinyin_tokens(text: str) -> str:
    """Convert Chinese/mixed text into searchable pinyin + initials tokens using macOS ICU.

    Example: '官网重构 H5' -> 'guan wang zhong gou h5 guanwangzhonggouh5 gwzgh'
    """
    cleaned = text.strip()
    if not cleaned:
        return ""
    # Only run CoreFoundation transform if text contains non-ASCII characters
    if all(ord(ch) < 128 for ch in cleaned):
        return ""

    cf = _get_cf()
    if cf is None:
        return ""

    import ctypes

    s_ref = cf.CFStringCreateWithCString(None, cleaned.encode("utf-8"), _K_CF_STRING_ENCODING_UTF8)
    if not s_ref:
        return ""
    m_ref = cf.CFStringCreateMutableCopy(None, 0, s_ref)
    t_ref = cf.CFStringCreateWithCString(None, b"Any-Latin; Latin-ASCII", _K_CF_STRING_ENCODING_UTF8)
    try:
        cf.CFStringTransform(m_ref, None, t_ref, False)
        buf = ctypes.create_string_buffer(max(256, len(cleaned) * 16))
        if not cf.CFStringGetCString(m_ref, buf, len(buf), _K_CF_STRING_ENCODING_UTF8):
            return ""
        latin = buf.value.decode("utf-8", errors="ignore").lower()
    finally:
        if t_ref:
            cf.CFRelease(t_ref)
        if m_ref:
            cf.CFRelease(m_ref)
        cf.CFRelease(s_ref)

    words = [w for w in re.split(r"[^a-z0-9]+", latin) if w]
    if not words:
        return ""

    tokens: list[str] = []
    seen: set[str] = set()

    def _add(tok: str) -> None:
        if tok and tok not in seen:
            seen.add(tok)
            tokens.append(tok)

    for w in words:
        _add(w)
    _add("".join(words))
    initials = "".join(w[0] for w in words if w[0].isalnum())
    _add(initials)
    return " ".join(tokens)


@dataclass
class ProjectMeta:
    alias: str = ""
    group: str = ""
    tags: str = ""
    pinned: bool = False
    pinyin: str = ""

    def is_empty(self) -> bool:
        return not (self.alias or self.group or self.tags or self.pinned)

    def to_dict(self) -> dict[str, object]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> "ProjectMeta":
        return cls(
            alias=str(data.get("alias", "")).strip(),
            group=str(data.get("group", "")).strip(),
            tags=str(data.get("tags", "")).strip(),
            pinned=bool(data.get("pinned", False)),
            pinyin=str(data.get("pinyin", "")).strip(),
        )


def get_project_meta_path() -> str:
    return os.path.join(get_data_dir(), "project_meta.json")


def _norm_key(project_path: str) -> str:
    expanded = os.path.expanduser(project_path.strip())
    return os.path.realpath(expanded) if os.path.exists(expanded) else expanded


def load_project_meta_map() -> dict[str, ProjectMeta]:
    path = get_project_meta_path()
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as fh:
            raw = json.load(fh)
        if not isinstance(raw, dict):
            return {}
        return {
            str(k): ProjectMeta.from_dict(v)
            for k, v in raw.items()
            if isinstance(v, dict)
        }
    except Exception:
        return {}


def save_project_meta_map(meta_map: Mapping[str, ProjectMeta]) -> None:
    payload = {k: v.to_dict() for k, v in meta_map.items() if not v.is_empty()}
    atomic_write_json(get_project_meta_path(), payload)


def get_project_meta(
    project_path: str,
    meta_map: Optional[Mapping[str, ProjectMeta]] = None,
) -> ProjectMeta:
    source = load_project_meta_map() if meta_map is None else meta_map
    norm = _norm_key(project_path)
    return source.get(norm) or source.get(project_path) or ProjectMeta()


def upsert_project_meta(
    project_path: str,
    alias: str = "",
    group: str = "",
    tags: str = "",
    pinned: bool = False,
) -> tuple[ProjectMeta, dict[str, ProjectMeta]]:
    meta_map = load_project_meta_map()
    key = _norm_key(project_path)
    cleaned_alias = alias.strip()
    cleaned_group = group.strip()
    cleaned_tags = tags.strip()

    pinyin_parts = [
        text_to_pinyin_tokens(cleaned_alias),
        text_to_pinyin_tokens(cleaned_group),
    ]
    pinyin_str = " ".join(p for p in pinyin_parts if p).strip()

    meta = ProjectMeta(
        alias=cleaned_alias,
        group=cleaned_group,
        tags=cleaned_tags,
        pinned=bool(pinned),
        pinyin=pinyin_str,
    )
    if meta.is_empty():
        meta_map.pop(key, None)
        meta_map.pop(project_path, None)
    else:
        meta_map[key] = meta

    save_project_meta_map(meta_map)
    return meta, meta_map


def delete_project_meta(project_path: str) -> dict[str, ProjectMeta]:
    meta_map = load_project_meta_map()
    key = _norm_key(project_path)
    meta_map.pop(key, None)
    meta_map.pop(project_path, None)
    save_project_meta_map(meta_map)
    return meta_map


def list_all_groups(meta_map: Optional[Mapping[str, ProjectMeta]] = None) -> list[str]:
    source = load_project_meta_map() if meta_map is None else meta_map
    groups = sorted({m.group for m in source.values() if m.group}, key=str.lower)
    return groups
