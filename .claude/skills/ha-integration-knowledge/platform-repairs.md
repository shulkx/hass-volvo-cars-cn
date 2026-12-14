> Adapted from Home Assistant core's `ha-integration-knowledge` skill (https://github.com/home-assistant/core/tree/e671057c7214c8ce501c7f9e05f0fa58e60de780/.claude/skills/ha-integration-knowledge, commit `e671057`),
> licensed under Apache-2.0 (see `.claude/skills/LICENSE-home-assistant.md`).
> Changes: paths for a custom integration.

# Repairs platform

Platform exists as `custom_components/volvo_cars_cn/repairs.py`.

- **Actionable Issues Required**: All repair issues must be actionable for end users
- **Issue Content Requirements**:
  - Clearly explain what is happening
  - Provide specific steps users need to take to resolve the issue
  - Use friendly, helpful language
  - Include relevant context (device names, error details, etc.)
- **String Content Must Include**:
  - What the problem is
  - Why it matters
  - Exact steps to resolve (numbered list when multiple steps)
  - What to expect after following the steps
- **Avoid Vague Instructions**: Don't just say "update firmware" - provide specific steps
- **Severity Guidelines**:
  - `CRITICAL`: Reserved for extreme scenarios only
  - `ERROR`: Requires immediate user attention
  - `WARNING`: Indicates future potential breakage
- Only create issues for problems users can potentially resolve
