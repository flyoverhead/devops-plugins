---
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash, AskUserQuestion]
tags: [outcome]
---

/sdlc:change fix: parse_port(" 8080 ") returns 0 but should return 8080, padding comes from a config file
