"""Dynamic gRPC client for GameTelemetryService.

Call shapes come from whichever descriptor set is loaded, so the same code
talks to the synthetic practice server and to a schema extracted from the
owner's StarCitizen.exe.
"""

from __future__ import annotations

from google.protobuf.descriptor import FieldDescriptor

from pitboard.passphrase import PASSPHRASE_HINT, bearer_metadata
from pitboard.safety import classify_action, is_dangerous, prettify_action
from pitboard.schema_loader import LoadedSchema

_NAME_FIELDS = ("action_name", "action", "name", "action_id", "id")
_HOLD_FIELDS = ("hold_ms", "hold", "hold_millis", "duration_ms")
_INTS = {
    FieldDescriptor.TYPE_INT32,
    FieldDescriptor.TYPE_INT64,
    FieldDescriptor.TYPE_UINT32,
    FieldDescriptor.TYPE_UINT64,
    FieldDescriptor.TYPE_SINT32,
    FieldDescriptor.TYPE_SINT64,
    FieldDescriptor.TYPE_FIXED32,
    FieldDescriptor.TYPE_FIXED64,
    FieldDescriptor.TYPE_SFIXED32,
    FieldDescriptor.TYPE_SFIXED64,
}

CHANNEL_OPTIONS = (("grpc.enable_http_proxy", 0),)


class Unsupported(RuntimeError):
    pass


TRIGGER_STATUS = {
    0: ("TRIGGER_GAME_ACTION_STATUS_UNSPECIFIED", False, "The game did not report a result."),
    1: ("TRIGGER_GAME_ACTION_STATUS_OK", True, "accepted"),
    2: ("TRIGGER_GAME_ACTION_STATUS_UNKNOWN_ACTION", False, "The game does not know that command."),
    3: ("TRIGGER_GAME_ACTION_STATUS_MAP_INACTIVE", False, "That command map is not active."),
    4: ("TRIGGER_GAME_ACTION_STATUS_RATE_LIMITED", False, "That command was sent too recently."),
    5: ("TRIGGER_GAME_ACTION_STATUS_FAILED", False, "The game could not run that command."),
    6: ("TRIGGER_GAME_ACTION_STATUS_HOLD_NOT_ALLOWED", False, "That command cannot be held."),
    7: ("TRIGGER_GAME_ACTION_STATUS_FILTERED", False, "The game is blocking that command right now."),
}
_STATUS_BY_NAME = {name: (number, ok, text) for number, (name, ok, text) in TRIGGER_STATUS.items()}

HOLD_MS_MAX = 10_000
ACTION_RATE_LIMIT_S = 0.2


class DynamicClient:
    def __init__(self, channel, schema: LoadedSchema, passphrase: str = ""):
        self.channel = channel
        self.schema = schema
        self.passphrase = passphrase

    def metadata(self) -> tuple[tuple[str, str], ...]:
        return bearer_metadata(self.passphrase)

    def has(self, name: str) -> bool:
        return name in self.schema.methods

    def _path(self, name: str) -> str:
        return f"/{self.schema.service_name}/{name}"

    async def telemetry_frames(self):
        method = self.schema.methods.get("TelemetryStream")
        if method is None:
            raise Unsupported("TelemetryStream is not in the loaded schema.")
        if method.client_streaming:
            raise Unsupported("TelemetryStream is a client stream, which this board does not send.")
        request_cls = self.schema.request_class("TelemetryStream")
        response_cls = self.schema.response_class("TelemetryStream")
        request = request_cls()
        if method.server_streaming:
            call = self.channel.unary_stream(
                self._path("TelemetryStream"),
                request_serializer=request_cls.SerializeToString,
                response_deserializer=response_cls.FromString,
            )
            async for frame in call(request, metadata=self.metadata()):
                yield frame
            return
        call = self.channel.unary_unary(
            self._path("TelemetryStream"),
            request_serializer=request_cls.SerializeToString,
            response_deserializer=response_cls.FromString,
        )
        yield await call(request, metadata=self.metadata())

    async def list_actions(self) -> list[dict]:
        if not self.has("ListTriggerableActions"):
            raise Unsupported("This game build does not list commands.")
        request_cls = self.schema.request_class("ListTriggerableActions")
        response_cls = self.schema.response_class("ListTriggerableActions")
        call = self.channel.unary_unary(
            self._path("ListTriggerableActions"),
            request_serializer=request_cls.SerializeToString,
            response_deserializer=response_cls.FromString,
        )
        response = await call(request_cls(), metadata=self.metadata())
        return actions_from_message(response)

    async def trigger(self, action_name: str, hold_ms: int) -> tuple[bool, str, str]:
        if not self.has("TriggerGameAction"):
            raise Unsupported("This game build does not accept commands.")
        method = self.schema.methods["TriggerGameAction"]
        request = build_trigger_request(method, action_name, hold_ms)
        request_cls = request.__class__
        response_cls = self.schema.response_class("TriggerGameAction")
        call = self.channel.unary_unary(
            self._path("TriggerGameAction"),
            request_serializer=request_cls.SerializeToString,
            response_deserializer=response_cls.FromString,
        )
        response = await call(request, metadata=self.metadata())
        return interpret_trigger_response(response)


def build_trigger_request(method, action_name: str, hold_ms: int):
    from google.protobuf.message_factory import GetMessageClass

    message = GetMessageClass(method.input_type)()
    name_field = None
    hold_field = None
    string_fields = []
    for field in method.input_type.fields:
        lowered = field.name.lower()
        if field.type == FieldDescriptor.TYPE_STRING and not field.is_repeated:
            string_fields.append(field)
            if lowered in _NAME_FIELDS and (name_field is None or lowered == "action_name"):
                name_field = field
        if lowered in _HOLD_FIELDS and field.type in _INTS and not field.is_repeated:
            hold_field = field
    if name_field is None and len(string_fields) == 1:
        name_field = string_fields[0]
    if name_field is None:
        raise Unsupported("TriggerGameAction has no action name field in this schema.")
    setattr(message, name_field.name, action_name)
    if hold_field is not None and hold_ms:
        setattr(message, hold_field.name, min(int(hold_ms), HOLD_MS_MAX))
    return message


def lowered_bool(field, value) -> bool:
    if field.name.lower() in {"available", "enabled"}:
        return True
    return bool(field.has_presence or value)


def _action_from_submessage(message) -> dict | None:
    strings = {}
    bools = {}
    for field in message.DESCRIPTOR.fields:
        if field.is_repeated or field.message_type:
            continue
        value = getattr(message, field.name)
        if field.type == FieldDescriptor.TYPE_STRING and value:
            strings[field.name.lower()] = value
        elif field.type == FieldDescriptor.TYPE_BOOL and lowered_bool(field, value):
            bools[field.name.lower()] = bool(value)
    name = ""
    for key in _NAME_FIELDS:
        if strings.get(key):
            name = strings[key]
            break
    if not name and len(strings) == 1:
        name = next(iter(strings.values()))
    if not name:
        return None
    category = strings.get("category") or strings.get("group") or ""
    label = strings.get("label") or strings.get("display_name") or prettify_action(name)
    available = True
    if "available" in bools:
        available = bools["available"]
    elif "enabled" in bools:
        available = bools["enabled"]
    holdable = bool(bools.get("holdable"))
    return {
        "name": name,
        "label": label[:80],
        "group": classify_action(name, category),
        "dangerous": is_dangerous(name) or is_dangerous(label),
        "available": available,
        "holdable": holdable,
    }


def actions_from_message(message) -> list[dict]:
    found: list[dict] = []

    def walk(current) -> None:
        for field in current.DESCRIPTOR.fields:
            value = getattr(current, field.name)
            if field.is_repeated and field.type == FieldDescriptor.TYPE_STRING:
                for item in value:
                    if item:
                        found.append(
                            {
                                "name": item,
                                "label": prettify_action(item),
                                "group": classify_action(item),
                                "dangerous": is_dangerous(item),
                                "available": True,
                                "holdable": False,
                            }
                        )
            elif field.is_repeated and field.message_type:
                for sub in value:
                    action = _action_from_submessage(sub)
                    if action:
                        found.append(action)
            elif field.message_type and not field.is_repeated and current.HasField(field.name):
                walk(value)

    walk(message)
    deduped = []
    seen = set()
    for action in found:
        if action["name"] in seen:
            continue
        seen.add(action["name"])
        deduped.append(action)
    return deduped


def _status_from_value(field, value) -> tuple[int, str, bool, str] | None:
    if field.type == FieldDescriptor.TYPE_ENUM:
        number = int(value)
        named = field.enum_type.values_by_number.get(number)
        name = named.name if named is not None else ""
        if number in TRIGGER_STATUS:
            _label, ok, text = TRIGGER_STATUS[number]
            return number, name or TRIGGER_STATUS[number][0], ok, text
        if name in _STATUS_BY_NAME:
            mapped, ok, text = _STATUS_BY_NAME[name]
            return mapped, name, ok, text
        return number, name or str(number), False, "The game rejected that command."
    if field.type in _INTS:
        number = int(value)
        if number in TRIGGER_STATUS:
            name, ok, text = TRIGGER_STATUS[number]
            return number, name, ok, text
    if isinstance(value, str) and value in _STATUS_BY_NAME:
        number, ok, text = _STATUS_BY_NAME[value]
        return number, value, ok, text
    return None


def interpret_trigger_response(message) -> tuple[bool, str, str]:
    accepted = None
    detail = ""
    status_name = ""
    for field in message.DESCRIPTOR.fields:
        if field.is_repeated or field.message_type:
            continue
        value = getattr(message, field.name)
        lowered = field.name.lower()
        if lowered == "status":
            parsed = _status_from_value(field, value)
            if parsed is not None:
                _number, status_name, accepted, fallback = parsed
                if not detail:
                    detail = fallback
        elif field.type == FieldDescriptor.TYPE_BOOL and lowered in {"accepted", "success", "ok"}:
            if field.has_presence and not message.HasField(field.name):
                continue
            accepted = bool(value)
        elif field.type == FieldDescriptor.TYPE_STRING and lowered in {"message", "detail", "reason", "error"} and value:
            detail = str(value)[:200]
    if accepted is None:
        return True, detail or "sent", status_name
    if detail:
        return accepted, detail, status_name
    return accepted, ("accepted" if accepted else "rejected by the game"), status_name


def friendly_rpc(exc: Exception, *, passphrase_set: bool = False) -> str:
    import grpc

    code = getattr(exc, "code", None)
    if callable(code):
        status = code()
        details = ""
        details_fn = getattr(exc, "details", None)
        if callable(details_fn):
            details = details_fn() or ""
        if status == grpc.StatusCode.UNAUTHENTICATED:
            return PASSPHRASE_HINT + " If you regenerated the passphrase in-game, paste the new one in Settings."
        if status == grpc.StatusCode.RESOURCE_EXHAUSTED:
            return (
                "The game is rate-limiting telemetry after a burst of wrong passphrases. "
                "Wait a second, then reconnect with the current Game Telemetry Passphrase."
            )
        if status == grpc.StatusCode.UNAVAILABLE:
            if not passphrase_set:
                return (
                    "The game telemetry service is unavailable. It may have no passphrase yet, "
                    "or the port is closed. Turn on Game Telemetry, copy the passphrase, and paste it in Settings."
                )
            return (
                "The game telemetry service is unavailable. Confirm Game Telemetry is on, "
                "the passphrase is set in-game, and the local port is open."
            )
        if status == grpc.StatusCode.UNIMPLEMENTED:
            return "This game build does not implement that call."
        label = status.name.replace("_", " ").lower()
        if details and len(details) < 160:
            return f"The game returned {label}: {details}"
        return f"The game returned {label}."
    text = str(exc).lower()
    if "parse" in text or "decode" in text or "truncat" in text:
        return "Could not decode a telemetry message with the loaded schema."
    return "Telemetry connection failed."
