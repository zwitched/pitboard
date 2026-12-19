import grpc
import pytest

from pitboard.grpc_link import DynamicClient, friendly_rpc, interpret_trigger_response
from pitboard.passphrase import PassphraseError, bearer_metadata, parse_passphrase
from pitboard.schema_loader import load_official


class _FakeRpc(Exception):
    def __init__(self, status, details=""):
        self._status = status
        self._details = details

    def code(self):
        return self._status

    def details(self):
        return self._details


def test_passphrase_parse_and_bearer_metadata():
    assert parse_passphrase("  pilot-vanguard  ") == "pilot-vanguard"
    assert parse_passphrase(" \t ") == ""
    assert bearer_metadata("pilot-vanguard") == (("authorization", "Bearer pilot-vanguard"),)
    assert bearer_metadata("") == ()
    with pytest.raises(PassphraseError):
        parse_passphrase("pilot-vänguard")
    with pytest.raises(PassphraseError):
        parse_passphrase("a" * 129)


def test_auth_error_mapping():
    missing = friendly_rpc(_FakeRpc(grpc.StatusCode.UNAUTHENTICATED), passphrase_set=False)
    assert "passphrase" in missing.lower()
    assert "Comms, FOIP, VR" in missing
    limited = friendly_rpc(_FakeRpc(grpc.StatusCode.RESOURCE_EXHAUSTED), passphrase_set=True)
    assert "rate-limiting" in limited.lower() or "rate limiting" in limited.lower()
    unavailable = friendly_rpc(_FakeRpc(grpc.StatusCode.UNAVAILABLE), passphrase_set=False)
    assert "passphrase" in unavailable.lower()
    closed = friendly_rpc(_FakeRpc(grpc.StatusCode.UNAVAILABLE), passphrase_set=True)
    assert "unavailable" in closed.lower()


def test_trigger_status_codes_one_through_seven():
    schema = load_official()
    response_cls = schema.response_class("TriggerGameAction")
    expected = {
        1: True,
        2: False,
        3: False,
        4: False,
        5: False,
        6: False,
        7: False,
    }
    for number, ok in expected.items():
        message = response_cls()
        message.status = number
        message.message = f"status {number}"
        accepted, detail, status = interpret_trigger_response(message)
        assert accepted is ok
        assert detail == f"status {number}"
        assert status.startswith("TRIGGER_GAME_ACTION_STATUS_")


@pytest.mark.asyncio
async def test_metadata_is_sent_on_every_rpc():
    schema = load_official()
    seen = []

    async def stream(request, context):
        seen.append(tuple(context.invocation_metadata()))
        frame = schema.response_class("TelemetryStream")()
        frame.header.sequence = 1
        yield frame

    async def listed(request, context):
        seen.append(tuple(context.invocation_metadata()))
        reply = schema.response_class("ListTriggerableActions")()
        item = reply.actions.add()
        item.action_name = "v_lights"
        item.category = "ship"
        item.holdable = False
        return reply

    async def triggered(request, context):
        seen.append(tuple(context.invocation_metadata()))
        reply = schema.response_class("TriggerGameAction")()
        reply.status = 1
        reply.message = "ok"
        return reply

    server = grpc.aio.server()
    handlers = {
        "TelemetryStream": grpc.unary_stream_rpc_method_handler(
            stream,
            request_deserializer=schema.request_class("TelemetryStream").FromString,
            response_serializer=schema.response_class("TelemetryStream").SerializeToString,
        ),
        "ListTriggerableActions": grpc.unary_unary_rpc_method_handler(
            listed,
            request_deserializer=schema.request_class("ListTriggerableActions").FromString,
            response_serializer=schema.response_class("ListTriggerableActions").SerializeToString,
        ),
        "TriggerGameAction": grpc.unary_unary_rpc_method_handler(
            triggered,
            request_deserializer=schema.request_class("TriggerGameAction").FromString,
            response_serializer=schema.response_class("TriggerGameAction").SerializeToString,
        ),
    }
    server.add_generic_rpc_handlers((grpc.method_handlers_generic_handler(schema.service_name, handlers),))
    port = server.add_insecure_port("127.0.0.1:0")
    await server.start()
    channel = grpc.aio.insecure_channel(f"127.0.0.1:{port}")
    try:
        client = DynamicClient(channel, schema, passphrase="seat-of-the-pants")
        frames = []
        async for frame in client.telemetry_frames():
            frames.append(frame)
            break
        actions = await client.list_actions()
        accepted, message, status = await client.trigger("v_lights", 0)
        assert frames
        assert actions[0]["name"] == "v_lights"
        assert accepted is True
        assert status == "TRIGGER_GAME_ACTION_STATUS_OK"
        assert len(seen) == 3
        for metadata in seen:
            headers = {key.lower(): value for key, value in metadata}
            assert headers.get("authorization") == "Bearer seat-of-the-pants"
    finally:
        await channel.close()
        await server.stop(0)
