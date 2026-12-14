---
name: ha-review
description: Reviews volvo_cars_cn code changes against Home Assistant standards and this repository's rules, and provides constructive feedback. Should be used when a review is requested to provide a consistent review behavior and output format. This skill can be used for code reviews in general, not just for GitHub pull requests.
---

> Adapted from Home Assistant core's `ha-review` skill (https://github.com/home-assistant/core/tree/e671057c7214c8ce501c7f9e05f0fa58e60de780/.claude/skills/ha-review, commit `e671057`),
> licensed under Apache-2.0 (see `.claude/skills/LICENSE-home-assistant.md`).
> Changes: default base branch, the public check, and the section "This repository".

# Review Code Changes

## Scope:
- Unless instructed otherwise, review the full changes (the ones from the branch plus uncommitted ones) against the target branch. Resolve the base to an available ref (prefer `origin/<base>`, then local `<base>`) and review `git diff "$(git merge-base "$BASE_REF" HEAD)"`; use `main` as the default base.

## Analyze the code changes for:
- Code quality and style consistency
- Potential bugs or issues
- Performance implications
- Security concerns
- Test coverage
- Documentation updates if needed
- Values that reach new code from existing code. Read the producing side, including its fallbacks and defaults, not only the diff.
- State added to an entity or coordinator. Check where it is reset, for example on reconnect or reload.

## Quality scale:
- If the changes include a `quality_scale.yaml` file, run a subagent to verify all the added or modified rules, following the `ha-quality-scale-verify` skill.
- Include the verification results in the final review comments.

## Verification:
- After the review, run parallel subagents for each finding to double-check it.
- When a finding suggests a change, also check that the suggested change is valid, for example that it does not violate one of the Home Assistant pylint plugin rules.
- Spawn up to a maximum of 10 parallel subagents at a time.
- Gather the results from the subagents and summarize them in the final review comments.

## IMPORTANT:
- Just review. DO NOT make any changes.
- Be constructive and specific in your comments.
- Suggest improvements where appropriate.
- No need to run tests or linters, just review the code changes. Exception: run `python script/check_public.py` and include its result.
- No need to highlight things that are already good.

## Output format:
- List specific comments for each file/line that needs attention.
- In the end, summarize with an overall assessment (approve, request changes, or comment) and bullet point list of changes suggested, if any.
  - Example output:
    ```
    Overall assessment: request changes.
    1. [CRITICAL] sensor.py:143 - Memory leak
    2. [PROBLEM] data_processing.py:87 - Inefficient algorithm
    3. [SUGGESTION] test_init.py:45 - Improve x variable name
    4. [NIT][PRE-EXISTING] const.py:12 - Unused constant
    ```
  - Make sure to include the file and line number when possible in the bullet points.
  - Flag findings with `[PRE-EXISTING]` after the category when the issue already exists on the base branch and the change only touches, moves or sits next to that code. Confirm against the base branch before flagging. Pre-existing findings should not on their own make the overall assessment "request changes".

## This repository:
- Follow the `ha-integration-knowledge` skill and `docs/design.md`.
- Check that `custom_components/volvo_cars_cn/api/` does not import `homeassistant`.
- Check streams and commands against `docs/design.md`: streams reopen with backoff and are cancelled explicitly; commands read the whole response stream; channels are closed on unload.
- Check the public/private split in `CLAUDE.md`: no VIN, phone numbers, tokens, coordinates or trip addresses, no reverse-engineering details, no code copied from other integrations.
