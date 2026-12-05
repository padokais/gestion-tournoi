def is_int(value: object) -> bool:
    """True uniquement pour les int purs, pas pour bool (bool est sous-classe de int)."""
    return isinstance(value, int) and not isinstance(value, bool)
