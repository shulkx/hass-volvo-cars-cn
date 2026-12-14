> Adapted from Home Assistant core's `ha-integration-knowledge` skill (https://github.com/home-assistant/core/tree/e671057c7214c8ce501c7f9e05f0fa58e60de780/.claude/skills/ha-integration-knowledge, commit `e671057`),
> licensed under Apache-2.0 (see `.claude/skills/LICENSE-home-assistant.md`).
> Changes: paths for a custom integration.

# Integration Diagnostics

Platform exists as `custom_components/volvo_cars_cn/diagnostics.py`.

- **Required**: Implement diagnostic data collection
- **Security**: Never expose passwords, tokens, or sensitive coordinates
- **This repository**: redact with `async_redact_data`: VIN, coordinates, tokens, phone numbers, account IDs. Include per-stream state (open, last message, reopen count, last error).
