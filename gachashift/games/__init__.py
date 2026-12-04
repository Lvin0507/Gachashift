"""Game modules. Each returns a report.GameReport."""
from .arknights import Arknights
from .bluearchive import BlueArchive
from .custom import custom_class, custom_ids, names as custom_names
from .endfield import Endfield
from .genshin import Genshin
from .starrail import StarRail
from .wuthering import WutheringWaves
from .zzz import ZenlessZoneZero

# The default order. Blue Archive, ZZZ and Genshin go last: they may wait for their server's
# daily reset. Genshin is the slowest and least predictable, so a timeout there can't hold up
# the rest. The player can change the order on Home; ordered() applies it.
GAMES = [Endfield, Arknights, WutheringWaves, BlueArchive, ZenlessZoneZero, Genshin, StarRail]
GAMES_BY_ID = {g.id: g for g in GAMES}


def all_games(cfg):
    """Every game the config knows: the built-in ones, then the player's custom games. Their
    names are registered for the report on the way (they are only in the config)."""
    from ..i18n import CUSTOM_NAMES
    CUSTOM_NAMES.update(custom_names(cfg))
    return list(GAMES) + [custom_class(gid) for gid in custom_ids(cfg)]


def game_class(cfg, gid):
    """The class of one game, built-in or custom; None for an id the config doesn't have."""
    return next((g for g in all_games(cfg) if g.id == gid), None)


def ordered(cfg):
    """The games in the player's order (config "order"). Unknown ids are ignored, and games
    the saved order doesn't mention yet (added in a newer version, or a custom game just
    added) follow in default order."""
    games = all_games(cfg)
    by_id = {g.id: g for g in games}
    chosen = [gid for gid in dict.fromkeys(cfg.get("order") or []) if gid in by_id]
    return [by_id[gid] for gid in chosen] + [g for g in games if g.id not in chosen]


def move_to(cfg, gid, target):
    """Put a game where another one is (dragged onto it on Home); the rest shift along."""
    ids = [g.id for g in ordered(cfg)]
    if gid == target or gid not in ids or target not in ids:
        return
    j = ids.index(target)
    ids.remove(gid)
    ids.insert(j, gid)
    cfg["order"] = ids


def move(cfg, gid, step):
    """Move a game up (step -1) or down (+1) in the player's order."""
    ids = [g.id for g in ordered(cfg)]
    i = ids.index(gid)
    j = max(0, min(len(ids) - 1, i + step))
    ids.insert(j, ids.pop(i))
    cfg["order"] = ids
