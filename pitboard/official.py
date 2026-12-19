"""Map an official 5.0.0 TelemetryStreamResponse onto the dashboard model.

Paths follow sc.game.telemetry.v1 and the SDK field catalog: Availability
toggles read .active, ifcs_coupled is inverted for Decoupled, shield faces
are Front/Back/Left/Right, and uec_balance is the wallet, not a vital.
"""

from __future__ import annotations

from pitboard.normalize import (
    CHARACTER_SPECS,
    SHIP_SPECS,
    _as_ratio,
    _blank,
    _format_metric,
    _tone,
)

ANNUNCIATOR_KEYS = ("pwr", "wpn", "thr", "shld", "cool", "qdrv", "radr", "prox", "hit", "misl")
POWER_GROUPS = (
    ("powerplants", "Powerplants"),
    ("engines", "Engines"),
    ("weapons", "Weapons"),
    ("coolers", "Coolers"),
    ("life_support", "Life support"),
    ("gravity_generators", "Gravity generators"),
    ("sensors", "Sensors"),
    ("shield_generators", "Shield generators"),
    ("shield_emitters", "Shield emitters"),
)
FACE_ORDER = ("front", "rear", "left", "right")
INTOX_LABELS = ("Sober", "Mild", "Intoxicated", "Overdosed")
LOCOMOTION = {
    "ACTOR_LOCOMOTION_STATE_ON_FOOT": ("on_foot", "On foot"),
    "ACTOR_LOCOMOTION_STATE_EVA": ("eva", "EVA"),
    "ACTOR_LOCOMOTION_STATE_SEATED": ("seated", "Seated"),
}
CREW_ROLE = {
    "ACTOR_CREW_ROLE_PILOT": "Pilot",
    "ACTOR_CREW_ROLE_GUNNER": "Gunner",
    "ACTOR_CREW_ROLE_CREW": "Crew",
}
OPERATOR_MODE = {
    "ACTOR_OPERATOR_MODE_INACTIVE": "Inactive",
    "ACTOR_OPERATOR_MODE_FLIGHT": "Flight",
    "ACTOR_OPERATOR_MODE_COMBAT": "Combat",
    "ACTOR_OPERATOR_MODE_TURRET": "Turret",
    "ACTOR_OPERATOR_MODE_MISSILE": "Missile",
    "ACTOR_OPERATOR_MODE_SCANNING": "Scanning",
    "ACTOR_OPERATOR_MODE_MINING": "Mining",
    "ACTOR_OPERATOR_MODE_QUANTUM_NAVIGATION": "Quantum navigation",
    "ACTOR_OPERATOR_MODE_REFUEL": "Refuel",
    "ACTOR_OPERATOR_MODE_SALVAGE": "Salvage",
}
MASTER_MODE = {
    "VEHICLE_MASTER_MODE_UNSPECIFIED": "SMP",
    "VEHICLE_MASTER_MODE_NAVIGATION": "NAV",
    "VEHICLE_MASTER_MODE_SCM": "SCM",
    "VEHICLE_MASTER_MODE_STEALTH": "Stealth",
}
QT_STATE = {
    "QUANTUM_TRAVEL_STATE_OFF": "Off",
    "QUANTUM_TRAVEL_STATE_IDLE": "Idle",
    "QUANTUM_TRAVEL_STATE_ALIGNING": "Aligning",
    "QUANTUM_TRAVEL_STATE_TRAVELING": "Traveling",
    "QUANTUM_TRAVEL_STATE_COOLDOWN": "Cooldown",
}
EVENT_LABELS = {
    "GAME_EVENT_TYPE_ACTOR_SPAWN": "Spawned",
    "GAME_EVENT_TYPE_ACTOR_DEAD": "Died",
    "GAME_EVENT_TYPE_ACTOR_ENTER_SEAT": "Entered seat",
    "GAME_EVENT_TYPE_ACTOR_LEAVE_SEAT": "Left seat",
    "GAME_EVENT_TYPE_ACTOR_RESPAWN": "Respawned",
    "GAME_EVENT_TYPE_ACTOR_DOWNED": "Downed",
}
DEPLOYED = {
    "VEHICLE_COMPONENT_DEPLOYMENT_STATE_DEPLOYED": True,
    "VEHICLE_COMPONENT_DEPLOYMENT_STATE_DEPLOYING": True,
    "VEHICLE_COMPONENT_DEPLOYMENT_STATE_RETRACTED": False,
    "VEHICLE_COMPONENT_DEPLOYMENT_STATE_RETRACTING": False,
}


def looks_official(raw: dict) -> bool:
    if not isinstance(raw, dict):
        return False
    if "header" in raw and any(key in raw for key in ("actor", "game", "vehicle", "weapons")):
        return True
    vehicle = raw.get("vehicle")
    if isinstance(vehicle, dict) and isinstance(vehicle.get("state"), dict):
        return True
    actor = raw.get("actor")
    return isinstance(actor, dict) and ("vitals" in actor or "state" in actor or "environment" in actor)


def _dig(node, *parts):
    current = node
    for part in parts:
        if not isinstance(current, dict) or part not in current:
            return None
        current = current[part]
    return current


def _num(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _text(value) -> str | None:
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _availability_active(node) -> bool | None:
    if not isinstance(node, dict) or "active" not in node:
        return None
    return bool(node.get("active"))


def _gauge_ratio(node) -> tuple[float | None, float | None]:
    if not isinstance(node, dict):
        number = _num(node)
        return number, _as_ratio(number) if number is not None else None
    current = _num(node.get("current"))
    maximum = _num(node.get("max"))
    if current is None:
        return None, None
    if maximum and maximum > 0:
        ratio = max(0.0, min(1.0, current / maximum))
        return current, ratio
    return current, _as_ratio(current)


def _metric(spec, value, path: str, *, ratio: float | None = None) -> dict:
    formatted = _format_metric(spec, value, path)
    if ratio is not None:
        formatted["ratio"] = ratio
        if spec.kind == "ratio":
            formatted["display"] = f"{round(ratio * 100)}%"
            formatted["bar"] = spec.bar
            formatted["tone"] = _tone(spec.kind, ratio, value, spec.key)
    return formatted


def _spec(specs, key: str):
    return next(item for item in specs if item.key == key)


def _blank_metrics(specs) -> dict:
    return {spec.key: _blank(spec) for spec in specs}


def _location_name(node) -> str | None:
    if isinstance(node, dict):
        return _text(node.get("display_name")) or _text(node.get("id"))
    return _text(node)


def _hierarchy_label(location) -> str | None:
    if not isinstance(location, dict):
        return None
    names = []
    for item in location.get("hierarchy") or []:
        label = _location_name(item)
        if label:
            names.append(label)
    if names:
        return " · ".join(names[-2:] if len(names) > 1 else names)
    return None


def _deployed(value) -> bool | None:
    if isinstance(value, str):
        return DEPLOYED.get(value)
    if isinstance(value, bool):
        return value
    return None


def _enum_short(value, table: dict, fallback: str | None = None) -> str | None:
    if not isinstance(value, str) or not value or value.endswith("_UNSPECIFIED"):
        return fallback
    return table.get(value, value.replace("_", " ").title())


def _annunciator_tone(state: str | None) -> str:
    if not state or state.endswith("UNSPECIFIED") or state.endswith("_OFF"):
        return "off"
    if state.endswith("NOMINAL"):
        return "nominal"
    if "MAJOR" in state:
        return "major"
    if "MINOR" in state:
        return "minor"
    return "off"


def _format_eta(seconds) -> str | None:
    number = _num(seconds)
    if number is None:
        return None
    total = max(0, int(number + 0.999))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def _format_distance(meters) -> str | None:
    number = _num(meters)
    if number is None:
        return None
    value = max(0.0, number)
    if value < 1000:
        return f"{value:.0f} m"
    if value < 1_000_000:
        return f"{value / 1000:.1f} km"
    if value < 1_000_000_000:
        return f"{value / 1_000_000:.2f} Mm"
    return f"{value / 1_000_000_000:.2f} Gm"


def extract_official_events(frame: dict) -> list[dict]:
    found = []
    events = _dig(frame, "events", "events")
    if not isinstance(events, list):
        events = frame.get("events") if isinstance(frame.get("events"), list) else []
    stamp = _dig(frame, "header", "game_time_unix_ms")
    for item in events:
        if not isinstance(item, dict):
            continue
        kind = item.get("type")
        if not isinstance(kind, str) or kind.endswith("UNSPECIFIED"):
            continue
        found.append(
            {
                "name": EVENT_LABELS.get(kind, kind.replace("GAME_EVENT_TYPE_", "").replace("_", " ").title()),
                "detail": kind,
                "at": int(stamp) if isinstance(stamp, (int, float)) else None,
            }
        )
    return found[-20:]


def normalize_official(raw: dict, *, events: list | None = None) -> dict:
    root = raw or {}
    actor = root.get("actor") if isinstance(root.get("actor"), dict) else {}
    vitals = actor.get("vitals") if isinstance(actor.get("vitals"), dict) else {}
    state = actor.get("state") if isinstance(actor.get("state"), dict) else {}
    environment = actor.get("environment") if isinstance(actor.get("environment"), dict) else {}
    location = state.get("location") if isinstance(state.get("location"), dict) else {}
    vehicle_frame = root.get("vehicle") if isinstance(root.get("vehicle"), dict) else {}
    vehicle = vehicle_frame.get("state") if isinstance(vehicle_frame.get("state"), dict) else {}
    flight = vehicle.get("flight") if isinstance(vehicle.get("flight"), dict) else {}
    flight_state = flight.get("state") if isinstance(flight.get("state"), dict) else {}
    settings = flight.get("settings") if isinstance(flight.get("settings"), dict) else {}
    instruments = flight.get("instruments") if isinstance(flight.get("instruments"), dict) else {}
    boost = instruments.get("boost") if isinstance(instruments.get("boost"), dict) else {}
    g_meter = instruments.get("g_meter") if isinstance(instruments.get("g_meter"), dict) else {}
    power = vehicle.get("power") if isinstance(vehicle.get("power"), dict) else {}
    shields_msg = vehicle.get("shields") if isinstance(vehicle.get("shields"), dict) else {}
    doors = vehicle.get("doors") if isinstance(vehicle.get("doors"), dict) else {}
    master = vehicle.get("master_mode") if isinstance(vehicle.get("master_mode"), dict) else {}
    quantum = vehicle.get("quantum_travel") if isinstance(vehicle.get("quantum_travel"), dict) else {}
    annunciators = vehicle.get("annunciators") if isinstance(vehicle.get("annunciators"), dict) else {}
    weapons_frame = root.get("weapons") if isinstance(root.get("weapons"), dict) else {}
    weapon_settings = weapons_frame.get("settings") if isinstance(weapons_frame.get("settings"), dict) else {}
    turret = root.get("turret") if isinstance(root.get("turret"), dict) else {}
    game = root.get("game") if isinstance(root.get("game"), dict) else {}
    debug = game.get("debug") if isinstance(game.get("debug"), dict) else {}
    feedback = root.get("force_feedback") if isinstance(root.get("force_feedback"), dict) else {}

    character_metrics = _blank_metrics(CHARACTER_SPECS)
    for key, path in (
        ("health", ("actor", "vitals", "health")),
        ("oxygen", ("actor", "vitals", "oxygen")),
        ("hunger", ("actor", "vitals", "hunger")),
        ("thirst", ("actor", "vitals", "thirst")),
        ("body_temperature", ("actor", "vitals", "body_temperature")),
    ):
        current, ratio = _gauge_ratio(_dig(root, *path))
        if current is None:
            continue
        spec = _spec(CHARACTER_SPECS, key)
        if key == "body_temperature":
            character_metrics[key] = _format_metric(spec, current, ".".join(path))
        else:
            character_metrics[key] = _metric(spec, ratio if ratio is not None else current, ".".join(path), ratio=ratio)

    heart = _num(vitals.get("heart_rate"))
    if heart is not None:
        character_metrics["heart_rate"] = _format_metric(_spec(CHARACTER_SPECS, "heart_rate"), heart, "actor.vitals.heart_rate")
    gravity = _num(vitals.get("gravity"))
    if gravity is not None:
        character_metrics["gravity"] = _format_metric(_spec(CHARACTER_SPECS, "gravity"), gravity, "actor.vitals.gravity")
        character_metrics["gravity"]["unit"] = "G"
    pressure = _num(vitals.get("pressure"))
    if pressure is not None:
        hpa = pressure * 1013.25
        character_metrics["pressure"] = _format_metric(_spec(CHARACTER_SPECS, "pressure"), hpa, "actor.vitals.pressure")
        character_metrics["pressure"]["unit"] = "hPa"
        character_metrics["pressure"]["display"] = f"{hpa:.0f}"
        character_metrics["pressure"]["raw"] = pressure
    outside = _num(environment.get("external_temperature"))
    if outside is not None:
        character_metrics["outside_temperature"] = _format_metric(
            _spec(CHARACTER_SPECS, "outside_temperature"), outside, "actor.environment.external_temperature"
        )
    radiation = _num(environment.get("ambient_radiation_rate"))
    if radiation is not None:
        spec = _spec(CHARACTER_SPECS, "radiation")
        character_metrics["radiation"] = {
            "label": spec.label,
            "kind": "scalar",
            "raw": radiation,
            "ratio": None,
            "display": f"{radiation:.3f}",
            "unit": "",
            "path": "actor.environment.ambient_radiation_rate",
            "tone": "ok" if radiation < 0.3 else "warn" if radiation < 0.7 else "bad",
            "bar": False,
        }
    intox = vitals.get("intoxication_level")
    if isinstance(intox, (int, float)) and not isinstance(intox, bool):
        level = max(0, min(3, int(intox)))
        spec = _spec(CHARACTER_SPECS, "intoxication")
        character_metrics["intoxication"] = {
            "label": spec.label,
            "kind": "count",
            "raw": level,
            "ratio": level / 3 if level else 0.0,
            "display": INTOX_LABELS[level],
            "unit": "",
            "path": "actor.vitals.intoxication_level",
            "tone": "ok" if level == 0 else "warn" if level < 3 else "bad",
            "bar": False,
        }
    if "breathable_atmosphere" in environment:
        character_metrics["breathable"] = _format_metric(
            _spec(CHARACTER_SPECS, "breathable"),
            bool(environment.get("breathable_atmosphere")),
            "actor.environment.breathable_atmosphere",
        )

    locomotion = state.get("locomotion")
    posture, posture_label = LOCOMOTION.get(locomotion, (None, None)) if isinstance(locomotion, str) else (None, None)
    crew = CREW_ROLE.get(state.get("crew_role")) if isinstance(state.get("crew_role"), str) else None
    location_label = _hierarchy_label(location)
    jurisdiction = _location_name(location.get("jurisdiction")) if location else None
    uec = state.get("uec_balance")
    uec_display = None
    if isinstance(uec, int) and not isinstance(uec, bool) and uec != 0:
        uec_display = f"{uec:,} aUEC"
    contract = None
    tracked = state.get("tracked_contract") if isinstance(state.get("tracked_contract"), dict) else {}
    details = tracked.get("details") if isinstance(tracked.get("details"), dict) else None
    if details:
        objective = details.get("current_objective") if isinstance(details.get("current_objective"), dict) else {}
        contract = {
            "title": _text(details.get("title")),
            "giver": _text(details.get("giver_name")),
            "objective": _text(objective.get("text")) if objective else None,
            "completed": details.get("objectives_completed"),
            "total": details.get("objectives_total"),
        }

    ship_metrics = _blank_metrics(SHIP_SPECS)
    speed = _num(instruments.get("speed"))
    if speed is not None:
        ship_metrics["speed"] = _format_metric(_spec(SHIP_SPECS, "speed"), speed, "vehicle.state.flight.instruments.speed")
    vsi = _num(instruments.get("vertical_speed_indicator"))
    if vsi is not None:
        ship_metrics["vertical_speed"] = _format_metric(
            _spec(SHIP_SPECS, "vertical_speed"), vsi, "vehicle.state.flight.instruments.vertical_speed_indicator"
        )
    radar = _num(instruments.get("radar_altitude"))
    if radar is not None and abs(radar) < 1_000_000:
        ship_metrics["radar_altitude"] = _format_metric(
            _spec(SHIP_SPECS, "radar_altitude"), radar, "vehicle.state.flight.instruments.radar_altitude"
        )
    altitude = instruments.get("altitude")
    altitude_n = _num(altitude)
    if altitude_n is not None and abs(altitude_n) < 1_000_000:
        ship_metrics["altitude"] = _format_metric(
            _spec(SHIP_SPECS, "altitude"), altitude_n, "vehicle.state.flight.instruments.altitude"
        )
    g_now = _num(g_meter.get("current"))
    if g_now is not None:
        ship_metrics["g_force"] = _format_metric(
            _spec(SHIP_SPECS, "g_force"), g_now, "vehicle.state.flight.instruments.g_meter.current"
        )
    g_max = _num(g_meter.get("max"))
    if g_max is not None:
        ship_metrics["g_force_peak"] = _format_metric(
            _spec(SHIP_SPECS, "g_force_peak"), g_max, "vehicle.state.flight.instruments.g_meter.max"
        )
    hull = _num(vehicle.get("health"))
    if hull is not None:
        ship_metrics["hull"] = _metric(_spec(SHIP_SPECS, "hull"), hull, "vehicle.state.health", ratio=_as_ratio(hull))
    reserves = _num(boost.get("reserves"))
    if reserves is not None:
        ship_metrics["boost"] = _metric(
            _spec(SHIP_SPECS, "boost"), reserves, "vehicle.state.flight.instruments.boost.reserves", ratio=_as_ratio(reserves)
        )
    hydrogen = _num(instruments.get("hydrogen_fuel"))
    if hydrogen is not None:
        ship_metrics["hydrogen"] = _metric(
            _spec(SHIP_SPECS, "hydrogen"), hydrogen, "vehicle.state.flight.instruments.hydrogen_fuel", ratio=_as_ratio(hydrogen)
        )
    qfuel = instruments.get("quantum_fuel")
    qfuel_n = _num(qfuel)
    if qfuel_n is not None:
        ship_metrics["quantum_fuel"] = _metric(
            _spec(SHIP_SPECS, "quantum_fuel"),
            qfuel_n,
            "vehicle.state.flight.instruments.quantum_fuel",
            ratio=_as_ratio(qfuel_n),
        )
    heading = _num(instruments.get("heading"))
    if heading is not None:
        ship_metrics["heading"] = _format_metric(
            _spec(SHIP_SPECS, "heading"), heading, "vehicle.state.flight.instruments.heading"
        )

    faces = {}
    ratios = []
    raw_faces = shields_msg.get("faces") if isinstance(shields_msg.get("faces"), list) else []
    for index, key in enumerate(FACE_ORDER):
        if index >= len(raw_faces):
            break
        value = _num(raw_faces[index])
        if value is None:
            continue
        ratio = _as_ratio(value)
        faces[key] = {
            "ratio": ratio,
            "raw": value,
            "tone": _tone("ratio", ratio, value),
            "path": f"vehicle.state.shields.faces[{index}]",
        }
        if ratio is not None:
            ratios.append(ratio)
    level = _num(shields_msg.get("level"))
    if level is not None:
        ratio = _as_ratio(level)
        faces["all"] = {
            "ratio": ratio,
            "raw": level,
            "tone": _tone("ratio", ratio, level),
            "path": "vehicle.state.shields.level",
        }
        if ratio is not None and not ratios:
            ratios.append(ratio)
    shields = {"average": (sum(ratios) / len(ratios)) if ratios else (_as_ratio(level) if level is not None else None), "faces": faces}

    groups = {}
    known_power = []
    for key, _label in POWER_GROUPS:
        if key in power:
            groups[key] = bool(power.get(key))
            known_power.append(groups[key])
    if "powerplants" in groups:
        main_power = groups["powerplants"]
    else:
        main_power = all(known_power) if known_power else None
    power_view = {
        "engines": groups.get("engines"),
        "weapons": groups.get("weapons"),
        "shields": groups.get("shield_generators"),
        "main": main_power,
        "groups": groups,
    }

    coupled = _availability_active(settings.get("ifcs_coupled"))
    night = None
    if "light_amplification" in turret:
        night = bool(turret.get("light_amplification"))
    elif "flight_light_amplification" in settings:
        night = bool(settings.get("flight_light_amplification"))
    toggles = {
        "landing_gear": _deployed(flight_state.get("gear")),
        "lights": bool(vehicle.get("lights_enabled")) if "lights_enabled" in vehicle else None,
        "vtol": _deployed(flight_state.get("vtol")),
        "decoupled": None if coupled is None else (not coupled),
        "g_safe": _availability_active(settings.get("ifcs_g_safe")),
        "cruise_control": _availability_active(settings.get("ifcs_cruise_mode")),
        "proximity_assist": _availability_active(settings.get("ifcs_proximity_assist")),
        "esp": _availability_active(settings.get("ifcs_esp")),
        "night_vision": night,
        "doors_open": True
        if doors.get("open_state") == "DOOR_OPEN_STATE_OPENED"
        else False
        if doors.get("open_state") == "DOOR_OPEN_STATE_CLOSED"
        else None,
        "doors_locked": True
        if doors.get("lock_state") == "DOOR_LOCK_STATE_LOCKED"
        else False
        if doors.get("lock_state") == "DOOR_LOCK_STATE_UNLOCKED"
        else None,
        "boost_active": bool(boost.get("engaged")) if "engaged" in boost else None,
        "main_power": main_power,
    }

    weapons_list = weapons_frame.get("weapons") if isinstance(weapons_frame.get("weapons"), list) else []
    ready = sum(1 for item in weapons_list if isinstance(item, dict) and item.get("ready_to_fire"))
    weapons = {
        "ready": ready if weapons_list else None,
        "total": len(weapons_list) if weapons_list else None,
        "group": weapons_frame.get("preset_index") if "preset_index" in weapons_frame else None,
        "preset": _text(weapons_frame.get("preset_name")),
        "gimbals_locked": bool(weapon_settings.get("gimbals_locked")) if "gimbals_locked" in weapon_settings else None,
        "items": [
            {
                "name": _text(item.get("name")) or "Weapon",
                "powered": bool(item.get("is_powered")),
                "ready": bool(item.get("ready_to_fire")),
                "preset": bool(item.get("contained_in_preset")),
            }
            for item in weapons_list
            if isinstance(item, dict)
        ],
    }
    decoys = None
    noise = None
    for item in weapons_frame.get("countermeasures") or []:
        if not isinstance(item, dict):
            continue
        kind = item.get("type")
        amount = item.get("amount")
        if not isinstance(amount, (int, float)) or isinstance(amount, bool):
            continue
        if kind == "COUNTERMEASURE_TYPE_DECOY":
            decoys = int(amount)
        elif kind == "COUNTERMEASURE_TYPE_NOISE":
            noise = int(amount)

    lamps = {}
    for key in ANNUNCIATOR_KEYS:
        state_name = annunciators.get(key) if isinstance(annunciators.get(key), str) else None
        lamps[key] = {
            "state": state_name,
            "tone": _annunciator_tone(state_name),
            "flashing": bool(state_name and "FLASHING" in state_name),
        }

    dest = quantum.get("destination") if isinstance(quantum.get("destination"), dict) else None
    quantum_view = None
    if quantum:
        quantum_view = {
            "state": _enum_short(quantum.get("state"), QT_STATE),
            "state_raw": quantum.get("state"),
            "spool_ratio": _num(quantum.get("spool_ratio")),
            "calibration_ratio": _num(quantum.get("calibration_ratio")),
            "destination": _location_name(dest) if dest else None,
            "eta_seconds": _num(quantum.get("eta_seconds")),
            "eta": _format_eta(quantum.get("eta_seconds")),
            "remaining_distance_m": _num(quantum.get("remaining_distance_m")),
            "distance": _format_distance(quantum.get("remaining_distance_m")),
            "spooled": bool(master.get("spooled")) if "spooled" in master else None,
        }

    debug_view = None
    if debug:
        network = debug.get("network") if isinstance(debug.get("network"), dict) else {}
        debug_view = {
            "fps": _num(debug.get("fps")),
            "frame_time_ms": _num(debug.get("frame_time_ms")),
            "ping_ms": _num(network.get("ping_ms")),
            "packet_loss_percent": _num(network.get("packet_loss_percent")),
            "shard_id": _text(debug.get("shard_id")),
            "shard_name": _text(debug.get("shard_name")),
        }

    landed = bool(flight_state.get("is_landed")) if "is_landed" in flight_state else None
    flying = None if landed is None else (not landed)
    mode = _enum_short(master.get("mode"), MASTER_MODE) if master else None
    identified = bool(vehicle.get("name") or vehicle.get("class_name") or hull is not None or speed is not None)
    aboard = True if posture == "seated" else False if posture in {"on_foot", "eva"} else None
    gunfire = _num(feedback.get("gunfire"))

    return {
        "character": {
            "posture": posture,
            "posture_label": posture_label,
            "crew_role": crew,
            "location": location_label,
            "jurisdiction": jurisdiction,
            "position": None,
            "metrics": character_metrics,
            "player_name": _text(state.get("player_name")),
            "seat_name": _text(state.get("seat_name")),
            "operator_mode": _enum_short(state.get("operator_mode"), OPERATOR_MODE) if state.get("operator_mode") else None,
            "crime_stat": int(state["crime_stat"]) if isinstance(state.get("crime_stat"), (int, float)) and not isinstance(state.get("crime_stat"), bool) else None,
            "armistice_zone": bool(location.get("armistice_zone")) if "armistice_zone" in location else None,
            "uec_balance": uec if isinstance(uec, int) and not isinstance(uec, bool) and uec != 0 else None,
            "uec_display": uec_display,
            "tracked_contract": contract,
        },
        "ship": {
            "identified": identified,
            "aboard": aboard,
            "name": _text(vehicle.get("name")),
            "manufacturer": _text(vehicle.get("manufacturer")),
            "model": _text(vehicle.get("class_name")),
            "role": _enum_short(vehicle.get("type"), {
                "VEHICLE_TYPE_SPACESHIP": "Spaceship",
                "VEHICLE_TYPE_GROUND": "Ground",
                "VEHICLE_TYPE_GRAVLEV": "Gravlev",
                "VEHICLE_TYPE_BOAT": "Boat",
            }),
            "mode": mode,
            "flying": flying,
            "landed": landed,
            "metrics": ship_metrics,
            "shields": shields,
            "power": power_view,
            "countermeasures": {"decoys": decoys, "noise": noise},
            "weapons": weapons,
            "toggles": toggles,
            "turret": {
                "occupied": True if state.get("crew_role") == "ACTOR_CREW_ROLE_GUNNER" else None,
                "yaw_deg": None,
                "pitch_deg": None,
            },
            "force_feedback": gunfire,
            "annunciators": lamps if annunciators else None,
            "quantum_travel": quantum_view,
            "master_mode_spooled": bool(master.get("spooled")) if "spooled" in master else None,
        },
        "session": {
            "game_state": game.get("state"),
            "menu_open": bool(game.get("menu_open")) if "menu_open" in game else None,
            "game_mode": _text(game.get("game_mode")),
            "debug": debug_view,
        },
        "events": list(events or []),
        "unmapped": [],
    }
