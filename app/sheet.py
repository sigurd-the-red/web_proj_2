"""Character-sheet rules: dot groups, point budgets and editor data for the builder."""

from flask_login import current_user

ATTRIBUTE_GROUPS = {
    "physical": ["strength", "dexterity", "stamina"],
    "social": ["charisma", "manipulation", "appearance"],
    "mental": ["perception", "intelligence", "wits"],
}
ABILITY_GROUPS = {
    "Dawn": ["archery", "brawl", "martial-arts", "thrown", "melee"],
    "Zenith": ["endurance", "performance", "presence", "resistance", "survival"],
    "Twilight": ["craft", "investigation", "lore", "medicine", "occult"],
    "Night": ["athletics", "awareness", "dodge", "larceny", "stealth"],
    "Eclipse": ["bureaucracy", "linguistics", "ride", "sail", "socialize"],
}
ALL_ABILITIES = [ability for group in ABILITY_GROUPS.values() for ability in group]
VIRTUES = ["compassion", "conviction", "temperance", "valor"]


def _int_value(formdata, key, default, minimum, maximum, errors):
    raw = formdata.get(key, str(default))
    try:
        value = int(raw)
    except (TypeError, ValueError):
        errors.append(f"{key.replace('-', ' ').title()} must be a whole number.")
        return default
    if not minimum <= value <= maximum:
        errors.append(f"{key.replace('-', ' ').title()} must be between {minimum} and {maximum}.")
        return max(minimum, min(maximum, value))
    return value


def collect_character_sheet(formdata, caste):
    """Read the dynamic dot fields and enforce the supplied builder's point budgets."""
    errors = []
    priorities = {}
    attributes = {}
    abilities = {}
    specialties = {}
    virtues = {}

    for category in ATTRIBUTE_GROUPS:
        key = f"{category}-priority"
        priorities[category] = _int_value(formdata, key, 0, 0, 8, errors)
        if priorities[category] not in (4, 6, 8):
            errors.append(f"Choose a {category} priority of 8, 6, or 4 points.")
        spent = 0
        for attribute in ATTRIBUTE_GROUPS[category]:
            value = _int_value(formdata, attribute, 1, 1, 5, errors)
            attributes[attribute] = value
            spent += value - 1
        if spent > priorities[category]:
            errors.append(
                f"{category.title()} Attributes spend {spent} points, exceeding the {priorities[category]}-point priority."
            )

    if len(set(priorities.values())) != 3 or any(value == 0 for value in priorities.values()):
        errors.append("Physical, Social, and Mental priorities must be 8, 6, and 4, each used once.")

    favored = ABILITY_GROUPS.get(caste, [])
    ability_spent = 0
    for ability in ALL_ABILITIES:
        minimum = 1 if ability in favored else 0
        value = _int_value(formdata, ability, minimum, 0, 5, errors)
        if value < minimum:
            errors.append(f"{ability.replace('-', ' ').title()} is favored by {caste} and starts at 1 dot.")
            value = minimum
        abilities[ability] = value
        ability_spent += value - minimum
        specialty = (formdata.get(f"{ability}-specialty", "") or "").strip()
        if specialty:
            specialties[ability] = specialty[:80]
    if ability_spent > 20:
        errors.append(f"Abilities spend {ability_spent} points; the maximum is 20.")

    for virtue in VIRTUES:
        virtues[virtue] = _int_value(formdata, virtue, 1, 1, 5, errors)

    core = {
        "willpower": _int_value(formdata, "willpower", 5, 1, 10, errors),
        "essence": _int_value(formdata, "essence", 2, 1, 5, errors),
    }
    sheet = {
        "priorities": priorities,
        "attributes": attributes,
        "abilities": abilities,
        "specialties": specialties,
        "virtues": virtues,
        "core": core,
        "personal_motes": (formdata.get("personal_motes", formdata.get("personal-motes", "")) or "")[:40],
        "peripheral_motes": (formdata.get("peripheral_motes", formdata.get("peripheral-motes", "")) or "")[:40],
        "backgrounds": (formdata.get("backgrounds", "") or "")[:4000],
    }
    return sheet, errors


def editor_data_from_character(character):
    if character is None:
        return {}
    data = dict(character.sheet or {})
    data.update(
        {
            "name": character.name,
            "player_name": current_user.username,
            "caste": character.caste,
            "concept": character.concept,
            "nature": character.nature,
            "anima": character.anima,
        }
    )
    return data


def editor_data_from_form(formdata):
    """Preserve submitted values if server-side character validation fails."""
    caste = formdata.get("caste", "Dawn")
    sheet, _ = collect_character_sheet(formdata, caste)
    data = dict(sheet)
    data.update(
        {
            "name": formdata.get("name", ""),
            "player_name": current_user.username,
            "caste": caste,
            "concept": formdata.get("concept", ""),
            "nature": formdata.get("nature", ""),
            "anima": formdata.get("anima", ""),
        }
    )
    return data
