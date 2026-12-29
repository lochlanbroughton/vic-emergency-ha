# VicEmergency for Home Assistant (unofficial)

Warnings, fires, fire danger ratings and total fire bans from [VicEmergency](https://www.emergency.vic.gov.au/respond/), for any place in Victoria, Australia.

> **Don't rely on this for your safety.** It can be late, wrong or unavailable. If life is at risk, call **000**. For official warnings use [emergency.vic.gov.au](https://www.emergency.vic.gov.au/respond/), the VicEmergency app or the VicEmergency Hotline on **1800 226 226**.
>
> This project is not affiliated with or endorsed by VicEmergency or Emergency Management Victoria.

## Install

1. In HACS, add this repository as a custom repository of type "Integration", then download it. (HACS needs the repository to be public. Without HACS, copy `custom_components/vic_emergency` into your `config/custom_components`.)
2. Restart Home Assistant.
3. In Settings > Devices & services, choose **Add integration** and search for "VicEmergency".
4. Check the pin and the circle around it. The circle is how far away "nearby" reaches: 20 km unless you change it.

You can add more than one place. To move one, choose **Reconfigure** in its menu.

## What you get

| Entity | What it says |
| --- | --- |
| Warning | The most serious warning whose area covers the place: `no_warning`, `community_information`, `advice`, `watch_and_act`, `unrecognised`, `emergency_warning` or `evacuation`. |
| Warning nearby | The same, for warnings that cover the place or come within the circle. |
| Weather warning | On while a Bureau of Meteorology warning covers the place. These cover whole districts, so they're common. |
| Fires nearby | How many fire reports there are within the circle, not counting ones that are finished. Two agencies can report the same fire. |
| Nearest fire | How far away the nearest of those is, or unknown if there are none. |
| Fire danger today, tomorrow | `no_rating`, `moderate`, `high`, `extreme` or `catastrophic`, for the place's fire district. |
| Total fire ban today, tomorrow | On if there's a ban in the place's fire district. |
| Heat health alert, Thunderstorm asthma risk | Today's, in the words VicEmergency uses. |
| Feed | A problem if VicEmergency couldn't be read, or part of it couldn't. |

The two warning sensors have the most serious warning's `title`, `action` and `url` as attributes, and a list of all of them in `warnings`. Any warning whose location couldn't be read is in `without_location`: it may or may not be for your place.

For example, to be told when a warning gets more serious:

```yaml
triggers:
  - trigger: state
    entity_id: sensor.vicemergency_warning
    to: [watch_and_act, unrecognised, emergency_warning, evacuation]
actions:
  - action: notify.notify
    data:
      title: "{{ state_attr('sensor.vicemergency_warning', 'title') }}"
      message: "{{ state_attr('sensor.vicemergency_warning', 'action') }}"
```

## Safety rules

These are deliberate. Keep them when changing the code.

- **A failure is never "no warning".** If the feed can't be read, or stops changing, the last good copy is used until it's 30 minutes old. Then every entity is unavailable, except Feed, which says there's a problem.
- **"No warning listed" isn't an all clear.** New emergencies may not have a warning yet.
- **An unknown fire ban is unknown**, never "no ban". The same goes for ratings.
- **Nothing is dropped quietly.** A warning of a level that isn't known here is `unrecognised`, and ranks above Watch and Act. Entries that can't be read are counted on Feed.

## Data and privacy

The feed is read every 2 minutes, once however many places you add. The whole state is downloaded and compared with your place inside Home Assistant, so **VicEmergency is never sent your location**.

It's the feed behind the VicEmergency website. Its format is undocumented and may change. The code licence (MIT) doesn't cover the data.

## Develop

Python 3.14:

```bash
pip install -r requirements-test.txt
pytest
```

`feed.py` and `geo.py` have no Home Assistant code in them. They're based on [vic-emergency-mcp](https://github.com/lochlanbroughton/vic-emergency-mcp), which answers the same questions for AI assistants.
