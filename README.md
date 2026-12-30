# Thermia Genesis

A custom [Home Assistant](https://www.home-assistant.io/) integration for
Thermia Diplomat Inverter and Mega heat pumps over Modbus TCP, using
[pythermiagenesis](https://github.com/CJNE/pythermiagenesis).

Requires Home Assistant **2026.11 or newer**. Enable Modbus on the heat pump
and make its TCP port (normally 502) reachable from Home Assistant.

## Installation

Install this repository as a custom integration in [HACS](https://hacs.xyz/),
or copy `custom_components/thermiagenesis` into your Home Assistant
`custom_components` directory. Restart Home Assistant, then go to
**Settings → Devices & services → Add integration → Thermia Genesis**.

Enter the pump's hostname/IP address, TCP port and model (`inverter` or
`mega`). The connection is validated before the configuration is saved.

## Updating

Update the existing installation; do not remove the integration or add the
pump again. Existing configuration, entity IDs and customizations are kept.
Read the release notes and check the required Home Assistant version before
updating. A backup of your Home Assistant configuration is recommended.

- **HACS:** Open HACS, find Thermia Genesis and install the available update.
- **Manual installation:** Replace the `custom_components/thermiagenesis`
  directory with the one from the new release. Do not delete your Home
  Assistant configuration or `.storage` files.

Restart Home Assistant after updating. Existing configurations migrate
automatically when needed; no manual changes to registry files are required.

## Entities

| Platform      | Purpose                                                   |
| ------------- | --------------------------------------------------------- |
| Sensor        | Temperatures, energy, operating hours and pump demand     |
| Binary sensor | Discrete inputs and alarms                                |
| Climate       | Heating, pool and hot-water controls, where supported     |
| Switch        | Writable coils, including circuit enable/disable controls |
| Number        | Writable holding-register settings                        |
| Select        | Writable Enum holding-register settings                   |

The integration exposes the register entities supported by the selected
model. Most are disabled by default; enable those you need on the device's
entity page.

For recommended sensors, explanations of power and energy readings, and
model-specific setup advice, start with the
[entity setup guide in Discussions](https://github.com/CJNE/thermiagenesis/discussions/364).

Gear-limit controls use the pump's reported number of available compressor
gears as their upper bound, without needing to enable the separate gear-count
sensor. If the count is missing or non-positive, the existing limit of 9 is
retained.

Enabled entities' registers are polled every 30 seconds, together with
firmware version registers. The heat-pump summary also reads the operating
information and alarm registers it displays. Removing or disabling an
entity releases its register subscriptions.

If no room-temperature sensor is installed, the pump's 200°C room-temperature
reading is treated as missing. The heating climate omits the measurement and
the standalone room-temperature sensor shows `unknown`; heating controls and
the target temperature remain available.

Controls write the requested register once, then refresh from the pump.
Displayed values come from readback rather than optimistic state changes.
Connection/readback failures make the entities unavailable until a
successful refresh. Modbus I/O runs outside Home Assistant's event loop.

**Use controls with care:** they change how your heat pump operates.
Modbus TCP has no authentication; keep the pump on a trusted network and
do not expose port 502 to the internet. Failed write acknowledgements are
reported without automatically retrying the command. A missing acknowledgement
does not prove that the pump did not apply the change; readback alone is not
proof that a command was accepted.

## Multiple heat pumps and upgrades

Each configured pump has its own device and entity identities. Adding the
same host and port again is rejected, even if a different model is selected.
Without a device serial number, this check cannot recognize that a hostname
and an IP address point to the same physical pump.

Existing configurations migrate automatically. Their entity IDs, entity
registry IDs, custom names, icons, disabled settings, areas and device IDs
are retained; only the integration's internal unique IDs change. Device
model information now reflects the selected pump instead of a fixed model.
Existing duplicate configurations are not automatically removed.

## Development

See [CONTRIBUTING.md](CONTRIBUTING.md) for the development environment,
test commands and contribution guidelines. Tests use a mocked pump and
do not contact real hardware.

## Credits and license

Originally generated from the Home Assistant Custom Component Cookiecutter
and integration_blueprint templates. Licensed under the [MIT License](LICENSE).
