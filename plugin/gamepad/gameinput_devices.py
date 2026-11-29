"""
Enumerate the devices GameInput can see.

From the Talon REPL:

    actions.user.gameinput_list_devices()        # controllers: gamepads, arcade sticks, wheels, ...
    actions.user.gameinput_list_all_devices()    # also keyboards, mice and sensors

Each prints a table and returns a list of dicts, so you can also poke at the result:

    [d["vid_pid"] for d in actions.user.gameinput_list_devices()]
"""

import ctypes
from ctypes import byref, c_void_p, c_uint64

from talon import Module

from . import GameInput as GI


mod = Module()

CONTROLLER_KINDS = (
    GI.GameInputKind.Controller
    | GI.GameInputKind.ArcadeStick
    | GI.GameInputKind.FlightStick
    | GI.GameInputKind.Gamepad
    | GI.GameInputKind.RacingWheel
)

ALL_KINDS = (
    CONTROLLER_KINDS
    | GI.GameInputKind.Keyboard
    | GI.GameInputKind.Mouse
    | GI.GameInputKind.Sensors
)


# -----------------------------------------------------------------------------
# Decoding helpers
# -----------------------------------------------------------------------------

def _flag_names(flag_type, value):
    """Names of the individual flags set in value (composite members are skipped)."""
    names = []
    for member in flag_type:
        bits = member.value
        if bits and (bits & (bits - 1)) == 0 and value & bits:   # single-bit members only
            names.append(member.name)
    return names


def _kind_names(value):
    # Gamepad/ArcadeStick/etc. are single-bit; Controller (0xE) is composite and skipped.
    return _flag_names(GI.GameInputKind, value)

def _status_names(value):
    names = []
    if value & GI.GameInputDeviceStatus.Connected:
        names.append("Connected")
    if value & GI.GameInputDeviceStatus.HapticInfoReady:
        names.append("HapticInfoReady")
    return names or ["NoStatus"]


def _family_name(value):
    try:
        return GI.GameInputDeviceFamily(value).name
    except ValueError:
        return f"Unknown({value})"


def _text(value):
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return str(value)


def _read_device(device_ptr, current_status):
    """Copy everything we want out of a device while the pointer is guaranteed valid."""
    info_ptr = c_void_p()
    hr = GI.IGameInputDevice.getDeviceInfo(device_ptr, byref(info_ptr))
    if hr != 0 or not info_ptr.value:
        return {"error": f"GetDeviceInfo failed (HRESULT=0x{hr & 0xFFFFFFFF:08X})"}

    info = ctypes.cast(info_ptr, ctypes.POINTER(GI.GameInputDeviceInfo)).contents

    return {
        "name": _text(info.displayName),
        "vid_pid": f"{info.vendorId:04X}:{info.productId:04X}",
        "vendor_id": info.vendorId,
        "product_id": info.productId,
        "family": _family_name(info.deviceFamily),
        "kinds": _kind_names(info.supportedInput),
        "status": _status_names(current_status),
        "rumble": bool(info.supportedRumbleMotors),
        "pnp_path": _text(info.pnpPath),
    }


# -----------------------------------------------------------------------------
# Enumeration
# -----------------------------------------------------------------------------

def enumerate_devices(kinds=CONTROLLER_KINDS, connected_only=True):
    """Return a list of dicts, one per device GameInput reports for the given kinds."""
    status_filter = (
        GI.GameInputDeviceStatus.Connected if connected_only else GI.GameInputDeviceStatus.AnyStatus
    )

    gameinput = GI.create_gameinput()
    devices = []

    def callback(callback_token, context, device_ptr, timestamp, current_status, previous_status):
        # Exceptions inside a ctypes callback are swallowed, so record them instead.
        try:
            if device_ptr:
                devices.append(_read_device(c_void_p(device_ptr), current_status))
        except Exception as e:
            devices.append({"error": f"{type(e).__name__}: {e}"})

    callback_ref = GI.GameInputDeviceCallback(callback)   # must stay alive during the call
    token = c_uint64()

    try:
        hr = GI.IGameInput.registerDeviceCallback(
            gameinput,
            None,
            kinds,
            status_filter,
            GI.GameInputEnumerationKind.BlockingEnumeration,
            None,
            callback_ref,
            byref(token),
        )
        GI.check_hresult(hr, "RegisterDeviceCallback")

        if token.value:
            GI.IGameInput.unregisterCallback(gameinput, token.value)
    finally:
        GI.IUnknown.release(gameinput)

    return devices


def _print_devices(devices):
    if not devices:
        print("GameInput: no devices found")
        return

    print(f"GameInput: {len(devices)} device(s)")
    for i, d in enumerate(devices):
        print()
        if "error" in d:
            print(f"[{i}] error: {d['error']}")
            continue
        print(f"[{i}] {d['name'] or '(no name)'}")
        print(f"    VID:PID   {d['vid_pid']}")
        print(f"    family    {d['family']}")
        print(f"    kinds     {', '.join(d['kinds']) or '-'}")
        print(f"    status    {', '.join(d['status'])}")
        print(f"    rumble    {'yes' if d['rumble'] else 'no'}")
        if d["pnp_path"]:
            print(f"    pnp path  {d['pnp_path']}")


# -----------------------------------------------------------------------------
# Talon actions
# -----------------------------------------------------------------------------

@mod.action_class
class Actions:

    def gameinput_list_devices() -> list[dict]:
        """Print and return the controllers (gamepads, arcade sticks, wheels, ...) GameInput can see."""
        devices = enumerate_devices(CONTROLLER_KINDS)
        _print_devices(devices)
        return devices

    def gameinput_list_all_devices() -> list[dict]:
        """Print and return every device GameInput can see, including keyboards, mice and sensors."""
        devices = enumerate_devices(ALL_KINDS)
        _print_devices(devices)
        return devices
