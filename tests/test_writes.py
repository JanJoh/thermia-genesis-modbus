"""Writing a setting: a write the pump did not accept must not look accepted."""

import asyncio

import pytest
from pyModbusTCP.constants import MB_EXCEPT_ERR
from pyModbusTCP.constants import MB_TIMEOUT_ERR

import thermia_genesis_modbus.const as const
from thermia_genesis_modbus import ThermiaGenesis
from thermia_genesis_modbus import ThermiaWriteError

COIL = const.ATTR_COIL_ENABLE_HEAT
HOLDING = const.ATTR_HOLDING_COMFORT_WHEEL_SETTING


class WriteClient:
    """Records writes and answers them the way pyModbusTCP does."""

    def __init__(self, answer=True, error=0, raises=None):
        self.answer = answer
        self.error = error
        self.raises = raises
        self.writes = []
        self.closed = 0

    def is_open(self):
        return True

    def close(self):
        self.closed += 1

    def _write(self, kind, address, value):
        self.writes.append((kind, address, value))
        if self.raises:
            raise self.raises
        return self.answer

    def write_single_coil(self, address, value):
        return self._write("coil", address, value)

    def write_single_register(self, address, value):
        return self._write("holding", address, value)

    def last_error(self):
        return self.error

    def last_except_txt(self, verbose=False):
        return "illegal data value"


def pump(client):
    thermia = ThermiaGenesis("192.0.2.10", kind=const.MODEL_MEGA, delay=0)
    thermia._client = client
    return thermia


def test_an_accepted_coil_write_returns_the_value():
    client = WriteClient()
    assert asyncio.run(pump(client).async_set(COIL, True)) is True
    assert client.writes == [("coil", const.REGISTERS[COIL][const.KEY_ADDRESS], True)]


def test_an_accepted_holding_write_is_scaled():
    client = WriteClient()
    meta = const.REGISTERS[HOLDING]
    asyncio.run(pump(client).async_set(HOLDING, 21.5))
    assert client.writes == [
        ("holding", meta[const.KEY_ADDRESS], int(21.5 * meta[const.KEY_SCALE]))
    ]


def test_a_refused_write_raises_with_the_modbus_reason():
    client = WriteClient(answer=None, error=MB_EXCEPT_ERR)
    with pytest.raises(ThermiaWriteError, match="illegal data value"):
        asyncio.run(pump(client).async_set(HOLDING, 99))


def test_a_write_that_never_got_an_answer_raises():
    client = WriteClient(answer=None, error=MB_TIMEOUT_ERR)
    with pytest.raises(ThermiaWriteError, match="did not accept"):
        asyncio.run(pump(client).async_set(COIL, False))


def test_a_transport_error_during_a_write_raises():
    client = WriteClient(raises=OSError("connection reset"))
    with pytest.raises(ThermiaWriteError, match="connection reset"):
        asyncio.run(pump(client).async_set(COIL, True))


def test_an_input_register_cannot_be_written():
    client = WriteClient()
    with pytest.raises(ThermiaWriteError, match="not a writable register"):
        asyncio.run(pump(client).async_set(const.ATTR_INPUT_OUTDOOR_TEMPERATURE, 1))
    assert client.writes == []


def test_the_connection_is_closed_even_when_a_write_fails():
    client = WriteClient(answer=None)
    with pytest.raises(ThermiaWriteError):
        asyncio.run(pump(client).async_set(COIL, True))
    assert client.closed == 1


def test_the_error_message_reads_well():
    client = WriteClient(answer=None, error=MB_EXCEPT_ERR)
    with pytest.raises(ThermiaWriteError) as caught:
        asyncio.run(pump(client).async_set(HOLDING, 99))
    assert str(caught.value) == caught.value.message
    assert str(caught.value).startswith("The pump did not accept 99")
