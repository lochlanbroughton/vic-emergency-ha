# Agent notes

- People may rely on this in an emergency. Read "Safety rules" in README.md first, and add a test for any change to how failures, old data or unreadable entries are handled.
- This repo is public and for anyone in Victoria. Keep everything about one person's home out of it: locations, addresses, entity names, device names and automations. That goes for tests, commit messages, pull requests and issues too.
- Test data is made up. Never record a real search or a real home's location in tests or logs.
- This was written independently, on top of vic-emergency-mcp. Don't copy code from other VicEmergency integrations.
- The feed is undocumented. Stay tolerant: count or pass on what isn't recognised, and never reject the whole feed for it.
- It only reports. Leave alerts and automations to the people who use it.
- Don't change entity keys or the domain, because people's automations depend on them.
- Public text must not say or suggest that VicEmergency has approved this, and the icon mustn't look like theirs.
- Raise `version` in `manifest.json` with each release.
