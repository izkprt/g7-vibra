# g7-vibra

Rumble on Linux for the **GameSir G7 Pro** on its 2.4 GHz dongle when it is stuck in HID mode (`3537:6701`).

[Leia em português](README.pt-BR.md)

## Is this for you?

With the controller on and connected through the dongle:

```bash
lsusb | grep 3537
```

| ID | Meaning |
|---|---|
| `3537:6701` | HID mode over the dongle. Input works, rumble does not. **This project is for you.** |
| `3537:1022` | Another HID mode. Hold **Share + Menu** for 3 to 5 seconds; on the tested unit this switched it to `6701`. |
| `3537:109c` | Xbox mode, handled by the kernel's `xpad` driver. If it stays here with the controller on and buttons responding, you do not need this. |

Bluetooth and cable are not supported.

## Why it happens

In this mode the controller shows up as a generic HID gamepad. Its descriptor declares a rumble report, but `hid-generic` does not use it, so games and Steam are told that the controller has no rumble.

On the tested unit the dongle briefly appeared as `109c`, `xpad` loaded, and it then re-enumerated as `6701` (once within 2 seconds). Button shortcuts did not keep it in `109c`.

## How it works

`g7-vibra.py` is a single Python file that uses only the standard library:

1. finds the `6701` gamepad and grabs it, so games do not get each input twice;
2. creates a virtual Xbox controller through `uinput`, with rumble support;
3. forwards buttons and axes to the virtual controller, and rumble from games back to the real one.

It does not use the network or write settings to the controller. When it stops, the virtual controller disappears and everything goes back to how it was.

### Rumble packet

Nine bytes, written to the gamepad's `hidraw` node:

| Byte | Value | Meaning |
|---|---|---|
| 0 | `0x02` | report ID |
| 1 | `0x03` | both grip motors |
| 2, 3 | `0x00` | trigger motors (not used, untested) |
| 4 | 0-100 | strong motor |
| 5 | 0-100 | weak motor |
| 6 | 0-100 | duration in 10 ms steps |
| 7, 8 | `0x00` | delay, repeats |

The controller stops by itself after the duration, so the bridge resends the packet every 0.5 s while an effect is playing.

## Usage

Test the motors (strong, then weak):

```bash
sudo python3 g7-vibra.py --test
```

Run the bridge (Ctrl+C to stop):

```bash
sudo python3 g7-vibra.py
```

Start it with the computer (systemd), or remove it:

```bash
sudo bash install.sh
sudo bash install.sh --remove
```

Then restart Steam. If two controllers show up, pick **GameSir G7 Pro (g7-vibra)**.

Stop any bridge running in a terminal before installing. To see what the service is doing: `journalctl -u g7-vibra -e`.

Messages are shown in Portuguese or English, following the system language.

Root is needed to create the virtual controller and talk to the dongle. The installer copies the script to a root-owned folder, and the service runs with no network access and no access to `/home`.

## Status

Experimental. Tested on **one** controller:

- CachyOS, kernel 7.4.0-6, dongle USB version 1.57
- `--test`: works
- `fftest` through the virtual controller: works
- In a real game: works (Black Myth: Wukong, on Steam)
- systemd installer: works; starting after a reboot is not confirmed yet

Trigger motors, gyro and the four extra buttons are not supported. Reports from other units and firmware versions are welcome. Please include your `lsusb | grep 3537` output.

## Tests

No controller needed:

```bash
python3 test_g7_vibra.py
python3 test_sintetico.py
```

The first checks the logic only. The second runs the real bridge between a fake controller and a fake game, and checks buttons, axes, rumble timing, gain, a game that closes mid-rumble and a controller that disconnects. It needs access to `/dev/uinput`. Close Steam and games first: they open every new controller and may send their own rumble.

## Alternatives

- [GameSir Native Linux](https://github.com/RetroGamerGER/gamesir-native-linux): experimental kernel driver with more features.
- [Deadband](https://github.com/broroeror/deadband): configuration app for GameSir controllers.
- SDL 3.6 adds support for the G7 Pro. The change reviewed for this project lists `1022` over Bluetooth, not `6701`.

## Credits

The rumble report was found and published in [deadband issue #115](https://github.com/broroeror/deadband/issues/115), together with a C bridge that uses the same approach. This is a separate Python implementation based on that description, written with help from Claude (AI).

Not affiliated with GameSir or Microsoft.

## License

[MIT](LICENSE)
