from pitboard.messages import message_to_dict
from pitboard.normalize import extract_events, normalize
from pitboard.schema_loader import load_official


def _full_frame():
    schema = load_official()
    frame = schema.response_class("TelemetryStream")()
    frame.header.sequence = 42
    frame.header.game_time_unix_ms = 1_700_000_000_000
    frame.game.state = 3
    frame.game.game_mode = "SC_Default"
    frame.game.debug.fps = 58.4
    frame.game.debug.network.ping_ms = 37
    frame.game.debug.shard_name = "pub_use1b_123"

    actor = frame.actor
    actor.vitals.health.current = 82
    actor.vitals.health.max = 100
    actor.vitals.oxygen.current = 0.91
    actor.vitals.oxygen.max = 1
    actor.vitals.hunger.current = 40
    actor.vitals.hunger.max = 100
    actor.vitals.thirst.current = 55
    actor.vitals.thirst.max = 100
    actor.vitals.body_temperature.current = 36.7
    actor.vitals.body_temperature.max = 37
    actor.vitals.heart_rate = 78
    actor.vitals.gravity = 1.0
    actor.vitals.pressure = 1.0
    actor.vitals.intoxication_level = 1
    actor.environment.external_temperature = 18.5
    actor.environment.ambient_radiation_rate = 0.042
    actor.environment.breathable_atmosphere = True
    actor.state.locomotion = 3
    actor.state.crew_role = 1
    actor.state.seat_name = "Pilot Seat"
    actor.state.uec_balance = 125000
    actor.state.operator_mode = 2
    actor.state.crime_stat = 0
    actor.state.player_name = "LighterBurrito"
    loc = actor.state.location.hierarchy.add()
    loc.id = "stanton"
    loc.display_name = "Stanton"
    loc = actor.state.location.hierarchy.add()
    loc.id = "crusader"
    loc.display_name = "Crusader"
    loc = actor.state.location.hierarchy.add()
    loc.id = "orison"
    loc.display_name = "Orison"
    actor.state.location.jurisdiction.id = "uee"
    actor.state.location.jurisdiction.display_name = "UEE"
    actor.state.location.armistice_zone = True
    actor.state.tracked_contract.revision = 2
    actor.state.tracked_contract.details.title = "Priority Delivery"
    actor.state.tracked_contract.details.giver_name = "Covalex"
    actor.state.tracked_contract.details.current_objective.text = "Deliver 3/5 boxes"
    actor.state.tracked_contract.details.objectives_completed = 1
    actor.state.tracked_contract.details.objectives_total = 3

    vehicle = frame.vehicle.state
    vehicle.name = "Cutter"
    vehicle.class_name = "DRAK_Cutter"
    vehicle.manufacturer = "Drake"
    vehicle.type = 1
    vehicle.lights_enabled = True
    vehicle.health = 0.93
    vehicle.doors.open_state = 2
    vehicle.doors.lock_state = 2
    vehicle.annunciators.pwr = 1
    vehicle.annunciators.wpn = 2
    vehicle.annunciators.thr = 1
    vehicle.annunciators.shld = 4
    vehicle.annunciators.cool = 1
    vehicle.annunciators.qdrv = 1
    vehicle.annunciators.radr = 1
    vehicle.annunciators.prox = 3
    vehicle.annunciators.hit = 6
    vehicle.annunciators.misl = 5
    vehicle.flight.state.is_landed = False
    vehicle.flight.state.gear = 1
    vehicle.flight.state.vtol = 1
    vehicle.flight.settings.ifcs_coupled.enabled = True
    vehicle.flight.settings.ifcs_coupled.active = False
    vehicle.flight.settings.ifcs_esp.enabled = True
    vehicle.flight.settings.ifcs_esp.active = True
    vehicle.flight.settings.ifcs_g_safe.enabled = True
    vehicle.flight.settings.ifcs_g_safe.active = True
    vehicle.flight.settings.ifcs_cruise_mode.enabled = True
    vehicle.flight.settings.ifcs_cruise_mode.active = False
    vehicle.flight.settings.ifcs_proximity_assist.enabled = True
    vehicle.flight.settings.ifcs_proximity_assist.active = True
    vehicle.flight.settings.flight_light_amplification = True
    vehicle.flight.instruments.speed = 142.5
    vehicle.flight.instruments.hydrogen_fuel = 0.71
    vehicle.flight.instruments.quantum_fuel = 0.4
    vehicle.flight.instruments.g_meter.current = 2.4
    vehicle.flight.instruments.g_meter.max = 6.1
    vehicle.flight.instruments.boost.engaged = True
    vehicle.flight.instruments.boost.reserves = 0.62
    vehicle.flight.instruments.altitude = 81914
    vehicle.flight.instruments.radar_altitude = 2400
    vehicle.flight.instruments.vertical_speed_indicator = 18
    vehicle.flight.instruments.heading = 226
    vehicle.power.powerplants = True
    vehicle.power.engines = True
    vehicle.power.weapons = True
    vehicle.power.coolers = True
    vehicle.power.life_support = True
    vehicle.power.gravity_generators = True
    vehicle.power.sensors = True
    vehicle.power.shield_generators = True
    vehicle.power.shield_emitters = False
    vehicle.shields.level = 0.74
    vehicle.shields.faces.extend([0.9, 0.2, 0.8, 0.7])
    vehicle.master_mode.mode = 2
    vehicle.master_mode.spooled = True
    vehicle.quantum_travel.state = 4
    vehicle.quantum_travel.spool_ratio = 1
    vehicle.quantum_travel.calibration_ratio = 1
    vehicle.quantum_travel.destination.display_name = "Port Olisar"
    vehicle.quantum_travel.eta_seconds = 62
    vehicle.quantum_travel.remaining_distance_m = 12_350_000

    weapons = frame.weapons
    weapons.settings.gimbals_locked = False
    weapons.preset_index = 0
    weapons.preset_name = "All Weapons"
    gun = weapons.weapons.add()
    gun.name = "CF-227 Badger Laser Repeater"
    gun.is_powered = True
    gun.ready_to_fire = True
    gun.contained_in_preset = True
    gun = weapons.weapons.add()
    gun.name = "Sledge II Mass Driver Cannon"
    gun.is_powered = True
    gun.ready_to_fire = False
    decoy = weapons.countermeasures.add()
    decoy.type = 1
    decoy.amount = 22
    noise = weapons.countermeasures.add()
    noise.type = 2
    noise.amount = 8

    event = frame.events.events.add()
    event.type = 3
    frame.force_feedback.gunfire = 0.2
    return frame


def test_availability_uses_active_and_inverts_coupled():
    schema = load_official()
    frame = schema.response_class("TelemetryStream")()
    settings = frame.vehicle.state.flight.settings
    settings.ifcs_coupled.enabled = True
    settings.ifcs_coupled.active = False
    settings.ifcs_esp.enabled = True
    settings.ifcs_esp.active = False
    settings.ifcs_g_safe.enabled = False
    settings.ifcs_g_safe.active = False
    view = normalize(message_to_dict(frame))
    toggles = view["ship"]["toggles"]
    assert toggles["decoupled"] is True
    assert toggles["esp"] is False
    assert toggles["g_safe"] is False


def test_official_frame_normalizes_player_ship_and_session():
    frame = _full_frame()
    parsed = type(frame).FromString(frame.SerializeToString())
    raw = message_to_dict(parsed)
    events = extract_events(raw)
    view = normalize(raw, events=events)

    character = view["character"]
    assert character["metrics"]["health"]["display"] == "82%"
    assert character["metrics"]["health"]["path"] == "actor.vitals.health"
    assert character["metrics"]["radiation"]["path"] == "actor.environment.ambient_radiation_rate"
    assert character["metrics"]["radiation"]["display"] == "0.042"
    assert character["metrics"]["intoxication"]["display"] == "Mild"
    assert character["posture"] == "seated"
    assert character["location"] == "Crusader · Orison"
    assert character["jurisdiction"] == "UEE"
    assert character["uec_display"] == "125,000 aUEC"
    assert character["metrics"]["balance"]["raw"] is None
    assert character["seat_name"] == "Pilot Seat"
    assert character["operator_mode"] == "Flight"
    assert character["crime_stat"] == 0
    assert character["armistice_zone"] is True
    assert character["tracked_contract"]["title"] == "Priority Delivery"

    ship = view["ship"]
    assert ship["name"] == "Cutter"
    assert ship["metrics"]["hull"]["path"] == "vehicle.state.health"
    assert ship["metrics"]["g_force"]["raw"] == 2.4
    assert ship["metrics"]["g_force_peak"]["raw"] == 6.1
    assert ship["metrics"]["altitude"]["raw"] == 81914
    assert ship["metrics"]["boost"]["path"] == "vehicle.state.flight.instruments.boost.reserves"
    assert ship["toggles"]["boost_active"] is True
    assert ship["toggles"]["decoupled"] is True
    assert ship["toggles"]["night_vision"] is True
    assert ship["toggles"]["landing_gear"] is False
    assert ship["toggles"]["doors_locked"] is True
    assert ship["shields"]["faces"]["front"]["ratio"] == 0.9
    assert ship["shields"]["faces"]["rear"]["ratio"] == 0.2
    assert ship["shields"]["faces"]["left"]["ratio"] == 0.8
    assert ship["shields"]["faces"]["right"]["ratio"] == 0.7
    assert ship["power"]["groups"]["powerplants"] is True
    assert ship["power"]["groups"]["shield_emitters"] is False
    assert ship["power"]["main"] is True
    assert ship["countermeasures"] == {"decoys": 22, "noise": 8}
    assert ship["weapons"]["ready"] == 1
    assert ship["weapons"]["total"] == 2
    assert ship["weapons"]["items"][0]["name"].startswith("CF-227")
    assert ship["annunciators"]["pwr"]["tone"] == "nominal"
    assert ship["annunciators"]["hit"]["tone"] == "major"
    assert ship["annunciators"]["misl"]["flashing"] is True
    assert ship["quantum_travel"]["state"] == "Traveling"
    assert ship["quantum_travel"]["destination"] == "Port Olisar"
    assert ship["quantum_travel"]["eta"] == "1:02"
    assert ship["master_mode_spooled"] is True
    assert view["session"]["debug"]["fps"] == 58.4
    assert view["session"]["debug"]["shard_name"] == "pub_use1b_123"
    assert events[0]["name"] == "Entered seat"
