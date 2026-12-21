# Cover Time Percentage — time-based position for Tuya shutters and RF awnings

[Leer en español](README.es.md)

A Home Assistant custom integration that gives a **position (0–100 %)** to roller shutters driven by **Tuya / Smart Life curtain switches** and to **awnings controlled by radio (RF)**, for example through a Broadlink remote, that only know *open*, *close* and *stop*. It measures time, optionally uses a door sensor at the bottom (or at the retracted position of an awning), and ships with its own dashboard card with guided calibration.

![The card with shutters at 25 % and 50 %, and a step of the guided calibration](https://raw.githubusercontent.com/semoja-ha/cover-time-percentage/main/images/card_en.png)

*Left and middle: the card with a shutter at 25 % and another at 50 %. The slider and the 25/50/75/100 % buttons send it to a position; Up, Stop, Down and Vent (slats just open) work as usual. Right: one step of the guided calibration.*

> **Status: 0.2.0, early.** In daily use since December 2026 on five real shutters in one house, all with the same kind of Tuya switch. Measured with a tape: within ±2 points going up and down. Other Tuya switches may report differently. **Awnings by radio are new in 0.2.0**: in use since 21 December 2026 on two awnings driven by a Broadlink RM4 pro, each with a retracted sensor; first checks give about ±4 points. Feedback is welcome.
>
> **In English and Spanish.** Each user sees their own Home Assistant language; any language other than Spanish gets English.

## What makes it different

There are good time-based cover integrations already, such as [ha-cover-time-based](https://github.com/Sese-Schneider/ha-cover-time-based). This one is built specifically on top of the **existing Tuya cover entity**:

- **No rewiring, no reflashing.** It wraps the cover that the official Tuya integration already creates.
- **Uses Tuya's own timestamps.** Every open / close / stop report carries the time the switch acted, so moves made from the wall switch or the Smart Life app are tracked too.
- **Knows who gave the order.** Its own orders and orders from Home Assistant (automations, Alexa, groups, other cards) are taken at face value; orders from outside (wall, Smart Life, Tuya scenes) are corrected by the wall delay.
- **Models the real shutter:** the slats opening before the shutter lifts, and the roll getting thicker so the top goes faster (a "curve" factor).
- **Optional bottom sensor:** any binary sensor (for example a Zigbee door sensor) resets the position to zero at the exact moment the shutter touches the sill.
- **Guided calibration from the card:** about 5 minutes with a phone and a tape measure.
- **Its own card:** a drawing of the shutter with its slats, percentage buttons, and optional dots for extra sensors. No resources to add by hand.

### Awnings and other covers by radio (RF)

![The awning card at 60 % and retracted, and a step of its calibration](https://raw.githubusercontent.com/semoja-ha/cover-time-percentage/main/images/toldo_en.png)

*Left and middle: an awning at 60 % and another one retracted (the green dot is the retracted sensor). Extend, Stop and Retract instead of Up, Stop, Down and Vent. Right: step 2 of its three-step calibration.*

Since 0.2.0 it also works on top of **any other cover**, for example a [template cover](https://www.home-assistant.io/integrations/template/) whose open / close / stop actions run scripts that send RF codes through a Broadlink. Nobody confirms those movements, so:

- **It trusts each order** from the moment it is sent, including orders that automations send straight to that cover.
- **It never sends "stop" to a motor that may be standing still**, nor at the end stops: on some RF motors, stop while idle moves to a stored position.
- **With a retracted sensor it notices lost RF orders:** if the sensor doesn't release after "extend", or the awning hasn't reached it after "retract", the order is sent once more.
- **Awning type:** no slats or vent button; the card shows Extend / Stop / Retract and a side view of the awning. Calibration takes three steps. With a sensor it also measures how long the awning moves before the sensor releases.

## Requirements

- Home Assistant **2026.12** or later (tested on 2026.12.2).
- For shutters: the official **Tuya** integration, with the shutter already added. For RF awnings: a cover that sends the orders, such as a template cover running your Broadlink scripts.
- A motor with **its own end stops** (it stops by itself at the top and bottom).
- In the Smart Life app, set the **switch run time 2–3 s longer** than a full travel including the slats. If it cuts earlier, the shutter won't reach the top.
- Optional: a **door sensor** at the bottom. Magnet on the bottom bar of the shutter, sensor on the frame or guide, less than 1–1.5 cm apart when closed. It should change exactly when the bar touches the sill.

## Install

[![Open your Home Assistant instance and open this repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=semoja-ha&repository=cover-time-percentage&category=integration)

**With HACS (custom repository):** HACS → three dots → *Custom repositories* → add `https://github.com/semoja-ha/cover-time-percentage` as *Integration* → install **Persiana por tiempo** → restart Home Assistant.

**By hand:** copy `custom_components/persiana_tiempo` into `/config/custom_components/` and restart Home Assistant.

Then:

1. **Settings → Devices & services → Add integration → Time-based shutter.**
2. Give it a name (different from the original one), choose **Roller shutter** or **Awning**, pick the cover that sends the orders (the Tuya shutter, or the template cover of the awning) and, if you have one, the bottom or retracted sensor.
3. Reload the page and add the **Time-based shutter** card to your dashboard.

Add more shutters by repeating from step 1; no restart needed.

## The card

```yaml
type: custom:persiana-tiempo-card
entity: cover.living_room_shutter
name: Living room                               # optional
sensor_medio: binary_sensor.shutter_middle_contact # optional: draws a dot
altura_medio: 50                                # optional: % where that sensor is
```

The middle sensor is only drawn; it does not correct the position yet.

## Calibrate

Stand in front of the shutter with your phone and a tape measure and press **Calibrate the shutter** on the card. Seven steps:

1. It goes fully down.
2. Up: press when it lifts off.
3. Press when it reaches the top.
4. Down: press when it touches the sill.
5. Press when it is fully closed.
6. It goes up towards the middle; type the centimetres (optional, gives the curve).
7. Press the wall switch and the card at the same time (optional, gives the wall delay; default 0.16 s).

With a bottom sensor, steps 2 and 4 are marked automatically. **Stop and cancel** stops at any time and keeps the previous calibration.

**An awning** has three steps: retract it fully, extend it fully (press when the motor stops), and retract it again (press when it is fully in; a retracted sensor marks it by itself). By radio there is no wall-delay step.

## Check with a tape

From fully closed, ask for 25, 50, 75 and 100 %, measuring each time; then 50 % from the top to check the way down. Up to ±2 points is normal. If the error grows the higher it goes, the up time is too long: shorten it in **Configure**.

## Tips

- An automation that stops the shutter half way should **not act** while the integration is moving it to a percentage or calibrating: check that the shutter's `destino` and `calibracion` attributes are empty.
- Tuya scenes that move "for some seconds" don't always end at the same height. Use a script that sets a percentage instead.
- To move several shutters together, create a Home Assistant **cover group**.

## Tests

`pruebas/` holds a simulator with 64 checks (shutters with Tuya, plus awnings and shutters by radio, with lost orders) that runs the real code in the browser with Pyodide. On Windows, run `pruebas/servidor.ps1` and open `http://localhost:8768`. It needs internet to load Pyodide.

## Changelog

- **0.2.0:** awnings and any cover by radio (RF), without confirmation: awning type, three-step calibration, lost RF orders repeated with a retracted sensor, Extend / Retract card with an awning drawing.
- **0.1.3:** card, calibration and error messages in English too.
- **0.1.2:** default wall delay 0.16 s instead of 2.3 s.
- **0.1.1:** orders from Home Assistant are no longer treated as wall presses.
- **0.1.0:** first version.

## License

[MIT](LICENSE)
