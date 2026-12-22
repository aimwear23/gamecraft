# Contributing to gamecraft

Thanks for helping. A good skill is narrow, correct for a named engine version, and ends with checks an agent can
actually run.

1. Pick a group under `skills/` (see the list in [AUTHORING.md](AUTHORING.md)) and copy
   [templates/SKILL.template.md](templates/SKILL.template.md) to `skills/<group>/<your-skill>/SKILL.md`.
2. Follow [AUTHORING.md](AUTHORING.md): frontmatter, section order, 80-450 lines, relative links that resolve,
   scripts that use only the Python or Node standard library and support `--help`.
3. Test every code block you can. Say in the skill which version it was written for.
4. Run the checks and regenerate the generated files:

   ```bash
   python3 scripts/validate.py --scripts
   python3 scripts/build_catalog.py
   python3 -m unittest discover -s tests
   ```

5. Open a pull request that says what the skill does and how you tested it.

Fixes to existing skills are just as welcome: wrong APIs, outdated versions, missing pitfalls.

Please write in your own words, and only add assets or code you have the right to share under the MIT licence.
